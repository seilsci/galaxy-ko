#!/usr/bin/env bash
# 매시 crawl(Actions update.yml) 결과 보기(2026-12-16, 2026-12-21 고침): 최근 crawl 실행 5개 + 가장 최근 끝난 crawl 로그의 점검 줄 + 사이트 data.json 요약.
# 쓰는 법: bash tools/actions_log.sh [run]
# 언제: "갱신이 안 돼", "숫자가 그대로야", 경고(⚠)가 떴는지, push 뒤 반영됐는지 볼 때.
# 고친 점(2026-12-21 사용자 "토큰이 없더라도 확인되도록"): 예전엔 저장소 전체 '가장 최근 실행'을 골라 페이지 배포(dynamic) 로그를 읽어 crawl 줄이 안 나왔음
#   → update.yml 실행만, 끝난 것만 고름. gh가 안 되면(토큰 없음) 공개 API를 curl로, 로그를 못 받으면 사이트 data.json 요약으로 확인(토큰 불필요).
# 사용: bash tools/actions_log.sh            → crawl 실행 목록 + 점검 줄 + 사이트 요약
#       bash tools/actions_log.sh all        → 가장 최근 crawl 로그 전체
#       bash tools/actions_log.sh run        → 지금 바로 crawl 실행 요청(workflow_dispatch, 토큰 필요 — 없으면 GitHub Actions 화면의 Run workflow)
# 통과 기준: 목록 맨 위가 방금 시각 근처 success, 점검 줄에 "저장 완료", 사이트 요약의 갱신 시각이 최근.
set -uo pipefail
REPO=seilsci/galaxy-ko
SITE=https://seilsci.github.io/galaxy-ko
export TZ=Asia/Seoul   # 실행 시각을 KST로

api() {   # gh api(토큰) → 안 되면 공개 API(curl, 토큰 없이)
  gh api "$1" 2>/dev/null || curl -sfL "https://api.github.com/$1"
}

if [ "${1:-}" = run ]; then
  if gh api -X POST "repos/$REPO/actions/workflows/update.yml/dispatches" -f ref=main 2>/dev/null; then
    echo "실행 요청함 $(date +%H:%M) KST → 2~3분 뒤: bash tools/actions_log.sh"
  else
    echo "실행 요청 실패(토큰 없음) → 매시 23분 자동 실행을 기다리거나 GitHub 저장소 Actions 탭 → update → Run workflow"
  fi
  exit 0
fi

RUNS=$(api "repos/$REPO/actions/workflows/update.yml/runs?per_page=5")
if [ -n "$RUNS" ]; then
  echo "$RUNS" | python3 -c '
import json, sys
from datetime import datetime, timezone, timedelta
for r in json.load(sys.stdin)["workflow_runs"]:
    t = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=9)))
    how, st = r["event"], r["conclusion"] or r["status"]
    print(f"crawl 실행(KST) {t:%m/%d %H:%M} {how} {st}")'
  R=$(echo "$RUNS" | python3 -c 'import json,sys; print(next((r["id"] for r in json.load(sys.stdin)["workflow_runs"] if r["status"] == "completed"), ""))')
  J=$([ -n "$R" ] && api "repos/$REPO/actions/runs/$R/jobs" | python3 -c 'import json,sys; print(json.load(sys.stdin)["jobs"][0]["id"])' 2>/dev/null)
  LOG=$([ -n "$J" ] && api "repos/$REPO/actions/jobs/$J/logs")
  if [ -n "$LOG" ]; then
    if [ "${1:-}" = all ]; then echo "$LOG"; else echo "$LOG" | grep -E "건너뜀|점검|의심|합침|예측|번역 필요|튀는|지움|저장 완료|Error|Traceback" | cut -c30-; fi
  else
    echo "(로그를 못 받음 — 토큰 없음? 아래 사이트 요약으로 확인)"
  fi
else
  echo "(실행 목록을 못 받음 — 아래 사이트 요약으로 확인)"
fi

# 사이트에 실제로 올라간 data.json 요약(토큰 불필요)
curl -sf "$SITE/data.json?$(date +%s)" | python3 -c '
import json, sys
from datetime import datetime, timezone, timedelta
d = json.load(sys.stdin); ev = d["events"]
t = datetime.fromisoformat(d["latest_update"].replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=9)))
n_live = sum(1 for e in ev if "forecast" in e); n_last = sum(1 for e in ev if "forecast_last" in e)
print(f"사이트 data.json: 갱신 {t:%m/%d %H:%M} KST · 대회 {len(ev)}개 · 진행 중 예상 {n_live}개 · 끝난 대회 마감 전 예상 {n_last}개")' \
  || echo "사이트 data.json을 못 받음"
echo "사이트 판 $(curl -sf "$SITE/version.txt?$(date +%s)" || echo '?') (저장소 $(cat "$(dirname "$0")/../docs/version.txt" 2>/dev/null || echo '?'))"
