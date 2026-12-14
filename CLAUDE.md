# 순위 컷 (galaxy-ko)
Asphalt Legends Galaxy 클럽 대회 순위 컷을 한국어로 보여 주는 정적 사이트. https://seilsci.github.io/galaxy-ko/ (GitHub Pages = main의 /docs, push 1~2분 뒤 배포).

## 방식
- 한국어로 짧게, 숫자는 표, 시각 KST. 남에게 설명할 글은 수치 뺀 불릿. 스크린샷의 특이점(이상한 값·중복 등)은 먼저 짚기.
- 폰 작업이 많음: 코드는 파일 말고 복붙용 풀코드(한 줄만 바뀌어도 그 함수 전체).
- 디자인 변경은 미리보기 그림 먼저.
- 긴 작업은 단계마다 "단계 끝 / 전체 n/N / 지금(KST) / 100% 예상".
- 확인(문법·화면)한 변경은 묻지 않고 main(빨리감기만, 강제 push·기록 다시 쓰기 금지). Actions 봇이 매시간 커밋하니 push 전에 `git fetch origin main`, 겹치면 병합.
- 개인정보·키는 저장소·외부 요청에 넣지 않음(키는 Secrets: SUPABASE_ANON_KEY, ANTHROPIC_API_KEY, DISCORD_BOT_TOKEN, DISCORD_CHANNEL_ID).

## 파일
- crawl.py: 순위 → docs/data.json(대회 이름은 glossary.json·translation_cache.json으로 번역), 매번 history.py로 docs/history.json에 값이 바뀔 때만 점 추가(`{"v":1,"events":{id:[[epoch초,총인원,[순위],[퍼센트]?],...]}}`).
- tools/backfill_history.py: 과거 커밋의 data.json에서 기록 복원.
- docs/index.html: 화면(카드마다 시간대별 그래프 창, 자세히 notes/04).
- tools/stamp_version.py: docs/index.html을 고치면 push 전에 실행(판 번호 GK_B·docs/version.txt → 열린 화면이 새 판으로 바뀜, notes/04).
- .github/workflows/update.yml: 매시 23분 + dispatch로 crawl.py, 바뀌면 "데이터 갱신" 커밋. glossary.json·edits.json push 때도 실행.
- 고치는 표: bad_points.json(튀는 점)·tier_overrides.json(% 구간)·end_overrides.json(종료 시각, 사용자 값 우선)·edits.json(편집 모드 `?w=7` 이력)·event_aliases.json(잘못 들어온 글 합치기). 같은 이름 새 종료일 글은 merge_shifted_ends로 자동 합치기(notes/01).
- 데이터 쪽 변경은 crawl.py를 네트워크 없이 모의 실행해 확인(경로를 임시 폴더로, load_*_events를 가짜로).
- docs/는 공개 폴더 → 기록은 맨 위 notes/. 새 페이지엔 화면 오류 상자.

## 기록 보관
여기엔 규칙·현재 상태만. 한 일·결과·이유는 notes/ 주제 파일 끝에 날짜와 함께(새 주제는 다음 번호로 만들고 아래에 추가, 규칙이 바뀌면 이 파일도).
notes: 01-데이터출처합치기(override·대회 합치기) 02-튀는값내림 03-마감예측 04-화면 05-자료위치기준 06-옛CLAUDE원문(12/14 줄이기 전 원문)
