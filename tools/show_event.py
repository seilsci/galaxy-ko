#!/usr/bin/env python3
"""대회 하나 들여다보기(2026-12-16): 카드 값과 시간대별 기록 점을 KST 표로 찍는다.
쓰는 법: python3 tools/show_event.py <id 또는 이름> [--last 40] [--site] · 통과 기준: 그 대회의 카드 값과 기록 표가 나옴

언제: 사용자가 "이 대회 숫자가 이상해", "그래프가 튀어", "카드가 둘이야", "종료 시각이 달라" 할 때 먼저.
      bad_points.json(지울 점)·end_overrides.json(종료 시각)·event_aliases.json(합치기)에 넣을 id·ts를 찾을 때.
사용:
  python3 tools/show_event.py Bugatti          # 이름 일부(한국어·영어, 대소문자 무시) → 맞는 카드 모두
  python3 tools/show_event.py 1797238800774    # id
  python3 tools/show_event.py Bugatti --last 20  # 기록 점은 마지막 20개만(기본 40)
  python3 tools/show_event.py Bugatti --site   # 저장소 대신 배포된 사이트의 data.json·history.json으로(seilsci.github.io 허용 필요)
표의 ts(epoch초)를 그대로 bad_points.json의 "ts"에 쓰면 됨. 증가 배수가 큰 점에 ⚠.
"""
import argparse
import json
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://seilsci.github.io/galaxy-ko/"
KST = timezone(timedelta(hours=9))
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from history import expand  # noqa: E402


def load(name, site):
    if site:
        try:
            with urllib.request.urlopen(SITE + name, timeout=30) as r:
                return json.load(r)
        except OSError as e:   # URLError 포함
            sys.exit(f"사이트 자료 받기 실패({SITE + name}): {e}\n→ 이 환경 네트워크가 seilsci.github.io를 막았으면 --site 없이 저장소 자료로 보세요")
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def kst(ts):
    return datetime.fromtimestamp(ts, KST).strftime("%m/%d %H:%M") if ts else "-"


def iso_kst(iso):
    return kst(int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())) if iso else "-"


# 대회 하나의 기록 점과 예상을 찍음
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("q", help="대회 id 또는 이름 일부")
    ap.add_argument("--last", type=int, default=40, help="기록 점을 마지막 몇 개만 볼지(기본 40)")
    ap.add_argument("--site", action="store_true", help="배포된 사이트 자료로 보기")
    a = ap.parse_args()

    data, hist = load("data.json", a.site), load("history.json", a.site)
    cards = data.get("events", []) + data.get("merged", [])
    q = a.q.lower()
    hit = [e for e in cards if str(e["id"]) == a.q or any(q in str(e.get(k) or "").lower() for k in ("name_ko", "name_en", "name_zh"))]
    if not hit:
        sys.exit(f"'{a.q}'에 맞는 카드 없음")
    fixes = {n: json.loads((ROOT / n).read_text(encoding="utf-8")) for n in
             ("bad_points.json", "end_overrides.json", "event_aliases.json", "tier_overrides.json")}
    for e in sorted(hit, key=lambda x: x.get("ends_at") or 0):
        eid = e["id"]
        tags = [n for n, rows in fixes.items() if any(eid in (r.get("id"), r.get("from"), r.get("to")) for r in rows)]
        print(f"\n■ {e.get('name_ko')} ({e.get('name_en') or e.get('name_zh') or ''})")
        print(f"  id {eid} · {e.get('src', '원본')} · {e.get('status')} · 종료 {kst(e.get('ends_at'))} KST · 갱신 {iso_kst(e.get('updated_at'))} KST")
        print(f"  참가자 {e.get('total'):,}명 · " + ", ".join(f"{t['pct']}% {t['rank']:,}위" for t in e.get("tiers") or []))
        if e.get("forecast"):
            f = e["forecast"]
            print(f"  예상 마감 {f['total']:,}명 (±{f['err']}%, 진행률 {f['f']:.0%})")
        for k in ("dup_of", "merged_into"):
            if e.get(k):
                print(f"  {k}: {e[k]}")
        if tags:
            print("  고치는 표에 있음:", ", ".join(tags))
        rows = expand(hist["events"].get(str(eid)) or [])
        if not rows:
            print("  기록 없음" + (f" (dup_of {e['dup_of']} 쪽에 합쳐짐)" if e.get("dup_of") else ""))
            continue
        print(f"  기록 {len(rows)}점 (마지막 {min(a.last, len(rows))}개)")
        print("  | KST | ts | 참가자 | 배수 | 순위(" + "/".join(f"{p}%" for p in rows[-1][3]) + ") |")
        start = max(0, len(rows) - a.last)
        for i in range(start, len(rows)):
            ts, total, ranks, _ = rows[i]
            prev = rows[i - 1][1] if i else 0
            mul = total / prev if prev else 0
            flag = " ⚠" if prev and (mul >= 1.5 or mul < 0.99) else ""
            print(f"  | {kst(ts)} | {ts} | {total:,} | {mul:.2f}{flag} | {'/'.join(f'{r:,}' for r in ranks)} |")


if __name__ == "__main__":
    main()
