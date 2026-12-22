#!/usr/bin/env bash
# push 전 한 번에 확인(2026-12-16): 문법 → 공통 화면 코드·판 번호 → crawl 모의 실행 → 화면 시험 → 편집 모드 저장 시험 → 남은 변경.
# 사용: bash tools/check.sh        (저장소 어디서 실행해도 됨, 끝 줄 "모두 통과"면 push해도 됨)
# 하나라도 실패하면 거기서 멈추고 종료 코드 1. 각 단계를 따로 돌리는 법은 notes/07.
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== 1/5 문법 (KST $(TZ=Asia/Seoul date +%H:%M)) =="
PYTHONPYCACHEPREFIX=/tmp/pyc python3 -m py_compile crawl.py history.py discord_source.py tools/*.py
for f in *.json; do python3 -m json.tool "$f" >/dev/null || { echo "✗ $f JSON 오류"; exit 1; }; done
echo "✓ 파이썬·JSON 문법"
echo "== 2/5 공통 화면 코드·판 번호 =="
python3 -B tools/pages/page_ver.py docs/index.html
echo "== 3/5 crawl 모의 실행 =="
python3 tools/mock_crawl.py | tail -12
echo "== 4/5 화면 시험 =="
node tools/screen_test.js
echo "== 5/5 편집 모드 저장 시험 =="
node tools/edit_test.js | tail -3
echo "== 남은 변경 =="
git status --short
echo "모두 통과"
