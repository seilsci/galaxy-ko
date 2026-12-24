#!/usr/bin/env python3
"""git 기록(매시간 커밋된 docs/data.json)에서 docs/history.json 을 처음 만든다. 한 번만 실행하면 된다.
언제: 기록 파일을 잃었거나 처음 만들 때 한 번 · 쓰는 법: python3 tools/backfill_history.py · 통과 기준: docs/history.json이 생기고 더한 점 수를 찍음

사용: python tools/backfill_history.py   (저장소가 얕은 클론이면 먼저 git fetch --unshallow 또는 --depth=2000)
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from history import add_snapshot, save_history  # noqa: E402


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True, encoding="utf-8")


def blobs(shas):
    """커밋마다 docs/data.json 내용을 git 한 번(cat-file --batch)으로 받음. 없으면 None."""
    req = "".join(f"{sha}:docs/data.json\n" for sha, _ in shas).encode()
    out = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch"], input=req, capture_output=True, check=True).stdout
    res, i = [], 0
    for _ in shas:
        j = out.index(b"\n", i)
        head = out[i:j].split()
        if len(head) < 3 or head[1] != b"blob":   # "… missing" 등
            res.append(None)
            i = j + 1
            continue
        n = int(head[2])
        res.append(out[j + 1:j + 1 + n].decode("utf-8"))
        i = j + 1 + n + 1
    return res


# 옛 커밋의 data.json을 차례로 읽어 기록에 없는 점을 채움
def main():
    shas = git("log", "--reverse", "--format=%H %ct", "--", "docs/data.json").split("\n")
    shas = [s.split() for s in shas if s.strip()]
    history = {"v": 1, "events": {}}
    added = 0
    for (sha, ct), text in zip(shas, blobs(shas)):
        try:
            data = json.loads(text) if text is not None else None
        except json.JSONDecodeError:
            continue
        if data is None:
            continue
        for ev in data.get("events", []):
            if add_snapshot(history, ev, fallback_ts=int(ct)):
                added += 1
    save_history(history)
    pts = sum(len(v) for v in history["events"].values())
    print(f"커밋 {len(shas)}개 → 대회 {len(history['events'])}개, 기록 {pts}점 저장")


if __name__ == "__main__":
    main()
