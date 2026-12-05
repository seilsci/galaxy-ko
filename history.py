"""대회별 순위 컷 변화(시간대별 기록)를 docs/history.json 에 쌓는다.

형식: {"v": 1, "events": {"<대회 id>": [[시각(초, UTC epoch), 참가자 수, [순위...], [상위 %...]], ...]}}
- 순위·% 배열의 길이는 같고, 값이 이전 기록과 달라졌을 때만 새로 추가한다(변화 없는 시간은 그래프에서 직선으로 이어짐).
- 상위 % 배열이 이전 기록과 같으면 생략(null)해서 용량을 줄인다.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

HISTORY_PATH = Path(__file__).resolve().parent / "docs" / "history.json"


def load_history(path=HISTORY_PATH):
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("events"), dict):
                return data
        except json.JSONDecodeError:
            pass
    return {"v": 1, "events": {}}


def to_epoch(iso):
    if not iso:
        return None
    try:
        return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def last_pcts(points):
    """기록을 거꾸로 보면서 가장 최근에 적힌 상위 % 배열을 찾는다."""
    for p in reversed(points):
        if len(p) > 3 and p[3]:
            return p[3]
    return None


def add_snapshot(history, event, fallback_ts=None):
    """대회 한 개의 현재 값을 기록에 더한다. 새로 추가했으면 True."""
    tiers = event.get("tiers") or []
    if not tiers:
        return False
    ts = to_epoch(event.get("updated_at")) or fallback_ts
    if ts is None:
        return False
    ranks = [t["rank"] for t in tiers]
    pcts = [t["pct"] for t in tiers]
    total = event.get("total") or 0
    pts = history["events"].setdefault(str(event["id"]), [])
    prev_pcts = last_pcts(pts)
    if pts:
        last = pts[-1]
        if last[2] == ranks and (prev_pcts == pcts) and (last[1] or 0) == total:
            return False
        if ts <= last[0]:                      # 시각이 거꾸로 가는 값은 무시(같은 시각이면 마지막 값을 덮어씀)
            if ts == last[0]:
                last[1], last[2] = total, ranks
                if prev_pcts != pcts:
                    last[3:] = [pcts]
                return True
            return False
    point = [ts, total, ranks]
    if prev_pcts != pcts:
        point.append(pcts)
    pts.append(point)
    return True


def expand(points):
    """압축된 기록 → [(시각, 참가자 수, 순위 배열, 상위 % 배열)] (% 배열이 생략된 점은 직전 값을 채움)."""
    rows, pcts = [], None
    for p in points:
        if len(p) > 3 and p[3]:
            pcts = p[3]
        if pcts is None or len(pcts) != len(p[2]):
            continue
        rows.append((p[0], p[1], list(p[2]), list(pcts)))
    return rows


def merge_histories(history, from_id, to_id):
    """같은 이벤트의 두 출처 기록을 시간 순서로 하나로 합쳐 to_id 아래에 둔다(매번 새로 계산해도 결과가 같음)."""
    src = history["events"].get(str(from_id)) or []
    dst = history["events"].get(str(to_id)) or []
    if not src:
        return False
    rows = {r[0]: r for r in expand(src)}
    rows.update({r[0]: r for r in expand(dst)})        # 같은 시각이면 대상(to_id) 값을 씀
    history["events"][str(to_id)] = []
    for ts in sorted(rows):
        _, total, ranks, pcts = rows[ts]
        iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        add_snapshot(history, {"id": to_id, "total": total, "updated_at": iso,
                               "tiers": [{"pct": p, "rank": r} for p, r in zip(pcts, ranks)]})
    return True


def save_history(history, path=HISTORY_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def drop_points(history, event_id, bad_ts):
    """잘못 들어온 튀는 값(시각이 bad_ts 중 하나인 점)을 기록에서 지운다. 매번 해도 결과가 같다. 지웠으면 True."""
    pts = history["events"].get(str(event_id)) or []
    rows = expand(pts)
    keep = [r for r in rows if r[0] not in bad_ts]
    if len(keep) == len(rows):
        return False
    history["events"][str(event_id)] = []
    for ts, total, ranks, pcts in keep:
        iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        add_snapshot(history, {"id": event_id, "total": total, "updated_at": iso,
                               "tiers": [{"pct": p, "rank": r} for p, r in zip(pcts, ranks)]})
    return True


UP_SPIKE = 3          # 직전 정상 값의 몇 배 이상이면 위로 튀는 값 후보로 볼지
SLOPE_TOL = 15        # 최근 정상 구간의 시간당 증가량(기울기)의 몇 배 넘게 가파르면 후보로 볼지 (실제 기록의 정상 최대는 8배)
SLOPE_MIN_JUMP = 1.3  # 기울기 검사는 직전 값보다 1.3배 이상 늘었을 때만(평평한 구간의 작은 변화는 무시)
SLOPE_MIN_N = 6       # 기울기 검사에 필요한 정상 점 수(그보다 초기엔 검사 안 함)


def clean_monotone(history):
    """시간이 지나는데 참가자 수가 줄어드는 점은 가짜(튀는 값)로 보고 지운다. 매번 해도 결과가 같다.

    대회마다 참가자 수가 줄지 않는 가장 긴 점 묶음을 기준으로 삼고, 거기서 1% 넘게 벗어난 점을 지운다.
    반환: 점을 지운 대회 id 목록
    """
    from bisect import bisect_right
    fixed = []
    for eid, pts in list(history["events"].items()):
        rows = expand(pts)
        pend = history.get("pending", {}).pop(eid, None)      # 지난번에 "다음 기록을 보고 판단"하려고 보류한 점
        inserted = False
        if pend and all(r[0] != pend[0] for r in rows):
            rows.append((pend[0], pend[1], list(pend[2]), list(pend[3]))); rows.sort(key=lambda r: r[0]); inserted = True
        idx = [i for i, r in enumerate(rows) if (r[1] or 0) > 0]
        tails, tail_i, prev = [], [], {}
        for i in idx:
            v = rows[i][1]
            pos = bisect_right(tails, v)
            if pos == len(tails):
                tails.append(v); tail_i.append(i)
            else:
                tails[pos] = v; tail_i[pos] = i
            prev[i] = tail_i[pos - 1] if pos else None
        keep = set()
        i = tail_i[-1] if tail_i else None
        while i is not None:
            keep.add(i); i = prev[i]
        # 지울 후보 중 이웃한 정상 값에서 1% 넘게 벗어난 것만 가짜로 본다(몇 명 차이의 흔들림은 그대로 둠)
        drop = set()
        for i in idx:
            if i in keep:
                continue
            v = rows[i][1]
            before = max((rows[j][1] for j in keep if j < i), default=None)
            after = min((rows[j][1] for j in keep if j > i), default=None)
            if (before is not None and v < before * 0.99) or (after is not None and v > after * 1.01):
                drop.add(i)
        # 위로 튀는 값: 초기 점(앞 3개)이 아닌데 직전 정상 값의 3배 이상이고, 다음 기록이 이어지지 않으면 가짜
        # (전체 참가자 수나 어느 순위든 해당. 다음 기록도 비슷하게 높으면 진짜 변화로 인정. 가장 최근 점은 다음 기록이 올 때까지 보류)
        def vec(r):
            d = {"total": r[1] or 0}; d.update({p: x for p, x in zip(r[3], r[2])}); return d
        trusted = history.get("trusted", {}).get(eid, 0)      # 이 시각까지의 점은 이미 진짜로 확인됨
        alive = [i for i in range(len(rows)) if i not in drop]
        prev = None
        kept = []                                              # 지금까지 정상으로 본 (시각, 참가자 수)
        for n, i in enumerate(alive):
            cur = vec(rows[i])
            if prev is not None and n >= 3 and rows[i][0] > trusted:
                nxt = vec(rows[alive[n + 1]]) if n + 1 < len(alive) else None
                # 의심 항목: (키, 값, 직전 값, 다음 기록이 이 값 이상이면 이어진 것으로 보는 기준)
                sus = [(k, v, prev[k], v / 2) for k, v in cur.items() if prev.get(k, 0) > 0 and v >= UP_SPIKE * prev[k]]
                # 시간 기울기 검사: 최근 정상 구간들의 기울기(시간당 증가)에 비해 이번 구간이 너무 가파르면 의심
                if n >= SLOPE_MIN_N and cur["total"] > 0 and prev.get("total", 0) > 0 and len(kept) >= SLOPE_MIN_N - 1:
                    segs = [(kept[j][1] - kept[j - 1][1]) / max(kept[j][0] - kept[j - 1][0], 1) for j in range(len(kept) - SLOPE_MIN_N + 2, len(kept))]
                    segs = sorted(x for x in segs if x > 0)
                    if segs:
                        ref = segs[len(segs) // 2]
                        pv, v = prev["total"], cur["total"]
                        slope = (v - pv) / max(rows[i][0] - kept[-1][0], 1)
                        if v >= SLOPE_MIN_JUMP * pv and slope > SLOPE_TOL * ref:
                            sus.append(("total", v, pv, pv + (v - pv) / 2))
                for k, v, pv, floor in sus:
                    if nxt is not None and nxt.get(k, 0) >= floor:      # 다음 기록이 이어짐 → 진짜 변화로 인정하고 기억해 둠
                        history.setdefault("trusted", {})[eid] = trusted = max(trusted, rows[i][0])
                        continue
                    drop.add(i)
                    if nxt is None:                                      # 가장 최근 점: 다음 기록이 이어지면 진짜일 수 있어 보류해 둠
                        history.setdefault("pending", {})[eid] = [rows[i][0], rows[i][1], rows[i][2], rows[i][3]]
                    break
            if i not in drop:
                prev = cur
                if rows[i][1]:
                    kept.append((rows[i][0], rows[i][1]))
        if not drop and not inserted:
            continue
        history["events"][eid] = []
        for i, (ts, total, ranks, pcts) in enumerate(rows):
            if i in drop:
                continue
            iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
            add_snapshot(history, {"id": eid, "total": total, "updated_at": iso,
                                   "tiers": [{"pct": p, "rank": r} for p, r in zip(pcts, ranks)]})
        if drop:
            fixed.append(eid)
    if not history.get("pending"):
        history.pop("pending", None)
    return fixed


def floor_rank(total, pct, rank):
    """인게임 기준: 상위 pct%의 순위는 참가자 수 × pct/100 을 내림한 값. 반올림·올림으로 1 미만 차이 나는 값만 내림으로 맞춘다."""
    if not total or pct >= 100:
        return rank
    exact = total * pct / 100
    fl = int(exact + 1e-9)
    return fl if (fl != rank and abs(rank - exact) < 1) else rank


def floor_tiers(total, tiers):
    """tiers([{pct, rank}...])의 순위를 내림 기준으로 맞춘다(제자리 수정). 바뀐 개수를 돌려줌."""
    n = 0
    for t in tiers or []:
        r = floor_rank(total, t["pct"], t["rank"])
        if r != t["rank"]:
            t["rank"] = r; n += 1
    return n


def normalize_ranks(history):
    """기록 전체의 순위를 내림 기준으로 맞춘다. 매번 해도 결과가 같다. 바뀐 대회 id 목록을 돌려줌."""
    changed = []
    for eid, pts in list(history["events"].items()):
        rows = expand(pts)
        new = [(ts, total, [floor_rank(total, p, r) for p, r in zip(pcts, ranks)], pcts) for ts, total, ranks, pcts in rows]
        if new == rows:
            continue
        history["events"][eid] = []
        for ts, total, ranks, pcts in new:
            iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
            add_snapshot(history, {"id": eid, "total": total, "updated_at": iso,
                                   "tiers": [{"pct": p, "rank": r} for p, r in zip(pcts, ranks)]})
        changed.append(eid)
    return changed


def spike_margins(history):
    """정상으로 남은 기록에서 '위로 튄 정도'의 최대치를 잰다(기준에 얼마나 가까운지 보는 로그용, 기록은 바꾸지 않음).

    반환: {"jump": (최대 증가 배수, 대회 id) — 초기 점 제외, "slope": (최대 기울기 배수, 대회 id) — 증가가 SLOPE_MIN_JUMP 이상인 구간만}
    """
    best = {"jump": (1.0, None), "slope": (0.0, None)}
    for eid, pts in history["events"].items():
        rows = [r for r in expand(pts) if (r[1] or 0) > 0]
        for i in range(3, len(rows)):
            j = rows[i][1] / rows[i - 1][1]
            if j > best["jump"][0]:
                best["jump"] = (j, eid)
        for i in range(SLOPE_MIN_N, len(rows)):
            segs = [(rows[k][1] - rows[k - 1][1]) / max(rows[k][0] - rows[k - 1][0], 1) for k in range(i - SLOPE_MIN_N + 2, i)]
            segs = sorted(x for x in segs if x > 0)
            if not segs or rows[i][1] < SLOPE_MIN_JUMP * rows[i - 1][1]:
                continue
            s = (rows[i][1] - rows[i - 1][1]) / max(rows[i][0] - rows[i - 1][0], 1) / segs[len(segs) // 2]
            if s > best["slope"][0]:
                best["slope"] = (s, eid)
    return best


def forecast_final(history, live, finished_ids, now_ts=None, min_train_points=25, min_train_days=5,
                   half_life_days=60, min_errs=5):
    """진행 중 대회의 마감 때 총 참가자 수를 예측한다(기록을 바꾸지 않음).

    - 지난 대회 곡선을 '진행률(첫 기록~종료 시각) → 최종 대비 비율'로 맞춰 쓰되, **같은 진행률에서 현재 인원이 가장 비슷한(로그 거리) 대회**만 참고한다(총인원 규모별로 따로).
    - 참고하는 대회 수 k는 모수(끝난 대회 수) n에 맞춰 늘린다: k = clamp(round(sqrt(n)), 3, 8).
    - 오래된 대회일수록 가중치를 줄인다(half_life_days마다 절반) → 가중 중앙값으로 최신 자료에 맞춘다.
    - 오차(err)는 **시간순 시험**: 각 지난 대회를 '그보다 먼저 끝난 대회만' 써서 같은 진행률에서 예측해 본 오차의 최신 가중 중앙값(%).
      표시하는 오차는 중앙값이 아니라 **75% 지점**(지난 시험에서 4번 중 3번은 이 안에 들어옴) — 중앙값은 큰 오차를 가려서 낙관적이다.\n      미래 정보를 쓰지 않아서 실제 정확도에 가깝고, 데이터가 쌓여 정확해지면 저절로 줄어든다.
    live: {id(str): {"end": 종료 시각 epoch초, "start": 카드 생성 시각 epoch초, "total": 카드 인원, "ts": 카드 시각 epoch초}}, finished_ids: 끝난 대회 id 집합(str).
    진행 중인 대회는 모두 예측한다(기록이 없거나 적으면 카드 값으로, 진행률이 낮을수록 ± 가 커진다).
    반환: {id: {"total": 예측 인원(유효숫자 2자리), "err": 오차 %, "f": 진행률}}
    """
    import math
    import time
    from bisect import bisect_right

    now_ts = now_ts or time.time()
    half = half_life_days * 86400

    def at(rows, t):
        i = bisect_right([r[0] for r in rows], t) - 1
        return rows[max(i, 0)][1]

    def wmedian(vals, ws, q=0.5):                          # 가중 분위수(q=0.5가 중앙값)
        tot, c = sum(ws), 0.0
        for v, w in sorted(zip(vals, ws)):
            c += w
            if c >= tot * q:
                return v

    train = []                                              # (끝난 시각, 기록, 첫 기록 시각, 최종 인원) — 끝난 순서
    for eid, pts in history["events"].items():
        if eid not in finished_ids or eid in live:
            continue
        rows = [(r[0], r[1]) for r in expand(pts) if (r[1] or 0) > 0]
        if len(rows) >= min_train_points and rows[-1][0] - rows[0][0] >= min_train_days * 86400:
            train.append((rows[-1][0], rows, rows[0][0], rows[-1][1]))
    train.sort(key=lambda x: x[0])

    def predict(pool, now, f, ref_ts):
        if not pool:
            return None
        k = max(3, min(8, round(math.sqrt(len(pool)))))
        near = sorted(pool, key=lambda o: abs(math.log(at(o[1], o[2] + f * (o[0] - o[2])) / now)))[:k]
        ratios = [at(o[1], o[2] + f * (o[0] - o[2])) / o[3] for o in near]
        ws = [0.5 ** (max(ref_ts - o[0], 0) / half) for o in near]
        return now / wmedian(ratios, ws)

    out = {}
    for eid, info in live.items():
        end = info.get("end")
        rows = [(r[0], r[1]) for r in expand(history["events"].get(eid) or []) if (r[1] or 0) > 0]
        # 기록이 없거나 적으면 카드의 현재 값(인원·시각)을 쓴다. 시작 시각은 첫 기록·카드 생성 시각 중 빠른 쪽.
        if rows:
            cur_ts, now = rows[-1]
        elif info.get("total") and info.get("ts"):
            cur_ts, now = info["ts"], info["total"]
        else:
            continue
        starts = [x for x in ([rows[0][0]] if rows else []) + [info.get("start")] if x]
        if not end or not starts:
            continue
        t0 = min(starts)
        if end <= t0:
            continue
        f = min(max((cur_ts - t0) / (end - t0), 0.0), 0.99)
        pred = predict(train, now, f, now_ts)
        if not pred:
            continue
        errs, ws = [], []
        for i, (t1, r, a, fin) in enumerate(train):
            if i < 4:                                      # 앞선 대회가 너무 적으면 시험 안 함
                continue
            p = predict(train[:i], at(r, a + f * (t1 - a)), f, t1)
            if p:
                errs.append(abs(p - fin) / fin)
                ws.append(0.5 ** (max(now_ts - t1, 0) / half))
        if len(errs) < min_errs:
            continue
        digits = len(str(int(pred))) - 2
        out[eid] = {"total": int(round(pred, -digits)) if digits > 0 else int(pred),
                    "err": max(1, round(wmedian(errs, ws, 0.75) * 100)), "f": round(f, 2)}
    return out
