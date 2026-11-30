#!/usr/bin/env python3
"""狂野飙车传奇 순위 데이터를 가져와 한국어 이름을 붙여 docs/data.json 으로 저장한다.

기존 data.json에 있던 대회는 원본 서버에서 사라져도 지우지 않고 보존한다(병합).
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from history import add_snapshot, load_history, save_history

ROOT = Path(__file__).resolve().parent
API = "https://jflpzvmpjeeqfkvqppuq.supabase.co/rest/v1/leaderboards"
PAGE = 100
HAN = re.compile(r"[\u4e00-\u9fff]")
TIER_KEY = re.compile(r"^(\d+(?:\.\d+)?)%$")

GLOSSARY_PATH = ROOT / "glossary.json"
CACHE_PATH = ROOT / "translation_cache.json"
OUT_PATH = ROOT / "docs" / "data.json"


def load_json(path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print(f"{path.name} 을(를) 읽지 못해 기본값을 사용합니다.", file=sys.stderr)
    return default


def fetch_all(key):
    rows, offset = [], 0
    while True:
        url = f"{API}?select=*&order=updated_at.desc,id.desc&offset={offset}&limit={PAGE}"
        # 예전 키(JWT, 점 두 개)는 Authorization도 같이 보내고, 새 키(sb_publishable_…)는 JWT가 아니라 apikey만 보냄
        headers = {"apikey": key}
        if key.count(".") == 2:
            headers["Authorization"] = f"Bearer {key}"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                batch = json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:200]
            sys.exit(f"원본 서버가 키를 거절했습니다(HTTP {e.code}): {body}\n"
                     "→ 원본 사이트가 예전(legacy) API 키를 끈 경우입니다. 새 키(sb_publishable_…)를 저장소 Secrets의 SUPABASE_ANON_KEY에 넣으세요.")
        rows += batch
        if len(batch) < PAGE:
            return rows
        offset += PAGE


def apply_glossary(text, glossary):
    for zh in sorted(glossary, key=len, reverse=True):
        text = text.replace(zh, glossary[zh])
    return re.sub(r"\s+", " ", text).strip()


def translate_api(text):
    """용어집으로 해결되지 않은 이름만 Claude API로 번역한다. 키가 없으면 None."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    prompt = (
        "모바일 레이싱 게임 Asphalt Legends(狂野飙车传奇)의 중국어 대회 이름을 "
        "자연스러운 한국어로 번역하세요. 차량명·영문·숫자는 그대로 두고, "
        "번역 결과만 한 줄로 출력하세요.\n\n" + text
    )
    body = json.dumps(
        {
            "model": os.environ.get("TRANSLATE_MODEL", "claude-haiku-5-5"),
            "max_tokens": 100,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=body,
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
        return data["content"][0]["text"].strip()
    except Exception as exc:  # 번역 실패가 전체 갱신을 막지 않게 한다
        print(f"번역 API 실패 ({text}): {exc}", file=sys.stderr)
        return None


def translate_name(zh, glossary, cache):
    ko = apply_glossary(zh, glossary)
    if not HAN.search(ko):
        return ko
    if zh in cache:
        return cache[zh]
    translated = translate_api(zh)
    if translated:
        cache[zh] = translated
        return translated
    print(f"번역 필요: {zh}  (glossary.json에 추가하세요)", file=sys.stderr)
    return ko


def parse_tiers(raw):
    """'10%' 형식의 키만 골라 [{'pct','rank'}] 로 만든다. 다른 형식은 건너뛴다."""
    tiers = []
    if not isinstance(raw, dict):
        return tiers
    for key, value in raw.items():
        match = TIER_KEY.match(str(key))
        if not match or not isinstance(value, (int, float)):
            continue
        pct = float(match.group(1))
        tiers.append({"pct": int(pct) if pct.is_integer() else pct, "rank": int(value)})
    return sorted(tiers, key=lambda t: t["pct"])


def resolve_total(total, tiers):
    """참가자 수가 0/없음(null)이면 상위 100% 순위를 참가자 수로 쓴다."""
    if total:
        return total
    for t in tiers:
        if t["pct"] == 100:
            return t["rank"]
    return total


def build_event(row, glossary, cache):
    zh = (row.get("event_name") or "").strip()
    tiers = parse_tiers(row.get("tier_ranks"))
    return {
        "id": row["id"],
        "name_ko": translate_name(zh, glossary, cache),
        "name_zh": zh,
        "status": row.get("status"),
        "total": resolve_total(row.get("total_participants"), tiers),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        "tiers": tiers,
    }


def merge_events(old_events, new_events):
    """id 기준으로 병합한다. 새로 받은 값이 우선이고, 원본에서 사라진 대회는 그대로 남긴다."""
    merged = {e["id"]: e for e in old_events if isinstance(e, dict) and "id" in e}
    kept = len(merged)
    for e in new_events:
        merged[e["id"]] = e
    kept_only = len(merged) - len(new_events)
    print(f"기존 {kept}개 + 새로 받은 {len(new_events)}개 → 병합 {len(merged)}개 "
          f"(원본에서 사라졌지만 보존한 대회 {max(kept_only, 0)}개)")
    return sorted(
        merged.values(),
        key=lambda e: (e.get("updated_at") or "", str(e["id"])),
        reverse=True,
    )


def main():
    key = os.environ.get("SUPABASE_ANON_KEY")
    if not key:
        sys.exit("SUPABASE_ANON_KEY 환경변수가 필요합니다.")

    rows = fetch_all(key)
    if not rows:
        sys.exit("받아온 데이터가 없어 data.json을 덮어쓰지 않습니다.")

    glossary = load_json(GLOSSARY_PATH, {})
    cache = load_json(CACHE_PATH, {})
    old = load_json(OUT_PATH, {})

    new_events = [build_event(r, glossary, cache) for r in rows]
    events = merge_events(old.get("events", []), new_events)
    result = {
        "latest_update": max(e["updated_at"] for e in events if e["updated_at"]),
        "events": events,
    }

    # 시간대별 기록(docs/history.json): 값이 바뀐 대회만 새 점을 더한다
    history = load_history()
    now = int(time.time())
    added = sum(1 for e in new_events if add_snapshot(history, e, fallback_ts=now))
    save_history(history)
    print(f"시간대별 기록: 새 점 {added}개 추가")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    CACHE_PATH.write_text(
        json.dumps(cache, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(f"{len(events)}개 대회 저장 완료")


if __name__ == "__main__":
    main()
