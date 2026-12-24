#!/usr/bin/env python3
"""마감 예측 시간순 시험(2026-12-17): 지금 history.py 예측 방식을 끝난 대회로 시험하고, 실제 결과를 아는 대회를 그 시점으로 재현한다.
쓰는 법: python3 tools/forecast_backtest.py [--set 이름=값]

언제: history.py의 예측(forecast_final·_curve_predict·기준값 RATE_W·SCALE_BAND 등)을 바꾸기 전·후. 한두 대회만 보고 바꾸지 말고 이 표로 비교.
      (12/17 Bugatti 4,900→4,300 고칠 때 속도 섞기·꼬리 자르기·글로벌 배수·규모 3배를 모두 이걸로 비교함)
사용:
  python3 tools/forecast_backtest.py               # 진행률 구간별 오차 + 실제 결과 아는 대회 재현
  python3 tools/forecast_backtest.py --set RATE_W_END=0.85 --set SCALE_BAND=2   # 기준값을 바꿔 보면(파일은 안 바꿈)
출력: 구간(초반 10~40%·중반 50~80%·막판 85~97%)별 75% 지점 오차·최대 오차·평균 치우침(+높게/−낮게), 재현 대회의 예상 vs 실제.
통과 기준: 바꾼 뒤 막판·중반 75% 오차가 나빠지지 않고, 재현 대회가 실제에 가까움. 정답은 끝난 뒤 평평한 꼬리를 자른 기록(실제 종료).
실제 결과 아는 대회는 아래 KNOWN에 추가(사용자 인게임 확인값).
"""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import history as h  # noqa: E402

# (id, 재현 시각 epoch초, 실제 최종 인원, 설명) — notes/03 기록
KNOWN = [
    ("1797498000616", 1797477189, 4286, "Bugatti Bolide 12/17 12:13 (인게임 428위=10%, 마지막 30분 시간당 35명 내외)"),
    ("1797498000114", 1797486598, None, "VLF Force 1 V10 12/17 14:49 (실제 최종 모름)"),
]
HALF = 60 * 86400


# 끝난 대회들을 예측 시험 자료로(중복·인원 없는 것은 뺌)
def build_train(D, H):
    tr = []
    for e in D["events"]:
        if e.get("dup_of") or e.get("status") != "finished" or not e.get("total"):
            continue
        rows = [(r[0], r[1]) for r in h.expand(H["events"].get(str(e["id"])) or []) if r[1]]
        if len(rows) >= 25 and rows[-1][0] - rows[0][0] >= 5 * 86400:
            mx = max(r[1] for r in rows)
            cut = rows[:next(i for i, r in enumerate(rows) if r[1] >= mx * (1 - h.TAIL_CUT)) + 1]
            tr.append({"id": str(e["id"]), "rows": rows, "t0": rows[0][0], "t1": rows[-1][0], "fin": rows[-1][1],
                       "keys": h.name_keys(e), "src": e.get("src"), "cut": {"rows": cut, "t0": cut[0][0], "t1": cut[-1][0], "fin": cut[-1][1]}})
    return sorted(tr, key=lambda o: o["t1"])


# 진행률마다 앞 대회들만 보고 맞혀 틀린 폭을 모음
def run(train, fs):
    errs = []
    for f in fs:
        for i, o in enumerate(train):
            if i < 4:
                continue
            c = o["cut"]; t = c["t0"] + f * (c["t1"] - c["t0"]); now = h._at(c["rows"], t)
            p = h._curve_predict(train[:i], o["keys"], now, f, c["t1"], HALF, h._rate_at(c["rows"], t), c["t1"] - t, True, o["src"])
            if p:
                errs.append((p - c["fin"]) / c["fin"])
    a = sorted(abs(x) for x in errs)
    return f"75% {a[int(len(a) * .75)] * 100:4.1f}% · 최대 {a[-1] * 100:5.1f}% · 치우침 {sum(errs) / len(errs) * 100:+4.1f}% ({len(a)}번)"


# 지금 기준값(또는 --set으로 바꾼 값)의 틀린 폭을 표로
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", action="append", default=[], help="NAME=값 (history.py 기준값을 이 실행에서만 바꿈)")
    a = ap.parse_args()
    for kv in a.set:
        k, v = kv.split("=")
        setattr(h, k, float(v))
        print(f"기준값 {k} = {v}")
    D = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
    H = json.loads((ROOT / "docs" / "history.json").read_text(encoding="utf-8"))
    train = build_train(D, H)
    print(f"학습·시험 대회 {len(train)}개 (끝난 대회, 기록 25점·5일↑)")
    for name, fs in (("초반 10~40%", (0.1, 0.2, 0.3, 0.4)), ("중반 50~80%", (0.5, 0.6, 0.7, 0.8)), ("막판 85~97%", (0.85, 0.9, 0.95, 0.97))):
        print(f"  {name}: {run(train, fs)}")
    print("실제 결과 아는 대회 재현(그 시각까지의 기록만):")
    for eid, tc, real, note in KNOWN:
        ev = [dict(e) for e in D["events"]]
        for e in ev:
            if str(e["id"]) == eid:
                e["status"] = "active"
        H2 = json.loads(json.dumps(H)); H2["events"][eid] = [p for p in H2["events"].get(eid, []) if p[0] <= tc]
        fc = h.forecast_final(H2, ev, now_ts=tc + 60).get(eid)
        gap = f" → 실제 {real:,} ({(fc['total'] - real) / real * 100:+.1f}%)" if fc and real else ""
        print(f"  {note}: 예상 {fc and format(fc['total'], ',')} (±{fc and fc['err']}%){' 표본 부족' if fc and fc.get('few') else ''}{gap}")


if __name__ == "__main__":
    main()
