# 옛 CLAUDE.md 원문 (2026-12-14 줄이기 전)
토큰을 줄이려고 CLAUDE.md를 짧게 고치면서 빠진 날짜·근거·자세한 설명은 여기서 찾는다. 규칙은 새 CLAUDE.md가 우선.

---

# 아스팔트 레전드 순위 컷 (galaxy-ko) — 작업 안내 (새 세션은 이 파일부터 읽음)

Asphalt Legends Galaxy 클럽 대회 순위 컷을 한국어로 보여 주는 정적 사이트. 사이트: https://seilsci.github.io/galaxy-ko/ (GitHub Pages = main의 `/docs`, push하면 1~2분 안에 배포).

## 소통·작업 방식 (사용자 선호)
- **한국어**로, 짧고 바로 쓸 수 있게. 숫자는 표로. 남에게 설명할 글은 세부 수치를 뺀 불릿으로.
- 폰으로 작업할 때가 많음 → 코드는 파일로 주지 말고 **복붙하기 좋은 풀코드**로(한 줄만 바뀌어도 해당 함수 전체).
- 디자인 변경은 **미리보기 이미지를 먼저** 보여 주고 확인받기.
- 오래 걸리는 일은 단계 끝날 때마다 "무슨 단계 끝 / 전체 n/N / 현재시각(KST) / 100% 예상 시각". 시각은 한국 시간(KST).
- 스크린샷의 특이한 점(이상한 값·중복 등)은 먼저 짚어 주기.
- **main 반영: 사용자가 "앞으로 묻지 말고 올려"라고 함 → 확인(문법·화면)한 변경은 바로 main에 올림**(빨리감기일 때만, 강제 push·기록 다시 쓰기 금지). Actions 봇이 매시간 커밋하므로 push 전에 `git fetch origin main`으로 최신을 받아 그 위에 올릴 것.
- 개인정보·API 키는 저장소·외부 요청에 넣지 않음(키는 저장소 Secrets: `SUPABASE_ANON_KEY`, `ANTHROPIC_API_KEY`).

## 파일 구성
- `crawl.py`: 순위 데이터를 받아 `docs/data.json` 생성(대회 이름은 `glossary.json`·`translation_cache.json`으로 번역), 매번 `history.py`로 `docs/history.json`에 점 추가.
- `history.py`: 시간대별 기록 함수. `docs/history.json` 형식 `{"v":1,"events":{id:[[epoch초,총인원,[순위들],[퍼센트들]?],...]}}`, **값이 바뀔 때만** 점 추가.
- `tools/backfill_history.py`: 과거 커밋(606개)의 data.json에서 기록 복원(대회 232개·3,904점).
- `docs/index.html`: 화면. 카드마다 "📈 시간대별 그래프" 버튼 → 꺾은선 그래프 창(닫기 ✕·바깥 클릭·Esc, 기간 전체/7일/3일/24시간, 선형(기본)/로그 눈금, 상위 % 칩으로 선 켜고 끄기, 마우스 올리면 표 형태 말풍선(시각·각 컷 순위·참가자), 터치하면 말풍선 유지, 화면 밖으로 안 삐져나감).
- `.github/workflows/update.yml`: 매시 23분(cron) + workflow_dispatch로 `crawl.py` 실행, 바뀌면 `docs/data.json`·`docs/history.json`·`translation_cache.json`을 "데이터 갱신"으로 커밋. `glossary.json`을 push해도 바로 실행.
## 작업 규칙 메모
- `git push`는 Actions 봇 커밋과 겹치기 쉬움 → 먼저 `git fetch origin main` 후 반영. **강제 push(-f) 금지**(작업 브랜치 `claude/…`도 마찬가지, 겹치면 fetch 후 병합).
- 데이터 쪽 변경은 `crawl.py`를 네트워크 없이 모의 실행(경로를 임시 폴더로 바꾸고 `load_*_events`를 가짜로 대체)해 확인함.

## 확인할 것
- 배포된 사이트의 폰 화면·그래프 시간 눈금 간격.
- 자동 실행에서 history.json이 갱신 커밋되는지(Actions 탭). 참고: 11/27 아침 기준 5분마다 workflow_dispatch 실행(외부에서 호출)이 성공 중이고, 값이 안 바뀌면 커밋이 없음.

## 고치는 표 (자세히는 notes/01)
- `bad_points.json`(튀는 점 지우기)·`tier_overrides.json`(% 구간)·`end_overrides.json`(종료 시각, 사용자 값이 항상 우선)·`edits.json`(편집 모드 `?w=7` 이력)·`event_aliases.json`(잘못 들어온 글 합치기). 같은 이름 새 종료일 글은 자동 합치기 판단 규칙이 있음(`merge_shifted_ends`).
- 주의: `docs/`는 GitHub Pages로 공개되는 폴더라 기록 파일은 저장소 맨 위 `notes/`에 둠.
- 새 페이지에는 화면 오류 상자. 새 사이트 자료 위치 기준은 `notes/05-자료위치기준.md`.

## 기록 보관 방법 (2026-12-13 사용자 지시)
- 이 파일은 세션마다 자동으로 읽히므로 **규칙·현재 상태만** 둔다. 한 일·시험 결과·결정 이유는 `notes/` 주제별 파일 맨 아래에 날짜와 함께 이어 붙인다(필요할 때만 읽음).
- 새 주제는 다음 번호로 파일을 만들고 아래 표에 한 줄 추가. 규칙이 바뀌면 이 파일의 해당 줄도 고친다.

| 번호 | 파일 | 내용 |
|---|---|---|
| 01 | `notes/01-데이터출처합치기.md` | Supabase→디스코드, override 파일들, 같은 대회 묶기·종료 시각 변경 합치기 |
| 02 | `notes/02-튀는값내림.md` | clean_monotone 기준값, 점검 로그, 내림 규칙 |
| 03 | `notes/03-마감예측.md` | forecast_final 방식·같은 이름 우선·반복 대회 |
| 04 | `notes/04-화면.md` | 그래프, 편집 모드, 폰 캐시, 여는 속도, 과거 기록 캐시, 탭 기억, 연·월 고르기 |
| 05 | `notes/05-자료위치기준.md` | 시트 vs GitHub 판단표 |
