# -*- coding: utf-8 -*-
"""
Live Twitter/X & Reddit Intelligence Engine + Time-Series Buzz Volume Analytics.
Uses fast, verified HTTP-200 public endpoints:
  - Google News RSS (unparenthesized site:x.com & site:reddit.com for high-recall timestamped items)
  - PullPush Reddit Submission API (short timeout=4s)
  - Persistent local store (`data/custom_social.json`) for "+ Tambah Twitter/X" and "+ Tambah Reddit"
Generates 7-Day Daily & 24-Hour (4h-slot) mention counts for AlphaToken Buzz Charts.
"""

from __future__ import annotations

import email.utils
import json
import os
import ssl
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

WIB = timezone(timedelta(hours=7))
SSL_CTX = ssl._create_unverified_context()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CUSTOM_SOCIAL_PATH = os.path.join(DATA_DIR, "custom_social.json")

BULLISH_WORDS = {
    "surge", "pump", "breakout", "bullish", "rally", "moon", "whale", "accumulate",
    "accumulation", "buy", "listing", "burn", "catalyst", "partnership", "ath",
    "inflow", "multibagger", "gem", "alpha", "soar", "explode", "recovery", "support"
}
BEARISH_WORDS = {
    "rug", "scam", "dump", "crash", "hack", "exploit", "selloff", "plunge",
    "collapse", "honeypot", "unlock", "dilution", "liquidation", "bearish", "warning"
}
CRYPTO_RELEVANCE_WORDS = {
    "crypto", "coin", "token", "solana", "sol", "btc", "bitcoin", "eth", "ethereum",
    "defi", "meme", "memecoin", "pump", "trading", "altcoin", "market", "binance",
    "reku", "dex", "whale", "wallet", "airdrop", "price", "chart", "usd", "usdt"
}

_SOCIAL_CACHE: Dict[str, Dict[str, Any]] = {}
CACHE_TTL_SEC = 600  # 10 minutes


def ensure_data_dir() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(CUSTOM_SOCIAL_PATH):
        with open(CUSTOM_SOCIAL_PATH, "w", encoding="utf-8") as f:
            json.dump({"items": {}}, f, indent=2, ensure_ascii=False)


def load_custom_social() -> Dict[str, List[Dict[str, Any]]]:
    ensure_data_dir()
    try:
        with open(CUSTOM_SOCIAL_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
            return raw.get("items", {})
    except Exception:
        return {}


def save_custom_social(items: Dict[str, List[Dict[str, Any]]]) -> None:
    ensure_data_dir()
    with open(CUSTOM_SOCIAL_PATH, "w", encoding="utf-8") as f:
        json.dump({"items": items, "updated_at": datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")}, f, indent=2, ensure_ascii=False)


def _fetch_text(url: str, timeout: int = 8) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AlphaTokenSocial/2.0",
            "Accept": "application/xml, application/json, text/plain, */*",
        },
    )
    with urllib.request.urlopen(req, context=SSL_CTX, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _parse_pubdate_ts(pub_str: str) -> Optional[int]:
    if not pub_str:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(pub_str)
        return int(dt.timestamp())
    except Exception:
        return None


def fetch_google_news_rss(query: str, limit: int = 60) -> List[Dict[str, Any]]:
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=en-US&gl=US&ceid=US:en"
    results: List[Dict[str, Any]] = []
    try:
        xml_txt = _fetch_text(url, timeout=8)
        root = ET.fromstring(xml_txt)
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            ts = _parse_pubdate_ts(pub)
            src_el = item.find("source")
            src = src_el.text.strip() if (src_el is not None and src_el.text) else "Social Index"
            if title:
                pub_fmt = datetime.fromtimestamp(ts, tz=WIB).strftime("%d %b %H:%M WIB") if ts else pub
                results.append({
                    "title": title,
                    "url": link,
                    "published": pub_fmt,
                    "timestamp": ts,
                    "source": src,
                    "is_custom": False,
                })
    except Exception:
        pass
    return results


def fetch_pullpush_reddit(query: str, limit: int = 8) -> List[Dict[str, Any]]:
    url = f"https://api.pullpush.io/reddit/search/submission/?q={urllib.parse.quote(query)}&size={limit}&sort=desc"
    results: List[Dict[str, Any]] = []
    try:
        txt = _fetch_text(url, timeout=4)
        data = json.loads(txt)
        for post in data.get("data", []):
            title = (post.get("title") or "").strip()
            sub = post.get("subreddit") or "CryptoCurrency"
            perm = post.get("permalink") or ""
            score = int(post.get("score") or 0)
            comments = int(post.get("num_comments") or 0)
            ts = post.get("created_utc")
            ts_int = int(float(ts)) if ts else None
            pub = (
                datetime.fromtimestamp(ts_int, tz=WIB).strftime("%d %b %H:%M WIB")
                if ts_int
                else ""
            )
            sub_l = sub.lower()
            title_l = title.lower()
            if title and (
                any(k in sub_l for k in ("crypto", "solana", "bitcoin", "eth", "altcoin", "satoshi", "defi", "memecoin", "trading"))
                or any(k in title_l for k in CRYPTO_RELEVANCE_WORDS)
            ):
                results.append({
                    "title": title,
                    "url": f"https://www.reddit.com{perm}" if perm.startswith("/") else perm,
                    "subreddit": f"r/{sub}",
                    "score": score,
                    "comments": comments,
                    "published": pub,
                    "timestamp": ts_int,
                    "source": f"r/{sub}",
                    "is_custom": False,
                })
    except Exception:
        pass
    return results


def score_sentiment(posts: List[Dict[str, Any]]) -> Dict[str, Any]:
    bull = 0
    bear = 0
    for p in posts:
        text = (p.get("title", "") + " " + p.get("note", "")).lower()
        for w in BULLISH_WORDS:
            if w in text:
                bull += 1
        for w in BEARISH_WORDS:
            if w in text:
                bear += 1
    if bull > bear + 1:
        label = "BULLISH / HYPE AKTIF"
        tone = "bull"
    elif bull >= bear and len(posts) >= 2:
        label = "AKUMULASI / POSITIF"
        tone = "positive"
    elif bear > bull:
        label = "WASPADA / KONTROVERSI"
        tone = "bear"
    else:
        label = "NETRAL / RADAR AWAL"
        tone = "neutral"
    return {"label": label, "tone": tone, "bull_hits": bull, "bear_hits": bear}


def build_buzz_series(x_posts: List[Dict[str, Any]], r_posts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build 7-day daily and 24-hour (4h-bucket) mention series for AlphaToken Buzz Charts."""
    now_dt = datetime.now(WIB)
    today_date = now_dt.date()

    # 7-day daily buckets
    daily_map: Dict[str, Dict[str, Any]] = {}
    daily_keys: List[str] = []
    for offset in range(6, -1, -1):
        d = today_date - timedelta(days=offset)
        k = d.strftime("%Y-%m-%d")
        daily_keys.append(k)
        daily_map[k] = {
            "date": k,
            "label": d.strftime("%d %b"),
            "twitter": 0,
            "reddit": 0,
            "total": 0,
        }

    # 24h (six 4-hour slots)
    slot_base = now_dt.replace(minute=0, second=0, microsecond=0)
    slots_24h: List[Dict[str, Any]] = []
    for idx in range(5, -1, -1):
        end_dt = slot_base - timedelta(hours=idx * 4) + timedelta(hours=1)
        start_dt = end_dt - timedelta(hours=4)
        slots_24h.append({
            "label": start_dt.strftime("%H:%M"),
            "start_ts": int(start_dt.timestamp()),
            "end_ts": int(end_dt.timestamp()),
            "twitter": 0,
            "reddit": 0,
            "total": 0,
        })

    x_7d = 0
    r_7d = 0
    x_24h = 0
    r_24h = 0

    for item in x_posts:
        ts = item.get("timestamp")
        if not ts:
            continue
        dt = datetime.fromtimestamp(ts, tz=WIB)
        dk = dt.strftime("%Y-%m-%d")
        if dk in daily_map:
            daily_map[dk]["twitter"] += 1
            daily_map[dk]["total"] += 1
            x_7d += 1
        for sl in slots_24h:
            if sl["start_ts"] <= ts < sl["end_ts"]:
                sl["twitter"] += 1
                sl["total"] += 1
                x_24h += 1
                break

    for item in r_posts:
        ts = item.get("timestamp")
        if not ts:
            continue
        dt = datetime.fromtimestamp(ts, tz=WIB)
        dk = dt.strftime("%Y-%m-%d")
        if dk in daily_map:
            daily_map[dk]["reddit"] += 1
            daily_map[dk]["total"] += 1
            r_7d += 1
        for sl in slots_24h:
            if sl["start_ts"] <= ts < sl["end_ts"]:
                sl["reddit"] += 1
                sl["total"] += 1
                r_24h += 1
                break

    buzz_7d = [daily_map[k] for k in daily_keys]
    buzz_24h = [
        {"label": s["label"], "twitter": s["twitter"], "reddit": s["reddit"], "total": s["total"]}
        for s in slots_24h
    ]

    combined_7d = x_7d + r_7d
    combined_24h = x_24h + r_24h
    daily_avg_7d = combined_7d / 7.0
    spike_ratio = round(combined_24h / max(1.0, daily_avg_7d), 2)

    if spike_ratio >= 1.5 or combined_24h >= 15:
        buzz_status = "🔥 VIRAL / LONJAKAN PERBINCANGAN"
    elif combined_7d >= 20:
        buzz_status = "📈 RAMAI DIPERBINCANGKAN"
    elif combined_7d >= 5:
        buzz_status = "💬 DISKUSI MODERAT"
    else:
        buzz_status = "🌱 RADAR AWAL / SEPI"

    total_all = max(1, combined_7d)
    return {
        "buzz_7d": buzz_7d,
        "buzz_24h": buzz_24h,
        "buzz_stats": {
            "twitter_total_7d": x_7d,
            "reddit_total_7d": r_7d,
            "combined_7d": combined_7d,
            "twitter_24h": x_24h,
            "reddit_24h": r_24h,
            "combined_24h": combined_24h,
            "daily_avg_7d": round(daily_avg_7d, 1),
            "buzz_spike_ratio": spike_ratio,
            "buzz_status": buzz_status,
            "twitter_share_pct": round((x_7d / total_all) * 100.0, 1),
            "reddit_share_pct": round((r_7d / total_all) * 100.0, 1),
        },
    }


def _dedupe_posts(posts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    out = []
    for p in posts:
        key = (p.get("url") or "") + "|" + (p.get("title") or "")[:60].lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(p)
    out.sort(key=lambda x: x.get("timestamp") or 0, reverse=True)
    return out


def get_coin_social(
    symbol: str,
    name: str = "",
    twitter_url: str = "",
    extra_query: str = "",
    force: bool = False,
) -> Dict[str, Any]:
    sym = symbol.upper().strip()
    cache_key = f"{sym}|{extra_query.strip().lower()}"
    now = time.time()

    if not force and cache_key in _SOCIAL_CACHE:
        cached = _SOCIAL_CACHE[cache_key]
        if now - cached["ts"] < CACHE_TTL_SEC:
            return _merge_custom_social(sym, cached["payload"])

    clean_name = (name or sym).strip()
    q_kw = extra_query.strip() if extra_query.strip() else sym

    # 1. Twitter/X Live Mentions (unparenthesized Google News RSS for high recall)
    x_raw = fetch_google_news_rss(f"site:x.com {q_kw} crypto when:7d", limit=60)
    x_raw += fetch_google_news_rss(f"twitter {q_kw} crypto when:7d", limit=40)
    if len(x_raw) < 5 and clean_name.lower() != sym.lower():
        x_raw += fetch_google_news_rss(f"twitter {clean_name} crypto when:7d", limit=30)
    x_all = _dedupe_posts(x_raw)

    # 2. Reddit Live Threads (unparenthesized Google News RSS + fast PullPush)
    r_raw = fetch_google_news_rss(f"site:reddit.com {q_kw} crypto when:14d", limit=70)
    if len(r_raw) < 5 and clean_name.lower() != sym.lower():
        r_raw += fetch_google_news_rss(f"site:reddit.com {clean_name} crypto when:14d", limit=30)
    r_raw += fetch_pullpush_reddit(f"{q_kw} crypto", limit=8)
    r_all = _dedupe_posts(r_raw)

    buzz = build_buzz_series(x_all, r_all)

    x_display = list(x_all[:10])
    if twitter_url:
        x_display.insert(0, {
            "title": f"Akun / Komunitas X Resmi {sym} ({clean_name})",
            "url": twitter_url,
            "published": "Verified On-Chain Link",
            "timestamp": int(now),
            "source": "X.com Official",
            "is_official": True,
            "is_custom": False,
        })

    payload = {
        "symbol": sym,
        "fetched_at_wib": datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB"),
        "twitter_search_url": f"https://x.com/search?q={urllib.parse.quote('$' + sym + ' OR ' + clean_name)}&f=live",
        "reddit_search_url": f"https://www.reddit.com/search/?q={urllib.parse.quote(sym + ' crypto')}&sort=new",
        "twitter": x_display[:10],
        "reddit": r_all[:10],
        "buzz_7d": buzz["buzz_7d"],
        "buzz_24h": buzz["buzz_24h"],
        "buzz_stats": buzz["buzz_stats"],
    }

    _SOCIAL_CACHE[cache_key] = {"ts": now, "payload": payload}
    return _merge_custom_social(sym, payload)


def _merge_custom_social(sym: str, base_payload: Dict[str, Any]) -> Dict[str, Any]:
    custom_all = load_custom_social()
    user_entries = custom_all.get(sym, [])

    x_list = list(base_payload.get("twitter", []))
    r_list = list(base_payload.get("reddit", []))

    for entry in reversed(user_entries):
        item = {
            "id": entry.get("id"),
            "title": entry.get("title") or entry.get("query") or "Catatan Komunitas",
            "note": entry.get("note", ""),
            "url": entry.get("url") or "",
            "published": entry.get("added_at_wib", "Ditambahkan User"),
            "source": f"Pin User ({entry.get('platform', '').upper()})",
            "is_custom": True,
        }
        if entry.get("platform") == "twitter":
            x_list.insert(0, item)
        else:
            r_list.insert(0, item)

    sentiment = score_sentiment(x_list + r_list)
    out = dict(base_payload)
    out["twitter"] = x_list
    out["reddit"] = r_list
    out["sentiment"] = sentiment
    out["custom_count"] = len(user_entries)
    return out


def add_custom_social_entry(
    symbol: str,
    platform: str,
    url: str = "",
    title: str = "",
    note: str = "",
    custom_query: str = "",
) -> Dict[str, Any]:
    sym = symbol.upper().strip()
    plat = "twitter" if platform.lower() in {"x", "twitter", "twitter/x"} else "reddit"
    custom_all = load_custom_social()
    entries = custom_all.setdefault(sym, [])

    if url or title or note:
        entry = {
            "id": f"{plat}_{int(time.time()*1000)}",
            "platform": plat,
            "url": url.strip(),
            "title": title.strip() or (f"Sinyal {plat.upper()} untuk ${sym}"),
            "note": note.strip(),
            "query": custom_query.strip(),
            "added_at_wib": datetime.now(WIB).strftime("%d %b %H:%M WIB"),
        }
        entries.append(entry)
        save_custom_social(custom_all)

    if custom_query.strip():
        return get_coin_social(sym, name=sym, extra_query=custom_query.strip(), force=True)
    return get_coin_social(sym, name=sym, force=False)


if __name__ == "__main__":
    sample = get_coin_social("SOL", "Solana")
    print(json.dumps({
        "symbol": sample["symbol"],
        "sentiment": sample["sentiment"],
        "buzz_stats": sample["buzz_stats"],
        "buzz_7d": sample["buzz_7d"],
        "twitter_count": len(sample["twitter"]),
        "reddit_count": len(sample["reddit"]),
    }, indent=2, ensure_ascii=False))
