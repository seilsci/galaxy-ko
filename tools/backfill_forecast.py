#!/usr/bin/env python3
"""끝난 대회의 '마감 전 예상'(forecast_last.json)을 빈 대회만 한 번 채운다(2026-12-18).

언제: forecast_last.json에 없는 끝난 대회(이 기능 전에 끝난 대회)가 있을 때만. 이미 있는 값은 절대 다시 계산하지 않음
      (사용자 "현기준의 마감 예상값을 지금기준에서 적고 앞으로는 지난대회는 그 값으로 고정해줘 (다시 고치지 않음)").
      앞으로 끝나는 대회는 crawl.py가 진행 중 마지막 예상을 forecast_last.json에 남기므로 이 도구가 필요 없음.
사용:
  python3 tools/backfill_forecast.py          # 빈 대회를 계산해 보여 줌(파일은 안 바꿈)
  python3 tools/backfill_forecast.py --write  # 위 결과를 forecast_last.json에 넣음
계산: 지금 예측 방식 + 지금 가진 자료 전부(그 대회보다 나중에 끝난 대회도 학습에 씀). 그 대회 기록만 종료 시각 전 마지막 점까지로 잘라
      그 시점에서 forecast_final을 부름(tools/forecast_backtest.py의 재현과 같은 방법).
대상: 기록이 2점 이상(화면에 그래프가 생기는 대회)이고 종료 시각이 있는 끝난 대회.
통과 기준: 대상마다 값이 나오고, 이미 있던 값은 하나도 안 바뀜.
"""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import history as h  # noqa: E402

PATH = ROOT / "forecast_last.json"


def predict(H, events, e):
    """끝난 대회 e를 종료 전 마지막 기록 시점에서 지금 자료로 예측 → {total, err, f, at, few?} 또는 None."""
    eid = str(e["id"])
    rows = [r for r in H["events"].get(eid) or [] if r[0] < e["ends_at"]]
    if len([r for r in h.expand(rows) if r[1]]) < 2:
        return None
    tc = rows[-1][0]
    ev = [dict(x, status="active", total=None, updated_at=None) if str(x["id"]) == eid else x for x in events]
    H2 = dict(H, events=dict(H["events"], **{eid: rows}))
    fc = h.forecast_final(H2, ev, now_ts=tc + 1).get(eid)
    return dict(fc, at=tc) if fc else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    D = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
    H = json.loads((ROOT / "docs" / "history.json").read_text(encoding="utf-8"))
    cur = json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else {}
    new = {}
    for e in D["events"]:
        eid = str(e["id"])
        if e.get("dup_of") or e.get("status") != "finished" or not e.get("ends_at") or eid in cur:
            continue
        fc = predict(H, D["events"], e)
        if not fc:
            continue
        gap = (fc["total"] - e["total"]) / e["total"] * 100 if e.get("total") else 0
        print(f"{e.get('name_ko', eid)[:28]:28} 진행 {fc['f'] * 100:3.0f}%  예상 {fc['total']:>9,} (±{fc['err']}%)  마지막 {e.get('total') or 0:>9,}  차이 {gap:+5.1f}%")
        new[eid] = fc
    if a.write and new:
        PATH.write_text(json.dumps({**cur, **new}, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"빈 대회 {len(new)}개 {'씀' if a.write else '계산(파일은 안 바꿈, 넣으려면 --write)'}, 있던 값 {len(cur)}개는 그대로")


if __name__ == "__main__":
    main()
