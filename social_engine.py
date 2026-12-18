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
import re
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
    "crypto", "cryptocurrency", "coin", "token", "solana", "sol", "btc", "bitcoin", "eth", "ethereum",
    "defi", "memecoin", "altcoin", "binance", "upbit", "coinbase", "bybit", "okx", "dex", "whale",
    "wallet", "airdrop", "usdt", "perp", "futures", "staking", "mainnet", "testnet", "blockchain",
    "web3", "rwa", "liquidation", "pump.fun", "raydium", "jupiter", "tokenomics", "market cap",
    "bullish", "bearish", "breakout", "listing", "kripto", "kucoin", "bitget", "cryptomarkets",
}
ONCHAIN_CRYPTO_KW = {
    "solana", "sol", "memecoin", "crypto", "cryptocurrency", "pump.fun", "raydium", "jupiter",
    "dex", "wallet", "whale", "token", "coin", "bullish", "breakout", "ath", "ca", "rug", "cto",
}
GENERIC_ENGLISH_NAMES = {
    "trust", "init", "eden", "portal", "prom", "rune", "sand", "ape", "act", "poppy", "santa hat",
    "cat", "dog", "hot", "sun", "comp", "bb", "es", "one", "flow", "near", "link", "mask", "safe",
    "time", "s", "a", "h", "m", "x", "zero", "pain", "bitcoiner", "jesus", "uranus", "trump", "meme",
    "not", "two", "drb", "rat", "rats", "bat", "hei", "syn", "ai", "op", "ar", "ton", "mana", "gala",
    "lit", "gen", "job", "br", "b2", "mmt", "mon", "ff", "cookie", "usual", "shell", "useless",
}
SEO_SPAM_PATTERNS = (
    "how to sell", "how to buy", "price today", "live price & chart", "price prediction",
    "historical data & market cap", "will mint new millionaires", "where to buy", "what is the price of",
)
CRITICAL_BEAR_NEWS_WORDS = (
    "exploit", "exploited", "hacked", "hack ", "halt", "halted", "delist", "delisted", "delisting",
    "bars new", "suspend", "suspended", "rugpull", "rug pull", "bankruptcy", "insolvent", "sec lawsuit",
)
NOISE_BLACKLIST = (
    "sleep token", "vocal cover", "runescape", "mcdonald", "spider-man", "askreddit",
    "rocketleague", "charity", "divorce", "amanda seyfried", "eden hazard", "courtney love",
    "normal amount of pain", "switch2emu", "billy evans", "taurus in happiest", "gemini (mithuna)",
    "festive aurora", "gta 6", "32gb ram", "nvidia quarterly", "regret in life", "jacky jie cai",
    "theo von", "jobs in finance", "zeta global", "tealium", "completes acquisition",
    "his intuition was right", "what makes you trust", "nyse:", "nasdaq:",
    "broadridge", "proxy voting", "shareholder", "stock split", "earnings call",
    "dividend", "wall street analysts", "price target raised",
)
SHORT_TICKER_CRYPTO_WORDS = {
    "crypto", "token", "coin", "defi", "binance", "upbit", "bithumb", "bybit", "okx",
    "blockchain", "staking", "airdrop", "solana", "ethereum", "base", "bsc", "memecoin",
    "altcoin", "raydium", "jupiter", "reku", "kripto", "web3", "dex",
}
SHORT_TICKER_STOCK_NOISE = (
    "nyse", "nasdaq", "shares", "broadridge", "public companies", "shareholder",
    "proxy voting", "earnings", "dividend", "sec filing", "etf flows", "s&p 500",
)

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
            if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", text):
                bull += 1
        for w in BEARISH_WORDS:
            if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", text):
                bear += 1
        if any(cw in text for cw in CRITICAL_BEAR_NEWS_WORDS):
            bear += 3
    if bull > bear + 1 and bear == 0:
        label = "BULLISH / HYPE AKTIF"
        tone = "bull"
    elif bull >= bear and bear == 0 and len(posts) >= 2:
        label = "AKUMULASI / POSITIF"
        tone = "positive"
    elif bear > 0 or bear > bull:
        label = "WASPADA / KONTROVERSI"
        tone = "bear"
    else:
        label = "NETRAL / RADAR AWAL"
        tone = "neutral"
    return {"label": label, "tone": tone, "bull_hits": bull, "bear_hits": bear}


def is_seo_spam_title(title: str) -> bool:
    tl = (title or "").lower()
    return any(p in tl for p in SEO_SPAM_PATTERNS)


def check_critical_bear_news(
    symbol: str,
    name: str = "",
    social_entry: Optional[Dict[str, Any]] = None,
    news_items: Optional[List[Dict[str, Any]]] = None,
    address: str = "",
    is_onchain: bool = False,
) -> tuple[bool, str]:
    """Return (is_vetoed, headline) if verified coin-specific news/social contains exploit/halt/delist risk."""
    sym = str(symbol or "").upper().strip()
    clean_name = str(name or sym).strip()
    candidates: List[Dict[str, Any]] = []
    if social_entry:
        for k in ("news", "twitter", "reddit"):
            for it in (social_entry.get(k) or []):
                if isinstance(it, dict) and not it.get("is_official"):
                    candidates.append(it)
    if news_items:
        for it in news_items:
            if isinstance(it, dict):
                candidates.append(it)

    major_l1_syms = {"BTC", "ETH", "SOL", "BNB", "AVAX", "ADA", "XRP", "DOT", "LINK", "TON", "SUI", "NEAR", "ATOM", "HBAR", "LTC"}
    for it in candidates:
        title = str(it.get("title") or "").strip()
        if not title or is_seo_spam_title(title):
            continue
        tl = title.lower()
        matched_kws = [kw for kw in CRITICAL_BEAR_NEWS_WORDS if kw in tl]
        if not matched_kws:
            continue
        # Major L1 ecosystems shouldn't be vetoed by "rug pull on a Solana-based memecoin" headlines
        if not is_onchain and sym in major_l1_syms and all(kw in {"rugpull", "rug pull"} for kw in matched_kws):
            continue
        # Ensure the critical headline actually refers to this coin (prevent collateral hits)
        if _is_relevant_post(title, sym, clean_name, is_crypto_sub=True, is_onchain=is_onchain, address=address):
            return True, title
    return False, ""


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


def _is_relevant_post(
    title: str,
    sym: str,
    clean_name: str,
    is_crypto_sub: bool = False,
    is_onchain: bool = False,
    address: str = "",
) -> bool:
    if not title:
        return False
    tl = title.lower()
    if any(bad in tl for bad in NOISE_BLACKLIST) or is_seo_spam_title(tl):
        return False

    sl = sym.lower().strip()
    nl = (clean_name or "").lower().strip()
    if address and len(address) >= 12 and address.lower() in tl:
        return True

    if len(sl) <= 2 or sl in GENERIC_ENGLISH_NAMES:
        if any(st in tl for st in SHORT_TICKER_STOCK_NOISE):
            return False

    has_cashtag = bool(
        re.search(rf"(?<![a-z0-9])[\$#]{re.escape(sl)}(?![a-z0-9])", tl)
        or f"{sl}/usdt" in tl
        or f"{sl}/usd" in tl
        or f"{sl}/idr" in tl
    )
    if has_cashtag:
        return True

    has_sym = len(sl) >= 2 and bool(re.search(rf"(?<![a-z0-9]){re.escape(sl)}(?![a-z0-9])", tl))
    has_name = (
        len(nl) >= 4
        and nl != sl
        and nl not in GENERIC_ENGLISH_NAMES
        and bool(re.search(rf"(?<![a-z0-9]){re.escape(nl)}(?![a-z0-9])", tl))
    )

    # Short (<= 3 chars) or common English-word tickers (e.g. NOT, BAT, TWO, DRB, LIT)
    # MUST match cashtag ($NOT) or explicit project name (Notcoin) + crypto context.
    is_ambiguous_sym = len(sl) <= 3 or sl in GENERIC_ENGLISH_NAMES
    if is_ambiguous_sym:
        if not has_name:
            return False
        has_crypto_ctx = is_crypto_sub or any(
            re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", tl)
            for w in (ONCHAIN_CRYPTO_KW if is_onchain else CRYPTO_RELEVANCE_WORDS)
        )
        return has_crypto_ctx

    if is_onchain:
        if sl in GENERIC_ENGLISH_NAMES or nl in GENERIC_ENGLISH_NAMES:
            return False
        has_oc_kw = is_crypto_sub or any(
            re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", tl) for w in ONCHAIN_CRYPTO_KW
        )
        return (has_sym or has_name) and has_oc_kw

    has_crypto = is_crypto_sub or any(
        re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", tl) for w in CRYPTO_RELEVANCE_WORDS
    )
    return (has_sym or has_name) and has_crypto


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


def _build_social_analysis(
    sym: str,
    x_list: List[Dict[str, Any]],
    r_list: List[Dict[str, Any]],
    news_list: List[Dict[str, Any]],
    buzz_stats: Dict[str, Any],
    sentiment: Dict[str, Any],
    twitter_url: str = "",
) -> tuple[str, str]:
    x24 = int(buzz_stats.get("twitter_24h") or 0)
    x7 = int(buzz_stats.get("twitter_total_7d") or buzz_stats.get("twitter_7d") or 0)
    r24 = int(buzz_stats.get("reddit_24h") or 0)
    r7 = int(buzz_stats.get("reddit_total_7d") or buzz_stats.get("reddit_7d") or 0)
    sent_lbl = sentiment.get("label") or "NETRAL"

    real_tweets = [p for p in x_list if not p.get("is_official")]
    if real_tweets:
        top_x = real_tweets[0]
        snip_x = (top_x.get("title") or "").replace(" - X", "").strip()
        if len(snip_x) > 165:
            snip_x = snip_x[:162] + "..."
        analysis_x = f"[{sent_lbl} · {x24} post 24J / {x7} post 7H] Sorotan X: \"{snip_x}\""
    elif twitter_url:
        analysis_x = f"Komunitas X resmi ${sym} aktif; belum ada tweet publik tambahan di indeks RSS 7H."
    else:
        analysis_x = f"Belum ada tweet publik terindeks di radar RSS (7H) untuk ${sym} — cek Cari Live X.com."

    if r_list:
        top_r = r_list[0]
        snip_r = (top_r.get("title") or "").replace(" - Reddit", "").strip()
        if len(snip_r) > 165:
            snip_r = snip_r[:162] + "..."
        src_r = top_r.get("source") or "Reddit"
        analysis_reddit = f"[{r24} thread 24J / {r7} thread 7H] {src_r}: \"{snip_r}\""
    elif news_list:
        top_n = news_list[0]
        snip_n = (top_n.get("title") or "").strip()
        if len(snip_n) > 160:
            snip_n = snip_n[:157] + "..."
        analysis_reddit = f"Belum ada thread kripto spesifik ${sym} di Reddit (30H); berita terkait: \"{snip_n}\""
    else:
        analysis_reddit = f"Belum ada thread kripto spesifik ${sym} di Reddit (14–30H)."

    return analysis_x, analysis_reddit


def get_coin_social(
    symbol: str,
    name: str = "",
    twitter_url: str = "",
    extra_query: str = "",
    force: bool = False,
    address: str = "",
    is_onchain: bool = False,
) -> Dict[str, Any]:
    sym = symbol.upper().strip()
    cache_key = f"{sym}|{extra_query.strip().lower()}|{'oc' if is_onchain else 'cex'}"
    now = time.time()

    if not force and cache_key in _SOCIAL_CACHE:
        cached = _SOCIAL_CACHE[cache_key]
        if now - cached["ts"] < CACHE_TTL_SEC:
            return _merge_custom_social(sym, cached["payload"], twitter_url=twitter_url)

    clean_name = (name or sym).strip()
    q_kw = extra_query.strip() if extra_query.strip() else sym
    use_name = (
        clean_name.lower() != q_kw.lower()
        and len(clean_name) >= 4
        and clean_name.lower() not in GENERIC_ENGLISH_NAMES
    )

    # 1. Twitter/X Live Mentions (targeted queries + strict crypto filter)
    is_ambig = len(sym) <= 3 or sym.lower() in GENERIC_ENGLISH_NAMES
    x_raw: List[Dict[str, Any]] = []
    if is_onchain:
        if address:
            x_raw += fetch_google_news_rss(f'site:x.com ("${sym}" OR "{address}") when:7d', limit=30)
        x_raw += fetch_google_news_rss(f'site:x.com "${sym}" solana when:7d', limit=30)
        x_raw += fetch_google_news_rss(f'site:x.com "${sym}" memecoin when:7d', limit=25)
    else:
        name_clause = f' OR "{clean_name}"' if use_name else ""
        if is_ambig:
            x_raw += fetch_google_news_rss(f'site:x.com ("${q_kw}"{name_clause}) crypto when:7d', limit=45)
        else:
            x_raw += fetch_google_news_rss(f'site:x.com ("${q_kw}"{name_clause} OR "{q_kw} crypto") when:7d', limit=45)
            if len(x_raw) < 4:
                x_raw += fetch_google_news_rss(f'site:x.com {q_kw} crypto when:7d', limit=30)

    x_filtered = [
        p for p in x_raw
        if _is_relevant_post(p.get("title", ""), sym, clean_name, is_crypto_sub=False, is_onchain=is_onchain, address=address)
    ]
    x_all = _dedupe_posts(x_filtered)

    # 2. Reddit Live Threads (crypto subreddits + broad crypto-filtered Reddit)
    r_raw: List[Dict[str, Any]] = []
    q_sub = clean_name if use_name else f'"{sym}"'
    for item in fetch_google_news_rss(f'site:reddit.com/r/CryptoCurrency {q_sub} when:30d', limit=25):
        item["_crypto_sub"] = True
        r_raw.append(item)
    sub_second = "solana" if is_onchain else "defi"
    for item in fetch_google_news_rss(f'site:reddit.com/r/{sub_second} {q_sub} when:30d', limit=25):
        item["_crypto_sub"] = True
        r_raw.append(item)
    if not is_onchain:
        if not is_ambig:
            r_raw += fetch_google_news_rss(f"site:reddit.com {q_kw} crypto when:14d", limit=35)
        if use_name:
            r_raw += fetch_google_news_rss(f'site:reddit.com "{clean_name}" crypto when:14d', limit=25)
        elif is_ambig:
            r_raw += fetch_google_news_rss(f'site:reddit.com "${q_kw}" crypto when:14d', limit=25)
    else:
        r_raw += fetch_google_news_rss(f'site:reddit.com "${q_kw}" (solana OR base OR memecoin) when:14d', limit=25)

    pp_kw = clean_name if (is_ambig and use_name) else f"${q_kw}" if is_ambig else q_kw
    for pp in fetch_pullpush_reddit(f"{pp_kw} {'solana' if is_onchain else 'crypto'}", limit=8):
        pp["_crypto_sub"] = True
        r_raw.append(pp)

    r_filtered: List[Dict[str, Any]] = []
    for p in r_raw:
        is_csub = bool(p.pop("_crypto_sub", False))
        if _is_relevant_post(p.get("title", ""), sym, clean_name, is_crypto_sub=is_csub, is_onchain=is_onchain, address=address):
            r_filtered.append(p)
    r_all = _dedupe_posts(r_filtered)

    # 3. Verified Crypto News Catalysts (filtered)
    news_raw: List[Dict[str, Any]] = []
    if not is_onchain:
        news_q = f'("{clean_name}" OR "${q_kw}") (crypto OR blockchain OR defi OR token) when:7d' if use_name else f'("${q_kw}" OR "{q_kw} token") (crypto OR blockchain OR defi) when:7d'
        news_raw = fetch_google_news_rss(news_q, limit=25)
    news_all = _dedupe_posts([
        n for n in news_raw
        if _is_relevant_post(n.get("title", ""), sym, clean_name, is_crypto_sub=False, is_onchain=is_onchain, address=address)
    ])[:5]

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
        "name": clean_name,
        "address": address,
        "is_onchain": bool(is_onchain),
        "fetched_at_wib": datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB"),
        "twitter_search_url": f"https://x.com/search?q={urllib.parse.quote('$' + sym + ' OR ' + clean_name)}&f=live",
        "reddit_search_url": f"https://www.reddit.com/search/?q={urllib.parse.quote(sym + ' crypto')}&sort=new",
        "twitter": x_display[:10],
        "reddit": r_all[:10],
        "news": news_all,
        "buzz_7d": buzz["buzz_7d"],
        "buzz_24h": buzz["buzz_24h"],
        "buzz_stats": buzz["buzz_stats"],
    }

    _SOCIAL_CACHE[cache_key] = {"ts": now, "payload": payload}
    return _merge_custom_social(sym, payload, twitter_url=twitter_url)


def _merge_custom_social(sym: str, base_payload: Dict[str, Any], twitter_url: str = "") -> Dict[str, Any]:
    custom_all = load_custom_social()
    user_entries = custom_all.get(sym, [])

    x_list = list(base_payload.get("twitter", []))
    r_list = list(base_payload.get("reddit", []))
    news_list = list(base_payload.get("news", []))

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

    sentiment = score_sentiment(x_list + r_list + news_list)
    analysis_x, analysis_reddit = _build_social_analysis(
        sym,
        x_list,
        r_list,
        news_list,
        base_payload.get("buzz_stats") or {},
        sentiment,
        twitter_url=twitter_url,
    )
    out = dict(base_payload)
    out["twitter"] = x_list
    out["reddit"] = r_list
    out["news"] = news_list
    out["sentiment"] = sentiment
    out["analysis_x"] = analysis_x
    out["analysis_reddit"] = analysis_reddit
    out["custom_count"] = len(user_entries)
    veto, veto_reason = check_critical_bear_news(
        sym,
        str(base_payload.get("name") or sym),
        social_entry=out,
        address=str(base_payload.get("address") or ""),
        is_onchain=bool(base_payload.get("is_onchain")),
    )
    out["critical_bear_veto"] = veto
    out["critical_bear_reason"] = veto_reason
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
