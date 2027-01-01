#!/usr/bin/env python3
"""crawl.py 모의 실행(2026-12-16): 네트워크·키 없이 crawl.py 전체 흐름을 임시 폴더에서 돌려 보고, 저장소 파일은 건드리지 않는다.
쓰는 법: python3 tools/mock_crawl.py [--feed 파일] · 통과 기준: 오류 없이 끝나고 바뀐 카드가 뜻한 대로

언제: crawl.py·history.py·고치는 표(bad_points·tier_overrides·end_overrides·edits·event_aliases·same_events.json)를 고친 뒤 push 전에.
하는 일:
  1) 저장소의 *.json·docs/data.json·docs/history.json을 임시 폴더로 복사, crawl.py의 경로를 모두 그쪽으로 돌림
  2) 원본 사이트는 '없음', 디스코드는 '지금 data.json의 진행 중 디스코드 카드'(또는 --feed 파일)를 받은 것으로 침
  3) 같은 입력으로 두 번 돌려 결과가 같은지(멱등) 확인, 저장소 data.json과 달라진 카드를 표로 보여 줌
사용:
  python3 tools/mock_crawl.py                        # 기본(지금 시각)
  python3 tools/mock_crawl.py --now "2026-12-17 18:00"  # 그 시각(KST)에 돌린 것처럼(마감·예측 확인)
  python3 tools/mock_crawl.py --feed /tmp/feed.json  # 디스코드에서 이 카드들을 받은 것처럼(새 글·튀는 값 시험)
  python3 tools/mock_crawl.py --keep /tmp/mock       # 결과 파일을 그 폴더에 남김(화면 시험에 쓰려면 docs/도 거기 있음)
--feed 파일 = 카드 목록 [{"id","name_ko","name_en","status","ends_at","total","updated_at","tiers":[{"pct","rank"}],"src":"discord"}, ...]
끝 줄이 "모의 실행 OK"면 통과. 실패하면 이유를 찍고 종료 코드 1.
"""
import argparse
import copy
import importlib
import json
import os
import shutil
import sys
import tempfile
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(os.environ.get("CRAWL_ROOT") or Path(__file__).resolve().parent.parent)      # CRAWL_ROOT = 견줄 옛 폴더(crawl_rand.py가 정함), 보통은 이 저장소
KST = timezone(timedelta(hours=9))
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True


def no_net(*a, **k):
    raise RuntimeError("모의 실행: 네트워크 사용 금지")


def point_to(work, now):
    """crawl.py를 새로 불러 읽고 쓰는 곳을 모두 임시 폴더 work로, 시각을 now로 바꿔 돌려준다(source_test.py도 씀)."""
    import crawl
    import history
    crawl = importlib.reload(crawl)
    for name in ("SAME_PATH", "FINISHED_PATH", "BAD_PATH", "TIER_FIX_PATH", "END_PATH", "ALIAS_PATH",
                 "EDITS_PATH", "GLOSSARY_PATH", "CACHE_PATH", "FC_LAST_PATH"):
        setattr(crawl, name, work / getattr(crawl, name).name)
    crawl.OUT_PATH = work / "docs" / "data.json"
    crawl.WEB_OLD = work / "docs" / "hist_old.json"
    crawl.WEB_LIVE = work / "docs" / "hist_live.json"
    hpath = work / "docs" / "history.json"
    crawl.load_history = lambda: history.load_history(hpath)
    crawl.save_history = lambda h: history.save_history(h, hpath)
    crawl.time = type("T", (), {"time": staticmethod(lambda: now)})
    return crawl


def run_once(work, now, feed):
    """임시 폴더 work 안에서 crawl.main()을 한 번 돌리고 data.json·history.json 내용을 돌려준다."""
    crawl = point_to(work, now)
    crawl.load_supabase_events = lambda g, c: (None, "모의 실행(원본 사이트 없음)")
    crawl.load_discord_events = lambda g, c, n, known=(): (copy.deepcopy(feed), "", copy.deepcopy(feed))
    crawl.main()
    return (json.loads((work / "docs" / "data.json").read_text(encoding="utf-8")),
            json.loads((work / "docs" / "history.json").read_text(encoding="utf-8")))


# 시험 폴더에 지금 자료를 복사
def prepare(dst):
    (dst / "docs").mkdir(parents=True)
    for p in ROOT.glob("*.json"):
        shutil.copy(p, dst / p.name)
    for n in ("data.json", "history.json", "hist_old.json", "hist_live.json"):
        if (ROOT / "docs" / n).exists():
            shutil.copy(ROOT / "docs" / n, dst / "docs" / n)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--now", help='KST 시각 "YYYY-MM-DD HH:MM" (기본: 지금)')
    ap.add_argument("--feed", help="디스코드에서 받은 것으로 칠 카드 목록 JSON 파일")
    ap.add_argument("--keep", help="결과 폴더를 남길 곳(비어 있거나 없는 폴더)")
    a = ap.parse_args()

    for k in ("SUPABASE_ANON_KEY", "ANTHROPIC_API_KEY", "DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID"):
        os.environ.pop(k, None)
    urllib.request.urlopen = no_net
    now = int(datetime.strptime(a.now, "%Y-%m-%d %H:%M").replace(tzinfo=KST).timestamp()) if a.now \
        else int(datetime.now(timezone.utc).timestamp())
    base = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
    if a.feed:
        feed = json.loads(Path(a.feed).read_text(encoding="utf-8"))
    else:
        feed = [copy.deepcopy(e) for e in base["events"] if e.get("src") == "discord" and e.get("status") == "active"]
        for e in feed:
            e.pop("forecast", None)

    tmp = Path(tempfile.mkdtemp(prefix="gk_mock_"))
    try:
        w1, w2 = tmp / "a", tmp / "b"
        prepare(w1)
        print(f"== 모의 실행 1 ({datetime.fromtimestamp(now, KST):%Y-%m-%d %H:%M} KST, 받은 카드 {len(feed)}개) ==")
        d1, h1 = run_once(w1, now, feed)
        shutil.copytree(w1, w2)                       # 1번 결과에서 같은 입력으로 한 번 더 → 같아야 함
        print("== 모의 실행 2 (같은 입력 다시) ==")
        d2, h2 = run_once(w2, now, feed)
        ok = True
        if d1 != d2 or h1 != h2:
            ok = False
            print("✗ 두 번 실행 결과가 다름(멱등 아님)")

        old = {e["id"]: e for e in base["events"]}
        rows = []
        for e in d1["events"]:
            o = old.get(e["id"])
            f_new = (e.get("forecast") or e.get("forecast_last") or {}).get("total")      # 끝난 대회는 마감 전 예상
            f_old = ((o or {}).get("forecast") or (o or {}).get("forecast_last") or {}).get("total")
            if o is None or o.get("total") != e.get("total") or o.get("status") != e.get("status") or f_new != f_old:
                rows.append((e.get("name_ko", "")[:28], (o or {}).get("status", "새 카드"), e.get("status"),
                             (o or {}).get("total"), e.get("total"), f_old, f_new))
        gone = [o.get("name_ko") for i, o in old.items() if i not in {e["id"] for e in d1["events"]}]
        pts_old = json.loads((ROOT / "docs" / "history.json").read_text(encoding="utf-8"))["events"]
        pts_diff = sum(1 for k in set(pts_old) | set(h1["events"]) if pts_old.get(k) != h1["events"].get(k))
        print(f"\n카드 {len(base['events'])} → {len(d1['events'])}개 · 합친 옛 카드 {len(d1.get('merged') or [])}개 · 기록이 바뀐 대회 {pts_diff}개")
        if rows:
            print("| 대회 | 상태 전 → 후 | 인원 전 → 후 | 예상 마감 전 → 후 |")
            for n, s0, s1, t0, t1, f0, f1 in rows[:30]:
                print(f"| {n} | {s0} → {s1} | {t0} → {t1} | {f0} → {f1} |")
        else:
            print("저장소 data.json과 다른 카드 없음")
        if gone:
            print("사라진 카드:", ", ".join(map(str, gone)))
        if a.keep:
            shutil.copytree(w1, a.keep, dirs_exist_ok=True)
            for p in (ROOT / "docs").iterdir():   # 화면 파일(index.html·아이콘)도 넣어 screen_test.js로 바로 열리게
                if p.is_file() and not (Path(a.keep) / "docs" / p.name).exists():
                    shutil.copy(p, Path(a.keep) / "docs" / p.name)
            print("결과 폴더:", a.keep)
        print("\n모의 실행 OK" if ok else "\n모의 실행 실패")
        sys.exit(0 if ok else 1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
