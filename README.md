# ⚡ energy-briefing

전력·발전설비·원전·스마트정비 뉴스와 공식 유튜브를 매일 아침 자동으로 모아 AI로 요약해 텔레그램으로 받는 개인 프로젝트.

- 실행: GitHub Actions (매일 08:00 KST)
- 수집: RSS (전기신문·전기저널·공식 유튜브 채널·구글 뉴스) → 키워드 필터 (`collect.py`)
- 요약: Claude Code (공식 claude-code-action), 실패 시 Gemini Flash (`fallback_gemini.py`)
- 발송: 텔레그램 봇 (`send.py`)
- 기록: `briefings/날짜.md` (요약만 저장, 기사 원문은 저장하지 않음)
