#!/usr/bin/env python3
"""가짜 디스코드 글 만들기(2026-12-16): 지금 카드 하나를 복사해 값만 바꾼 --feed 파일을 만든다(tools/mock_crawl.py --feed 용).
쓰는 법: 아래 예 · 통과 기준: --feed에 넣을 파일이 생김

언제: 새 규칙·고치는 표를 '디스코드에서 이런 글이 오면?'으로 시험할 때. 예전엔 세션마다 손으로 짰음
      (12/13 Bugatti 5%→1%: 5% 글이 계속 와도 1%로 바뀌는지 / 12/12 007S: 종료가 밀린 새 id 글이 오면 합쳐지는지).
사용(한 줄씩):
  python3 tools/make_feed.py Bugatti --total 2000 > /tmp/feed.json            # 참가자만 바꿈(순위는 % 비율로 다시 계산)
  python3 tools/make_feed.py Bugatti --pct 1:5 > /tmp/feed.json               # 1% 줄을 5%로 되돌린 글(tier_overrides 시험)
  python3 tools/make_feed.py 007S --ends "2026-12-20 18:00" --new-id > /tmp/feed.json   # 종료가 밀려 id가 바뀐 글(자동 합침 시험)
  python3 tools/make_feed.py Weekly --total 3000 --ends "2026-12-22 09:00" --new-id --hours 1 > /tmp/feed.json  # 새 회차(0부터)
  python3 tools/mock_crawl.py --feed /tmp/feed.json
옵션: --total N 참가자 · --pct A:B A% 줄을 B%로(순위도 다시) · --ends "YYYY-MM-DD HH:MM"(KST) 종료 · --new-id 종료 시각으로 id 새로 만듦(디스코드 방식)
      · --hours H 갱신 시각 = 지금+H시간(기본 1, 모의 실행 시각보다 뒤여야 새 점) · --all 진행 중 다른 카드도 같이 넣음(기본: 그 카드만)
이름이 여러 카드에 맞으면 진행 중·최근 것 하나. 결과는 표준 출력(JSON), 설명은 표준 오류로.
"""
import argparse, copy, json, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KST = timezone(timedelta(hours=9))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("key", help="이름 일부 또는 id")
    ap.add_argument("--total", type=int)
    ap.add_argument("--pct", action="append", default=[], help="A:B (A%% 줄을 B%%로)")
    ap.add_argument("--ends")
    ap.add_argument("--new-id", action="store_true")
    ap.add_argument("--hours", type=float, default=1)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    events = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))["events"]
    k = a.key.lower()
    hits = [e for e in events if e.get("src") == "discord" and (str(e["id"]) == a.key or k in (e.get("name_en") or "").lower() or k in (e.get("name_ko") or "").lower())]
    if not hits:
        sys.exit(f"'{a.key}'에 맞는 디스코드 카드 없음")
    hits.sort(key=lambda e: (e.get("status") == "active", e.get("updated_at") or ""), reverse=True)
    e = copy.deepcopy(hits[0])
    for x in ("forecast", "merged_into", "dup_of"):
        e.pop(x, None)
    old_total = e.get("total") or 1
    if a.total:
        e["total"] = a.total
        for t in e.get("tiers") or []:
            t["rank"] = a.total if t["pct"] == 100 else int(a.total * t["pct"] // 100)
    for spec in a.pct:
        f, t = (float(x) for x in spec.split(":"))
        f, t = (int(v) if v.is_integer() else v for v in (f, t))
        for row in e.get("tiers") or []:
            if row["pct"] == f:
                row["pct"], row["rank"] = t, int(e["total"] * t // 100)
        e["tiers"].sort(key=lambda r: r["pct"])
    if a.ends:
        e["ends_at"] = int(datetime.strptime(a.ends, "%Y-%m-%d %H:%M").replace(tzinfo=KST).timestamp())
    if a.new_id:
        e["id"] = e["ends_at"] * 1000 + e["id"] % 1000            # 디스코드 id = 종료시각×1000 + 제목 해시 3자리
    e["status"] = "active"
    e["updated_at"] = datetime.fromtimestamp(time.time() + a.hours * 3600, tz=timezone.utc).isoformat()
    feed = [e]
    if a.all:
        feed += [copy.deepcopy(x) for x in events if x.get("src") == "discord" and x.get("status") == "active" and x["id"] != hits[0]["id"]]
    print(f"카드 {hits[0]['id']} ({e.get('name_en')}) → id {e['id']}, 참가자 {old_total:,} → {e['total']:,}, "
          f"종료 {datetime.fromtimestamp(e['ends_at'], KST):%m/%d %H:%M} KST, 구간 {[t['pct'] for t in e['tiers']]}, 글 {len(feed)}개", file=sys.stderr)
    json.dump(feed, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
