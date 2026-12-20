"""④ 노션 저장: today.json + briefings/날짜.md → 노션 '기사 DB'
기사 한 건 = 페이지 한 개 (속성: 날짜·종류·트랙·분야·출처·링크·요약·관점·원문)
페이지 본문 = 요약 + 원문(개인 비공개 노션에만 저장, 로그에는 출력 안 함)

필요한 환경 변수: NOTION_TOKEN, NOTION_DB_ID
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
API = "https://api.notion.com/v1"
FIELDS = {"원전", "계통", "정비", "신기술", "정책", "데이터센터", "회사", "안전"}
MAX_BLOCKS = 95


def notion(method, path, body, token):
    req = urllib.request.Request(
        f"{API}{path}", method=method, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28",
                 "Content-Type": "application/json"})
    time.sleep(0.4)  # 초당 3회 제한
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def parse_briefing(md):
    """### 제목 섹션마다 {링크들, 요약 줄, 관점, 분야}"""
    sections = []
    for block in re.split(r"\n(?=### )", md):
        if not block.startswith("### "):
            continue
        links = re.findall(r"\((https?://[^)\s]+)\)", block)
        bullets, view, fields = [], "", []
        for line in block.splitlines():
            line = line.strip()
            if not line.startswith("- "):
                continue
            text = line[2:].strip()
            if text.startswith("💡"):
                view = re.sub(r"^💡\s*관점:\s*", "", text)
            elif text.startswith("🏷"):
                fields = [f.strip() for f in re.sub(r"^🏷\s*분야:\s*", "", text).split(",")]
                fields = [f for f in fields if f in FIELDS]
            else:
                bullets.append(text)
        sections.append({"links": links, "bullets": bullets, "view": view, "fields": fields})
    return sections


def full_text(url):
    """원문 본문 추출. 실패하면 None (구글뉴스 중계 링크 등)"""
    if "news.google.com" in url:
        return None
    try:
        import trafilatura
        html = trafilatura.fetch_url(url)
        text = trafilatura.extract(html, include_comments=False) if html else None
        return text if text and len(text) > 200 else None
    except Exception:
        return None


def rt(text):
    return [{"type": "text", "text": {"content": text[:1900]}}]


def blocks_for(summary_lines, view, text):
    blocks = [{"type": "heading_2", "heading_2": {"rich_text": rt("요약")}}]
    blocks += [{"type": "bulleted_list_item", "bulleted_list_item": {"rich_text": rt(b)}}
               for b in summary_lines]
    if view:
        blocks.append({"type": "callout", "callout": {"rich_text": rt(view), "icon": {"emoji": "💡"}}})
    if text:
        blocks.append({"type": "heading_2", "heading_2": {"rich_text": rt("원문")}})
        for para in [p.strip() for p in text.split("\n") if p.strip()]:
            while para:
                if len(blocks) >= MAX_BLOCKS:
                    blocks.append({"type": "paragraph", "paragraph": {"rich_text": rt("(길어서 이하 생략 — 링크에서 이어 읽기)")}})
                    return blocks
                blocks.append({"type": "paragraph", "paragraph": {"rich_text": rt(para[:1900])}})
                para = para[1900:]
    return blocks


def exists(db, link, token):
    res = notion("POST", f"/databases/{db}/query",
                 {"filter": {"property": "링크", "url": {"equals": link}}, "page_size": 1}, token)
    return bool(res.get("results"))


def main():
    token = os.environ.get("NOTION_TOKEN")
    db = os.environ.get("NOTION_DB_ID") or "43c704ba1ef881d1b7e7e103195dbf8c"  # 기사 DB (비밀 아님)
    if not token or not db:
        print("NOTION_TOKEN / NOTION_DB_ID 없음 → 건너뜀")
        return 0
    data = json.loads((ROOT / "today.json").read_text(encoding="utf-8"))
    path = ROOT / "briefings" / f"{data['date']}.md"
    sections = parse_briefing(path.read_text(encoding="utf-8")) if path.exists() else []

    saved = skipped = no_text = failed = 0
    items = [("기사", x) for x in data["articles"]] + [("영상", x) for x in data["videos"]]
    for kind, x in items:
        try:
            if exists(db, x["link"], token):
                skipped += 1
                continue
            sec = next((s for s in sections if x["link"] in s["links"]), None)
            bullets = sec["bullets"] if sec else []
            view = sec["view"] if sec else ""
            text = full_text(x["link"]) if kind == "기사" else None
            if kind == "기사" and not text:
                no_text += 1
            props = {
                "제목": {"title": rt(x["title"])},
                "날짜": {"date": {"start": x["published"][:10]}},
                "종류": {"select": {"name": kind}},
                "트랙": {"select": {"name": x.get("track", "동향")}},
                "분야": {"multi_select": [{"name": f} for f in (sec["fields"] if sec else [])]},
                "출처": {"select": {"name": x["source"].replace(",", " ")[:90]}},
                "링크": {"url": x["link"]},
                "요약": {"rich_text": rt(" / ".join(bullets))},
                "관점": {"rich_text": rt(view)},
                "원문": {"select": {"name": "해당없음" if kind == "영상" else ("있음" if text else "없음")}},
            }
            notion("POST", "/pages", {"parent": {"database_id": db}, "properties": props,
                                      "children": blocks_for(bullets, view, text)}, token)
            saved += 1
        except urllib.error.HTTPError as e:
            failed += 1
            print("노션 오류:", e.code, e.read().decode()[:200])
    print(f"노션 저장 {saved}건 (이미 있음 {skipped}, 원문 없음 {no_text}, 실패 {failed})")
    return 1 if failed and not saved else 0


if __name__ == "__main__":
    sys.exit(main())
