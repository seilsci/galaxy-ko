#!/usr/bin/env python3
"""순위 컷 데이터를 두 출처(원본 사이트 Supabase = 중국 서버 狂野飙车传奇, 디스코드 #event-count = 글로벌)에서 가져와
한국어 이름을 붙여 docs/data.json 으로 저장하고, 시간대별 기록(docs/history.json, 화면용 hist_live·hist_old.json)도 갱신한다.

기존 data.json에 있던 대회는 출처에서 사라져도 지우지 않고 보존한다(병합). 한쪽 출처가 실패해도 다른 쪽으로 계속하고, 둘 다 실패하면 덮어쓰지 않는다.
"""
import hashlib
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from history import add_snapshot, load_history, load_saved, to_epoch, merge_histories, save_history, drop_points, clean_monotone, edit_states, apply_point_edits, expand, floor_tiers, normalize_ranks, spike_margins, UP_SPIKE, SLOPE_TOL, forecast_final, forecast_before_end
import discord_source

ROOT = Path(__file__).resolve().parent
API = "https://jflpzvmpjeeqfkvqppuq.supabase.co/rest/v1/leaderboards"
PAGE = 100
HAN = re.compile(r"[\u4e00-\u9fff]")
HANGUL = re.compile(r"[\uac00-\ud7a3]")
TIER_KEY = re.compile(r"^(\d+(?:\.\d+)?)%$")

SAME_PATH = ROOT / "same_events.json"
FINISHED_PATH = ROOT / "finished_events.json"
BAD_PATH = ROOT / "bad_points.json"
TIER_FIX_PATH = ROOT / "tier_overrides.json"
END_PATH = ROOT / "end_overrides.json"
ALIAS_PATH = ROOT / "event_aliases.json"    # 디스코드가 같은 대회를 다른 id(종료 시각이 달라짐)로 올릴 때 한 카드로 합치는 표
EDITS_PATH = ROOT / "edits.json"            # 화면(?w=7)에서 직접 고친 기록·대회 정보의 수정 이력(되돌리기 가능)
GLOSSARY_PATH = ROOT / "glossary.json"
CACHE_PATH = ROOT / "translation_cache.json"
OUT_PATH = ROOT / "docs" / "data.json"
FC_LAST_PATH = ROOT / "forecast_last.json"   # 대회별 마지막 예상 마감(진행 중일 때 매번 덮어씀 → 끝나면 마감 전 마지막 값이 남음, 종료 시각이 바뀌면 다시 계산, 옛 대회는 tools/backfill_forecast.py)


class SourceError(Exception):
    """데이터 출처 한 곳이 실패했을 때(다른 출처가 있으면 계속 진행한다)."""


# JSON 파일 읽기(없거나 깨졌으면 기본값)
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
            raise SourceError(f"원본 서버가 키를 거절했습니다(HTTP {e.code}): {body}\n"
                     "→ 원본 사이트가 예전(legacy) API 키를 끈 경우입니다. 새 키(sb_publishable_…)를 저장소 Secrets의 SUPABASE_ANON_KEY에 넣으세요.")
        except (OSError, ValueError, http.client.HTTPException) as e:      # 연결 끊김·시간 넘김·JSON이 아닌 오류 쪽
            raise SourceError(f"원본 서버에서 받지 못함({type(e).__name__})") from None
        if not isinstance(batch, list):
            raise SourceError("원본 서버의 답이 대회 목록이 아님")
        rows += batch
        if len(batch) < PAGE:
            return rows
        offset += PAGE


# 용어집의 중국어를 한국어로(긴 낱말부터 — 짧은 것이 긴 것 속을 먼저 바꾸지 않게)
def apply_glossary(text, glossary):
    for zh in sorted(glossary, key=len, reverse=True):
        text = text.replace(zh, glossary[zh])
    return re.sub(r"\s+", " ", text).strip()


def translate_api(text):
    """용어집으로 해결되지 않은 이름만 Claude API로 번역한다. 키가 없거나 실패하면 None."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    prompt = (
        "모바일 레이싱 게임 Asphalt Legends(狂野飙车传奇)의 중국어 또는 영어 대회 이름을 "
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


# 대회 이름 번역: 용어집 → 전에 번역한 것 → API 차례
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


def translate_en(name, glossary, cache):
    """영어 대회 이름(디스코드 출처)을 한국어로. 용어집 → 저장된 번역 → API 순. 키가 없으면 영어 그대로 둔다."""
    ko = apply_glossary(name, glossary)
    if HANGUL.search(ko) or ko != name:
        return ko
    if name in cache:
        return cache[name]
    translated = translate_api(name)
    if translated:
        cache[name] = translated
        return translated
    return name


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
    """원본 사이트의 한 줄 → 대회. 번호가 없거나 모양이 다르면 예외(부르는 쪽이 그 줄만 건너뜀), 숫자·날짜가 아닌 값은 없는 것으로 친다."""
    zh = (row.get("event_name") or "").strip()
    tiers = parse_tiers(row.get("tier_ranks"))
    total = row.get("total_participants")
    when = lambda k: row.get(k) if to_epoch(row.get(k)) else None
    return {
        "id": int(row["id"]),
        "name_ko": translate_name(zh, glossary, cache),
        "name_zh": zh,
        "status": row.get("status"),
        "total": resolve_total(total if isinstance(total, (int, float)) else None, tiers),
        "created_at": when("created_at"),
        "updated_at": when("updated_at"),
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


SITE_URL = "https://xeyj7va4zfx8.space.minimax.io/"   # 원본 사이트 화면(키를 여기서 찾음)
SITE_KEY = re.compile(r"sb_publishable_[A-Za-z0-9_-]{20,}|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")


def site_keys():
    """원본 사이트 화면 코드(html·js)에 들어 있는 공개 키 후보(새 sb_publishable_ 먼저). 못 받으면 []."""
    def get(url):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read().decode("utf-8", "replace")
    try:
        html = get(SITE_URL)
    except Exception as e:
        print(f"[원본 사이트] 화면을 못 받음({type(e).__name__}) → 키 찾기 건너뜀")
        return []
    texts = [html]
    for src in re.findall(r"""<script[^>]+src=["']([^"']+\.js)["']""", html)[:10]:
        try:
            texts.append(get(urllib.parse.urljoin(SITE_URL, src)))
        except Exception:
            pass
    keys = list(dict.fromkeys(k for t in texts for k in SITE_KEY.findall(t)))
    return sorted(keys, key=lambda k: not k.startswith("sb_publishable_"))


def load_supabase_events(glossary, cache):
    """원본(Supabase) 출처. Secrets 키 → 거절되거나 없으면 원본 사이트 화면 코드에서 찾은 키로 다시(2026-12-21 사용자 "원본 사이트 401 키 거절도 고쳐줘"). 다 안 되면 (None, 이유)."""
    key = os.environ.get("SUPABASE_ANON_KEY")
    why = "SUPABASE_ANON_KEY 없음"
    rows = None
    if key:
        try:
            rows = fetch_all(key)
        except SourceError as e:
            why = str(e)
    if rows is None:
        found = site_keys()
        cands = [k for k in found if k != key]
        if found and not cands:   # 2026-12-21 확인: 원본 사이트 화면도 꺼진 예전 키 그대로 → 원본 사이트 자신도 자료를 못 받음, 사이트 주인이 새 키로 바꾸면 여기서 저절로 찾음
            return None, "원본 사이트도 같은 꺼진 예전 키를 씀(사이트 자체가 멈춤, 11/29~) → 사이트 주인이 새 키로 바꾸면 자동으로 다시 받음"
        for i, k in enumerate(cands, 1):
            try:
                rows = fetch_all(k)
                print(f"[원본 사이트] Secrets 키 대신 원본 사이트 화면의 키({'새 키' if k.startswith('sb_') else '예전 키'})로 받음 → Secrets SUPABASE_ANON_KEY를 이 키로 바꾸면 한 번에 받음")
                break
            except SourceError:
                continue
        else:
            return None, why.split("\n")[0][:80] + f" / 원본 사이트 화면에서 찾은 키 {len(cands)}개도 안 됨(원본 사이트도 멈춘 상태일 수 있음)"
    events = []
    for r in rows:
        try:
            events.append(build_event(r, glossary, cache))
        except (AttributeError, KeyError, TypeError, ValueError) as e:     # 모양이 다른 줄 하나가 전체 갱신을 막지 않게
            print(f"[원본 사이트] 읽지 못한 줄 건너뜀({type(e).__name__})", file=sys.stderr)
    return (events, "") if events else (None, "받아온 데이터 없음")


def load_discord_events(glossary, cache, now):
    """디스코드 출처(#event-count). 토큰·채널 ID가 없으면 (None, 이유, None)."""
    token = os.environ.get("DISCORD_BOT_TOKEN")
    channel = os.environ.get("DISCORD_CHANNEL_ID")
    if not token or not channel:
        return None, "DISCORD_BOT_TOKEN / DISCORD_CHANNEL_ID 없음", None
    try:
        msgs = discord_source.fetch_messages(token.strip(), channel.strip())
    except RuntimeError as e:
        return None, str(e), None
    except Exception as e:  # 네트워크 오류 등
        return None, f"디스코드 연결 실패: {type(e).__name__}", None
    events, snaps = discord_source.build_events(
        msgs, now, lambda name: translate_en(name, glossary, cache))
    print(f"디스코드: 글 {len(msgs)}개 → 대회 {len(events)}개, 시점 기록 {len(snaps)}개")
    skipped = [m for m in msgs if not discord_source.parse_message(m)]
    if skipped:
        print(f"디스코드: 순위 컷으로 읽지 못한 글 {len(skipped)}개 (봇 글이 아니거나 모양이 다름):")
        for m in skipped[:25]:
            print("  -", discord_source.describe(m, 90))
    if not events:
        for m in msgs[:3]:
            print("디스코드 글 모양 예시:", discord_source.describe(m), file=sys.stderr)
        return None, "글에서 순위 컷을 찾지 못함(글 모양이 바뀌었는지 확인)", None
    return events, "", snaps


def apply_aliases(events, aliases):
    """같은 대회가 다른 id로 올라오면(예: 디스코드 글의 종료 시각이 바뀜) 새 id 카드(from)의 값을 원래 카드(to)로 옮기고 새 카드는 목록에서 뺀다.
    종료 시각·이름 등 to 카드의 나머지는 그대로(종료 시각은 end_overrides.json). 항목에 stale_total이 있으면 from 카드의 참가자 수가 그 값의 70% 이상인 동안만 합침(뚝 떨어지면 새 대회). 매번 해도 결과가 같다. 반환: [(from, to)]"""
    by_id = {e["id"]: e for e in events}
    done = []
    for a in aliases:
        f, t = by_id.get(a["from"]), by_id.get(a["to"])
        if f and t and a.get("stale_total") and (f.get("total") or 0) < a["stale_total"] * 0.7:
            continue                                     # stale_total이 있으면 참가자 수가 그 값의 70% 이상인 동안만(= 전 대회 숫자가 계속 들어오는 동안만) 합침. 뚝 떨어지면 새 대회로 보고 별개 카드로 보임
        if f and t:
            for k in ("total", "tiers", "updated_at"):
                if f.get(k) is not None:
                    t[k] = f[k]
            done.append((a["from"], a["to"]))
    gone = {f for f, _ in done}
    events[:] = [e for e in events if e["id"] not in gone]
    return done


def warn_shifted_ends(events, aliased_from=()):
    """인게임 종료 시각이 하루 안팎으로 바뀌면 디스코드 글의 id도 바뀌어 같은 대회 카드가 둘 생길 수 있다.
    같은 영어 이름·종료 시각 차이 36시간 이하·참가자 수가 이어지면(90% 이상) 로그로만 알린다. 자동 합침은 앞서 merge_shifted_ends가 하므로 여기엔 그 조건에 안 맞아 남은 쌍만 나옴(→ 확인 후 event_aliases.json)."""
    g = {}
    for e in events:
        if e.get("src") == "discord" and e.get("ends_at") and e["id"] not in aliased_from and not e.get("dup_of"):
            g.setdefault(e.get("name_en") or e.get("name_ko"), []).append(e)
    n = 0
    for name, es in g.items():
        es.sort(key=lambda e: e["ends_at"])
        for a, b in zip(es, es[1:]):
            gap = (b["ends_at"] - a["ends_at"]) / 3600
            if gap <= 36 and (b.get("total") or 0) >= 0.9 * (a.get("total") or 0):
                print(f"[종료 시각 변경 의심] ⚠ {name}: 카드 둘 (id {a['id']} 종료 {a['ends_at']}, id {b['id']} 종료 {b['ends_at']}, {gap:.0f}시간 차) — 같은 대회의 종료 시각이 바뀐 것일 수 있음 → 확인 후 event_aliases.json")
                n += 1
    if not n:
        print("[종료 시각 변경 의심] 없음")


SHIFT_MAX_DAYS = 7        # 종료 시각이 이만큼 안에서 뒤로 밀린 같은 이름 카드만 후보
SHIFT_GAP_H = 48          # 옛 카드 마지막 값 뒤 이 시간 안에 새 카드 첫 값이 있어야 함
SHIFT_KEEP = 0.9          # 새 카드 첫 값·현재 값이 옛 카드 마지막 참가자 수의 90% 이상(= 숫자가 이어짐)


def merge_shifted_ends(events, history, skip_ids=()):
    """인게임 종료 시각이 바뀌어 디스코드 글 id가 바뀌면 같은 대회 카드가 둘 생긴다. 데이터로 판단해 자동으로 합친다.
    조건(같은 영어 이름, 디스코드 출처): 새 카드 종료가 옛 카드보다 늦고 7일 이내 · 새 카드 첫 값이 옛 카드 마지막 값 뒤 48시간 안 ·
    새 카드의 첫 값과 현재 값이 모두 옛 카드 마지막 참가자 수의 90% 이상(새 반복 대회는 0부터 다시 시작하므로 여기 안 걸림).
    옛 카드는 목록에서 빼서 data.json의 "merged"에 보관(merged_into=새 id), 기록은 main()에서 새 id 아래로 합침(옛 기록도 남겨 둠).
    조건이 깨지면(숫자가 뚝 떨어짐) 합친 옛 점을 새 기록에서 빼고 옛 카드를 다시 보임. 매번 다시 계산(멱등). 반환: (합친 [(옛 id, 새 id)], 보관할 옛 카드들)"""
    from datetime import datetime, timezone
    def ts_of(e):
        try:
            return int(datetime.fromisoformat(e["updated_at"]).timestamp())
        except Exception:
            return None
    g = {}
    for e in events:
        if e.get("src") == "discord" and e.get("ends_at") and e["id"] not in skip_ids:
            g.setdefault(e.get("name_en") or e.get("name_ko"), []).append(e)
    pairs, parked = [], []
    for name, es in g.items():
        es.sort(key=lambda e: e["ends_at"])
        for a, b in zip(es, es[1:]):
            last_ts, last_n = ts_of(a), a.get("total") or 0
            if not last_ts or not last_n or not (0 < b["ends_at"] - a["ends_at"] <= SHIFT_MAX_DAYS * 86400):
                continue
            later = [r for r in expand(history["events"].get(str(b["id"])) or []) if r[0] > last_ts]
            first_ts, first_n = (later[0][0], later[0][1]) if later else (ts_of(b), b.get("total") or 0)
            if (first_ts and first_ts - last_ts <= SHIFT_GAP_H * 3600
                    and first_n >= SHIFT_KEEP * last_n and (b.get("total") or 0) >= SHIFT_KEEP * last_n):
                pairs.append((a["id"], b["id"]))
                print(f"[종료 시각 변경 → 자동 합침] {name}: id {a['id']}(마지막 {last_n:,}명) → id {b['id']}(첫 값 {first_n:,}명, 지금 {b.get('total') or 0:,}명), 종료 {(b['ends_at'] - a['ends_at']) / 3600:.0f}시간 뒤로")
    into = dict(pairs)
    for e in events:
        if e["id"] in into:
            e["merged_into"] = into[e["id"]]
            parked.append(e)
        elif e.get("merged_into"):                       # 전에 합쳤는데 이제 조건이 깨짐 → 옛 점을 새 기록에서 빼고 다시 보임
            old_ts = {r[0] for r in expand(history["events"].get(str(e["id"])) or [])}
            tgt = str(e.pop("merged_into"))
            rows = [r for r in expand(history["events"].get(tgt) or []) if r[0] not in old_ts]
            history["events"][tgt] = []
            for ts, total, ranks, pcts in rows:
                add_snapshot(history, {"id": int(tgt), "total": total, "updated_at": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
                                       "tiers": [{"pct": p, "rank": r} for p, r in zip(pcts, ranks)]})
            print(f"[종료 시각 변경 합침 해제] id {e['id']} ↔ {tgt}: 숫자가 이어지지 않아 다시 별개 카드로")
    by_id = {e["id"]: e for e in events}
    for a_id, b_id in pairs:
        b = by_id[b_id]
        b["created_at"] = min(filter(None, [b.get("created_at"), by_id[a_id].get("created_at")]), default=None)
    gone = set(into)
    events[:] = [e for e in events if e["id"] not in gone]
    if not pairs:
        print("[종료 시각 변경 → 자동 합침] 없음")
    return pairs, parked


def link_same_events(events, pairs, skip_ids=()):
    """같은 이벤트인데 출처만 다른 두 기록(원본 사이트=중국어 이름, 디스코드=영어 이름)을 하나로 본다.

    - 원본 사이트 쪽 이벤트에 dup_of=<디스코드 이벤트 id>를 달아 목록에서는 한 카드만 보이게 한다.
    - 디스코드 이벤트의 name_zh 자리에 중국어 이름을 넣고(화면 부제는 SHOW_ZH가 true일 때만 보임), 시작 시각은 더 이른 쪽을 쓴다.
    - 시간대별 기록은 main()에서 두 출처를 시간 순서로 합친다.
    매번 새로 계산하므로(이전 표시는 지움) 표(same_events.json)를 고치면 바로 반영된다.
    반환: [(원본 쪽 id, 디스코드 쪽 id)]
    """
    for e in events:
        e.pop("dup_of", None)
    # 같은 이름이 달마다 되풀이되므로(예: OC精选) 이름마다 가장 최근 대회를 고른다
    recent = sorted((e for e in events if e["id"] not in skip_ids), key=lambda e: e.get("updated_at") or "")     # skip_ids: event_aliases.json의 새 카드(from)는 중국 서버 기록과 묶지 않음
    by_glob = {(e.get("name_en") or e["name_zh"]): e for e in recent if e.get("src") == "discord"}
    by_zh = {e["name_zh"]: e for e in recent if e.get("src") != "discord"}
    linked = []
    for pair in pairs:
        g, z = by_glob.get(pair.get("global")), by_zh.get(pair.get("zh"))
        if g and z:
            z["dup_of"] = g["id"]
            g["name_zh"] = z["name_zh"]
            g["created_at"] = min(filter(None, [g.get("created_at"), z.get("created_at")]), default=None)
            linked.append((z["id"], g["id"]))
    print(f"같은 이벤트 묶음: {len(linked)}쌍")
    return linked


def fix_tiers(items, fixes):
    """디스코드 글의 % 구간 표기가 인게임과 다를 때(tier_overrides.json) 구간을 바꾸고 순위는 참가자 수×%를 내림으로 다시 계산. 매번 해도 같음."""
    fx = {}
    for f in fixes:
        fx.setdefault(f["id"], []).append(f)
    n = 0
    for e in items:
        for f in fx.get(e.get("id"), []):
            for t in e.get("tiers") or []:
                if t["pct"] == f["from_pct"]:
                    t["pct"] = f["to_pct"]
                    if e.get("total"):
                        t["rank"] = int(e["total"] * f["to_pct"] // 100)
                    n += 1
            if e.get("tiers"):
                e["tiers"] = sorted({t["pct"]: t for t in e["tiers"]}.values(), key=lambda t: t["pct"])
    return n


def fix_history_tiers(history, fixes):
    """기록에 이미 들어간 점도 tier_overrides.json대로 고침(멱등)."""
    from datetime import datetime, timezone
    for f in fixes:
        key = str(f["id"])
        rows = expand(history["events"].get(key) or [])
        if not any(f["from_pct"] in pcts for _, _, _, pcts in rows):
            continue
        history["events"][key] = []
        for ts, total, ranks, pcts in rows:
            sn = {"id": f["id"], "total": total, "updated_at": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
                  "tiers": [{"pct": p, "rank": r} for p, r in zip(pcts, ranks)]}
            fix_tiers([sn], [f])
            add_snapshot(history, sn)
        print(f"% 구간 고침(기록): {key} {f['from_pct']}% → {f['to_pct']}%")


def ensure_100(events):
    """상위 100% 줄이 없는 대회는 참가자 수를 꼴찌 순위로 보고 100% 구간을 채운다(글로벌 글에는 100% 줄이 없음)."""
    n = 0
    for e in events:
        tiers = e.get("tiers") or []
        total = e.get("total")
        if tiers and total and not any(t["pct"] == 100 for t in tiers):
            tiers.append({"pct": 100, "rank": int(total)})
            n += 1
    if n:
        print(f"상위 100% 채움: {n}개")


def expire_events(events, now):
    """끝나는 시각(ends_at)이 지난 대회는 지난 대회로 돌린다. 디스코드 글 범위에서 빠진 옛 대회도 저장된 시각으로 처리한다."""
    n = 0
    for e in events:
        if e.get("status") == "active" and e.get("ends_at") and e["ends_at"] <= now:
            e["status"] = "finished"
            n += 1
    if n:
        print(f"끝나는 시각이 지나 지난 대회로 돌림: {n}개")


def force_finished(events, names):
    """원본 사이트가 멈춰 '진행 중'으로 남은 중국 서버 대회를 지난 대회로 돌린다(finished_events.json의 중국어 이름)."""
    names = set(names)
    n = 0
    for e in events:
        if e.get("src") != "discord" and e.get("name_zh") in names and e.get("status") != "finished":
            e["status"] = "finished"
            n += 1
    if n:
        print(f"지난 대회로 돌림: {n}개")


def main():
    glossary = load_json(GLOSSARY_PATH, {})
    cache = load_json(CACHE_PATH, {})
    old = load_saved(OUT_PATH, {"events": []})
    now = int(time.time())

    sb_events, sb_err = load_supabase_events(glossary, cache)
    dc_events, dc_err, dc_snaps = load_discord_events(glossary, cache, now)
    if sb_events is None:
        print(f"[원본 사이트] 건너뜀: {sb_err}", file=sys.stderr)
    if dc_events is None:
        print(f"[디스코드] 건너뜀: {dc_err}", file=sys.stderr)
    if sb_events is None and dc_events is None:
        sys.exit("두 출처 모두 받지 못해 data.json을 덮어쓰지 않습니다.")

    new_events = (sb_events or []) + (dc_events or [])
    tier_fixes = load_json(TIER_FIX_PATH, [])                # 디스코드 글의 % 구간이 인게임과 다를 때 고치는 표
    fix_tiers(new_events + list(dc_snaps or []), tier_fixes)
    for e in new_events + list(dc_snaps or []):          # 인게임 기준: 컷 순위는 참가자 수 × % 를 내림
        floor_tiers(e.get("total"), e.get("tiers"))
    events = merge_events(old.get("events", []) + old.get("merged", []), new_events)   # merged: 종료 시각이 바뀌어 합친 옛 카드(매번 다시 판단)
    fix_tiers(events, tier_fixes)                           # 예전에 저장된 카드도
    history = load_history()
    prev_into = {e["id"]: e["merged_into"] for e in old.get("merged", []) if e.get("merged_into")}
    for e in events:                                     # 디스코드에서 새로 받은 카드에도 지난번 합침 표시를 이어 줌(합침 해제 때 필요)
        if e["id"] in prev_into:
            e["merged_into"] = prev_into[e["id"]]
    aliases = load_json(ALIAS_PATH, [])
    aliased = apply_aliases(events, aliases)
    shifted, parked = merge_shifted_ends(events, history, {a["from"] for a in aliases} | {a["to"] for a in aliases})
    carried = [dict(f, id=t_id) for f in tier_fixes for f_id, t_id in shifted if f["id"] == f_id]
    if carried:                                          # 종료 시각이 바뀌어 id가 달라져도 % 구간 고침(tier_overrides.json)을 새 id에 이어 줌
        tier_fixes += carried
        fix_tiers(events + list(dc_snaps or []), carried)
    warn_shifted_ends(events, {a["from"] for a in aliases})
    if aliased:
        print(f"같은 대회로 합친 카드: {len(aliased)}개")
    ends = {o["id"]: o["ends_at"] for o in load_json(END_PATH, [])}      # 인게임 종료 시각으로 직접 고친 값(디스코드 글과 다를 때)
    edit_pts, edit_fields = edit_states((load_json(EDITS_PATH, {}) or {}).get("log", []))   # 화면에서 고친 수정 이력(되돌린 건 원래 값으로 계산됨)
    for (eid, f), v in edit_fields.items():
        if f == "ends_at" and v:
            ends[int(eid)] = int(v)                                      # 화면에서 고친 종료 시각이 파일보다 우선
    for e in events:
        if e["id"] in ends and e.get("ends_at") != ends[e["id"]]:
            e["ends_at"] = ends[e["id"]]
        if e["id"] in ends and ends[e["id"]] > now and e.get("status") == "finished" and e.get("src") == "discord":
            e["status"] = "active"                                       # 종료 시각을 뒤로 미뤘으면 다시 진행 중으로(이미 지난 대회로 넘어갔어도)
        nm = edit_fields.get((str(e["id"]), "name_ko"))
        if nm and e.get("name_ko") != nm:
            e["name_ko"] = nm
    linked = link_same_events(events, load_json(SAME_PATH, []), {a["from"] for a in aliases})
    force_finished(events, load_json(FINISHED_PATH, []))
    expire_events(events, now)
    ensure_100(events)
    for e in events:                                     # 예전에 저장된 카드도 같은 기준으로
        floor_tiers(e.get("total"), e.get("tiers"))
    result = {
        "latest_update": max(e["updated_at"] for e in events if e["updated_at"]),
        "events": events,
        "merged": parked,
    }

    # 시간대별 기록(docs/history.json): 값이 바뀐 대회만 새 점을 더한다
    added = sum(1 for e in (sb_events or []) if add_snapshot(history, e, fallback_ts=now))
    added += sum(1 for sn in (dc_snaps or []) if add_snapshot(history, sn, fallback_ts=now))
    merged_h = sum(1 for z_id, g_id in linked if merge_histories(history, z_id, g_id))
    print(f"기록 합침: {merged_h}쌍")
    for f_id, t_id in aliased:                           # 다른 id로 쌓인 기록도 원래 대회 아래로 합침
        merge_histories(history, f_id, t_id)
        history["events"].pop(str(f_id), None)
    for f_id, t_id in shifted:                           # 종료 시각이 바뀐 같은 대회: 옛 기록을 새 id 아래로 합침(옛 기록은 합침 해제 대비로 남김)
        merge_histories(history, f_id, t_id)
    fix_history_tiers(history, tier_fixes)
    normalize_ranks(history)                             # 기록도 내림 기준으로 (매번 해도 같음)
    bad = {}
    for b in load_json(BAD_PATH, []):
        bad.setdefault(b["id"], set()).add(b["ts"])
    dropped = sum(1 for eid, tss in bad.items() if drop_points(history, eid, tss))
    if dropped:
        print(f"튀는 값 지움: {dropped}개 대회")
    # 시간이 지나는데 참가자 수가 줄어드는 값은 가짜 → 기록에서 지우고, 카드에도 마지막 정상 값을 보여 줌
    protect = {}
    for (eid, ts), v in edit_pts.items():
        if v is not None:
            protect.setdefault(eid, set()).add(ts)               # 직접 넣은 점은 튀는 값 정리에서 지우지 않음
    fixed = set(clean_monotone(history, protect))
    n_clean = len(fixed)
    edited = apply_point_edits(history, edit_pts)                # 화면에서 고친 점 반영(카드도 마지막 값에 맞춤)
    if edited:
        print(f"화면에서 고친 기록 반영: {len(edited)}개 대회")
    fixed |= edited
    if fixed:
        from datetime import datetime, timezone
        for e in events:
            rows = expand(history["events"].get(str(e["id"])) or []) if str(e["id"]) in fixed else []
            if rows:
                ts, total, ranks, pcts = rows[-1]
                e["total"] = total
                e["tiers"] = [{"pct": p, "rank": r} for p, r in zip(pcts, ranks)]
                e["updated_at"] = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        result["latest_update"] = max(e["updated_at"] for e in events if e["updated_at"])
        print(f"가짜 값(역행) 지움: {n_clean}개 대회")
    # 튀는 값 기준 점검 로그: 정상 기록의 최대 변화가 기준에 가까워지면(50%↑) 경고
    names = {str(e["id"]): e.get("name_ko") for e in events}
    m = spike_margins(history)
    for label, (v, eid), limit, base in (("최대 증가 배수", m["jump"], UP_SPIKE, 1), ("최대 기울기 배수", m["slope"], SLOPE_TOL, 0)):
        pct = round((v - base) / (limit - base) * 100)          # 증가 배수는 1배(변화 없음)가 출발점
        warn = "  ⚠ 기준에 가까움 — history.py 기준값 점검" if pct >= 50 else ""
        print(f"[튀는 값 점검] {label} {v:.2f} / 기준 {limit} ({pct}%) — {names.get(eid, eid)}{warn}")
    # 종료 시각 점검(end_overrides.json이나 화면(?w=7)에서 직접 정한 대회는 제외): 보통 한국 시간 09:00 또는 18:00 → 다른 시각이면(자동으로 고치지 않고 그대로 둠) 인게임에서 다시 확인하도록 로그에 표시
    from datetime import datetime, timedelta, timezone
    kst = timezone(timedelta(hours=9))
    odd = [(e.get("name_ko"), datetime.fromtimestamp(e["ends_at"], kst)) for e in events
           if e.get("status") == "active" and e.get("ends_at") and not e.get("dup_of") and e["id"] not in ends   # 직접 지정한 대회는 제외
           and (datetime.fromtimestamp(e["ends_at"], kst).hour, datetime.fromtimestamp(e["ends_at"], kst).minute) not in ((9, 0), (18, 0))]
    for name, t in odd:
        print(f"[종료 시각 점검] ⚠ {name}: {t:%m/%d %H:%M} KST — 보통 09:00/18:00 → 인게임에서 확인 필요(고치려면 end_overrides.json)")
    if not odd:
        print("[종료 시각 점검] 진행 중 대회 종료 시각이 모두 09:00/18:00")
    # 마감 인원 예측: 진행 중이고 종료 시각이 있는 대회 전부가 대상(자료가 모자라면 건너뜀)
    # 끝난 대회는 마감 전 마지막 예상(forecast_last.json)을 forecast_last로 남김 — 그래프가 생기는(기록 2점↑) 대회만(2026-12-18 사용자 "예상마감을 끝난대회도 남겨줘", "그래프가 만들어진것만")
    for e in events:
        e.pop("forecast", None); e.pop("forecast_last", None)
    fc = forecast_final(history, events, now_ts=now)
    live_n = sum(1 for e in events if e.get("status") == "active" and e.get("ends_at") and e["ends_at"] > now and not e.get("dup_of"))
    last = load_json(FC_LAST_PATH, {})
    for e in events:
        eid = str(e["id"])
        if eid in fc:
            e["forecast"] = fc[eid]
            last[eid] = dict(fc[eid], at=now, end=e["ends_at"])      # end = 이 예상을 계산할 때의 종료 시각
        elif e.get("status") == "finished" and eid in last and len(history["events"].get(eid) or []) >= 2:
            # 끝난 대회 값은 고정하되, 종료 시각이 바뀌었으면(end_overrides.json·화면 ?w=7) 새 종료 시각으로 한 번 다시 계산(2026-12-23 사용자 "예상값을 바꾼값에 맞춰줘 앞으로도 그렇게 따라가서 바뀌게 해줘")
            v, end = last[eid], e.get("ends_at")
            if end and "end" not in v and v["at"] < end:          # end를 적기 전에 고정된 값: 종료 전에 계산한 것이면 지금 종료 시각 기준으로 봄
                v["end"] = end
            if end and v.get("end") != end:
                new = forecast_before_end(history, events, e)
                print(f"[마감 인원 예측] 종료 시각이 바뀌어 마감 전 예상 다시 계산: {e.get('name_ko')} {v['total']:,} → {format(new['total'], ',') if new else '계산 못 함(종료 전 기록 부족) → 표시 안 함'}")
                if not new:
                    continue
                v = last[eid] = new
            e["forecast_last"] = v
    FC_LAST_PATH.write_text(json.dumps(last, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[마감 인원 예측] 진행 중 {live_n}개 중 {len(fc)}개 예측, 끝난 대회 마감 전 예상 {sum(1 for e in events if 'forecast_last' in e)}개")
    save_history(history)
    print(f"시간대별 기록: 새 점 {added}개 추가")
    write_web_history(history, events, now)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    CACHE_PATH.write_text(
        json.dumps(cache, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(f"{len(events)}개 대회 저장 완료")


WEB_OLD = Path(__file__).resolve().parent / "docs" / "hist_old.json"
WEB_LIVE = Path(__file__).resolve().parent / "docs" / "hist_live.json"
OLD_AFTER = 3 * 86400   # 끝난 지 3일 넘은 대회는 '과거 기록' 파일로(화면이 기기에 저장해 두고 바뀔 때만 다시 받음)


def write_web_history(history, events, now):
    """화면용 기록 파일 둘: hist_live.json(진행 중·최근 끝난 대회, 매번 받음) + hist_old.json(과거 대회, 내용이 바뀔 때만 새로 씀).
    hist_live.json의 "old"는 과거 기록 내용의 지문 — 화면은 지문이 같으면 기기에 저장한 과거 기록을 그대로 씀.
    docs/history.json(전체 원본)은 그대로 두고 crawl.py가 계속 그것을 읽고 씀."""
    hot = set()
    for e in events:
        ends = e.get("ends_at") or 0
        if (e.get("status") == "active" and (not ends or ends > now)) or ends > now - OLD_AFTER:
            hot.add(str(e["id"]))
    evs = history.get("events", {})
    old = {k: evs[k] for k in sorted(evs) if k not in hot}
    live = {k: evs[k] for k in sorted(evs) if k in hot}
    old_text = json.dumps({"v": 1, "events": old}, ensure_ascii=False, separators=(",", ":")) + "\n"
    ver = hashlib.sha1(old_text.encode("utf-8")).hexdigest()[:10]
    if not WEB_OLD.exists() or WEB_OLD.read_text(encoding="utf-8") != old_text:
        WEB_OLD.write_text(old_text, encoding="utf-8")
        print(f"[화면 기록] 과거 기록 파일 새로 씀 (지문 {ver}, {len(old)}개 대회)")
    WEB_LIVE.write_text(json.dumps({"v": 1, "old": ver, "events": live}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"[화면 기록] 매번 받는 기록 {len(live)}개 대회 · 과거 {len(old)}개 대회")


if __name__ == "__main__":
    main()
