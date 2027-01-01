"""디스코드 #event-count 채널에 봇이 올리는 글에서 대회 순위 컷을 읽는다.

글 한 개 = 대회 한 개의 한 시점 값(embed, 새 방식 컴포넌트 글·본문도 읽음). 모양 예:
    제목:  Cyber Monday
    내용:  TOP 10% → Rank 11,065 / TOP 20% → Rank 22,130 ... / Players: 110,648 / Ends <t:1796461200:R> (<t:1796461200:F>)
봇 토큰으로 채널 글을 읽는다(DISCORD_BOT_TOKEN, DISCORD_CHANNEL_ID). 토큰은 로그·저장소에 남기지 않는다.
"""
import json
import re
import sys
import urllib.error
import urllib.request
import zlib

from history import to_epoch, to_iso

API = "https://discord.com/api/v10"
UA = "DiscordBot (https://github.com/seilsci/galaxy-ko, 1.0)"
TIER = re.compile(r"TOP\s*(\d+(?:\.\d+)?)\s*%\D{0,8}?Rank\s*(\d[\d,]*)", re.I)
PLAYERS = re.compile(r"Players\s*:?\s*(\d[\d,]*)", re.I)
STAMP = re.compile(r"<t:(\d{9,11})(?::[a-zA-Z])?>")


def fetch_messages(token, channel_id, max_messages=300):
    """채널의 최근 글을 새것부터 최대 max_messages개 가져온다."""
    out, before = [], None
    while len(out) < max_messages:
        url = f"{API}/channels/{channel_id}/messages?limit=100" + (f"&before={before}" if before else "")
        req = urllib.request.Request(url, headers={"Authorization": f"Bot {token}", "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                batch = json.load(resp)
        except urllib.error.HTTPError as e:
            hint = {
                401: "봇 토큰이 틀렸거나 다시 만들어졌습니다(Developer Portal → Bot → Reset Token 후 Secrets 갱신).",
                403: "봇이 이 채널을 볼 권한이 없습니다(채널 권한에 View Channel·Read Message History 허용, 봇이 서버에 들어와 있는지 확인).",
                404: "채널 ID가 틀렸습니다(채널을 우클릭 → 채널 ID 복사).",
            }.get(e.code, "")
            raise RuntimeError(f"디스코드가 요청을 거절했습니다(HTTP {e.code}). {hint}") from None
        if not batch:
            break
        out += batch
        before = batch[-1]["id"]
        if len(batch) < 100:
            break
    return out[:max_messages]


def _component_texts(components):
    """새 방식(Components V2) 글: 컨테이너·섹션 안에 중첩된 텍스트(content)를 순서대로 모은다."""
    out = []
    for c in components or []:
        if not isinstance(c, dict):
            continue
        if isinstance(c.get("content"), str) and c["content"].strip():
            out.append(c["content"])
        for key in ("components", "accessory"):
            v = c.get(key)
            if isinstance(v, dict):
                v = [v]
            out += _component_texts(v)
    return out


def _clean_title(line):
    return re.sub(r"^[#>\s*_`~-]+|[*_`~\s]+$", "", line or "").strip()


def message_text(msg):
    """글 본문, embed(제목·설명·필드·바닥글), 새 방식 컴포넌트 글을 한 덩어리 글로 합친다."""
    parts = [msg.get("content") or ""]
    for em in msg.get("embeds") or []:
        parts.append(em.get("title") or "")
        parts.append(em.get("description") or "")
        for f in em.get("fields") or []:
            parts.append(f"{f.get('name', '')} {f.get('value', '')}")
        parts.append((em.get("footer") or {}).get("text") or "")
    parts += _component_texts(msg.get("components"))
    return "\n".join(p for p in parts if p)


# 디스코드 글의 제목: 카드 제목, 없으면 본문의 첫 줄
def message_title(msg):
    for em in msg.get("embeds") or []:
        if em.get("title"):
            return em["title"].strip()
    for t in _component_texts(msg.get("components")) + [msg.get("content") or ""]:
        for line in t.splitlines():
            line = _clean_title(line)
            if line and not TIER.search(line) and not PLAYERS.search(line) and not line.lower().startswith("ends"):
                return line
    return ""


def parse_message(msg):
    """글 한 개 → {'title','tiers','total','end','ts'} (순위 컷이 없으면 None)."""
    title = message_title(msg)
    text = re.sub(r"[*_`]", "", message_text(msg))      # 굵은 글씨 표시(**) 등 제거
    tiers = []
    for pct, rank in TIER.findall(text):
        p = float(pct)
        tiers.append({"pct": int(p) if p.is_integer() else p, "rank": int(rank.replace(",", ""))})
    if not title or not tiers:
        return None
    tiers = sorted({t["pct"]: t for t in tiers}.values(), key=lambda t: t["pct"])
    m = PLAYERS.search(text)
    total = int(m.group(1).replace(",", "")) if m else None
    stamps = [int(s) for s in STAMP.findall(text)]
    ts = to_epoch(msg.get("edited_timestamp")) or to_epoch(msg.get("timestamp"))
    return {"title": title, "tiers": with_100(tiers, total), "total": total, "end": stamps[0] if stamps else None, "ts": ts}


def describe(msg, limit=260):
    """글 모양을 로그에 남기기 위한 요약(글 내용은 공개 채널의 공개 글)."""
    keys = sorted(k for k in msg if k in ("content", "embeds", "components", "attachments", "type", "flags", "webhook_id", "message_snapshots"))
    return json.dumps({"ts": (msg.get("timestamp") or "")[:16], "keys": keys, "text": message_text(msg)[:limit], "embeds": len(msg.get("embeds") or []),
                       "components": len(msg.get("components") or [])}, ensure_ascii=False)


def event_id(title, end):
    """숫자 id(화면의 정렬이 숫자를 기대함): 종료 시각×1000 + 제목 해시 3자리. 기존 id(작은 수)와 겹치지 않는다."""
    return int((end or 0) * 1000 + zlib.crc32(title.encode("utf-8")) % 1000)


def with_100(tiers, total):
    """글로벌 글에는 상위 100% 줄이 없다. 꼴찌 순위 = 참가자 수이므로 100% 구간을 채워 넣는다."""
    if total and not any(t["pct"] == 100 for t in tiers):
        return tiers + [{"pct": 100, "rank": int(total)}]
    return tiers


LATE_MAX = 48 * 3600      # 끝난 지 이보다 늦게 온 글은 안 받음(초). 바로 뒤의 마지막 값은 받음


def keep_posts(items, end, top):
    """한 대회의 글(시각 차례)에서 끝난 뒤에 온 옛 숫자를 뺀다: 48시간이 넘었거나, 그 안이어도 이미 본 인원(top = 저장된 인원)보다 적은 것.
    그런 글이 최종 인원을 덮었음(Miura: 두 달 뒤 28,106명, 2026-12-31 Duet). end = 글의 종료와 사람이 정한 종료 가운데 늦은 쪽."""
    out = []
    for p in items:
        if end and p["ts"] > end and (p["ts"] > end + LATE_MAX or (p["total"] or 0) < top):
            continue
        top = max(top, p["total"] or 0)
        out.append(p)
    return out


def build_events(messages, now_ts, translate, ends=None, totals=None):
    """글 목록 → (이벤트 목록, 시점별 기록 목록). 같은 (제목, 종료 시각)은 한 대회로 묶는다.

    translate(영어 이름) → 한국어 이름. ends = 사람이 정한 종료 시각 {id: 초}, totals = 저장된 인원 {id: 명}(끝난 뒤에 온 글을 가릴 때 봄).
    기록 목록은 시간 순서의 점 dict({id, total, tiers, updated_at}, add_snapshot에 그대로 넣음)들이다.
    """
    parsed = []
    for msg in messages:
        p = parse_message(msg)
        if p and p["ts"]:
            parsed.append(p)
    parsed.sort(key=lambda p: p["ts"])
    groups = {}
    for p in parsed:
        key = (p["title"], p["end"])
        groups.setdefault(key, []).append(p)
    events, snaps = [], []
    for (title, end), items in groups.items():
        eid, got = event_id(title, end), len(items)
        items = keep_posts(items, max(end or 0, (ends or {}).get(eid) or 0), (totals or {}).get(eid) or 0)
        if len(items) < got:
            print(f"[늦은 글] {title}: 끝난 뒤에 온 옛 숫자 {got - len(items)}개 안 받음")
        if not items:
            continue
        last = items[-1]
        total = next((p["total"] for p in reversed(items) if p["total"]), None)
        events.append({
            "id": eid,
            "name_ko": translate(title),
            "name_zh": title,
            "name_en": title,
            "status": "active" if (end and end > now_ts) else "finished",
            "ends_at": end,
            "total": total,
            "created_at": to_iso(items[0]["ts"]),
            "updated_at": to_iso(last["ts"]),
            "tiers": last["tiers"],
            "src": "discord",
        })
        for p in items:
            snaps.append({"id": eid, "total": p["total"], "tiers": p["tiers"], "updated_at": to_iso(p["ts"])})
    snaps.sort(key=lambda s: s["updated_at"])
    return events, snaps


if __name__ == "__main__":
    print("직접 실행하지 않고 crawl.py가 불러 씁니다.", file=sys.stderr)
