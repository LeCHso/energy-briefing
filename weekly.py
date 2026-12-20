"""일요일 알림: 이번 주 ⭐ 기사 목록 + 주간 정리 안내 → 텔레그램

필요한 환경 변수: NOTION_TOKEN, TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
"""
import os
import sys
from datetime import datetime, timedelta, timezone

from notion_save import notion
from send import chunks, load_env, md_to_html, send

KST = timezone(timedelta(hours=9))
DB = os.environ.get("NOTION_DB_ID") or "43c704ba1ef881d1b7e7e103195dbf8c"
REPO = "https://github.com/LeCHso/energy-briefing/blob/main/briefings"
NOTION_INSIGHT = "https://www.notion.so/43c704ba1ef88139a309cc35f73e6bcd"


def text_of(prop):
    return "".join(t["plain_text"] for t in prop.get("rich_text", []) + prop.get("title", []))


def main():
    load_env()
    token = os.environ.get("NOTION_TOKEN")
    tg, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and tg and chat):
        sys.exit("NOTION_TOKEN / TELEGRAM_TOKEN / TELEGRAM_CHAT_ID 필요")

    today = datetime.now(KST).date()
    start = today - timedelta(days=6)
    res = notion("POST", f"/databases/{DB}/query", {
        "filter": {"and": [
            {"property": "⭐", "checkbox": {"equals": True}},
            {"property": "날짜", "date": {"on_or_after": (start - timedelta(days=2)).isoformat()}},
        ]},
        "sorts": [{"property": "날짜", "direction": "ascending"}],
        "page_size": 50,
    }, token)
    stars = res.get("results", [])
    total = notion("POST", f"/databases/{DB}/query", {
        "filter": {"property": "날짜", "date": {"on_or_after": start.isoformat()}},
        "page_size": 100}, token).get("results", [])

    week = f"{start:%m/%d}~{today:%m/%d}"
    lines = [f"# 📅 주간 정리 시간 ({week})", "",
             f"이번 주 모은 기사·영상 **{len(total)}건**, ⭐ 표시 **{len(stars)}건**", ""]
    if stars:
        lines.append("## ⭐ 이번 주 깊게 볼 것 (NotebookLM에 링크 넣기)")
        for p in stars:
            pr = p["properties"]
            track = (pr["트랙"].get("select") or {}).get("name", "")
            memo = text_of(pr["내 메모"])
            lines.append(f"- [{track}] [{text_of(pr['제목'])}]({pr['링크']['url']})")
            if memo:
                lines.append(f"  └ 내 메모: {memo}")
    else:
        lines += ["⭐ 표시가 없어요. 대신 이번 주 브리핑 파일을 NotebookLM에 넣어도 돼요:"]
        lines += [f"- [{d:%m/%d} 브리핑]({REPO}/{d.isoformat()}.md)"
                  for d in (start + timedelta(days=i) for i in range(7))]
    lines += ["", "## 오늘 할 일 (30분)",
              "1. 위 링크를 NotebookLM 노트북에 넣기",
              "2. 마인드맵으로 흐름 보기 → 퀴즈로 확인",
              f"3. [주간 인사이트]({NOTION_INSIGHT})에 3줄 직접 쓰기: 가장 중요한 것 / 왜 / 전력설비 일과의 연결"]

    ok = all(send(tg, chat, part) for part in chunks(md_to_html("\n".join(lines))))
    print("주간 알림 발송", "성공" if ok else "실패", f"(⭐ {len(stars)}건)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
