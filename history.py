"""대회별 순위 컷 변화(시간대별 기록)를 docs/history.json 에 쌓고, 튀는 값 정리·내림 기준 맞춤·마감 인원 예측도 한다.

형식: {"v": 1, "events": {"<대회 id>": [[시각(초, UTC epoch), 참가자 수, [순위...], [상위 %...]], ...]}, "pending"?: {...}, "trusted"?: {...}}
- 순위·% 배열의 길이는 같고, 값이 이전 기록과 달라졌을 때만 새로 추가한다(변화 없는 시간은 그래프에서 직선으로 이어짐).
- 상위 % 배열이 이전 기록과 같으면 넷째 칸을 생략해서(점 = 세 칸) 용량을 줄인다.
- pending(다음 기록을 보고 판단하려고 보류한 점)·trusted(진짜로 확인된 마지막 시각)는 clean_monotone이 쓴다.

구역: 읽고 쓰기 → 점과 줄(add_point·rows_of·put_rows) → 합치고 지우고 고치기 → 튀는 값 → 내림 기준 → 마감 예측.
기록을 고치는 함수는 모두 rows_of로 펼쳐 메모리에서 고친 뒤 put_rows로 한 번에 다시 쓴다.
"""
import json
import math
import re
from bisect import bisect_right
from datetime import datetime, timezone
from pathlib import Path

HISTORY_PATH = Path(__file__).resolve().parent / "docs" / "history.json"


# ---------- 읽고 쓰기 ----------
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


# 자료 → 빈칸 없이 줄인 JSON 글(기록 파일들이 커서)
def packed(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


# 기록을 줄여서(빈칸 없이) 저장
def save_history(history, path=HISTORY_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(packed(history), encoding="utf-8")


# ---------- 시각 글 ↔ 초 ----------
# 시각 글을 초로(소수까지, 비었거나 틀리면 None)
def to_stamp(iso):
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() if iso else None
    except ValueError:
        return None


# 시각 글을 초로(소수는 버림, 비었거나 틀리면 None)
def to_epoch(iso):
    t = to_stamp(iso)
    return None if t is None else int(t)


# 초를 시각 글(UTC)로
def to_iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


# ---------- 점과 줄 ----------
def last_pcts(points):
    """기록을 거꾸로 보면서 가장 최근에 적힌 상위 % 배열을 찾는다."""
    for p in reversed(points):
        if len(p) > 3 and p[3]:
            return p[3]
    return None


def add_point(points, ts, total, ranks, pcts):
    """기록 points에 한 시점을 더한다. 새로 추가했거나 같은 시각의 마지막 점을 고쳤으면 True(값이 그대로거나 시각이 거꾸로 가면 안 넣고 False)."""
    before = last_pcts(points)
    if points:
        last = points[-1]
        if (last[2] == ranks and before == pcts and (last[1] or 0) == total) or ts < last[0]:
            return False
        if ts == last[0]:
            last[1], last[2] = total, ranks
            if before != pcts:
                last[3:] = [pcts]
            return True
    points.append([ts, total, ranks] + ([pcts] if before != pcts else []))
    return True


def add_snapshot(history, event, fallback_ts=None):
    """대회 한 개의 현재 값(카드나 디스코드의 시점 하나)을 기록에 더한다. 새로 추가했거나 같은 시각의 마지막 점을 고쳤으면 True."""
    tiers = event.get("tiers") or []
    ts = to_epoch(event.get("updated_at")) or fallback_ts
    if not tiers or ts is None:
        return False
    points = history["events"].setdefault(str(event["id"]), [])
    return add_point(points, ts, event.get("total") or 0, [t["rank"] for t in tiers], [t["pct"] for t in tiers])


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


# 대회 하나의 기록을 펼친 줄(expand 꼴)로. 기록이 없으면 []
def rows_of(history, eid):
    return expand(history["events"].get(str(eid)) or [])


# 펼친 줄(시각 차례)로 대회 하나의 기록을 다시 씀
def put_rows(history, eid, rows):
    points = history["events"][str(eid)] = []
    for ts, total, ranks, pcts in rows:
        if ranks:
            add_point(points, ts, total or 0, ranks, pcts)


# 순위·% 배열 → 카드의 구간 줄 [{pct, rank}…]
def to_tiers(ranks, pcts):
    return [{"pct": p, "rank": r} for p, r in zip(pcts, ranks)]


# ---------- 합치고 지우고 고치기 ----------
def merge_histories(history, from_id, to_id):
    """같은 이벤트의 두 출처 기록을 시간 순서로 하나로 합쳐 to_id 아래에 둔다(매번 새로 계산해도 결과가 같음)."""
    if not history["events"].get(str(from_id)):
        return False
    rows = {r[0]: r for r in rows_of(history, from_id) + rows_of(history, to_id)}      # 같은 시각이면 대상(to_id) 값을 씀
    put_rows(history, to_id, [rows[ts] for ts in sorted(rows)])
    return True


def drop_points(history, event_id, bad_ts):
    """잘못 들어온 튀는 값(시각이 bad_ts 중 하나인 점)을 기록에서 지운다. 매번 해도 결과가 같다. 지웠으면 True."""
    rows = rows_of(history, event_id)
    keep = [r for r in rows if r[0] not in bad_ts]
    if len(keep) == len(rows):
        return False
    put_rows(history, event_id, keep)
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
        rows = {r[0]: r for r in rows_of(history, eid)}
        cur = dict(rows)
        for ts, v in changes.items():
            if v is None:
                cur.pop(ts, None)
            else:
                tiers = sorted(v["tiers"], key=lambda t: t["pct"])
                cur[ts] = (ts, v.get("total") or 0, [t["rank"] for t in tiers], [t["pct"] for t in tiers])
        if cur != rows:
            put_rows(history, eid, [cur[ts] for ts in sorted(cur)])
            touched.add(eid)
    return touched


# ---------- 튀는 값 ----------
UP_SPIKE = 3          # 직전 정상 값의 몇 배 이상이면 위로 튀는 값 후보로 볼지
SLOPE_TOL = 15        # 최근 정상 구간의 시간당 증가량(기울기)의 몇 배 넘게 가파르면 후보로 볼지 (지금 기록의 정상 최대는 crawl 로그 [튀는 값 점검]에 나옴)
SLOPE_MIN_JUMP = 1.3  # 기울기 검사는 직전 값보다 1.3배 이상 늘었을 때만(평평한 구간의 작은 변화는 무시)
SLOPE_MIN_N = 6       # 기울기 검사에 필요한 정상 점 수(그보다 초기엔 검사 안 함)
SPIKE_SKIP = 3        # 초기 점(앞 3개)은 위로 튀는지 안 봄(처음엔 몇 배씩 느는 게 정상)


# 두 줄 (시각, 참가자 수…) 사이의 기울기(초당 증가)
def slope(a, b):
    return (b[1] - a[1]) / max(b[0] - a[0], 1)


def recent_slope(rows):
    """요즘의 보통 기울기: 마지막 네 구간 중 늘어난 구간들의 가운데 값. 늘어난 구간이 없으면 None."""
    near = rows[-(SLOPE_MIN_N - 1):]
    ups = sorted(x for x in map(slope, near, near[1:]) if x > 0)
    return ups[len(ups) // 2] if ups else None


def longest_rising(rows):
    """참가자 수가 줄지 않는 가장 긴 줄 묶음(시간 차례). 길이마다 끝값이 가장 작은 묶음을 기억해 두고(tails) 맨 끝에서 거꾸로 되짚음."""
    tails, ends, prev = [], [], []
    for i, r in enumerate(rows):
        pos = bisect_right(tails, r[1])
        tails[pos:pos + 1], ends[pos:pos + 1] = [r[1]], [i]
        prev.append(ends[pos - 1] if pos else None)
    out, i = [], ends[-1] if ends else None
    while i is not None:
        out.append(rows[i])
        i = prev[i]
    return out[::-1]


def fallen(rows):
    """시간이 지나는데 참가자 수가 줄어든 가짜 점의 시각들: 줄지 않는 가장 긴 묶음에서 1% 넘게 벗어난 점(몇 명 차이의 흔들림은 그대로 둠)."""
    seen = [r for r in rows if (r[1] or 0) > 0]
    good = longest_rising(seen)
    out, fine = set(), {g[0] for g in good}
    for ts, n in ((r[0], r[1]) for r in seen if r[0] not in fine):
        before = max((g[1] for g in good if g[0] < ts), default=n)
        after = min((g[1] for g in good if g[0] > ts), default=n)
        if n < before * 0.99 or n > after * 1.01:
            out.add(ts)
    return out


# 한 줄에서 튀는지 볼 값들 {"total": 참가자 수, %: 순위…}
def values(row):
    return {"total": row[1] or 0, **dict(zip(row[3], row[2]))}


def jumps(prev, cur, at, n, kept):
    """직전 정상 값(prev)보다 너무 뛴 값들 [(무엇, 다음 기록이 이 값 이상이면 이어진 것으로 보는 기준)]. at = 지금 시각, n = 몇 번째 점인지, kept = 지금까지의 정상 줄."""
    out = [(k, v / 2) for k, v in cur.items() if prev.get(k, 0) > 0 and v >= UP_SPIKE * prev[k]]      # 참가자 수나 어느 순위든 3배 이상
    usual = recent_slope(kept) if n >= SLOPE_MIN_N and len(kept) >= SLOPE_MIN_N - 1 else None
    v, pv = cur["total"], prev["total"]
    if usual and pv > 0 and v >= SLOPE_MIN_JUMP * pv and slope(kept[-1], (at, v)) > SLOPE_TOL * usual:      # 최근 구간들보다 너무 가파름
        out.append(("total", pv + (v - pv) / 2))
    return out


def spiked(history, eid, rows):
    """위로 튄 가짜 점의 시각들. 초기 점과 이미 진짜로 확인된(trusted) 점은 안 봄.
    다음 기록도 비슷하게 높으면 진짜 변화로 보고 그 시각을 trusted에 적어 둠. 가장 최근 점은 진짜일 수 있어 다음 기록이 올 때까지 pending에 보류."""
    trusted = history.get("trusted", {}).get(eid, 0)
    out, prev, kept = set(), None, []                          # prev = 직전 정상 값들, kept = 지금까지의 정상 줄
    for n, (r, nxt) in enumerate(zip(rows, rows[1:] + [None])):
        at, cur = r[0], values(r)
        for k, floor in jumps(prev, cur, at, n, kept) if n >= SPIKE_SKIP and at > trusted else ():
            if nxt and values(nxt).get(k, 0) >= floor:
                trusted = history.setdefault("trusted", {})[eid] = at
                continue
            out.add(at)
            if not nxt:
                history.setdefault("pending", {})[eid] = list(r)
            break
        if at not in out:
            prev = cur
            if r[1]:
                kept.append(r)
    return out


def with_pending(history, eid):
    """대회 하나의 줄에 지난번에 "다음 기록을 보고 판단"하려고 보류한 점을 다시 끼워 넣는다 → (줄, 끼워 넣었나)"""
    rows, pend = rows_of(history, eid), history.get("pending", {}).pop(eid, None)
    if not pend or any(r[0] == pend[0] for r in rows):
        return rows, False
    return sorted(rows + [tuple(pend)], key=lambda r: r[0]), True


def clean_monotone(history, protect=None):
    """가짜 점(튀는 값)을 지운다. 매번 해도 결과가 같다.

    1) 시간이 지나는데 참가자 수가 줄어드는 점(fallen)
    2) 위로 튀는 점(spiked): 직전 정상 값의 UP_SPIKE배 이상이거나 기울기가 SLOPE_TOL배 넘게 가파른데 다음 기록이 이어지지 않으면
    protect: {대회 id: {시각...}} — 사람이 직접 넣거나 고친 점은 지우지 않음
    반환: 점을 지운 대회 id 목록
    """
    fixed = []
    for eid in list(history["events"]):
        rows, back = with_pending(history, eid)
        drop = fallen(rows)
        drop |= spiked(history, eid, [r for r in rows if r[0] not in drop])
        drop -= set((protect or {}).get(eid, ()))
        if drop or back:
            put_rows(history, eid, [r for r in rows if r[0] not in drop])
        if drop:
            fixed.append(eid)
    if not history.get("pending"):
        history.pop("pending", None)
    return fixed


def spike_margins(history):
    """정상으로 남은 기록에서 '위로 튄 정도'의 최대치를 잰다(기준에 얼마나 가까운지 보는 로그용, 기록은 바꾸지 않음).

    반환: {"jump": (최대 증가 배수, 대회 id) — 초기 점 제외, "slope": (최대 기울기 배수, 대회 id) — 증가가 SLOPE_MIN_JUMP 이상인 구간만}
    """
    best = {"jump": (1.0, None), "slope": (0.0, None)}
    for eid, pts in history["events"].items():
        rows = [r for r in expand(pts) if (r[1] or 0) > 0]
        for i in range(SPIKE_SKIP, len(rows)):
            a, b = rows[i - 1], rows[i]
            got = {"jump": b[1] / a[1]}
            usual = recent_slope(rows[i - SLOPE_MIN_N + 1:i]) if i >= SLOPE_MIN_N and b[1] >= SLOPE_MIN_JUMP * a[1] else None
            if usual:
                got["slope"] = slope(a, b) / usual
            for k, x in got.items():
                if x > best[k][0]:
                    best[k] = (x, eid)
    return best


# ---------- 내림 기준 ----------
def floor_rank(total, pct, rank):
    """인게임 기준: 상위 pct%의 순위는 참가자 수 × pct/100 을 내림한 값. 반올림·올림으로 1 미만 차이 나는 값만 내림으로 맞춘다."""
    if not total or pct >= 100:
        return rank
    exact = total * pct / 100
    fl = int(exact + 1e-9)
    return fl if (fl != rank and abs(rank - exact) < 1) else rank


def floor_tiers(total, tiers):
    """tiers([{pct, rank}...])의 순위를 내림 기준으로 맞춘다(제자리 수정)."""
    for t in tiers or []:
        t["rank"] = floor_rank(total, t["pct"], t["rank"])


def normalize_ranks(history):
    """기록 전체의 순위를 내림 기준으로 맞춘다. 매번 해도 결과가 같다."""
    for eid in list(history["events"]):
        rows = rows_of(history, eid)
        new = [(ts, total, [floor_rank(total, p, r) for p, r in zip(pcts, ranks)], pcts) for ts, total, ranks, pcts in rows]
        if new != rows:
            put_rows(history, eid, new)


# ---------- 마감 예측 (설명 notes/03, 바꾸기 전·후 tools/forecast_backtest.py) ----------
# 곡선 = {"rows": [(시각, 참가자 수)…], "t0": 처음, "t1": 끝, "fin": 최종 인원}. 지난 대회는 여기에 id·keys(이름 열쇠)·src(출처)·cut(꼬리 자른 곡선)이 더 붙음(past_events)
# 모습 = 어느 진행률에서 본 대회: {"keys", "src", "now": 그때 인원, "f": 진행률, "ref": 기준 시각, "rate": 최근 속도, "rem": 남은 초}(지금 대회는 _situation, 지난 대회는 _case)
MIN_POINTS, MIN_DAYS = 25, 5   # 곡선을 배울 대회: 기록 25점·5일 이상
HALF_LIFE = 60 * 86400    # 오래된 대회일수록 가볍게(60일마다 무게 절반)
MIN_ERRS = 5              # 시간순 시험이 이보다 적으면 예측하지 않음(±도 이보다 적으면 곡선만의 오차로)
SKIP_FIRST = 4            # 시간순 시험에서 맨 앞 네 대회는 볼 지난 대회가 모자라 맞혀 보지 않음
RATE_WIN = 24 * 3600      # 최근 속도: 마지막 24시간(그 안에 점이 없으면 가장 가까운 앞 점부터)
TAIL_CUT = 0.001          # 막판 배수를 배울 때 최댓값의 99.9%에 닿은 뒤(끝난 뒤 평평한 꼬리)는 자름(2026-12-17)
SCALE_BAND = 3            # 막판 배수는 지금 인원의 1/3~3배 대회에서(3개 이상일 때, 없으면 전체). 시험: 막판 3.5→3.3%, 중반 그대로
SAME_SRC_F = 0.8          # 진행률이 이 이상이면 막판 배수를 같은 서버(글로벌=디스코드) 대회에서 배움(3개 이상일 때)
RATE_END_F, RATE_W_END = 0.85, 0.9   # 진행률 85%↑는 속도 쪽 90%(시험: 막판 75% 오차 3.8→3.5%, Bugatti 12:13 재현 4,392→4,303 vs 실제 약 4,286, 2026-12-17)
RATE_W = 0.75             # 곡선 예측과 '최근 속도' 예측을 로그 눈금에서 섞을 때 속도 쪽 가중(2026-12-17 시간순 시험으로 정함)
NEAR_END_F = 0.9          # 진행률이 이 이상(마감 직전)이면 예상 마감을 유효숫자 3자리로(2026-12-17 사용자 "세 자리까지 보여줘")
FEW = 3                   # 규모가 맞는 지난 대회가 이보다 적으면 화면에 '표본 부족'(큰 대회 자료로 계산한 값, 2026-12-17)

# 같은 대회인데 이름이 서로 다르게 들어오는 경우의 별칭(정규화된 이름 → 대표 이름)
NAME_ALIASES = {"weeklycompetition": "주간경쟁", "周赛": "주간경쟁"}


def name_keys(e):
    """대회 이름 표(한글·영어·중국어)를 비교용으로 정규화한 집합. 숫자·공백·소괄호(전각 포함)·-·_는 지우고 소문자로, [Switch] 같은 대괄호 표시는 남긴다."""
    ks = set()
    for f in ("name_zh", "name_en", "name_ko"):
        v = e.get(f)
        if v:
            k = re.sub(r"[\d\s()（）\-_]+", "", v).lower()
            if k:
                ks.add(NAME_ALIASES.get(k, k))
    return frozenset(ks)


# 진행 중이고 종료 시각이 남은 카드인가(묶인 카드는 뺌)
def is_live(e, now):
    return bool(e.get("status") == "active" and e.get("ends_at") and e["ends_at"] > now and not e.get("dup_of"))


# 대회 하나의 기록에서 인원이 있는 점만 [(시각, 참가자 수)]
def _counts(history, eid):
    return [(r[0], r[1]) for r in rows_of(history, eid) if (r[1] or 0) > 0]


# [(시각, 참가자 수)…] → 곡선
def _curve(rows):
    return {"rows": rows, "t0": rows[0][0], "t1": rows[-1][0], "fin": rows[-1][1]}


# 끝난 뒤 같은 값이 이어지는 꼬리를 자른 기록(최댓값의 99.9%에 처음 닿은 때를 실제 종료로 봄). 중국 서버 기록은 종료 뒤에도 찍혀 막판 배수가 0 근처로 나왔음
def _cut_tail(rows):
    top = max(n for _, n in rows)
    return rows[:next(i for i, (_, n) in enumerate(rows) if n >= top * (1 - TAIL_CUT)) + 1]


def past_events(history, events):
    """끝난 대회에서 배울 것 → (곡선들, 최종 인원들 [(끝난 시각, 최종 인원, 이름 열쇠)]), 둘 다 먼저 끝난 것부터. 곡선은 기록이 25점·5일 이상인 대회만, 묶인 카드(dup_of)는 뺌."""
    curves, finals = [], []
    for e in events:
        if e.get("dup_of") or e.get("status") != "finished" or not (e.get("total") or 0) > 0:
            continue
        rows, keys = _counts(history, e["id"]), name_keys(e)
        end = rows[-1][0] if rows else e.get("ends_at") or to_stamp(e.get("updated_at"))
        if end:
            finals.append((end, e["total"], keys))
        if len(rows) >= MIN_POINTS and rows[-1][0] - rows[0][0] >= MIN_DAYS * 86400:
            curves.append(dict(_curve(rows), id=str(e["id"]), keys=keys, src=e.get("src"), cut=_curve(_cut_tail(rows))))
    return sorted(curves, key=lambda o: o["t1"]), sorted(finals, key=lambda x: x[0])


# 무게를 준 분위수(q=0.5면 가운데 값)
def _wquantile(vals, ws, q=0.5):
    tot, c = sum(ws), 0.0
    for v, w in sorted(zip(vals, ws)):
        c += w
        if c >= tot * q:
            return v


# 오래된 대회일수록 가벼운 무게(t = 그 대회가 끝난 시각)
def _age_weight(ref, t):
    return 0.5 ** (max(ref - t, 0) / HALF_LIFE)


# t 시각의 총인원(그때까지의 마지막 점)
def _at(rows, t):
    return rows[max(bisect_right(rows, t, key=lambda r: r[0]) - 1, 0)][1]


# 곡선 c의 진행률 f인 시각
def _time_at(c, f):
    return c["t0"] + f * (c["t1"] - c["t0"])


# 곡선 c의 진행률 f 때 인원
def _count_at(c, f):
    return _at(c["rows"], _time_at(c, f))


# 곡선 c가 같은 진행률에서 지금 인원의 1/3~3배였나(규모가 다르면 참가자 층이 달라 그래프도 다름, 사용자 2026-12-17)
def _same_size(c, s):
    return 1 / SCALE_BAND <= _count_at(c, s["f"]) / s["now"] <= SCALE_BAND


def _rate_at(rows, t):
    """t 시점까지 최근 24시간의 시간당 증가(초 단위). 구간이 1시간 미만이면 None."""
    prev = [r for r in rows if r[0] <= t - RATE_WIN]
    p = prev[-1] if prev else rows[0]
    dt = min(t, rows[-1][0]) - p[0] if t >= rows[0][0] else 0
    return (_at(rows, t) - p[1]) / dt if dt > 3600 else None


def _situation(e, rows, now_ts):
    """진행 중 대회의 지금 모습. 기록이 없으면 카드의 인원·시각으로, 시작(진행률 0)은 첫 기록과 카드의 시작 시각 중 이른 것. 알 수 없으면 None."""
    at, now = rows[-1] if rows else (to_stamp(e.get("updated_at")), e.get("total"))
    t0 = min((t for t in (rows[0][0] if rows else None, to_stamp(e.get("created_at"))) if t), default=None)
    if not at or not now or not t0 or e["ends_at"] <= t0:
        return None
    return {"keys": name_keys(e), "src": e.get("src"), "now": now, "f": min(max((at - t0) / (e["ends_at"] - t0), 0.0), 0.99), "ref": now_ts,
            "rate": _rate_at(rows, at) if len(rows) >= 2 else None, "rem": e["ends_at"] - at}


def _case(o, f, c=None):
    """지난 대회 o를 진행률 f였던 때로 되돌린 모습(시간순 시험용). c = 그때를 볼 곡선(없으면 o 그대로, forecast_backtest.py는 꼬리 자른 것)."""
    c = c or o
    t = _time_at(c, f)
    return {"keys": o["keys"], "src": o["src"], "now": _at(c["rows"], t), "f": f, "ref": c["t1"], "rate": _rate_at(c["rows"], t), "rem": c["t1"] - t}


def _shape_predict(pool, s):
    """곡선 방식 예측: 같은 이름 대회(곡선 있는 것)를 먼저, 모자라면 같은 진행률에서 현재 인원이 비슷한 대회로 채워 k개를 고른다."""
    if not pool:
        return None
    k = max(3, min(8, round(math.sqrt(len(pool)))))
    dist = lambda o: abs(math.log(_count_at(o, s["f"]) / s["now"]))
    same = sorted([o for o in pool if o["keys"] & s["keys"]], key=dist)[:k]
    rest = sorted([o for o in pool if o not in same], key=dist)[:max(k - len(same), 0)]
    near = same + rest
    ws = [_age_weight(s["ref"], o["t1"]) * (2.0 if o in same else 1.0) for o in near]
    return s["now"] / _wquantile([_count_at(o, s["f"]) / o["fin"] for o in near], ws)


def _rate_mult(c, f):
    """꼬리 자른 지난 곡선 c에서 진행률 f 이후 실제 증가 ÷ (그때 속도 × 남은 시간). 막판에 몰리면 1보다 큼. 속도를 못 구하면 None."""
    t = _time_at(c, f)
    r, rem = _rate_at(c["rows"], t), c["t1"] - t
    if not r or r <= 0 or rem <= 0:
        return None
    return (c["fin"] - _at(c["rows"], t)) / (r * rem)


def _end_mult(pool, s):
    """지금 대회에 쓸 막판 배수 = 지난 대회 배수들의 가운데 값(3개 미만이면 None). 비슷한 대회가 3개 이상이면 그것만으로 좁힘:
    규모 3배 이내(작은 대회 배수를 큰 대회에 쓰지 않음) → 마감 직전이면 같은 서버(글로벌 대회의 막판 급증이 더 큼. 초반은 글로벌 표본이 적어 전체)."""
    ok = [(o, m) for o, m in ((o, _rate_mult(o["cut"], s["f"])) for o in pool) if m is not None]
    near = [x for x in ok if _same_size(x[0]["cut"], s)]
    ok = near if len(near) >= 3 else ok
    kin = [x for x in ok if x[0]["src"] == s["src"]] if s["f"] >= SAME_SRC_F else []
    ok = kin if len(kin) >= 3 else ok
    return _wquantile([m for _, m in ok], [1.0] * len(ok)) if len(ok) >= 3 else None


def _curve_predict(pool, s):
    """곡선 예측에 그 대회 자신의 최근 속도 예측(지금 + 속도 × 남은 시간 × 막판 배수)을 섞는다.
    시간순 시험(2026-12-17, 진행률 10~97%)에서 곡선만 쓸 때보다 75% 지점 오차·최대 오차가 모두 줄어듦. 속도나 배수를 못 구하면 곡선만."""
    shape = _shape_predict(pool, s)
    mult = _end_mult(pool, s) if shape and s["rate"] and s["rate"] > 0 and s["rem"] > 0 else None
    if mult is None:
        return shape
    w = RATE_W_END if s["f"] >= RATE_END_F else RATE_W
    return math.exp((1 - w) * math.log(shape) + w * math.log(s["now"] + s["rate"] * s["rem"] * mult))


def _prior(finals, s):
    """같은 이름 지난 대회들(기준 시각보다 먼저 끝난 것)의 최종 인원 → (가운데 값, 로그 표준편차 추정). 이름이 같은 게 없으면 None."""
    peers = [(t, n) for t, n, keys in finals if keys & s["keys"] and t < s["ref"] and n > 0]
    if not peers:
        return None
    ws = [_age_weight(s["ref"], t) for t, _ in peers]
    logs = [math.log(n) for _, n in peers]
    med = _wquantile(logs, ws)
    mad = _wquantile([abs(x - med) for x in logs], ws)
    return math.exp(med), max(0.04, 1.4826 * mad) if len(peers) >= 3 else 0.35 if len(peers) == 1 else 0.2


def _combine(shape, sig_shape, prior):
    """곡선 예측과 같은 이름 최종 인원 기준값을 로그 눈금에서 섞는다(더 믿을 만한 쪽에 가중, 역분산). 기준값이 없으면 곡선 예측 그대로."""
    if not prior:
        return shape
    med, sig = prior
    w_s, w_p = 1 / sig_shape ** 2, 1 / sig ** 2
    return math.exp((w_s * math.log(shape) + w_p * math.log(med)) / (w_s + w_p))


# 예상 p가 그 대회의 최종 인원과 얼마나 틀렸나(비율)
def _miss(p, o):
    return abs(p - o["fin"]) / o["fin"]


def _shape_tries(train, f):
    """시간순 시험: 지난 대회마다 그보다 먼저 끝난 대회만 보고 진행률 f에서 곡선 방식으로 맞혀 본다 → [(그 대회, 그때 모습, 예상)]"""
    out = []
    for i, o in enumerate(train[SKIP_FIRST:], SKIP_FIRST):
        s = _case(o, f)
        p = _curve_predict(train[:i], s)
        if p:
            out.append((o, s, p))
    return out


def _error(tries, finals, s, sig):
    """표시할 ±(비율): 같은 이름 기준값까지 섞은 방식의 시간순 오차에서 75% 지점(요즘 대회일수록 무겁게).
    같은 이름 지난 대회가 있는 대회끼리 / 없는 대회끼리만 비교한다(이름 정보가 있는 쪽은 원래 더 잘 맞아서 섞으면 ±가 낙관적이 됨). 비교할 대회가 모자라면 곡선 방식만의 오차(더 보수적)."""
    named = bool(_prior(finals, s))
    pairs = [(o, p, _prior(finals, c)) for o, c, p in tries]
    errs = [(_miss(_combine(p, sig, prior), o), _age_weight(s["ref"], o["t1"])) for o, p, prior in pairs if bool(prior) == named]
    if len(errs) < MIN_ERRS:
        errs = [(_miss(p, o), 1.0) for o, _, p in tries]
    return _wquantile([x for x, _ in errs], [w for _, w in errs], 0.75)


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


def _forecast_one(e, rows, train, finals, now_ts):
    """진행 중 대회 하나의 예상(forecast_final의 값 하나). 자료가 모자라면 None."""
    s = _situation(e, rows, now_ts)
    tries = _shape_tries(train, s["f"]) if s else []
    if len(tries) < MIN_ERRS:
        return None
    sig = max(0.03, sorted(_miss(p, o) for o, _, p in tries)[int(len(tries) * 0.75)] / 1.15)      # 섞을 때의 곡선 쪽 불확실성
    pred = _combine(_curve_predict(train, s), sig, _prior(finals, s))
    few = sum(1 for o in train if _same_size(o, s)) < FEW
    return {"total": _round_total(pred, max(s["now"], e.get("total") or 0), 3 if s["f"] >= NEAR_END_F else 2), **({"few": True} if few else {}),
            "err": max(1, round(_error(tries, finals, s, sig) * 100)), "f": round(s["f"], 2)}


def forecast_final(history, events, now_ts):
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
    train, finals = past_events(history, events)
    got = {str(e["id"]): _forecast_one(e, _counts(history, e["id"]), train, finals, now_ts) for e in events if is_live(e, now_ts)}
    return {eid: fc for eid, fc in got.items() if fc}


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
