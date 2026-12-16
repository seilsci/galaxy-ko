#!/usr/bin/env bash
# 매시 crawl(Actions update-data) 결과 보기(2026-12-16): 최근 실행 5개 + 가장 최근 실행 로그의 점검 줄.
# 언제: "갱신이 안 돼", "숫자가 그대로야", 경고(⚠)가 떴는지 볼 때. gh api만 씀(키 불필요).
# 사용: bash tools/actions_log.sh            → 최근 로그의 점검 줄만
#       bash tools/actions_log.sh all        → 최근 로그 전체
#       bash tools/actions_log.sh run        → 지금 바로 crawl 실행 요청(workflow_dispatch, 2~3분 뒤 위 명령으로 결과 확인)
set -euo pipefail
REPO=seilsci/galaxy-ko
export TZ=Asia/Seoul   # 실행 시각을 KST로
if [ "${1:-}" = run ]; then
  gh api -X POST "repos/$REPO/actions/workflows/update.yml/dispatches" -f ref=main && echo "실행 요청함 $(date +%H:%M) KST → 2~3분 뒤: bash tools/actions_log.sh"
  exit 0
fi
gh api "repos/$REPO/actions/runs?per_page=5" --jq '.workflow_runs[]|(.created_at|fromdate|strflocaltime("%m/%d %H:%M"))+" "+.event+" "+(.conclusion//.status)' | sed 's/^/실행(KST) /' || true
R=$(gh api "repos/$REPO/actions/runs?per_page=1" --jq '.workflow_runs[0].id')
J=$(gh api "repos/$REPO/actions/runs/$R/jobs" --jq '.jobs[0].id')
if [ "${1:-}" = all ]; then
  gh api "repos/$REPO/actions/jobs/$J/logs"
else
  gh api "repos/$REPO/actions/jobs/$J/logs" | grep -E "건너뜀|점검|의심|합침|예측|번역 필요|튀는|지움|저장 완료|Error|Traceback" | cut -c30-
fi
