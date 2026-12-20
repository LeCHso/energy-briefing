"""③ 발송: briefings/날짜.md → 텔레그램
요약 파일이 없으면(AI가 둘 다 실패) today.json의 제목·링크만 보낸다.

필요한 환경 변수: TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
(로컬 시험은 .env 파일에 적어 두면 읽음)
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
LIMIT = 3800  # 텔레그램 한 메시지 최대 4096자


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def md_to_html(md):
    """마크다운 일부(제목·굵게·링크)만 텔레그램 HTML로 바꿈"""
    out = []
    for line in md.splitlines():
        if line.strip().startswith("```"):
            continue
        links = []

        def keep(m):
            links.append((m.group(1), m.group(2)))
            return f"\x00{len(links) - 1}\x00"

        line = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", keep, line)
        line = html.escape(line, quote=False)
        line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        line = re.sub(r"\x00(\d+)\x00", lambda m: '<a href="{}">{}</a>'.format(
            html.escape(links[int(m.group(1))][1]), html.escape(links[int(m.group(1))][0], quote=False)), line)
        h = re.match(r"^(#{1,3})\s+(.*)", line)
        if h:
            line = f"\n<b>{h.group(2)}</b>"
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def fallback_text(date):
    data = json.loads((ROOT / "today.json").read_text(encoding="utf-8"))
    lines = [f"# ⚡ 전력 동향 브리핑 — {date}", "(오늘은 AI 요약 실패 → 제목·링크만)", ""]
    for x in data["articles"] + data["videos"]:
        lines.append(f"- [{x['title']}]({x['link']}) · {x['source']}")
    if len(lines) == 3:
        lines.append("오늘은 새 소식이 없어요.")
    return "\n".join(lines)


def chunks(text):
    parts, cur = [], ""
    for block in text.split("\n\n"):
        if len(cur) + len(block) + 2 > LIMIT and cur:
            parts.append(cur)
            cur = ""
        cur = f"{cur}\n\n{block}" if cur else block
    if cur:
        parts.append(cur)
    return parts


def send(token, chat_id, text):
    data = urllib.parse.urlencode({
        "chat_id": chat_id, "text": text, "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        with urllib.request.urlopen(url, data=data, timeout=20) as r:
            return json.load(r).get("ok", False)
    except urllib.error.HTTPError as e:
        print("텔레그램 오류:", e.code, e.read().decode()[:200])
        return False


def main():
    load_env()
    token, chat_id = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        sys.exit("TELEGRAM_TOKEN / TELEGRAM_CHAT_ID 가 없어요")
    date = json.loads((ROOT / "today.json").read_text(encoding="utf-8"))["date"]
    path = ROOT / "briefings" / f"{date}.md"
    md = path.read_text(encoding="utf-8") if path.exists() else fallback_text(date)
    print("요약 파일 사용" if path.exists() else "요약 파일 없음 → 제목·링크만 발송")
    ok = all(send(token, chat_id, part) for part in chunks(md_to_html(md)))
    print("발송 성공" if ok else "발송 실패")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
