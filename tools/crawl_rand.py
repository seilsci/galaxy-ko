#!/usr/bin/env python3
"""순위 컷 코드를 크게 고친 뒤 옛 코드와 새 코드를 무작위 가짜 세상에서 견준다: 카드·기록·예상·화면용 파일·로그가 글자까지 같은지(네트워크·키 없이, 임시 폴더에서).
쓰는 법: python3 -B tools/crawl_rand.py <옛 폴더> [몇 가지=600] [첫 씨앗=0] · 통과 기준: 끝 줄 "모두 같음"(뜻한 변경이면 그 차이뿐)

언제: 2026-12-26 crawl.py·history.py 함수 나누기. 늘 도는 시험(crawl_test.py)은 손으로 고른 경우만 보므로, 구조를 바꿀 때 못 떠올린 경우까지 보려고(600가지 20초쯤, 훅은 안 돌림).
옛 폴더 만들기: mkdir -p /tmp/old && git archive origin/main | tar x -C /tmp/old
보는 법: 씨앗 하나 = 세상 하나(지난 대회와 기록·진행 중 글·고치는 표·원본 사이트 줄) + 시간을 흘려 가며 1~5번 실행(사이사이 화면에서 고침). 다르면 씨앗과 다른 파일·로그 줄을 찍음 → 그 세상만 다시: … <옛 폴더> 1 <씨앗>
"""
import io
import json
import math
import multiprocessing
import os
import random
import shutil
import sys
from itertools import zip_longest
from pathlib import Path

HOUR, DAY = 3600, 86400
NAMES = ["Alpha Cup", "Weekly Race 1", "Weekly Race 2", "Beta (B)", "Gamma", "[Switch] Alpha Cup", "LEGO", "Solo", "Weekly Competition"]
ZH = {"Alpha Cup": "阿尔法", "Gamma": "伽马 2", "Solo": "周赛 11"}      # 원본 사이트에 있는 같은 대회 이름
PCTS = [(10, 20, 50), (1, 5, 25, 50, 75), (0.5, 10, 50, 100), (5, 10, 20, 50), (10,)]
T = None                                                             # 시험 틀 crawl_test — 견줄 폴더를 정한 뒤에 부름(ready)


# ---------- 무작위 자료 (R = 씨앗으로 만든 무작위) ----------
def grow(R, fin, a, b, n):
    """a~b 시각 사이에 fin명까지 느는 점 [(시각, 인원)] n개쯤. 가끔 튀거나 줄거나 그대로거나 0"""
    bend, end, out = R.uniform(0.3, 1.6), R.uniform(0, 0.4), []
    for t in sorted({round(a + (b - a) * x) for x in [0.0] * (R.random() < 0.7) + [R.random() for _ in range(n)]}):
        f, x = (t - a) / max(b - a, 1), R.random()
        v = max(0, round(fin * ((1 - end) * f ** bend + end * f ** 9)) + R.choice([0, 0, 1, 3, 30]))
        if x < 0.10:
            v = round(v * R.choice([2, 2.9, 3, 3.01, 5, 20, 1.3, 1.31, 1.5] if x < 0.05 else [0.2, 0.5, 0.9, 0.98, 0.989, 0.991, 0.999]))
        elif x < 0.13 and out:
            v = out[-1][1]
        out.append((t, 0 if 0.13 <= x < 0.14 else v))
    return out


# 구간 줄 [{pct, rank}…]. odd: 0 내림, 1 올림, 2 올림에 가끔 비례하지 않는 값
def tiers(R, n, pcts, odd=0):
    return [{"pct": p, "rank": (math.ceil if odd else int)(n * p / 100) + (R.choice([0, 0, 0, 7]) if odd > 1 else 0)} for p in pcts]


def past_card(R, i):
    """끝난 대회 하나 → (카드, 기록 점들). 가끔 끝난 뒤에도 찍힌 꼬리·빈 인원·바뀐 % 구간이 섞임"""
    name, end = R.choice(NAMES), T.FIX - round(R.uniform(0.5, 150) * DAY)
    rows = grow(R, round(10 ** R.uniform(1.5, 5.7)), end - round(R.uniform(4, 15) * DAY), end, R.choice([1, 2, 10, 24, 25, 30, 40, 60, 60]))
    if R.random() < 0.4:
        rows += [(rows[-1][0] + (k + 1) * HOUR, rows[-1][1]) for k in range(R.randint(1, 8))]
    if R.random() < 0.7:
        rows = list(zip([t for t, _ in rows], sorted(n for _, n in rows)))
    pcts, odd, last = R.choice(PCTS) + (100,) * (R.random() < 0.8), R.choice([0, 0, 1, 2]), rows[-1]
    card = {"id": i, "name_ko": name, "name_zh": R.choice([name, ZH.get(name, name)]), "status": "finished", "total": last[1] if R.random() < 0.95 else None,
            "created_at": T.EPOCH(rows[0][0]) if R.random() < 0.9 else None, "updated_at": T.EPOCH(last[0] + R.choice([0, 0.25])), "tiers": tiers(R, last[1], pcts, odd)}
    if R.random() < 0.7:
        card.update(src="discord", name_en=name, ends_at=end)
    points, before = [], None
    for t, n in rows:
        now = pcts if R.random() < 0.97 else R.choice(PCTS)
        points.append([t, n, [x["rank"] for x in tiers(R, n, now, odd)]] + [list(now)] * (now != before))
        before = now
    return card, points if R.random() < 0.9 else []


def live_posts(R):
    """진행 중 대회 하나 → (그 대회의 [(이름, 종료 시각)], 글 [(시각, 이름, 인원, 종료 시각, 구간, 인원 줄이 빠졌나)]). 가끔 도중에 종료 시각이 밀리고(id가 바뀜) 숫자가 이어지거나 뚝 떨어짐"""
    name, a, pcts = R.choice(NAMES), T.FIX - round(R.uniform(0, 9) * DAY), R.choice(PCTS)
    b = (T.FIX + round(R.uniform(-1, 9) * DAY)) // DAY * DAY + R.choice([0, 9 * HOUR, 5 * HOUR + 60])
    b = b if b > a + HOUR else a + 2 * DAY
    moved, drop = R.uniform(a, b) if R.random() < 0.4 else math.inf, R.random() < 0.3
    late = b + R.choice([DAY, 3 * DAY, 7 * DAY, 7 * DAY + 60, 9 * DAY, -3 * HOUR])
    rows = grow(R, round(10 ** R.uniform(1.2, 5.6)), a, b, R.choice([1, 3, 6, 15, 40]))
    posts = [(t, name, round(n * 0.1) if t > moved and drop else n, late if t > moved else b, pcts, R.random() < 0.03) for t, n in rows]
    return [(name, b), (name, late)] if moved < b else [(name, b)], posts


def supa_rows(R):
    """원본 사이트가 주는 줄 몇 개(인원이 0·없음인 것, 100% 구간이 없는 것도)"""
    out = []
    for k in range(R.choice([0, 0, 2, 5])):
        t, n = T.FIX - round(R.uniform(0, 12) * DAY), round(10 ** R.uniform(1, 5))
        out.append({"id": 60 + k, "event_name": R.choice(["阿尔法", "伽马 2", "周赛 11", "其他"]), "status": R.choice(["active", "finished"]), "total_participants": R.choice([n, n, 0, None]),
                    "created_at": T.EPOCH(t - 5 * DAY + 0.5), "updated_at": T.EPOCH(t + R.choice([0, 0.123456])), "tier_ranks": {f"{p}%": int(n * p / 100) for p in R.choice(PCTS) + (100,) * (R.random() < 0.7)}})
    return out


def tables(R, pick, when):
    """사람이 고치는 표들 {파일 이름: 내용}(표마다 있을 때도 없을 때도). pick() = 아무 대회 id, when(id) = 그 대회의 기록·글 시각 하나"""
    maybe = {"glossary": (0.5, lambda: {"Weekly": "주간", "Alpha Cup": "알파컵", "伽马": "감마"}),
             "bad_points": (0.5, lambda: [{"id": i, "ts": when(i)} for i in [pick() for _ in range(R.randint(1, 3))]]),
             "tier_overrides": (0.5, lambda: [{"id": pick(), "from_pct": R.choice([10, 20, 5, 1]), "to_pct": R.choice([1, 15, 0.7, 50])} for _ in range(R.randint(1, 3))]),
             "end_overrides": (0.5, lambda: [{"id": pick(), "ends_at": T.FIX + round(R.uniform(-3, 5) * DAY)} for _ in range(R.randint(1, 2))]),
             "event_aliases": (0.4, lambda: [{"from": pick(), "to": pick(), **({"stale_total": R.choice([10, 1000, 30000])} if R.random() < 0.5 else {})}]),
             "same_events": (0.5, lambda: [{"global": n, "zh": z} for n, z in ZH.items()]), "finished_events": (0.3, lambda: ["周赛 11", "伽马 2"])}
    return {name: make() for name, (chance, make) in maybe.items() if R.random() < chance}


def edit(R, num, pick, when):
    """화면(?w=7)에서 고친 것 하나: 점 고치기·지우기, 대회 정보, 되돌리기"""
    def value():
        n = round(10 ** R.uniform(1, 5))
        return {"total": n, "tiers": tiers(R, n, R.choice(PCTS))}
    i, op = pick(), R.choice(["set", "del", "event", "revert"])
    more = {"set": lambda: {"ts": when(i) + R.choice([0, 0, 77]), "prev": R.choice([None, value()]), "to": value()}, "del": lambda: {"ts": when(i), "prev": value()},
            "event": lambda: {"prev": {"ends_at": T.FIX}, "to": R.choice([{"ends_at": T.FIX + R.randint(-2, 6) * DAY}, {"name_ko": "고친 이름"}])}, "revert": lambda: {"of": R.randint(1, num)}}
    return {"n": num, "op": op, "id": i, **more[op]()}


# 글 하나를 디스코드가 주는 꼴로(순위는 올림·내림·반올림이 섞임)
def message(R, p):
    t, name, n, end, pcts, odd = p
    lines = [f"TOP {q}% → Rank {R.choice([math.ceil, int, round])(n * q / 100):,}" for q in pcts] + [f"Players: {n:,}"] * (not odd) + [f"Ends <t:{end}:R>"]
    return {"id": "1", "timestamp": T.EPOCH(t), "edited_timestamp": None, "content": "", "embeds": [{"title": name, "description": "\n".join(lines)}]}


# ---------- 세상 하나를 만들어 돌리기 ----------
def make_world(R):
    """→ (빈 폴더에 지난 자료와 표를 넣은 World, 시각 차례의 글들, 원본 사이트 줄, pick, when)"""
    w, past = T.World(), [past_card(R, 5000 + k) for k in range(R.choice([0, 3, 7, 16, 24, 40]))]
    hist = {str(card["id"]): points for card, points in past if points}
    if past:
        w.put("docs/data", {"latest_update": None, "events": [card for card, _ in past]})
        w.put("docs/history", {"v": 1, "events": hist})
    live = [live_posts(R) for _ in range(R.randint(1, 7))]
    posts = sorted((p for _, ps in live for p in ps), key=lambda p: p[0])
    ids = [T.discord_id(*c) for cards, _ in live for c in cards] + [card["id"] for card, _ in past]
    pick = lambda: R.choice(ids)
    when = lambda i: R.choice([p[0] for p in hist.get(str(i), [])] or [p[0] for p in posts if T.discord_id(p[1], p[3]) == i] or [1])
    for name, v in tables(R, pick, when).items():
        w.put(name, v)
    return w, posts, supa_rows(R), pick, when


def one(seed):
    """씨앗 하나 → 실행마다 (끝난 까닭, {파일: 글}, 로그 줄들)"""
    R = random.Random(seed)
    (w, posts, supa, pick, when), log, out = make_world(R), [], []
    at = T.FIX - round(R.uniform(0, 6) * DAY)
    for _ in range(R.randint(1, 5)):
        w.posts[:0] = [message(R, p) for p in reversed([p for p in posts if p[0] <= at])]      # 채널처럼 새 글이 먼저
        posts = [p for p in posts if p[0] > at]
        if R.random() < 0.1:
            del w.posts[R.randint(5, 60):]                          # 오래된 글이 채널에서 밀려남
        if R.random() < 0.35:
            log += [edit(R, len(log) + 1 + k, pick, when) for k in range(R.randint(1, 3))]
            w.put("edits", {"v": 1, "log": log})
        text = io.StringIO()
        why = T.crawl_in(w.dir, at, supa if R.random() < 0.9 else 503, list(w.posts), text)
        out.append((why, T.files(w.dir), text.getvalue().splitlines()))
        at += R.choice([60, HOUR, 6 * HOUR, DAY, 3 * DAY, 3 * DAY])
    shutil.rmtree(w.dir, ignore_errors=True)
    return out


# ---------- 견주기 ----------
# 일꾼 프로세스가 견줄 폴더의 코드를 부르게 함(mock_crawl.py가 CRAWL_ROOT를 봄)
def ready(folder):
    global T
    os.environ["CRAWL_ROOT"] = str(folder)
    import crawl_test
    T = crawl_test


def differs(a, b):
    """실행 한 번의 결과 둘이 다른 곳들. 둘 다 같은 까닭으로 멈췄으면 까닭과 파일만 봄(멈추기 전 로그를 찍는 자리는 달라도 됨)"""
    out = [f"끝난 까닭: {a[0] or '끝까지'} → {b[0] or '끝까지'}"] * (a[0] != b[0]) + [f"파일 {n}" for n in sorted({*a[1], *b[1]}) if a[1].get(n) != b[1].get(n)]
    return out + ([] if a[0] else [f"로그: {x} → {y}" for x, y in zip_longest(a[2], b[2]) if x != y][:3])


# 같은 씨앗을 옛 폴더와 이 저장소에서 돌려 견주고 끝 줄에 결과
def main():
    old, count, first = (sys.argv[1:] + ["", "600", "0"][len(sys.argv) - 1:])[:3]
    if not (Path(old) / "crawl.py").is_file() or not old:
        sys.exit("쓰는 법: python3 -B tools/crawl_rand.py <옛 폴더> [몇 가지=600] [첫 씨앗=0]")
    seeds, runs, stops, bad = range(int(first), int(first) + int(count)), 0, 0, []
    fork = multiprocessing.get_context("fork")
    with fork.Pool(2, ready, (Path(old).resolve(),)) as before, fork.Pool(2, ready, (Path(__file__).resolve().parent.parent,)) as after:
        for seed, a, b in zip(seeds, before.imap(one, seeds, 8), after.imap(one, seeds, 8)):
            gaps = [f"{k + 1}번째 실행 — " + " · ".join(d) for k, d in enumerate(map(differs, a, b)) if d]
            runs, stops, bad = runs + len(a), stops + sum(1 for r in a if r[0]), bad + [seed] * bool(gaps)
            if gaps and len(bad) <= 5:
                print(f"✖ 씨앗 {seed}: {gaps[0]}")
    print(f"세상 {len(seeds)}가지 · 실행 {runs}번(옛 코드가 멈춘 것 {stops}번) · " + (f"다른 세상 {len(bad)}가지" if bad else "모두 같음"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
