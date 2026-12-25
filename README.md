# 데일리 갤러리 웹

매일 아침 시황과 뉴스만 보는 폰용 웹 앱: https://marcellojung.github.io/daily-gallery-web/

- **뉴스**: GitHub Actions가 매시간 Google 뉴스 RSS와 Google 트렌드에서 받아 올려요.
- **시황**: `briefs/날짜.html`. 클라우드 예약 작업이 매일 아침 `claude/briefing` 브랜치에 넣으면 바로 올라가요.
- 누구나 볼 수 있는 저장소라 관심종목, 보유 종목, 아이디어 같은 개인 내용은 넣지 않아요. 그런 말이 든 시황은 `scripts/build.py`가 빼요.

로컬에서 보기: `python3 scripts/build.py && python3 -m http.server -d _site`
