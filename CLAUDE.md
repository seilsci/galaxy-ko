# 순위 컷 (galaxy-ko)
Asphalt Legends Galaxy 클럽 대회 순위 컷을 한국어로 보여 주는 정적 사이트. https://seilsci.github.io/galaxy-ko/ (GitHub Pages = main의 /docs, push 1~2분 뒤 배포).

## 색인 (할 일 → 먼저 읽을 곳, 나머지는 읽지 않기)
| 하는 일 | 읽을 곳 |
|---|---|
| 새 계정·새 환경, 권한·키·저장소 요청(보낼 말 그대로 = 요청 카드), 비밀값 얻는 곳, 다른 저장소·도구 찾기, 스킬 목록 | notes/00 |
| 자료 출처 합치기·고치는 표·대회 합치기 | notes/01 |
| 튀는 값 내림 | notes/02 |
| 마감 예측 | notes/03 |
| 화면(그래프·편집 모드·새로고침·받기 다시 시도·새 판·속도·연월) | notes/04 |
| 자료 위치 기준(5개 사이트 공통, 한 곳에만) | stock-score notes/11 (`gh api repos/seilsci/stock-score/contents/notes/11-자료위치기준.md -H 'Accept: application/vnd.github.raw'`) |
| 시험·문제 진단 도구(언제·사용법·증상별 처방) | notes/07 |
(notes 06 = 옛 CLAUDE 원문)

## 방식 (7곳 공통: household-ledger(가계부·할일)·stock-score(주식점수)·galaxy-ko(순위컷)·decoder-helper(디코더)·seilsci-homepage(세일과학 홈페이지)·flight-tracker(항공권)·seilsci.github.io(커밋 기록) — household-ledger에서 고치고 `python3 tools/dev/common_sync.py --apply`)
- 한국어로 짧게(생각·중간 설명도), 숫자는 표. 시각은 모두 KST(클라우드 date는 UTC → `TZ=Asia/Seoul date`, 화면엔 KST 표시). 남에게 줄 글은 수치 뺀 쉬운 말 불릿. 스크린샷은 특이점(이상한 값·중복·옛 버전)부터.
- 폰 작업이 많음: 코드는 복붙용 풀코드(바뀐 함수 전체), 터미널 명령은 한 줄씩.
- 고를 게 있는 화면·디자인은 미리보기 그림으로 먼저 묻고, 고를 게 없으면 바로 하고 그림으로 보여 줌.
- main push는 미리 허락됨: 확인(문법·시험·화면 오류 0)한 변경은 작업 브랜치 → `git push origin HEAD:main`. 강제 push·기록 다시 쓰기 금지, 거절되면 `git fetch origin main && git merge --no-edit origin/main` 뒤 다시. 올린 뒤 배포 확인·알림. 태그를 달라고 하면 같은 이름의 브랜치로(클라우드는 태그를 못 올림) — 표시용이라 새 커밋·지우기 금지.
- 먼저 물을 것: 되돌리기 어려운 일(서버 파일·시트 자료 지우기)·메일 발송처럼 바깥에 바로 닿는 변경. 말하지 않은 기능은 만들지 않고, 필요해 보이면 끝 보고에 한 줄로만(2026-12-23 사용자). 사용자가 할 일은 방법만. 권한·키·저장소가 필요하면 notes/00 '요청 카드' 그대로(안 되면 다음 칸, 새로 겪은 건 카드에 한 줄).
- 긴 작업은 가장 작은 일 단위로 번호를 매긴 표를 먼저 보이고, 하나라도 끝날 때마다 맨 앞에 '끝난 개수/전체 (하는 번호 진행중)' 예) 4/110 (5,6,7,8 진행중)(2026-12-26 사용자 "일의 단위로 최소화해서"). 큰 묶음이 끝나면 지금(KST)·100% 예상도. 실수는 숨기지 말고 바로 알림.
- 속도·구조를 고칠 땐 7곳에 이미 있는 방법부터 비교해 옮기고(각 notes '하지 말 것' 먼저), 다른 곳에도 쓸 만한지 짚어 줌.
- 새 기능은 '같이 멈추는지'로 가름: 권한·자동 실행이 다르면 스크립트를 따로(시트는 그대로, 시트 ID로 그 탭만), 같은 자료면 파일만 나눔. 다시 쪼개기는 엉뚱한 데가 자주 깨질 때만.
- 새로 만들 때(고칠 때도 똑같이 — 코드·도구·스킬·훅 모두, 10곳 같은 글): 2026-12 구조변경의 골격이라 꼭 지킴(2026-12-24 사용자 "그 이후로도 지켜야 의미가 있는거니까"). ① 구조: 업무일지(seil-ledger-appscript) 구조를 지킴 = 읽기 → 검사 → 계산 → 쓰기로 역할을 나누고, 새 함수는 그 역할의 파일에 ② 읽고 쓰기: 한 번에 읽고 한 번에 씀(bulk read/write, 시트는 요청 하나에 읽기 1번·쓰기 1번), 더 필요하면 코드에 까닭을 적음 ③ 속도: 처음 만들 때부터 빠르게(독립 일은 동시에·조건 기다림), 재 보고 정함 ④ 주석: 만들고 나면 꼭 달기(하는 일과 까닭). 도구는 파일 머리에 언제 썼나·쓰는 법·통과 기준 ⑤ 먼저 찾기: 같은 일을 하는 공통 함수·도구가 있으면 새로 만들지 않고 씀(함수는 household-ledger notes/16 공통 함수표, 도구는 notes/00 3 find_tool), 두 곳 이상에서 쓰면 공통으로 옮김 ⑥ 전후 비교: 시험과 함께 만들고, 고친 뒤 결과가 전과 같은지 시험으로 확인 ⑦ 같이 정리: 설명 문서(CLAUDE.md·notes)를 같은 커밋에서 고치고, 안 쓰게 된 것은 그때 지움 ⑧ 먼저 묻기: 구조 자체를 바꿀 때는 먼저 여쭤봄 ⑨ 함수 하나에 일 하나(2026-12-26 사용자): 이름 하나로 말할 수 있는 일 하나만 하게 나누고(화면은 셈·그리기·누르기 연결, 서버·매크로는 읽기·검사·계산·쓰기), 나눈 것끼리 뜻까지 같은 코드는 하나로 합침(모양만 비슷하면 둠). ①②④⑨를 어긴 새 코드는 올리기 전 점검(shape.js, ⑨는 갈라지는 곳이 40을 넘는 함수)이 막음, 꼭 필요하면 그 자리에 까닭을 적음. 스킬은 같은 틀(언제 → 확인할 것 → 순서 → 끝난 뒤 검사)로 짧게, 실제 일은 공통 도구를 부름. 도구는 도구 폴더(tools/, 홈페이지는 notes/tools/)에, 일회용은 저장소 밖.
- 개인정보·키·시트 링크·금액은 저장소·외부 요청·채팅에 넣지 않고, 비밀값은 묻지도 찍지도 않음. 새 페이지엔 화면 오류 상자.
- 이 저장소: Actions 봇이 5분마다 보고 바뀌면 "데이터 갱신" 커밋(하루 200번 넘게) → push 전에 꼭 `git fetch origin main`, 겹치면 병합.

## 파일
- crawl.py(차례 = 읽기 → 카드 맞추기 → 기록 맞추기 → 점검 글 → 마감 예상 → 쓰기, 새 함수는 그 구역에)·history.py(기록 한 대회의 점 고치기·튀는 값·마감 예측)·discord_source.py(글 → 대회): 순위 → docs/data.json(끝난 대회 마감 전 예상은 forecast_last.json에 고정·종료 시각이 바뀌면 다시 계산, notes/03 맨 아래 · 대회 이름은 glossary.json·translation_cache.json으로 번역), 매번 history.py로 docs/history.json에 값이 바뀔 때만 점 추가, 화면은 나눠 만든 hist_live·hist_old.json을 받음(notes/04)(`{"v":1,"events":{id:[[epoch초,총인원,[순위],[퍼센트]?],...]}}`).
- tools/backfill_history.py: 과거 커밋의 data.json에서 기록 복원.
- docs/index.html: 화면(카드마다 시간대별 그래프 창, 자세히 notes/04).
- tools/pages/page_ver.py: docs/index.html을 고치면 push 전에 `python3 tools/pages/page_ver.py docs/index.html`(맨 앞 @common 자리에 공통 화면 코드 common.js + 판 번호 PB·docs/version.txt → 열린 화면이 새 판으로 바뀜, notes/04). 두 파일의 원본은 household-ledger(여기서 고치지 않음).
- .github/workflows/update.yml: 바깥에서 5분마다 부르는 workflow_dispatch + 예약(매시 23분, GitHub가 건너뛰어 하루 서너 번)으로 crawl.py, 바뀌면 "데이터 갱신" 커밋. glossary.json·edits.json push 때도 실행(어느 브랜치든).
- 고치는 표: bad_points.json(튀는 점)·tier_overrides.json(% 구간)·end_overrides.json(종료 시각, 사용자 값 우선)·edits.json(편집 모드 `?w=7` 이력)·event_aliases.json(잘못 들어온 글 합치기). 같은 이름 새 종료일 글은 merge_shifted_ends로 자동 합치기(notes/01).
- 확인 도구(notes/07): push 전 훅이 바뀐 것에 걸리는 점검을 저절로, 손으로 모두 보려면 `node .claude/hooks/precheck.js --all`(문법·이름·판 번호·crawl 모의 실행·화면 시험), 따로는 tools/crawl_test.py(출처 장애·규칙)·crawl_rand.py(크게 고친 뒤 옛 코드와 무작위로 견주기)·mock_crawl.py(지금 자료로, 가짜 글은 make_feed.py)·screen_test.js(지금 화면·느린 통신)·page_fail.js(장애·편집 모드), 진단은 tools/show_event.py·actions_log.sh(`run`이면 바로 갱신), 예측 시험은 tools/forecast_backtest.py. crawl.py를 진짜로 돌리지 않음.
- docs/는 공개 폴더 → 기록은 맨 위 notes/.

## 지금 (2026-12-23)
- 진행 중인 일 없음. 마감 예측은 **Bugatti가 4,300명(실제 약 4,286)으로 나오는 지금 방식을 기준으로 유지**(사용자 "일단 놔둬줘", 자료가 쌓이면 나아짐) — 방식·이유는 notes/03 맨 위 "지금 방식", 바꾸기 전·후엔 `python3 tools/forecast_backtest.py`. ±가 40%를 넘는 진행 중 대회는 숫자 없이 '표본 부족'만(2026-12-23). InfoAsphalt 웹(infoasphalt.uncutmakers.com)은 디스코드 #event-count와 같은 자료라 출처로 따로 받지 않음(notes/01).
- 2026-12 리팩토링 세 번(구조변경·최적화·함수 나누기)에서 바꾼 것·속도 전후·지운 것·되돌리는 법은 household-ledger notes/리팩토링/의 '저장소별 한 일'.

## 기록 규칙 (토큰 아끼기, 7곳 공통)
- 이 파일은 세션마다 통째로 읽힘 → 규칙·지금 상태·색인만(60줄 안). 한 일·이유·수치는 색인의 notes 맨 아래 `- 날짜(KST): 무엇(사용자 "말")`, 새 주제는 다음 번호 파일 + 색인 한 줄. '지금'은 쌓지 말고 바꿔 씀(현재 상태·가리키는 줄만).
- 읽기는 색인이 가리키는 파일만, 긴 파일은 grep으로. 같은 내용은 한 곳에만 적고 나머지는 가리킴. notes 맨 위 요약은 지금과 맞게. 옛CLAUDE원문은 평소 안 읽음.
- 커밋마다 그 커밋에서 한 일을 notes/작업기록.md 맨 아래에 `- YYYY-MM-DD HH:MM(KST): 한 일 요약(사용자 "말")` 한 줄로 적어 같은 커밋에 넣음(저장소마다 한 파일, 쌓기만·고치지 않음, 자동 커밋은 빼고). 이유·수치는 주제별 notes에(2026-12-18 사용자 "무언가 커밋을 하면 그때 한일을 요약해서 별도 파일에 기록을 날짜와 함께 남겨줘").
