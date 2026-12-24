"""대회별 순위 컷 변화(시간대별 기록)를 docs/history.json 에 쌓고, 튀는 값 정리·내림 기준 맞춤·마감 인원 예측도 한다.

형식: {"v": 1, "events": {"<대회 id>": [[시각(초, UTC epoch), 참가자 수, [순위...], [상위 %...]], ...]}, "pending"?: {...}, "trusted"?: {...}}
- 순위·% 배열의 길이는 같고, 값이 이전 기록과 달라졌을 때만 새로 추가한다(변화 없는 시간은 그래프에서 직선으로 이어짐).
- 상위 % 배열이 이전 기록과 같으면 넷째 칸을 생략해서(점 = 세 칸) 용량을 줄인다.
- pending(다음 기록을 보고 판단하려고 보류한 점)·trusted(진짜로 확인된 마지막 시각)는 clean_monotone이 쓴다.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

HISTORY_PATH = Path(__file__).resolve().parent / "docs" / "history.json"


def load_saved(path, empty):
    """지난번에 저장한 자료(data.json·history.json). 파일이 없으면 처음이라 empty, 있는데 못 읽으면 멈춤 — 빈 것으로 보고 이어 가면 지난 대회·기록이 모두 사라짐."""
    if not path.exists():
        return empty
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("events"), type(empty["events"])):
        raise SystemExit(f"{path.name}이 깨져 있어 덮어쓰지 않고 멈춤(git에서 앞 판으로 되돌린 뒤 다시 실행)")
    return data


def load_history(path=HISTORY_PATH):
    return load_saved(path, {"v": 1, "events": {}})


# 시각 글을 초로(비었거나 틀리면 None)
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
    """대회 한 개의 현재 값을 기록에 더한다. 새로 추가했거나 같은 시각의 마지막 점을 고쳤으면 True."""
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


# 기록을 줄여서(빈칸 없이) 저장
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


def edit_states(log):
    """edits.json의 수정 기록을 번호 순서대로 다시 계산한다(위키식: 되돌림은 그 수정을 취소, 되돌림을 또 되돌리면 다시 적용).

    반환: (점 상태, 대회 항목 상태)
    - 점 상태 {(대회 id, 시각): {"total","tiers"} 또는 None(= 그 점은 없어야 함)}
    - 대회 항목 상태 {(대회 id, 항목): 값}   항목은 ends_at(종료 시각, 초)·name_ko(한국어 이름)
    되돌린 수정은 수정 전 값(prev)으로 복원하는 것으로 계산한다. 같은 점을 여러 번 고쳤으면 마지막 수정이 이김."""
    flips = {}                                   # 수정 번호 → 지금 유효한 되돌림 횟수(되돌림도 되돌려지면 무효)
    for e in sorted((x for x in log if x.get("op") == "revert"), key=lambda x: -x.get("n", 0)):
        if flips.get(e.get("n"), 0) % 2 == 0:
            flips[e.get("of")] = flips.get(e.get("of"), 0) + 1
    pts, fields = {}, {}
    for e in sorted((x for x in log if x.get("op") != "revert"), key=lambda x: x.get("n", 0)):
        eid, rev = str(e.get("id")), flips.get(e.get("n"), 0) % 2 == 1
        if e.get("op") == "set":
            pts[(eid, int(e["ts"]))] = e.get("prev") if rev else e.get("to")
        elif e.get("op") == "del":
            pts[(eid, int(e["ts"]))] = e.get("prev") if rev else None
        elif e.get("op") == "event":
            for f, v in (e.get("to") or {}).items():
                fields[(eid, f)] = (e.get("prev") or {}).get(f) if rev else v
    return pts, fields


def apply_point_edits(history, pts):
    """edit_states의 점 상태를 기록에 반영한다(매번 해도 결과가 같음). 바뀐 대회 id(문자열) 집합을 돌려줌."""
    by = {}
    for (eid, ts), v in pts.items():
        by.setdefault(eid, {})[ts] = v
    touched = set()
    for eid, changes in by.items():
        rows = {r[0]: r for r in expand(history["events"].get(eid) or [])}
        cur = dict(rows)
        for ts, v in changes.items():
            if v is None:
                cur.pop(ts, None)
            else:
                tiers = sorted(v["tiers"], key=lambda t: t["pct"])
                cur[ts] = (ts, v.get("total") or 0, [t["rank"] for t in tiers], [t["pct"] for t in tiers])
        if cur == rows:
            continue
        history["events"][eid] = []
        for ts in sorted(cur):
            _, total, ranks, pcts = cur[ts]
            iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
            add_snapshot(history, {"id": eid, "total": total, "updated_at": iso,
                                   "tiers": [{"pct": p, "rank": r} for p, r in zip(pcts, ranks)]})
        touched.add(eid)
    return touched


UP_SPIKE = 3          # 직전 정상 값의 몇 배 이상이면 위로 튀는 값 후보로 볼지
SLOPE_TOL = 15        # 최근 정상 구간의 시간당 증가량(기울기)의 몇 배 넘게 가파르면 후보로 볼지 (지금 기록의 정상 최대는 crawl 로그 [튀는 값 점검]에 나옴)
SLOPE_MIN_JUMP = 1.3  # 기울기 검사는 직전 값보다 1.3배 이상 늘었을 때만(평평한 구간의 작은 변화는 무시)
SLOPE_MIN_N = 6       # 기울기 검사에 필요한 정상 점 수(그보다 초기엔 검사 안 함)


def clean_monotone(history, protect=None):
    """가짜 점(튀는 값)을 지운다. 매번 해도 결과가 같다.

    1) 시간이 지나는데 참가자 수가 줄어드는 점: 대회마다 참가자 수가 줄지 않는 가장 긴 점 묶음을 기준으로 삼고, 거기서 1% 넘게 벗어난 점을 지운다.
    2) 위로 튀는 점: 직전 정상 값의 UP_SPIKE배 이상이거나 기울기가 SLOPE_TOL배 넘게 가파른데 다음 기록이 이어지지 않으면 지운다(가장 최근 점은 history["pending"]에 보류).
    protect: {대회 id: {시각...}} — 사람이 직접 넣거나 고친 점은 지우지 않음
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
        keepts = (protect or {}).get(eid)
        if keepts:
            drop = {i for i in drop if rows[i][0] not in keepts}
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


import math as _math
import re as _re

# 같은 대회인데 이름이 서로 다르게 들어오는 경우의 별칭(정규화된 이름 → 대표 이름)
NAME_ALIASES = {"weeklycompetition": "주간경쟁", "周赛": "주간경쟁"}


def name_keys(e):
    """대회 이름 표(한글·영어·중국어)를 비교용으로 정규화한 집합. 숫자·공백·소괄호(전각 포함)·-·_는 지우고 소문자로, [Switch] 같은 대괄호 표시는 남긴다."""
    ks = set()
    for f in ("name_zh", "name_en", "name_ko"):
        v = e.get(f)
        if v:
            k = _re.sub(r"[\d\s()（）\-_]+", "", v).lower()
            if k:
                ks.add(NAME_ALIASES.get(k, k))
    return frozenset(ks)


# 무게를 준 분위수(q=0.5면 가운데 값)
def _wquantile(vals, ws, q=0.5):
    tot, c = sum(ws), 0.0
    for v, w in sorted(zip(vals, ws)):
        c += w
        if c >= tot * q:
            return v


# t 시각의 총인원(그때까지의 마지막 점)
def _at(rows, t):
    from bisect import bisect_right
    i = bisect_right([r[0] for r in rows], t) - 1
    return rows[max(i, 0)][1]


def _shape_predict(pool, keys, now, f, ref_ts, half, use_names=True):
    """곡선 방식 예측: 같은 이름 대회(곡선 있는 것)를 먼저, 모자라면 같은 진행률에서 현재 인원이 비슷한 대회로 채워 k개를 고른다."""
    if not pool:
        return None
    k = max(3, min(8, round(_math.sqrt(len(pool)))))
    dist = lambda o: abs(_math.log(_at(o["rows"], o["t0"] + f * (o["t1"] - o["t0"])) / now))
    same = sorted([o for o in pool if use_names and keys and (o["keys"] & keys)], key=dist)[:k]
    rest = sorted([o for o in pool if o not in same], key=dist)[:max(k - len(same), 0)]
    near = same + rest
    ratios = [_at(o["rows"], o["t0"] + f * (o["t1"] - o["t0"])) / o["fin"] for o in near]
    ws = [0.5 ** (max(ref_ts - o["t1"], 0) / half) * (2.0 if o in same else 1.0) for o in near]
    return now / _wquantile(ratios, ws)


RATE_WIN = 24 * 3600      # 최근 속도: 마지막 24시간(그 안에 점이 없으면 가장 가까운 앞 점부터)
TAIL_CUT = 0.001          # 막판 배수를 배울 때 최댓값의 99.9%에 닿은 뒤(끝난 뒤 평평한 꼬리)는 자름(2026-12-17)
SCALE_BAND = 3            # 막판 배수는 지금 인원의 1/3~3배 대회에서(3개 이상일 때, 없으면 전체). 시험: 막판 3.5→3.3%, 중반 그대로
SAME_SRC_F = 0.8          # 진행률 이 이상이면 막판 배수를 같은 서버(글로벌=디스코드) 대회에서 배움(3개 이상일 때)
RATE_END_F, RATE_W_END = 0.85, 0.9   # 진행률 85%↑는 속도 쪽 90%(시험: 막판 75% 오차 3.8→3.5%, Bugatti 12:13 재현 4,392→4,303 vs 실제 약 4,286, 2026-12-17)
RATE_W = 0.75             # 곡선 예측과 '최근 속도' 예측을 로그 눈금에서 섞을 때 속도 쪽 가중(2026-12-17 시간순 시험으로 정함)


def _rate_at(rows, t):
    """t 시점까지 최근 24시간의 시간당 증가(초 단위). 구간이 1시간 미만이면 None."""
    prev = [r for r in rows if r[0] <= t - RATE_WIN]
    p = prev[-1] if prev else rows[0]
    dt = min(t, rows[-1][0]) - p[0] if t >= rows[0][0] else 0
    return (_at(rows, t) - p[1]) / dt if dt > 3600 else None


def _rate_mult(o, f):
    """지난 대회 o에서 진행률 f 이후 실제 증가 ÷ (그때 속도 × 남은 시간). 막판에 몰리면 1보다 큼.
    o["cut"](끝난 뒤 같은 값이 이어지는 꼬리를 자른 기록)이 있으면 그것으로 계산(중국 서버 기록은 종료 뒤에도 찍혀 배수가 0 근처로 나왔음)."""
    o = o.get("cut", o)
    t = o["t0"] + f * (o["t1"] - o["t0"])
    r, rem = _rate_at(o["rows"], t), o["t1"] - t
    if not r or r <= 0 or rem <= 0:
        return None
    return (o["fin"] - _at(o["rows"], t)) / (r * rem)


def _curve_predict(pool, keys, now, f, ref_ts, half, rate, rem, use_names=True, src=None):
    """곡선 예측에 그 대회 자신의 최근 속도 예측(지금 + 속도 × 남은 시간 × 지난 대회들의 막판 배수 중앙값)을 섞는다.
    시간순 시험(2026-12-17, 진행률 10~97%)에서 곡선만 쓸 때보다 75% 지점 오차·최대 오차가 모두 줄어듦. 속도를 못 구하면 곡선만."""
    shape = _shape_predict(pool, keys, now, f, ref_ts, half, use_names)
    if not shape or not rate or rate <= 0 or rem <= 0:
        return shape
    ok = [o for o in pool if _rate_mult(o, f) is not None]
    size = lambda o: _at(o.get("cut", o)["rows"], o.get("cut", o)["t0"] + f * (o.get("cut", o)["t1"] - o.get("cut", o)["t0"]))
    near = [o for o in ok if 1 / SCALE_BAND <= size(o) / now <= SCALE_BAND]   # 규모가 3배 넘게 다른 대회의 배수는 안 씀(작은 대회 배수를 큰 대회에 쓰지 않음, 사용자 2026-12-17)
    if len(near) >= 3:
        ok = near
    same_src = [o for o in ok if o.get("src") == src] if f >= SAME_SRC_F else []   # 마감 직전은 같은 서버(글로벌) 대회 먼저(막판 급증이 더 큼). 초반은 글로벌 표본이 적어 전체
    if len(same_src) >= 3:
        ok = same_src
    ms = [_rate_mult(o, f) for o in ok]
    if len(ms) < 3:
        return shape
    by_rate = now + rate * rem * _wquantile(ms, [1.0] * len(ms))
    w = RATE_W_END if f >= RATE_END_F else RATE_W
    return _math.exp((1 - w) * _math.log(shape) + w * _math.log(by_rate))


def _prior(finals, keys, ref_ts, half):
    """같은 이름 지난 대회들의 최종 인원 → (중앙값, 로그 표준편차 추정, 개수). 이름이 같은 게 없으면 None."""
    peers = [(t, tot) for (t, tot, ks) in finals if keys and (ks & keys) and t < ref_ts and tot > 0]
    if not peers:
        return None
    ws = [0.5 ** (max(ref_ts - t, 0) / half) for t, _ in peers]
    logs = [_math.log(tot) for _, tot in peers]
    med = _wquantile(logs, ws)
    mad = _wquantile([abs(x - med) for x in logs], ws)
    sigma = max(0.04, 1.4826 * mad) if len(peers) >= 3 else 0.35 if len(peers) == 1 else 0.2
    return _math.exp(med), sigma, len(peers)


def _combine(shape, sig_shape, prior):
    """곡선 예측과 같은 이름 최종 인원 기준값을 로그 눈금에서 섞는다(더 믿을 만한 쪽에 가중, 역분산). 반환: (예측, 로그 표준편차)"""
    if not prior:
        return shape, sig_shape
    p, sig_p, _ = prior
    w_s, w_p = 1 / sig_shape ** 2, 1 / sig_p ** 2
    return _math.exp((w_s * _math.log(shape) + w_p * _math.log(p)) / (w_s + w_p)), (1 / (w_s + w_p)) ** 0.5


NEAR_END_F = 0.9          # 진행률이 이 이상(마감 직전)이면 예상 마감을 유효숫자 3자리로(2026-12-17 사용자 "세 자리까지 보여줘")


def _round_total(pred, now, sig=2):
    """예상 마감 인원을 유효숫자 sig자리(보통 2, 마감 직전 3)로 반올림. 지금 인원보다 작아지면(곡선이 낮게 보거나 반올림으로 내려가면) 안 되므로,
    그때는 지금 인원 이상이 되도록 한 자리 더(sig+1) 올림한다(122,182명 → 123,000명)."""
    pred = max(pred, now)
    digits = len(str(int(pred))) - sig
    total = int(round(pred, -digits)) if digits > 0 else int(pred)
    if total < now:
        step = 10 ** max(digits - 1, 0)
        total = -(-int(now) // step) * step
    return total


def forecast_final(history, events, now_ts=None, min_train_points=25, min_train_days=5, half_life_days=60, min_errs=5, use_names=True):
    """진행 중 대회의 마감 때 총 참가자 수를 예측한다(기록을 바꾸지 않음). events: data.json의 대회 목록.

    1) 곡선 방식: 지난 대회 곡선을 '진행률(첫 기록~종료 시각) → 최종 대비 비율'로 맞춰 쓴다.
       **이름이 같은 지난 대회(곡선 있는 것)를 먼저** 쓰고, 모자라면 같은 진행률에서 현재 인원이 비슷한 대회로 채운다(규모별).
       참고 대회 수 k=clamp(√모수,3,8), 오래된 대회일수록 가중치를 줄이는 가중 중앙값(60일마다 절반).
    2) 같은 이름 지난 대회의 **최종 인원**(곡선이 없어도 됨)을 기준값으로 두고, 곡선 예측과 로그 눈금에서 역분산 가중으로 섞는다
       → 같은 이름 대회의 최종 인원이 일정할수록 기준값을 더 믿고, 진행률이 높아져 곡선이 정확해지면 곡선을 더 믿는다.
    1-1) 그 대회 자신의 최근 24시간 속도로 남은 시간 증가를 구한 예측(막판 몰림은 지난 대회 배수로 반영)을 곡선 예측과 섞는다(속도 쪽 75%, `_curve_predict`).
    3) 오차(err)는 시간순 시험(그 대회보다 먼저 끝난 대회만 사용)의 최신 가중 **75% 지점**. 같은 방식(이름 우선·기준값 섞기)으로 시험한다.
    반환: {id(str): {"total": 예측(유효숫자 2자리, 마감 직전 3자리), "err": 오차 %, "f": 진행률, "few": 규모 맞는 표본이 3개 미만이면 True}}
    """
    import time
    from datetime import datetime
    now_ts = now_ts or time.time()
    half = half_life_days * 86400

    def ep(iso):
        try:
            return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() if iso else None
        except ValueError:
            return None

    live, train, finals = {}, [], []
    for e in events:
        if e.get("dup_of"):
            continue
        eid = str(e["id"]); keys = name_keys(e)
        if e.get("status") == "active" and e.get("ends_at") and e["ends_at"] > now_ts:
            live[eid] = {"end": e["ends_at"], "start": ep(e.get("created_at")), "total": e.get("total"), "ts": ep(e.get("updated_at")), "keys": keys, "src": e.get("src")}
        elif e.get("status") == "finished" and (e.get("total") or 0) > 0:
            rows = [(r[0], r[1]) for r in expand(history["events"].get(eid) or []) if (r[1] or 0) > 0]
            t_end = rows[-1][0] if rows else (e.get("ends_at") or ep(e.get("updated_at")))
            if not t_end:
                continue
            finals.append((t_end, e["total"], keys))
            if len(rows) >= min_train_points and rows[-1][0] - rows[0][0] >= min_train_days * 86400:
                mx = max(r[1] for r in rows)                 # 막판 배수용: 최댓값의 99.9%에 처음 닿은 때를 실제 종료로 보고 그 뒤 꼬리를 자름
                cut = rows[:next(i for i, r in enumerate(rows) if r[1] >= mx * (1 - TAIL_CUT)) + 1]
                train.append({"id": eid, "rows": rows, "t0": rows[0][0], "t1": rows[-1][0], "fin": rows[-1][1], "keys": keys, "src": e.get("src"),
                              "cut": {"rows": cut, "t0": cut[0][0], "t1": cut[-1][0], "fin": cut[-1][1]}})
    train.sort(key=lambda o: o["t1"])
    finals.sort(key=lambda x: x[0])

    def estimate(pool, fin_pool, keys, now, f, ref_ts, sig_shape, rate, rem, src):
        shape = _curve_predict(pool, keys, now, f, ref_ts, half, rate, rem, use_names, src)
        if not shape:
            return None
        return _combine(shape, sig_shape, _prior(fin_pool, keys, ref_ts, half) if use_names else None)[0]

    out = {}
    for eid, info in live.items():
        rows = [(r[0], r[1]) for r in expand(history["events"].get(eid) or []) if (r[1] or 0) > 0]
        if rows:
            cur_ts, now = rows[-1]
        elif info["total"] and info["ts"]:
            cur_ts, now = info["ts"], info["total"]
        else:
            continue
        starts = [x for x in ([rows[0][0]] if rows else []) + [info["start"]] if x]
        if not starts or info["end"] <= min(starts):
            continue
        t0 = min(starts)
        f = min(max((cur_ts - t0) / (info["end"] - t0), 0.0), 0.99)
        rate, rem = (_rate_at(rows, cur_ts) if len(rows) >= 2 else None), info["end"] - cur_ts
        at_f = lambda o: o["t0"] + f * (o["t1"] - o["t0"])   # 시험 대회의 같은 진행률 시각
        # 곡선 방식만의 시간순 오차(섞을 때의 곡선 쪽 불확실성)
        sh_errs = []
        for i, o in enumerate(train):
            if i < 4:
                continue
            p = _curve_predict(train[:i], o["keys"], _at(o["rows"], at_f(o)), f, o["t1"], half, _rate_at(o["rows"], at_f(o)), o["t1"] - at_f(o), use_names, o["src"])
            if p:
                sh_errs.append(abs(p - o["fin"]) / o["fin"])
        if len(sh_errs) < min_errs:
            continue
        sig_shape = max(0.03, sorted(sh_errs)[int(len(sh_errs) * 0.75)] / 1.15)
        pred = estimate(train, finals, info["keys"], now, f, now_ts, sig_shape, rate, rem, info["src"])
        if not pred:
            continue
        # 전체 방식(이름 우선 + 기준값 섞기)의 시간순 오차 → 표시할 ±
        # 같은 이름 지난 대회가 있는 대회끼리 / 없는 대회끼리만 비교한다(이름 정보가 있는 쪽은 원래 더 잘 맞아서 섞으면 ±가 낙관적이 됨)
        has_prior = bool(use_names and _prior(finals, info["keys"], now_ts, half))
        errs, ws = [], []
        for i, o in enumerate(train):
            if i < 4:
                continue
            fin_before = [x for x in finals if x[0] < o["t1"]]
            if bool(use_names and _prior(fin_before, o["keys"], o["t1"], half)) != has_prior:
                continue
            p = estimate(train[:i], fin_before, o["keys"], _at(o["rows"], at_f(o)), f, o["t1"], sig_shape, _rate_at(o["rows"], at_f(o)), o["t1"] - at_f(o), o["src"])
            if p:
                errs.append(abs(p - o["fin"]) / o["fin"]); ws.append(0.5 ** (max(now_ts - o["t1"], 0) / half))
        if len(errs) < min_errs:                           # 비교할 대회가 모자라면 곡선 방식만의 오차(더 보수적)를 씀
            errs = sh_errs
            ws = [1.0] * len(errs)
        peers = sum(1 for o in train if 1 / SCALE_BAND <= _at(o["rows"], o["t0"] + f * (o["t1"] - o["t0"])) / now <= SCALE_BAND)
        out[eid] = {"total": _round_total(pred, max(now, info["total"] or 0), 3 if f >= NEAR_END_F else 2),
                    **({"few": True} if peers < 3 else {}),     # 규모 3배 이내 지난 대회가 3개 미만 → 화면에 '표본 부족'(큰 대회 자료로 계산한 값, 2026-12-17)
                    "err": max(1, round(_wquantile(errs, ws, 0.75) * 100)), "f": round(f, 2)}
    return out


def forecast_before_end(history, events, e):
    """끝난 대회 e의 '마감 전 예상'을 지금 종료 시각(ends_at) 기준으로 계산한다: 종료 전 마지막 기록까지만 보고 그 시점에서 forecast_final을 부름(최종 인원은 안 씀, 기록·카드를 바꾸지 않음).
    crawl.py(종료 시각이 바뀐 대회)와 tools/backfill_forecast.py(값이 없는 대회)가 같이 씀. 반환: {total, err, f, at, end, few?}, 종료 전 기록이 2점 미만이면 None."""
    eid, end = str(e["id"]), e["ends_at"]
    rows = [r for r in history["events"].get(eid) or [] if r[0] < end]
    if len([r for r in expand(rows) if r[1]]) < 2:
        return None
    at = rows[-1][0]
    evs = [dict(x, status="active", total=None, updated_at=None) if str(x["id"]) == eid else x for x in events]
    fc = forecast_final(dict(history, events=dict(history["events"], **{eid: rows})), evs, now_ts=at + 1).get(eid)
    return dict(fc, at=at, end=end) if fc else None
