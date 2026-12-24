#!/usr/bin/env python3
"""crawl.py 시험: 원본 사이트(Supabase)·디스코드의 답을 가짜로 바꿔 받기부터 저장까지 끝까지 돌려 본다(네트워크·키 없이, 임시 폴더에서).
쓰는 법: python3 tools/crawl_test.py [규칙|결과|장애] [--save] · 통과 기준: ✖ 없이 끝, 종료 코드 0

언제: crawl.py·history.py·discord_source.py를 고친 뒤 push 전에(push 때 훅이 돌림, 2026-12-22 사용자 "구글이나 외부 사이트가 응답하지 않을 때").
보는 것:
  1) 출처 장애(지금 저장소 자료로): 한쪽이 안 돼도(연결 끊김·시간 넘김·키 거절·오류 쪽·모양이 다른 답) 다른 쪽 값은 들어가는지, 지난 대회가 하나도 안 사라지는지, 둘 다 안 되거나 저장된 자료가 깨졌으면 덮어쓰지 않고 멈추는지
  2) 규칙(빈 자료에서 시간을 흘려 가며): 튀는 값 보류·줄어드는 값 버림·종료 시각 밀림 합침과 해제·끝난 대회·화면에서 고친 값과 되돌리기·내림 순위
  3) 결과: 가짜 대회 묶음(고정한 시각·고정한 표)으로 여러 번 돌린 카드·기록·예측·로그가 저장해 둔 것(crawl_test.json)과 같은지 — 속도나 구조를 고칠 때 결과가 바뀌지 않았는지
사용: python3 tools/crawl_test.py [장애|규칙|결과]   → 마지막 줄 "모두 통과"면 통과(약 3초), 아니면 이유를 찍고 종료 코드 1. 저장소의 실제 카드가 어떻게 바뀌는지는 mock_crawl.py.
      python3 tools/crawl_test.py --save          → 결과가 달라지는 게 맞을 때 crawl_test.json을 새로 씀(다른 곳을 눈으로 보고 같은 커밋에)
"""
import contextlib
import io
import json
import multiprocessing
import os
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mock_crawl import ROOT, point_to, prepare   # noqa: E402
from discord_source import event_id as discord_id   # noqa: E402

NOW = int(time.time())
OLD = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
LIVE = next(e for e in OLD["events"] if e.get("src") == "discord" and e["status"] == "active" and e["ends_at"] > NOW + 7200)   # 진행 중 카드 하나에 새 값이 온 것으로
ISO = datetime.fromtimestamp(NOW - 60, tz=timezone.utc).isoformat()
KEYS = {"SUPABASE_ANON_KEY": "eyJh.eyJi.가짜", "DISCORD_BOT_TOKEN": "가짜", "DISCORD_CHANNEL_ID": "1"}


# 가짜 디스코드 카드 하나
def card(name, total, end, ts=ISO, **over):
    lines = [f"TOP {p}% → Rank {int(total * p / 100):,}" for p in (10, 20, 50)]
    return dict({"id": str(NOW), "timestamp": ts, "edited_timestamp": None, "content": "",
                 "embeds": [{"title": name, "description": "\n".join(lines) + f"\nPlayers: {total:,}\nEnds <t:{end}:R> (<t:{end}:F>)"}]}, **over)


UP = LIVE["total"] + 11
CARDS = [card(LIVE["name_en"], UP, LIVE["ends_at"]), card("Fake New Cup", 1234, NOW + 5 * 86400)]
ROW = {"id": 990001, "event_name": "가짜 원본 대회", "status": "active", "total_participants": 777, "created_at": ISO, "updated_at": ISO, "tier_ranks": {"10%": 77, "100%": 777}}


class Answer(io.BytesIO):
    pass


def reply(v):
    """가짜 답: 예외면 던지고, 숫자면 그 HTTP 오류, 글자면 그대로, 그 밖은 JSON."""
    if isinstance(v, BaseException):
        raise v
    if isinstance(v, int):
        raise urllib.error.HTTPError("https://x", v, "가짜 오류", {}, io.BytesIO(b"{}"))
    return Answer(v.encode() if isinstance(v, str) else json.dumps(v).encode())


def crawl_in(work, now, supa, disco, log=None):
    """폴더 work에서 crawl.main()을 한 번(찍는 글은 log에). → 끝난 까닭('' = 끝까지)"""
    if isinstance(disco, list):                       # 채널처럼 새 글이 먼저, 번호는 새 글이 큼
        disco = [dict(m, id=str(10 ** 6 - i)) if "id" in m else m for i, m in enumerate(disco)]

    def urlopen(req, timeout=None):
        url, head = req.full_url, {k.lower(): v for k, v in req.header_items()}
        ask = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
        page = lambda rows, at, n: rows[at:at + n] if isinstance(rows, list) else rows
        if "discord.com" in url:
            at = next((i + 1 for i, m in enumerate(disco) if m.get("id") == ask["before"]), len(disco)) if "before" in ask else 0
            return reply(page(disco, at, int(ask["limit"])))
        if "supabase.co" in url:
            key = head.get("apikey", "")
            if key.count(".") == 2 and head.get("authorization") != "Bearer " + key or isinstance(supa, dict) and "key" in supa and supa["key"] != key:
                return reply(401)
            return reply(page(supa["rows"] if isinstance(supa, dict) and "key" in supa else supa, int(ask["offset"]), int(ask["limit"])))
        if isinstance(supa, dict) and "site" in supa:      # 원본 사이트 화면(키 찾기)
            return reply(supa["site"].get(url.rsplit("/", 1)[1], 404))
        return reply("<html></html>")                      # 키 없음
    os.environ.pop("ANTHROPIC_API_KEY", None)
    os.environ.update(KEYS)
    urllib.request.urlopen, keep, log = urlopen, urllib.request.urlopen, log or io.StringIO()
    try:
        crawl = point_to(work, now)
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            crawl.main()
        return ""
    except SystemExit as e:
        return str(e.code)
    except Exception as e:
        return f"멈춤 {type(e).__name__}: {e}"
    finally:
        urllib.request.urlopen = keep


def files(work):
    return {p.name: p.read_text(encoding="utf-8") for p in list(work.glob("*.json")) + list((work / "docs").glob("*.json"))}


def run(supa, disco, spoil=None):
    """저장소 자료에서 한 번 → (끝난 까닭, 결과 data.json, 결과 history.json, 파일이 바뀌었는지). spoil(폴더) = 돌리기 전에 저장된 자료를 망가뜨림"""
    work = Path(tempfile.mkdtemp(prefix="gk_src_"))
    try:
        prepare(work)
        if spoil:
            spoil(work)
        before = files(work)
        why = crawl_in(work, NOW, supa, disco)
        after = files(work)
        load = lambda n: {} if why else json.loads(after[n])
        return why, load("data.json"), load("history.json"), before != after
    finally:
        shutil.rmtree(work, ignore_errors=True)


fails = []


def check(name, why, d, h, up=None, new=None, row=None):
    """끝까지 돌았고, 지난 대회·기록이 그대로 있고, 받은 쪽 값이 들어갔는지."""
    bad = []
    if why:
        bad.append(why)
    else:
        by = {e["id"]: e for e in d["events"] + d.get("merged", [])}
        lost = [e["name_ko"] for e in OLD["events"] + OLD.get("merged", []) if e["id"] not in by]
        if lost:
            bad.append(f"사라진 대회 {len(lost)}개")
        if len(h["events"]) < len(json.loads((ROOT / "docs" / "history.json").read_text(encoding="utf-8"))["events"]):
            bad.append("사라진 기록")
        got = (by.get(LIVE["id"], {}).get("total") == UP, any(e.get("name_en") == "Fake New Cup" and e["total"] == 1234 for e in d["events"]), 990001 in by)
        low = [e["name_ko"] for e in d["events"] if "forecast" in e and not e["forecast"]["total"] >= (e["total"] or 0)]
        if low:
            bad.append("예상 마감이 지금 인원보다 작음: " + ", ".join(low))
        for want, ok, label in zip((up, new, row), got, ("진행 중 카드의 새 값", "새 대회", "원본 사이트 대회")):
            if want is not None and want != ok:
                bad.append(f"{label}: {'안 들어감' if want else '들어가면 안 됨'}")
    say(name, bad)


# 걸음 하나의 결과를 ✔·✖로
def say(name, bad):
    print(("✖ " if bad else "✔ ") + name + (" — " + " · ".join(map(str, bad)) if bad else ""))
    if bad:
        fails.append(name)


# ---------- 2) 규칙: 빈 자료에서 시간을 흘려 가며 ----------
T0 = NOW - NOW % 3600 - 30 * 86400


class World:
    """빈 자료 폴더. 글(posts)은 채널처럼 쌓이고, at(시각)마다 crawl을 한 번 돌려 결과를 읽는다."""

    def __init__(self, **tables):
        self.dir, self.posts, self.bad = Path(tempfile.mkdtemp(prefix="gk_rule_")), [], []
        (self.dir / "docs").mkdir()
        for name, v in tables.items():
            self.put(name, v)

    def put(self, name, v):
        (self.dir / f"{name}.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")

    def post(self, h, name, total, end_h, **over):
        self.posts.insert(0, card(name, total, T0 + end_h * 3600, ts=datetime.fromtimestamp(T0 + h * 3600, tz=timezone.utc).isoformat(), **over))
        return self

    def at(self, h, supa=()):
        why = crawl_in(self.dir, T0 + h * 3600 + 60, list(supa), self.posts)
        if why:
            self.bad.append(why)
        f = files(self.dir)
        self.f, self.d, self.h = f, json.loads(f.get("data.json", '{"events":[]}')), json.loads(f.get("history.json", '{"events":{}}'))
        return self

    def cards(self):
        return sorted([(e["name_ko"], e["status"], e["total"]) for e in self.d["events"] if not e.get("dup_of")])

    def totals(self, name):
        i = next((e["id"] for e in self.d["events"] if e["name_ko"] == name), None)
        return [p[1] for p in self.h["events"].get(str(i), [])]

    def eq(self, got, want, label):
        if got != want:
            self.bad.append(f"{label}: {got} (이어야 할 값 {want})")

    def done(self, name):
        shutil.rmtree(self.dir, ignore_errors=True)
        say("규칙: " + name, self.bad)


def rules():
    w = World()
    for k in range(6):
        w.post(k, "Cup", 1000 + 100 * k, 200)
    w.post(6, "Cup", 9000, 200).at(6)
    w.eq(w.cards(), [("Cup", "active", 1500)], "튄 글이 막 왔을 때 카드"); w.eq(w.totals("Cup"), [1000, 1100, 1200, 1300, 1400, 1500], "기록"); w.eq(len(w.h.get("pending", {})), 1, "보류")
    one = w.f
    w.at(6); w.eq({k: v for k, v in w.f.items() if k != "forecast_last.json"} == {k: v for k, v in one.items() if k != "forecast_last.json"}, True, "같은 글로 한 번 더 돌려도 그대로")
    w.post(7, "Cup", 1600, 200).at(7); w.eq(w.totals("Cup"), [1000, 1100, 1200, 1300, 1400, 1500, 1600], "다음 글이 안 이어진 뒤 기록"); w.eq(w.h.get("pending"), None, "보류")
    w.done("한 번 튄 값은 보류했다가 버림")

    w = World()
    for k in range(6):
        w.post(k, "Cup", 1000 + 100 * k, 200)
    w.post(6, "Cup", 9000, 200).at(6).post(7, "Cup", 9100, 200).at(7)
    w.eq(w.totals("Cup"), [1000, 1100, 1200, 1300, 1400, 1500, 9000, 9100], "기록"); w.eq(w.cards(), [("Cup", "active", 9100)], "카드")
    w.done("튄 뒤에도 이어지면 진짜로 봄")

    w = World()
    for k, n in enumerate((1000, 1100, 1200, 600, 1300)):
        w.post(k, "Cup", n, 200)
    w.at(5); w.eq(w.totals("Cup"), [1000, 1100, 1200, 1300], "기록")
    w.post(6, "Cup", 700, 200).at(6); w.eq(w.cards(), [("Cup", "active", 1300)], "줄어든 글이 막 왔을 때 카드")
    w.done("사람 수가 줄어드는 값은 버림")

    w = World()
    w.post(0, "Cup", 4000, 48).post(5, "Cup", 5000, 48).at(5).post(8, "Cup", 5200, 72).at(8)
    w.eq(w.cards(), [("Cup", "active", 5200)], "종료 시각이 밀린 뒤 카드"); w.eq(w.totals("Cup"), [4000, 5000, 5200], "이어진 기록"); w.eq(len(w.d["merged"]), 1, "보관한 옛 카드")
    w.post(9, "Cup", 300, 72).at(9)
    if len(w.cards()) == 1:                              # 줄어든 값은 가짜로 버려지므로 합침이 풀리지 않는다(새 대회는 새 종료 시각으로 온다)
        w.eq(w.cards(), [("Cup", "active", 5200)], "줄어든 글 뒤 카드")
    w.done("종료 시각이 밀린 같은 대회는 한 카드로")

    w = World()
    w.post(0, "Cup", 4000, 48).post(5, "Cup", 5000, 48).at(5).post(49, "Cup", 120, 48 + 24).at(50)
    w.eq(w.cards(), [("Cup", "active", 120), ("Cup", "finished", 5000)], "카드")
    w.done("이름이 같아도 0부터 다시 시작하면 새 대회")

    w = World()
    w.post(0, "Cup", 1005, 10, embeds=[{"title": "Cup", "description": f"TOP 10% → Rank 101\nTOP 0.5% → Rank 5\nPlayers: 1,005\nEnds <t:{T0 + 36000}:R>"}]).at(1)
    w.eq(w.d["events"][0]["tiers"], [{"pct": 0.5, "rank": 5}, {"pct": 10, "rank": 100}, {"pct": 100, "rank": 1005}], "구간(내림, 100% 채움)")
    w.at(11); w.eq(w.cards(), [("Cup", "finished", 1005)], "끝난 뒤"); w.eq([len(json.loads(w.f["hist_live.json"])["events"]), len(json.loads(w.f["hist_old.json"])["events"])], [1, 0], "막 끝난 대회의 화면 기록 [매번, 과거]")
    w.posts.clear(); w.post(99, "Other", 10, 200).at(100); w.eq(w.cards(), [("Cup", "finished", 1005), ("Other", "active", 10)], "글이 채널에서 밀려난 뒤"); w.eq(len(json.loads(w.f["hist_old.json"])["events"]), 1, "3일 지난 대회는 과거 기록으로")
    w.done("끝난 대회·내림 순위·상위 100%")

    w = World()
    w.post(0, "Cup", 1000, 200).post(1, "Cup", 1100, 200).post(2, "Cup", 1200, 200).at(2)
    i, ts = w.d["events"][0]["id"], T0 + 2 * 3600
    v = lambda n: {"total": n, "tiers": [{"pct": 10, "rank": n // 10}, {"pct": 100, "rank": n}]}
    log = [{"n": 1, "op": "set", "id": i, "ts": ts, "prev": v(1200), "to": v(1250)}, {"n": 2, "op": "del", "id": i, "ts": T0 + 3600, "prev": v(1100)}, {"n": 3, "op": "event", "id": i, "prev": {"name_ko": "Cup"}, "to": {"name_ko": "고친 이름", "ends_at": T0 + 300 * 3600}}]
    w.put("edits", {"log": log}); w.at(3); w.eq(w.cards(), [("고친 이름", "active", 1250)], "고친 뒤 카드"); w.eq(w.totals("고친 이름"), [1000, 1250], "고친 뒤 기록"); w.eq(w.d["events"][0]["ends_at"], T0 + 300 * 3600, "종료 시각")
    w.put("edits", {"log": log + [{"n": 4, "op": "revert", "of": 1}, {"n": 5, "op": "revert", "of": 2}]}); w.at(4); w.eq(w.totals("고친 이름"), [1000, 1100, 1200], "되돌린 뒤 기록")
    w.put("edits", {"log": log + [{"n": 4, "op": "revert", "of": 1}, {"n": 5, "op": "revert", "of": 2}, {"n": 6, "op": "revert", "of": 4}]}); w.at(5); w.eq(w.totals("고친 이름"), [1000, 1100, 1250], "되돌림을 되돌린 뒤 기록")
    w.done("화면에서 고친 점·이름·종료 시각과 되돌리기")

    w = World(same_events=[{"global": "Cup", "zh": "가짜 중국 이름"}])
    row = {"id": 7, "event_name": "가짜 중국 이름", "status": "active", "total_participants": 900, "created_at": datetime.fromtimestamp(T0 - 3600, tz=timezone.utc).isoformat(), "updated_at": datetime.fromtimestamp(T0 + 1800, tz=timezone.utc).isoformat(), "tier_ranks": {"10%": 90, "100%": 900}}
    w.post(0, "Cup", 800, 200).post(1, "Cup", 1000, 200).at(1, [row]); w.eq(w.cards(), [("Cup", "active", 1000)], "두 출처의 같은 대회는 한 카드"); w.eq(w.totals("Cup"), [800, 900, 1000], "시간 순서로 합친 기록")
    w.done("두 출처의 같은 대회 묶기")


# ---------- 3) 결과: 고정한 가짜 대회 묶음 ----------
SNAP, FIX = Path(__file__).with_suffix(".json"), 1797735600      # 2026-12-20 12:00 KST
EPOCH = lambda ts: datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def curve(fin, f, bend):                                          # 진행률 f(0~1)의 참가자 수: 처음 빠르고 막판에 한 번 더 늚
    return max(3, round(fin * (0.88 * f ** bend + 0.12 * f ** 9)))


def tiers_of(n, pcts=(10, 20, 50, 100)):
    return [{"pct": p, "rank": max(1, int(n * p / 100))} for p in pcts]


def past():
    """끝난 대회 16개(같은 이름이 되풀이되는 것·다른 출처·짧은 것)와 그 기록 → data.json·history.json"""
    events, hist = [], {}
    for k in range(16):
        name, days = ("Alpha Cup", "Weekly Race", "Beta Cup", f"Solo {k}")[k % 4], 6 + k % 5
        fin, end, i = 2000 * (1 + k % 6) ** 2 + 37 * k, FIX - (8 + 7 * k) * 86400, 5000 + k
        pts = [(end - round(days * 86400 * (1 - j / 34)), curve(fin, (j + 0.5) / 34.5, 0.55 + 0.03 * (k % 7))) for j in range(35 if k != 9 else 12)]
        last = pts[-1][1]
        events.append(dict({"id": i, "name_ko": name, "name_en": name, "name_zh": name if k % 4 != 2 else "가짜 " + name, "status": "finished", "total": last, "created_at": EPOCH(pts[0][0]), "updated_at": EPOCH(pts[-1][0]), "tiers": tiers_of(last), "ends_at": end}, **({"src": "discord"} if k % 3 else {})))
        up = 1 if k == 4 else 0                                    # 하나는 순위가 올림으로 저장돼 있음(내림으로 고쳐져야 함)
        hist[str(i)] = [[t, n, [x["rank"] + (up if n * x["pct"] % 100 else 0) for x in tiers_of(n)]] + ([[10, 20, 50, 100]] if j == 0 else []) for j, (t, n) in enumerate(pts)]
        for t in events[-1]["tiers"]:
            t["rank"] += up if last * t["pct"] % 100 else 0
    return {"latest_update": events[0]["updated_at"], "events": events, "merged": []}, {"v": 1, "events": hist}


def make():
    """→ {걸음: 결과}. 걸음마다 새 글이 온 뒤 crawl 한 번."""
    w, H = World(), 3600
    data, hist = past()
    (w.dir / "docs" / "data.json").write_text(json.dumps(data), encoding="utf-8")
    (w.dir / "docs" / "history.json").write_text(json.dumps(hist), encoding="utf-8")
    end = lambda d, h=9: FIX - 12 * H + d * 86400 + h * H          # d일 뒤 한국 시각 h시
    eid = lambda name, e: discord_id(name, e)
    live = [("Alpha Cup", 40000, -3, 7), ("Weekly Race", 9000, -9, 1), ("Beta Cup", 30, -4, 5), ("New Name", 123456, -6, 0.6), ("Two Names", 700, -2, 6)]
    for name, v in {"glossary": {"컵": "컵", "Weekly": "주간", "周": "주간"}, "translation_cache": {"New Name": "새 이름", "没有": "없음"}, "finished_events": ["멈춘 대회"],
                    "same_events": [{"global": "Two Names", "zh": "두 이름"}, {"global": "없음", "zh": "두 이름"}], "tier_overrides": [{"id": eid("Shift Cup", end(1)), "from_pct": 20, "to_pct": 25}, {"id": 5003, "from_pct": 50, "to_pct": 40}, {"id": 5003, "from_pct": 1, "to_pct": 2}],
                    "event_aliases": [{"from": eid("Moved", end(3)), "to": eid("Moved", end(2)), "stale_total": 1000}], "end_overrides": [{"id": eid("Beta Cup", end(5)), "ends_at": end(4, 18)}],
                    "bad_points": [{"id": 5001, "ts": hist["events"]["5001"][5][0]}, {"id": 5001, "ts": 1}]}.items():
        w.put(name, v)
    def tell(name, n, at, e, **o):
        w.posts.insert(0, card(name, n, e, ts=EPOCH(at), **o))
    def news(a, b):                                               # 진행 중 대회마다 6시간에 한 번 글(a~b 시간 사이)
        for h in range(a, b, 6):
            for name, fin, d0, d1 in live:
                s, e, at = FIX + d0 * 86400, end(d1), FIX + h * H
                if s <= at < e:
                    tell(name, curve(fin, (at - s) / (e - s), 0.6), at, e)
    news(-216, 1)
    for h, n in enumerate((900, 910, 925, 930, 950, 955, 960, 1500, 1510)):      # 기울기가 갑자기 가파르지만 이어짐
        tell("Steep", n, FIX - (20 - h) * H, end(9))
    for h, n in enumerate((900, 910, 925, 930, 950, 955, 960, 1500, 965, 960, 700, 970)):   # 안 이어짐·조금 줄었다 늚·뚝 떨어짐
        tell("Bumpy", n, FIX - (20 - h) * H, end(9, 13))
    tell("Shift Cup", 5000, FIX - 30 * H, end(1)); tell("Shift Cup", 5400, FIX - 8 * H, end(1)); tell("Shift Cup", 5500, FIX - 2 * H, end(3, 18))
    tell("Moved", 1200, FIX - 9 * H, end(2)); tell("Moved", 1250, FIX - 3 * H, end(3)); tell("Near", 400, FIX - 9 * H, end(6)); tell("Near", 390, FIX - 70 * H, end(5))
    # 새 방식(Components V2) 글과 사람이 쓴 글
    tell("[Switch] 2 Cup", 640, FIX - H, end(8), embeds=[], components=[{"type": 17, "components": [{"content": " "}, {"content": "### **[Switch] 2 Cup**"}, {"accessory": {"content": "TOP 0.5% → Rank 3"}}, {"components": [{"content": f"TOP 1.5% → Rank 10\nPlayers: 640\nEnds <t:{end(8)}:R>"}, "글자"]}]}])
    tell("", 1, FIX - 2 * H, end(8), embeds=[], content="오늘 컷 몇 등이에요?")
    row = lambda i, zh, n, at, **o: dict({"id": i, "event_name": zh, "status": "active", "total_participants": n, "created_at": EPOCH(at - 9 * 86400), "updated_at": EPOCH(at), "tier_ranks": {"10%": n // 10, "50%": n // 2, "0.5%": 1.0, "이상": 1, "100%": n}}, **o)
    supa = [row(71, "두 이름", 300, FIX - 40 * H), row(72, "멈춘 대회", 50, FIX - 99 * H), row(73, "没有", 80, FIX - 50 * H), row(74, "周컵", 0, FIX - 51 * H, tier_ranks={"100%": 44}), row(75, "두 이름", 200, FIX - 900 * H), row(76, "100% 없음", 60, FIX - 52 * H, tier_ranks={"10%": 7}), row(77, "앞뒤가 바뀐 줄", 0, FIX - 53 * H, total_participants=None, tier_ranks={"100%": 9, "20%": 2, "3%": "하나"}, created_at=None)]
    out = {}
    def go(step, h):
        log = io.StringIO()
        why = crawl_in(w.dir, FIX + round(h * H), supa, w.posts, log)
        f = files(w.dir)
        d, hi, lv, od = (json.loads(f[n]) for n in ("data.json", "history.json", "hist_live.json", "hist_old.json"))
        flat = lambda e: {k: ([[t["pct"], t["rank"]] for t in v] if k == "tiers" else v) for k, v in e.items()}
        out[step] = {"끝난 까닭": why, "카드": {str(e["id"]): flat(e) for e in d["events"] if e["id"] < 5000 or e["id"] > 5015 or step == "처음"}, "차례": [e["id"] for e in d["events"]], "보관": [flat(e) for e in d["merged"]], "시각": d["latest_update"],
                     "기록": {k: v if len(v) < 15 or k == "5003" and step == "처음" else v[:2] + v[-3:] for k, v in hi["events"].items() if not ("5000" <= k <= "5015" and len(k) == 4) or k == "5003"}, "보류": [hi.get("pending"), hi.get("trusted")], "지난 기록": {k: [len(v), sum(p[1] for p in v), sum(map(sum, (p[2] for p in v)))] for k, v in hi["events"].items() if "5000" <= k <= "5015" and len(k) == 4},
                     "나눔": [sorted(lv["events"]), sorted(od["events"]), lv["v"], od["v"], lv["old"]], "예상": json.loads(f["forecast_last.json"]), "번역": json.loads(f["translation_cache.json"]), "로그": log.getvalue().splitlines()}
    go("처음", 0.1)
    go("새 글 없이 한 번 더", 0.2)
    news(6, 13); tell("Steep", 1530, FIX + 9 * H, end(9)); tell("Moved", 300, FIX + 9 * H, end(3)); tell("Shift Cup", 5600, FIX + 10 * H, end(3, 18)); supa.pop(0); supa[1].update(total_participants=90, tier_ranks={"10%": 9, "100%": 90})      # 같은 시각에 값만 바뀜
    go("반나절 뒤", 13)
    first = json.loads(files(w.dir)["data.json"])["events"]
    who = {e["name_ko"]: e["id"] for e in first}
    v = lambda n: {"total": n, "tiers": tiers_of(n)}
    w.put("edits", {"v": 1, "log": [{"n": 1, "at": 1, "op": "set", "id": who["Bumpy"], "ts": FIX - 13 * H, "prev": None, "to": v(1500)}, {"n": 2, "at": 2, "op": "event", "id": who["Near"], "prev": {"ends_at": None}, "to": {"ends_at": FIX + 14 * H, "name_ko": "가까운"}},
                                      {"n": 3, "at": 3, "op": "del", "id": who["Steep"], "ts": FIX - 20 * H, "prev": v(900)}, {"n": 4, "at": 4, "op": "set", "id": who["Steep"], "ts": FIX - 19 * H, "prev": v(910), "to": v(915)}, {"n": 5, "at": 5, "op": "revert", "of": 4, "id": who["Steep"]},
                                      {"n": 6, "at": 6, "op": "event", "id": 5000, "prev": {"ends_at": 1}, "to": {"ends_at": FIX + 90 * H}}, {"n": 7, "at": 7, "op": "event", "id": 5002, "prev": {"ends_at": 1}, "to": {"ends_at": FIX + 90 * H}}]})
    news(18, 25); tell("Shift Cup", 700, FIX + 20 * H, end(3, 18))
    go("하루 뒤: 화면에서 고친 것·숫자가 뚝 떨어진 것", 25)
    news(30, 97)
    go("나흘 뒤", 97)
    # 끝난 대회의 종료 시각을 고치면 마감 전 예상도 새 종료 시각으로 다시 셈하고(그 뒤 기록은 안 봄), 셈할 기록이 모자라면 안 보임. 그대로면 다시 셈하지 않음(2026-12-23, Duet PR #15)
    over = json.loads((w.dir / "end_overrides.json").read_text(encoding="utf-8"))
    w.put("end_overrides", over + [{"id": eid("Weekly Race", end(1)), "ends_at": end(1) - 33 * H}, {"id": eid("Moved", end(2)), "ends_at": FIX - 9 * H}, {"id": eid("Shift Cup", end(3, 18)), "ends_at": FIX - 5 * H}])   # 기록 시각과 똑같은 종료 시각 · 기록 1개 · 딱 2개
    go("끝난 대회의 종료 시각을 고침", 98)
    go("고친 뒤 한 번 더", 99)
    w.put("end_overrides", over)
    go("고친 것을 되돌림", 100)
    shutil.rmtree(w.dir, ignore_errors=True)
    return json.loads(json.dumps(out, ensure_ascii=False))


def diff(a, b, at=""):
    """다른 곳 [자리: 저장해 둔 값 → 지금 값]"""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in dict.fromkeys([*a, *b]) for x in diff(a.get(k, "(없음)"), b.get(k, "(없음)"), f"{at}/{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in diff(p, q, f"{at}[{i}]")]
    return [] if a == b and type(a) is type(b) else [f"{at}: {str(a)[:70]} → {str(b)[:70]}"]


# 저장해 둔 결과와 같은지(save면 새로 저장)
def same(save=False):
    got = make()
    if save:
        SNAP.write_text(json.dumps(got, ensure_ascii=False, indent=None, separators=(",", ":")).replace('},"', '},\n"') + "\n", encoding="utf-8")
        return print(f"저장해 둔 결과를 새로 씀: {SNAP.name}")
    want = json.loads(SNAP.read_text(encoding="utf-8")) if SNAP.exists() else {}
    for step in dict.fromkeys([*want, *got]):
        bad = diff(want.get(step, "(없음)"), got.get(step, "(없음)"))
        say("결과: " + step, bad[:6] + ([f"…모두 {len(bad)}곳(뜻한 변경이면 --save)"] if len(bad) > 6 else []))


def faults():
    """출처 장애 시험들 → 인자 없는 함수의 묶음(each가 나눠 돌림)"""
    jobs = []

    def goes(name, supa, disco, up, new, row, miss=lambda d: ""):   # 끝까지 돌고, 받은 쪽 값은 들어감
        def job():
            why, d, h, _ = run(supa, disco)
            check(name, why or miss(d), d, h, up, new, row)
        jobs.append(job)

    def stops(name, supa, disco, spoil=None):                       # 덮어쓰지 않고 까닭을 적고 멈춤
        def job():
            why, _, _, changed = run(supa, disco, spoil)
            say(name + " → 덮어쓰지 않고 까닭을 적고 멈춤", [] if why and not why.startswith("멈춤") and not changed else [("파일이 바뀜 " if changed else "") + (why or "끝까지 돌았음")])
        jobs.append(job)

    down = {"연결 끊김": urllib.error.URLError("가짜 끊김"), "시간 넘김": TimeoutError("가짜"), "키 거절": 401, "너무 잦음": 429, "서버 오류": 503, "오류 쪽(HTML)": "<html>오류</html>",
            "빈 글": "", "모양이 다른 답": {"message": "error"}, "빈 목록": []}
    goes("둘 다 됨", [ROW], CARDS, True, True, True)
    for k, v in down.items():
        goes(f"원본 사이트 {k} → 디스코드 값은 들어감", v, CARDS, True, True, False)
        goes(f"디스코드 {k} → 원본 사이트 값은 들어감", [ROW], v, False, False, True)
    new = "sb_publishable_" + "가".encode().hex() * 4
    old_key = KEYS["SUPABASE_ANON_KEY"]
    html = '<html><script type="module" src="/a.js"></script><script src="없는.js"></script></html>'
    for name, site, ok in [("화면에서 찾은 새 키로 다시 받음", {"": html, "a.js": f"x='{old_key}';y='{new}'"}, True), ("화면에도 같은 꺼진 키뿐이면 건너뜀", {"": html, "a.js": f"x='{old_key}'"}, False), ("화면도 안 열리면 건너뜀", {}, False)]:
        goes(f"원본 사이트가 키를 거절 → {name}", {"key": new, "rows": [ROW], "site": site}, CARDS, True, True, ok)
    many = [dict(ROW, id=980000 + i) for i in range(230)]
    goes("원본 사이트가 세 쪽 → 모두 받음", many, CARDS, True, True, False, lambda d: "" if len({e["id"] for e in d["events"]} & {r["id"] for r in many}) == 230 else "빠진 줄이 있음")
    goes("원본 사이트에 이상한 줄이 섞임 → 나머지는 들어감", [ROW, {"id": None}, {"id": 990002, "event_name": None, "tier_ranks": None, "total_participants": None, "updated_at": None}, {"id": 990003, "event_name": "이상한 줄", "tier_ranks": ["10%"], "total_participants": "백", "updated_at": "어제"}, "글자"], CARDS, True, True, True)
    odd = [{"id": "1"}, card("No Players", 100, NOW + 9000, embeds=[{"title": "No Players", "description": "TOP 10% → Rank 10"}]), card("", 100, NOW + 9000), card("날짜 없음", 50, NOW + 9000, ts=None), card("이상한 날짜", 50, NOW + 9000, ts="어제"),
           card("Bad Rank", 100, NOW + 9000, embeds=[{"title": "Bad Rank", "description": "TOP 10% → Rank ,\nPlayers: ,"}]), card("빈 상자", 1, NOW, embeds=None, content=None), card("Zero", 0, NOW + 9000)]
    goes("디스코드에 이상한 글이 섞임 → 나머지는 들어감", [], odd + CARDS, True, True, False)
    stops("둘 다 안 됨", down["연결 끊김"], down["시간 넘김"])
    for f in ("docs/data.json", "docs/history.json"):
        for t in ('{"events": [\n<<<<<<< HEAD', "", "[]"):
            stops(f"저장된 {f}이 깨짐", [ROW], CARDS, lambda w, f=f, t=t: (w / f).write_text(t, encoding="utf-8"))
    return jobs


# ---------- 돌리기 ----------
JOBS = []


# 묶음 하나를 돌려 나온 글과 실패를 돌려줌(여럿을 동시에 돌리려고)
def one(i):
    fails.clear()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        JOBS[i]()
    return out.getvalue(), list(fails)


def each(jobs):
    """서로 독립인 시험들을 프로세스 넷에 나눠 돌리고(fork라 위의 자료를 그대로 물려받음) 찍은 글과 실패를 차례대로 모음"""
    JOBS[:] = jobs
    with multiprocessing.get_context("fork").Pool(4) as pool:
        for text, bad in pool.imap(one, range(len(jobs))):
            print(text, end="", flush=True)
            fails.extend(bad)


# 고른 묶음을 동시에 돌리고 끝 줄에 결과
def main():
    if "--save" in sys.argv:
        return same(True)
    parts = [a for a in sys.argv[1:] if not a.startswith("-")] or ["규칙", "결과", "장애"]
    if set(parts) - {"규칙", "결과", "장애"}:
        sys.exit("쓰는 법: python3 tools/crawl_test.py [규칙|결과|장애] [--save]")
    each([rules] * ("규칙" in parts) + [same] * ("결과" in parts) + (faults() if "장애" in parts else []))
    print(f"실패 {len(fails)}개" if fails else "모두 통과")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
