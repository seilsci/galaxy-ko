# 순위 컷 (galaxy-ko)
Asphalt Legends Galaxy 클럽 대회 순위 컷을 한국어로 보여 주는 정적 사이트. https://seilsci.github.io/galaxy-ko/ (GitHub Pages = main의 /docs, push 1~2분 뒤 배포).

## 색인 (할 일 → 먼저 읽을 곳, 나머지는 읽지 않기)
| 하는 일 | 읽을 곳 |
|---|---|
| 새 계정·새 환경, 권한·키·저장소 요청(보낼 말 그대로 = 요청 카드), 비밀값 얻는 곳, 다른 저장소·7곳 도구 찾기 | notes/00 |
| 자료 출처 합치기·고치는 표·대회 합치기 | notes/01 |
| 튀는 값 내림 | notes/02 |
| 마감 예측 | notes/03 |
| 화면(그래프·편집 모드·새로고침·받기 다시 시도·새 판·속도·연월) | notes/04 |
| 자료 위치 기준(5개 사이트 공통, 한 곳에만) | stock-score notes/11 (`gh api repos/seilsci/stock-score/contents/notes/11-자료위치기준.md -H 'Accept: application/vnd.github.raw'`) |
| 시험·문제 진단 도구(언제·사용법·증상별 처방) | notes/07 |
(notes 06 = 옛 CLAUDE 원문)

## 방식 (6곳 공통 — household-ledger에서 고치고 `python3 tools/dev/common_sync.py --apply`)
- 한국어로 짧게(생각·중간 설명도 한국어), 숫자는 표. 시각은 모두 KST: 화면·기록·notes·시험(클라우드 date는 UTC → `TZ=Asia/Seoul date`, 화면엔 KST라고 표시). 남에게 설명할 글은 수치 뺀 불릿, 용어는 쉬운 말로. 스크린샷은 특이점(이상한 값·중복·옛 버전)부터 짚기.
- 폰 작업이 많음: 코드는 "어디를 고치세요" 말고 복붙용 풀코드(한 줄만 바뀌어도 그 함수 전체). 터미널 명령은 한 줄씩.
- 고를 게 있는 화면·디자인은 미리보기 그림으로 먼저 묻기. 형태를 정해 줬거나 고를 게 없으면 바로 하고 그림으로 보여 줌.
- main push는 미리 허락됨: 확인(문법·시험·화면 오류 0)한 변경은 묻지 않고 작업 브랜치 커밋·push → `git push origin HEAD:main`. 강제 push·기록 다시 쓰기 금지, 거절되면 `git fetch origin main && git merge --no-edit origin/main` 뒤 다시. 올린 뒤 배포 확인, 무엇을 올렸는지 알림.
- 먼저 물을 것: 되돌리기 어려운 일(서버 파일·시트 자료 지우기), 메일 발송처럼 바깥에 바로 닿는 변경. 사용자가 할 일은 방법만 안내. 권한·키·저장소가 필요하면 생각하기 전에 notes/00 '요청 카드' 그대로(보낼 말까지 있음, 안 되면 그 줄의 다음 칸, 새로 겪은 건 카드에 한 줄).
- 긴 작업은 단계마다 "단계 끝 / 전체 n/N / 지금(KST) / 100% 예상"(일이 늘면 N을 늘림). 실수는 숨기지 말고 바로 알림.
- 속도·구조를 고칠 땐 이 사이트만 보지 말고 6곳에 이미 있는 방법부터 비교해 옮김(각 notes의 '하지 말 것' 먼저). 한 곳을 고치면 다른 곳에도 쓸 만한지 짚어 줌.
- 새 기능은 '같이 멈추는지'로 가름: 권한·자동 실행이 다르면 따로 만들고(메일 권한 하나로 가계부·할 일·항공권이 같이 멈출 뻔함, 2026-12-15), 같은 자료를 쓰면 파일만 나눔. 다시 쪼개기는 고칠 때 엉뚱한 데가 자주 깨질 때만. 떼어 낼 땐 자료(시트)는 그대로 두고 스크립트만 따로(시트 ID로 그 탭만 읽고 씀) → 권한·배포·자동 실행·버전 한도만 나뉨.
- 주석은 코드와 맞게 고치고, 안 쓰는 함수·변수·실험 모드는 남기지 않음(틀린 주석·옛 함수는 다음 작업이 믿고 엉뚱하게 고침, 업무일지에서 온 습관).
- 새 도구: 만들기 전에 7곳에서 먼저 찾고(notes/00 3의 find_tool, 다른 계정이 만들었을 수 있음), 다시 쓸 만한 스크립트·시험은 저장소 도구 폴더(tools/, 세일과학 홈페이지는 notes/tools/)에 저장하고, 도구 문서(색인의 도구 줄)에 '언제 썼나(실제 상황)·쓰는 법(한 줄 명령)·통과 기준' 한 줄과 기록 줄, 파일 머리 주석에도 같은 내용. 같은 일을 하는 도구가 있으면 고쳐 하나만, 한 번 쓰고 버릴 것은 저장소 밖. 도구는 처음부터 빠르게(2026-12-17 사용자): 시트·API·git·브라우저는 반복문에서 하나씩 묻지 말고 한 번에(batchGet·batchUpdate, 메모리에서 고쳐 한 번 쓰기, git cat-file --batch, evaluateAll), 서로 안 기다려도 되는 일은 동시에(작은 공용 서버·Lighthouse 점수 재기는 예외), 고정 기다림보다 조건 기다림, 고친 뒤엔 전·후 결과 같은지와 시간을 재서 기록.
- 개인정보·키·시트 링크·금액은 저장소·외부 요청·채팅 출력에 넣지 않음, 비밀값은 묻지도 찍지도 않음. 새 페이지엔 화면 오류 상자.
- 이 저장소: Actions 봇이 매시간 "데이터 갱신" 커밋 → push 전에 꼭 `git fetch origin main`, 겹치면 병합.

## 파일
- crawl.py: 순위 → docs/data.json(대회 이름은 glossary.json·translation_cache.json으로 번역), 매번 history.py로 docs/history.json에 값이 바뀔 때만 점 추가(`{"v":1,"events":{id:[[epoch초,총인원,[순위],[퍼센트]?],...]}}`).
- tools/backfill_history.py: 과거 커밋의 data.json에서 기록 복원.
- docs/index.html: 화면(카드마다 시간대별 그래프 창, 자세히 notes/04).
- tools/stamp_version.py: docs/index.html을 고치면 push 전에 실행(판 번호 GK_B·docs/version.txt → 열린 화면이 새 판으로 바뀜, notes/04).
- .github/workflows/update.yml: 매시 23분 + dispatch로 crawl.py, 바뀌면 "데이터 갱신" 커밋. glossary.json·edits.json push 때도 실행.
- 고치는 표: bad_points.json(튀는 점)·tier_overrides.json(% 구간)·end_overrides.json(종료 시각, 사용자 값 우선)·edits.json(편집 모드 `?w=7` 이력)·event_aliases.json(잘못 들어온 글 합치기). 같은 이름 새 종료일 글은 merge_shifted_ends로 자동 합치기(notes/01).
- 확인 도구(notes/07): push 전 `bash tools/check.sh`(문법·판 번호·crawl 모의 실행·화면 시험), 따로는 tools/mock_crawl.py(가짜 글은 make_feed.py)·screen_test.js·edit_test.js(편집 모드)·perf_test.js(속도·CLS), 진단은 tools/show_event.py·actions_log.sh(`run`이면 바로 갱신). crawl.py를 진짜로 돌리지 않음.
- docs/는 공개 폴더 → 기록은 맨 위 notes/. 새 페이지엔 화면 오류 상자.

## 지금 (2026-12-17)
- 12/16 한 일: 예상 마감이 지금 인원보다 작게 나오지 않게 함(03). 임시로 짜던 시험·진단을 tools/에 도구로 저장(+make_feed.py·actions_log.sh run), 언제·사용법은 notes/07. id가 바뀌어도 % 고침이 따라가게 고침(01).
- 12/17: 도구 점검 — mock_crawl.py --keep 결과로 screen_test.js가 바로 열리게, show_event.py --site가 막힌 환경이면 안내(notes/07).

## 기록 규칙 (토큰 아끼기, 6곳 공통)
- 이 파일은 세션마다 통째로 읽힘 → 규칙·지금 상태·색인만(60줄 안). 한 일·이유·수치는 색인의 notes 파일 맨 아래에 `- 날짜(KST): 무엇(사용자 "말")`, 새 주제는 다음 번호 파일 + 색인 한 줄. '지금'은 쌓지 말고 바꿔 씀.
- 읽기는 색인이 가리키는 파일만, 긴 파일은 grep으로 필요한 곳만. 같은 내용은 한 곳에만 적고 나머지는 가리킴. notes 맨 위 요약은 지금과 맞게. 옛CLAUDE원문은 평소 안 읽음.
