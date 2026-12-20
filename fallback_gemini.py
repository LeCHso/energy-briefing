"""② 백업 요약: Claude가 briefings/날짜.md를 못 만들었을 때만 Gemini 무료 API로 생성

필요한 환경 변수: GEMINI_API_KEY (선택: GEMINI_MODEL)
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")


def main():
    data = json.loads((ROOT / "today.json").read_text(encoding="utf-8"))
    out = ROOT / "briefings" / f"{data['date']}.md"
    if out.exists():
        print("Claude 요약 있음 → 백업 안 씀")
        return
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        print("GEMINI_API_KEY 없음 → 건너뜀")
        return
    prompt = ((ROOT / "prompt.md").read_text(encoding="utf-8")
              + "\n\n## today.json\n" + json.dumps(data, ensure_ascii=False)
              + "\n\n위 형식의 마크다운 본문만 출력해.")
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.load(r)
        text = res["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:  # 실패해도 send.py가 제목·링크로 보냄
        print("Gemini 실패:", str(e)[:200])
        return
    text = text.removeprefix("```markdown").removeprefix("```").removesuffix("```").strip()
    out.parent.mkdir(exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")
    print(f"Gemini 백업 요약 → {out.name}")


if __name__ == "__main__":
    sys.exit(main())
