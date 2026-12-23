#!/usr/bin/env bash
# push 전 한 번에 확인: 문법 → 공통 화면 코드·판 번호 → crawl.py 시험(crawl_test·mock_crawl)·화면 시험(screen_test·page_fail)을 동시에 → 남은 변경
# 사용: bash tools/check.sh        (저장소 어디서 실행해도 됨. 끝 줄 "모두 통과"면 push해도 됨, 약 13초)
# 하나라도 실패하면 종료 코드 1(동시에 돌리는 넷은 끝까지 보고 실패한 것을 모두 보여 줌). 각 단계를 따로 돌리는 법은 notes/07
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== 1/4 문법 (KST $(TZ=Asia/Seoul date +%H:%M)) =="
PYTHONPYCACHEPREFIX=/tmp/pyc python3 -m py_compile crawl.py history.py discord_source.py tools/*.py
for f in *.json; do python3 -m json.tool "$f" >/dev/null || { echo "✗ $f JSON 오류"; exit 1; }; done
echo "✓ 파이썬·JSON 문법"
echo "== 2/4 공통 화면 코드·판 번호 =="
python3 -B tools/pages/page_ver.py docs/index.html
echo "== 3/4 crawl.py 시험·지금 자료로 모의 실행, 화면 시험(동시에) =="
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
RUN=("python3 tools/crawl_test.py" "python3 tools/mock_crawl.py" "node tools/screen_test.js" "node tools/page_fail.js") SHOW=(1 12 1 1) PID=() bad=0   # SHOW = 통과했을 때 보여 줄 끝 줄 수
for i in "${!RUN[@]}"; do ${RUN[i]} >"$T/$i" 2>&1 & PID+=($!); done
for i in "${!RUN[@]}"; do
  if wait "${PID[i]}"; then echo "-- ${RUN[i]##*/}"; tail -"${SHOW[i]}" "$T/$i"; else bad=1; echo "✗ ${RUN[i]##*/} 실패"; grep -E '^(✗|✖)|rror' "$T/$i" | head -30 || true; tail -5 "$T/$i"; fi
done
[ $bad = 0 ]
echo "== 4/4 남은 변경 =="
git status --short
echo "모두 통과"
