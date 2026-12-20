"""① 수집·필터: RSS → 키워드 필터·중복 제거 → today.json (AI 안 씀)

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
MAX_ARTICLES = 8
MAX_VIDEOS = 3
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


def hits(text, keywords):
    low = text.lower()
    return sum(1 for k in keywords if k.lower() in low)


def norm_title(title):
    # 구글 뉴스 제목 끝의 " - 언론사" 제거 후 비교
    return re.sub(r"\s+-\s+[^-]+$", "", title).replace(" ", "")


def main():
    sources = yaml.safe_load((ROOT / "sources.yaml").read_text(encoding="utf-8"))
    keywords = yaml.safe_load((ROOT / "keywords.yaml").read_text(encoding="utf-8"))
    since = datetime.now(timezone.utc) - timedelta(hours=HOURS)

    jobs = []  # (kind, source, url, use_filter)
    for s in sources.get("articles", []):
        jobs.append(("article", s["name"], s["url"], s.get("filter", True)))
    for s in sources.get("youtube", []):
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={s['channel_id']}"
        jobs.append(("video", s["name"], url, s.get("filter", True)))
    for q in sources.get("google_news", []):
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q)
               + "&hl=ko&gl=KR&ceid=KR:ko")
        jobs.append(("article", f"구글뉴스:{q}", url, False))

    items = {"article": [], "video": []}
    seen = set()
    print(f"수집 시작 (최근 {HOURS}시간)")
    for kind, source, url, use_filter in jobs:
        for e in fetch(url, source):
            when = published(e)
            if not when or when < since:
                continue
            title = clean(e.get("title", ""), 200)
            summary = clean(e.get("summary", "") or e.get("media_description", ""))
            score = hits(f"{title} {summary}", keywords)
            if use_filter and score == 0:
                continue
            key = norm_title(title)
            link = e.get("link", "")
            if key in seen or link in seen:
                continue
            seen.update([key, link])
            items[kind].append({
                "source": source,
                "title": title,
                "link": link,
                "published": when.astimezone(KST).strftime("%Y-%m-%d %H:%M"),
                "summary": summary,
                "score": score,
            })

    def top(lst, n):
        lst.sort(key=lambda x: (x["score"], x["published"]), reverse=True)
        return lst[:n]

    out = {
        "date": datetime.now(KST).strftime("%Y-%m-%d"),
        "articles": top(items["article"], MAX_ARTICLES),
        "videos": top(items["video"], MAX_VIDEOS),
    }
    (ROOT / "today.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"완료: 기사 {len(out['articles'])}건, 영상 {len(out['videos'])}건 → today.json")


if __name__ == "__main__":
    main()
