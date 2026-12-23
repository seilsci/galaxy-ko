# 아스팔트 레전드 순위 컷 (한국어)

Asphalt Legends Galaxy 클럽 대회의 순위 컷을 모아 한국어로 보여 주는 정적 사이트입니다. https://seilsci.github.io/galaxy-ko/

## 구조
- `crawl.py` : 순위를 받아 `docs/data.json` 생성 (대회 이름은 `glossary.json`으로 번역). `discord_source.py`(디스코드 글 읽기)·`history.py`(시간대별 기록, 튀는 값 정리, 마감 예측)를 불러 씀
- `docs/index.html` : 화면 (GitHub Pages로 공개)
- `.github/workflows/update.yml` : `crawl.py`를 실행하고 바뀐 데이터를 커밋 (바깥에서 5분마다 부름 + 매시 23분 예약)

## 설정 (한 번만)
1. 이 폴더를 GitHub 저장소에 올립니다.
2. 저장소 **Settings → Secrets and variables → Actions → New repository secret**에 등록합니다.
   - `DISCORD_BOT_TOKEN`·`DISCORD_CHANNEL_ID` : 지금 실제로 쓰는 출처(아래 '디스코드에서 받기')
   - `SUPABASE_ANON_KEY` : 원본 사이트에서 크롬 F12 → Network → `leaderboards` 요청 → Request Headers의 `apikey` 값. 원본 사이트가 2026-11-29부터 멈춰 지금은 없어도 됩니다.
   - `ANTHROPIC_API_KEY` (선택): 용어집에 없는 새 대회 이름을 자동 번역할 때만 필요
3. **Settings → Pages**에서 Source를 `Deploy from a branch`, Branch를 `main` / `/docs`로 지정합니다.
4. **Actions → update-data → Run workflow**로 첫 데이터를 만듭니다.

## 디스코드에서 받기 (2026-12 추가)
`#event-count` 채널에 봇이 올리는 글(대회 이름, `TOP 10% → Rank 37,213` 줄들, `Players`, 종료 시각)을 읽어 같은 화면에 합칩니다.
- 저장소 Secrets에 `DISCORD_BOT_TOKEN`(Developer Portal → Bot → Reset Token), `DISCORD_CHANNEL_ID`(채널 우클릭 → 채널 ID 복사)를 등록합니다.
- 봇에 **Message Content Intent**를 켜고, 서버에 초대하고, 그 채널을 볼 수 있어야 합니다(View Channel, Read Message History).
- 한쪽 출처가 실패해도 다른 쪽으로 계속 갱신하고, 둘 다 실패하면 data.json을 덮어쓰지 않습니다.
- 디스코드 대회는 id를 `종료 시각×1000+제목 해시 3자리`로 만들고 `src: "discord"`로 표시합니다. 영어 이름은 용어집(`glossary.json`) → API 번역(키가 있을 때) 순으로 한국어로 바꾸고, 원래 영어 이름은 `name_en`(과 `name_zh`)에 남깁니다. 화면의 원문 줄은 지금 꺼 둠(index.html `SHOW_ZH`).

## 이 컴퓨터에서 보기
```
python3 tools/mock_crawl.py
python3 -m http.server -d docs 8000
```
첫 줄은 네트워크·키 없이 모의로 돌려 보는 것(저장소 파일은 안 바뀜), 둘째 줄 뒤 브라우저에서 http://localhost:8000 을 엽니다.

## 번역 고치기
`glossary.json`에 `"중국어": "한국어"`(디스코드 대회는 `"영어": "한국어"`)를 추가하면 바로 다시 실행돼 반영됩니다.
실행 로그에 "번역 필요"가 보이면 그 단어를 추가하세요.
