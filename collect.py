"""① 수집·필터: RSS → 키워드 필터·트랙 분류·중복 제거 → today.json (AI 안 씀)

실행: python collect.py            # 최근 24시간
      HOURS=72 python collect.py   # 시험할 때 범위 넓히기
"""
import html
import json
import os
import re
import socket
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import yaml

ROOT = Path(__file__).parent
KST = timezone(timedelta(hours=9))
HOURS = int(os.environ.get("HOURS", "24"))
MAX = {("article", "동향"): 6, ("article", "기술"): 4, ("video", None): 3}
UA = "Mozilla/5.0 (energy-briefing personal RSS reader)"

socket.setdefaulttimeout(20)


def clean(text, limit=300):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return text[:limit]


def published(entry):
    t = entry.get("published_parsed") or entry.get("updated_parsed")
    return datetime(*t[:6], tzinfo=timezone.utc) if t else None


def fetch(url, label):
    feed = feedparser.parse(url, agent=UA)
    if feed.bozo and not feed.entries:
        print(f"  ✗ {label}: {feed.get('bozo_exception')}")
    else:
        print(f"  ✓ {label}: {len(feed.entries)}개")
    return feed.entries


def compile_keywords(words):
    pats = []
    for k in words:
        if k.isascii():  # 영어: 단어 단위, 대문자 약어는 대소문자 구분
            flags = 0 if k.isupper() else re.I
            pats.append(re.compile(r"(?<![A-Za-z])" + re.escape(k) + r"(?![A-Za-z])", flags))
        else:
            pats.append(re.compile(re.escape(k)))
    return pats


def hits(text, pats):
    return sum(1 for p in pats if p.search(text))


def norm_title(title):
    # 구글 뉴스 제목 끝의 " - 언론사" 제거 후 비교
    return re.sub(r"\s+-\s+[^-]+$", "", title).replace(" ", "")


def bigrams(title):
    t = re.sub(r"[^0-9A-Za-z가-힣]", "", title.lower())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def similar(a, b):
    """제목 두 글자 조각이 많이 겹치면 같은 사건으로 봄"""
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) > 0.5


def real_link(url):
    """구글 뉴스 중계 주소 → 진짜 기사 주소 (실패하면 그대로)"""
    if "news.google.com" not in url:
        return url
    try:
        from googlenewsdecoder import gnewsdecoder
        res = gnewsdecoder(url, interval=1)
        return res.get("decoded_url") or url
    except Exception:
        return url


def main():
    sources = yaml.safe_load((ROOT / "sources.yaml").read_text(encoding="utf-8"))
    kw = yaml.safe_load((ROOT / "keywords.yaml").read_text(encoding="utf-8"))
    trend, tech = compile_keywords(kw["동향"]), compile_keywords(kw["기술"])
    since = datetime.now(timezone.utc) - timedelta(hours=HOURS)

    jobs = []  # (kind, source, url, track, use_filter)
    for s in sources.get("articles", []):
        jobs.append(("article", s["name"], s["url"], s.get("track"), s.get("filter", True)))
    for s in sources.get("youtube", []):
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={s['channel_id']}"
        jobs.append(("video", s["name"], url, s.get("track"), s.get("filter", True)))
    for s in sources.get("google_news", []):
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(s["q"])
               + "&hl=ko&gl=KR&ceid=KR:ko")
        jobs.append(("article", f"구글뉴스:{s['q']}", url, s.get("track"), s.get("filter", True)))

    items = []
    seen = set()
    print(f"수집 시작 (최근 {HOURS}시간)")
    for kind, source, url, track, use_filter in jobs:
        for e in fetch(url, source):
            when = published(e)
            if not when or when < since:
                continue
            title = clean(e.get("title", ""), 200)
            summary = clean(e.get("summary", "") or e.get("media_description", ""))
            text = f"{title} {summary}"
            t_hits, k_hits = hits(text, trend), hits(text, tech)
            if use_filter:
                need = k_hits if track == "기술" else t_hits + k_hits
                if need == 0:
                    continue
            key = norm_title(title)
            link = e.get("link", "")
            if key in seen or link in seen:
                continue
            seen.update([key, link])
            items.append({
                "kind": kind,
                "track": track or ("기술" if k_hits else "동향"),
                "source": pub if "구글뉴스" in source and (pub := e.get("source", {}).get("title", "")) and not pub.startswith("http") else source,
                "title": re.sub(r"\s+-\s+[^-]+$", "", title) if "구글뉴스" in source else title,
                "link": link,
                "published": when.astimezone(KST).strftime("%Y-%m-%d %H:%M"),
                "summary": summary,
                "score": t_hits + k_hits,
            })

    # 같은 사건 묶기: 점수 높은 기사 하나만 남기고, 몇 곳이 보도했는지 기록
    items.sort(key=lambda x: (x["score"], x["published"]), reverse=True)
    kept = []
    for x in items:
        g = bigrams(x["title"])
        twin = next((k for k in kept if similar(g, k["_g"])), None)
        if twin:
            twin["also"] = twin.get("also", 0) + 1
        else:
            x["_g"] = g
            kept.append(x)

    def pick(kind, track):
        lst = [x for x in kept if x["kind"] == kind and (track is None or x["track"] == track)]
        return lst[:MAX[(kind, track)]]

    articles = pick("article", "동향") + pick("article", "기술")
    videos = pick("video", None)
    for x in articles:
        x["link"] = real_link(x["link"])
    for x in articles + videos:
        del x["kind"], x["_g"]

    out = {"date": datetime.now(KST).strftime("%Y-%m-%d"), "articles": articles, "videos": videos}
    (ROOT / "today.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    n_tech = sum(1 for x in articles if x["track"] == "기술")
    print(f"완료: 기사 {len(articles)}건 (동향 {len(articles) - n_tech}, 기술 {n_tech}), 영상 {len(videos)}건 → today.json")


if __name__ == "__main__":
    main()
