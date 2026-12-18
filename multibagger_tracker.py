# -*- coding: utf-8 -*-
"""
Daily Multibagger & On-Chain Lifecycle Tracker (Pure Python Stdlib).
Tracks enrolled Multibagger & On-Chain coins every day across:
  - Rule of Thumb checklist (Float, Vol/MC, Pattern, Risk/Reward)
  - Daily Crypto News updates via Google News RSS (never fabricated)
  - Wallet Accumulation (real GMGN/RugCheck On-Chain metrics or honest CEX Flow Proxy)
  - Live Target TP1 / TP2 / TP3 & Stop Loss (SL) lifecycle until hit or closed
Persisted in `data/multibagger_tracker.json` and exported to `docs/data/multibagger_tracker.json`.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import screener_engine as se
import social_engine as soc

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
TRACKER_PATH = os.path.join(DATA_DIR, "multibagger_tracker.json")
SCREEN_PATH = os.path.join(DATA_DIR, "screening_web_latest.json")
THROTTLE_SEC = 600  # 10 minutes
MAX_TRACKER_SANITY_PNL_PCT = 5000.0
MAX_TRACKED_COINS = 300


def load_tracker() -> Dict[str, Any]:
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(TRACKER_PATH):
        return {"tracked": [], "summary": {}, "last_updated_epoch": 0, "updated_at_wib": ""}
    try:
        with open(TRACKER_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
            if isinstance(raw, dict) and isinstance(raw.get("tracked"), list):
                return raw
    except Exception:
        pass
    return {"tracked": [], "summary": {}, "last_updated_epoch": 0, "updated_at_wib": ""}


def save_tracker(payload: Dict[str, Any]) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(TRACKER_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def _score_headline_sentiment(title: str) -> str:
    low = title.lower()
    pos = sum(1 for w in soc.BULLISH_WORDS if re.search(rf"\b{re.escape(w)}\b", low))
    neg = sum(1 for w in soc.BEARISH_WORDS if re.search(rf"\b{re.escape(w)}\b", low))
    if pos > neg:
        return "BULLISH"
    if neg > pos:
        return "BEARISH"
    return "NETRAL"


def fetch_daily_coin_news(symbol: str, name: str, limit: int = 4) -> List[Dict[str, Any]]:
    """Fetch recent crypto news headlines from Google News RSS (strict coin+crypto relevance, zero SEO spam)."""
    sym = str(symbol or "").upper().strip()
    nm = str(name or sym).strip()
    if not sym:
        return []
    is_ambig = len(sym) <= 3 or sym.lower() in soc.GENERIC_ENGLISH_NAMES
    use_nm = len(nm) >= 4 and nm.lower() != sym.lower() and nm.lower() not in soc.GENERIC_ENGLISH_NAMES
    if is_ambig and use_nm:
        query = f'("${sym}" OR "{nm}") (crypto OR token OR blockchain)'
    elif is_ambig:
        query = f'"${sym}" (crypto OR token OR blockchain)'
    else:
        query = f'("{sym}" OR "{nm}") (crypto OR token)' if use_nm else f'"{sym}" crypto token'
    raw_items = soc.fetch_google_news_rss(query, limit=14)
    filtered: List[Dict[str, Any]] = []
    seen_titles = set()
    sym_pat = re.compile(rf"(?<![a-z0-9]){re.escape(sym.lower())}(?![a-z0-9])")
    cash_pat = re.compile(rf"(?<![a-z0-9])[\$#]{re.escape(sym.lower())}(?![a-z0-9])")
    nm_l = nm.lower()

    for it in raw_items:
        title = str(it.get("title") or "").strip()
        if not title or soc.is_seo_spam_title(title):
            continue
        low = title.lower()
        if any(bad in low for bad in soc.NOISE_BLACKLIST):
            continue
        key = low[:72]
        if key in seen_titles:
            continue
        has_cash = bool(cash_pat.search(low))
        has_nm = bool(use_nm and re.search(rf"(?<![a-z0-9]){re.escape(nm_l)}(?![a-z0-9])", low))
        has_sym = bool(sym_pat.search(low))
        has_coin = (has_cash or has_nm) if is_ambig else (has_cash or has_nm or has_sym)
        has_crypto = any(
            re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", low) for w in soc.CRYPTO_RELEVANCE_WORDS
        )
        if not (has_coin and has_crypto):
            continue
        seen_titles.add(key)
        filtered.append({
            "title": title,
            "source": str(it.get("source") or "Berita Kripto"),
            "url": str(it.get("url") or ""),
            "published_wib": str(it.get("published") or ""),
            "timestamp": it.get("timestamp") or 0,
            "sentiment": _score_headline_sentiment(title),
            "critical_bear": any(cw in low for cw in soc.CRITICAL_BEAR_NEWS_WORDS),
        })
        if len(filtered) >= limit:
            break
    return filtered


def compute_wallet_accumulation(coin: Dict[str, Any], bars: List[Dict[str, float]]) -> Dict[str, Any]:
    """
    Honest wallet accumulation analysis:
      - On-Chain: GMGN / RugCheck Smart Money, Top10 %, Dev Hold %, Buy/Sell ratio
      - CEX: 24H candle buy-volume pressure proxy & EMA-20 trend
    """
    is_onchain = bool(coin.get("address")) or coin.get("track") == "onchain_alpha"
    if is_onchain:
        smart = se.safe_int(coin.get("smart_wallets"), 0)
        renowned = se.safe_int(coin.get("renowned_wallets"), 0)
        top10 = round(se.safe_float(coin.get("top_10_pct"), 0.0), 1)
        dev_hold = round(se.safe_float(coin.get("dev_hold_pct"), 0.0), 2)
        cc = bool(coin.get("creator_close"))
        buys = se.safe_int(coin.get("buys"), 0)
        sells = se.safe_int(coin.get("sells"), 0)
        buy_pct = round((buys / max(1, buys + sells)) * 100.0, 1) if (buys + sells) > 0 else 50.0
        rc_score = se.safe_int(coin.get("rugcheck_score"), -1)
        lp_lock = round(se.safe_float(coin.get("lp_locked_pct"), 0.0), 1)

        if smart >= 15 and dev_hold <= 2.5 and buy_pct >= 52.0:
            status_lbl = "AKUMULASI SMART MONEY"
            tone = "green"
        elif dev_hold > 5.0 or top10 > 35.0 or buy_pct < 44.0:
            status_lbl = "WASPADA DISTRIBUSI"
            tone = "red"
        else:
            status_lbl = "NETRAL / AKUMULASI BERTAHAP"
            tone = "amber"

        return {
            "mode": "On-Chain Wallet Audit",
            "status_label": status_lbl,
            "tone": tone,
            "smart_wallets": smart,
            "renowned_wallets": renowned,
            "top_10_pct": top10,
            "dev_hold_pct": dev_hold,
            "creator_close": cc,
            "buy_pressure_pct": buy_pct,
            "rugcheck_score": rc_score,
            "lp_locked_pct": lp_lock,
            "summary_text": (
                f"{smart} Smart Wallets (+{renowned} Elit) | Buy Pressure {buy_pct:.1f}% | "
                f"Top 10: {top10:.1f}% | Dev Hold: {dev_hold:.2f}%"
            ),
        }

    # CEX Flow Proxy (honest candle & turnover metrics without inventing wallet addresses)
    recent = bars[-24:] if bars else []
    tot_vol = sum(se.safe_float(b.get("volume"), 0.0) for b in recent)
    green_vol = sum(
        se.safe_float(b.get("volume"), 0.0)
        for b in recent
        if se.safe_float(b.get("close"), 0.0) >= se.safe_float(b.get("open"), 0.0)
    )
    green_share = round((green_vol / tot_vol) * 100.0, 1) if tot_vol > 0 else 50.0
    above_ema20 = False
    if bars:
        closes = [se.safe_float(b.get("close"), 0.0) for b in bars[-40:] if se.safe_float(b.get("close"), 0.0) > 0]
        if closes:
            ema20 = se.compute_ema(closes, min(20, len(closes)))[-1]
            above_ema20 = closes[-1] >= ema20 * 0.995

    vmc = round(se.safe_float(coin.get("vol_mc_ratio"), 0.0), 3)
    flt = round(se.safe_float(coin.get("float_pct"), 100.0), 1)
    if green_share >= 54.0 and (above_ema20 or vmc >= 0.12):
        status_lbl = "AKUMULASI VOLUME"
        tone = "green"
    elif green_share < 45.0 and not above_ema20:
        status_lbl = "TEKANAN JUAL"
        tone = "red"
    else:
        status_lbl = "KONSOLIDASI"
        tone = "amber"

    return {
        "mode": "CEX Flow Proxy",
        "status_label": status_lbl,
        "tone": tone,
        "green_vol_share_pct": green_share,
        "above_ema20": above_ema20,
        "vol_mc_ratio": vmc,
        "float_pct": flt,
        "summary_text": (
            f"Volume Beli 24J: {green_share:.1f}% | Vol/MC: {vmc * 100:.1f}% | "
            f"Float: {flt:.1f}% | EMA-20: {'Di Atas ✅' if above_ema20 else 'Konsolidasi'}"
        ),
    }


def _build_tracked_record(coin: Dict[str, Any], usdt_idr: float, now_dt: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    sym = str(coin.get("symbol") or "").upper().strip()
    addr = str(coin.get("address") or "").strip()
    if not sym or sym == "FIONA" or addr in se.EXCLUDED_ADDRESSES:
        return None
    p_usd = se.safe_float(coin.get("price_usd"), 0.0)
    if p_usd <= 0:
        return None

    dt = now_dt or se.now_wib()
    lv = coin.get("levels") or {}
    e_low = se.safe_float(lv.get("entry_low"), p_usd * 0.96)
    e_high = se.safe_float(lv.get("entry_high"), p_usd * 1.005)
    e_mid = se.safe_float(lv.get("entry_mid"), (e_low + e_high) / 2.0)
    sl = se.safe_float(lv.get("sl"), e_mid * 0.90)
    tp1 = se.safe_float(lv.get("tp1"), e_mid * 1.15)
    tp2 = se.safe_float(lv.get("tp2"), e_mid * 1.32)
    tp3 = se.safe_float(lv.get("tp3"), e_mid * 1.55)
    date_str = dt.strftime("%Y-%m-%d")
    track_name = str(coin.get("track") or ("onchain_alpha" if addr else "multibagger_blueprint"))

    return {
        "uid": f"{date_str}_{track_name}_{sym}",
        "symbol": sym,
        "name": str(coin.get("name") or sym),
        "track": track_name,
        "chain": str(coin.get("chain") or ("sol" if addr else "cex")).lower(),
        "address": addr,
        "cg_id": str(coin.get("id") or sym.lower()) if not addr else "",
        "coin_type": str(coin.get("coin_type") or se.classify_coin_type(sym, str(coin.get("name") or sym), track_name, str(coin.get("chain") or "cex"))),
        "enrolled_at_wib": dt.strftime("%Y-%m-%d %H:%M WIB"),
        "enrolled_epoch": int(dt.timestamp()),
        "enrolled_date": date_str,
        "entry_price_usd": p_usd,
        "entry_price_idr": se.safe_float(coin.get("price_idr"), p_usd * usdt_idr),
        "current_price_usd": p_usd,
        "current_price_idr": se.safe_float(coin.get("price_idr"), p_usd * usdt_idr),
        "peak_high_usd": p_usd,
        "trough_low_usd": p_usd,
        "live_pnl_pct": 0.0,
        "peak_pnl_pct": 0.0,
        "trough_pnl_pct": 0.0,
        "days_held": 0,
        "usdt_idr": usdt_idr,
        "entry_low": e_low,
        "entry_high": e_high,
        "entry_mid": e_mid,
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr1": se.safe_float(lv.get("rr1"), 1.6),
        "rr2": se.safe_float(lv.get("rr2"), 3.2),
        "rr3": se.safe_float(lv.get("rr3"), 5.2),
        "risk_pct": se.safe_float(lv.get("risk_pct"), round(((e_mid - sl) / max(e_mid, 1e-12)) * 100.0, 2)),
        "pattern": str(lv.get("pattern") or "STRUKTUR AKUMULASI"),
        "waktu_entry_wib": str(lv.get("waktu_entry_wib") or ""),
        "in_reku": bool(coin.get("in_reku")),
        "score": se.safe_int(coin.get("score"), 78),
        "float_pct": se.safe_float(coin.get("float_pct"), 100.0),
        "vol_mc_ratio": se.safe_float(coin.get("vol_mc_ratio"), 0.0),
        "market_cap": se.safe_float(coin.get("market_cap"), 0.0),
        "liquidity": se.safe_float(coin.get("liquidity"), 0.0),
        "smart_wallets": se.safe_int(coin.get("smart_wallets"), 0),
        "renowned_wallets": se.safe_int(coin.get("renowned_wallets"), 0),
        "top_10_pct": se.safe_float(coin.get("top_10_pct"), 0.0),
        "dev_hold_pct": se.safe_float(coin.get("dev_hold_pct"), 0.0),
        "creator_close": bool(coin.get("creator_close")),
        "buys": se.safe_int(coin.get("buys"), 0),
        "sells": se.safe_int(coin.get("sells"), 0),
        "rugcheck_score": se.safe_int(coin.get("rugcheck_score"), -1),
        "lp_locked_pct": se.safe_float(coin.get("lp_locked_pct"), 0.0),
        "narasi": str(coin.get("narasi") or ""),
        "catalysts": list(coin.get("catalysts") or []),
        "pillars": dict(coin.get("pillars") or {
            "float_pass": se.safe_float(coin.get("float_pct"), 100.0) >= 68.0,
            "velocity_pass": se.safe_float(coin.get("vol_mc_ratio"), 0.0) >= 0.08,
            "mcap_sweet_spot": 20_000_000 <= se.safe_float(coin.get("market_cap"), 0.0) <= 850_000_000,
            "reku_available": bool(coin.get("in_reku")),
        }),
        "target_status": "ACTIVE",
        "closed": False,
        "hits": {"tp1": None, "tp2": None, "tp3": None, "sl": None},
        "wallet_accumulation": {},
        "daily_news": [],
        "last_news_date": "",
        "daily_log": [],
    }


def enroll_from_screening(screen_payload: Dict[str, Any], max_multi: int = 6, max_onchain: int = 4) -> int:
    """Enroll top Multibagger & On-Chain candidates if not already active."""
    data = load_tracker()
    tracked = data.get("tracked", [])
    active_syms = {str(t.get("symbol") or "").upper() for t in tracked if not t.get("closed")}

    usdt_idr = se.safe_float(screen_payload.get("usdt_idr"), 18450.0)
    now_dt = se.now_wib()
    added = 0

    for track_key, cap in [("multibagger_blueprint", max_multi), ("onchain_alpha", max_onchain)]:
        for coin in (screen_payload.get(track_key) or [])[:cap]:
            sym = str(coin.get("symbol") or "").upper().strip()
            if not sym or sym in active_syms:
                continue
            rec = _build_tracked_record(coin, usdt_idr, now_dt=now_dt)
            if rec:
                tracked.insert(0, rec)
                active_syms.add(sym)
                added += 1

    if added > 0:
        data["tracked"] = tracked[:MAX_TRACKED_COINS]
        save_tracker(data)
    return added


def add_manual_coin(query: str) -> Dict[str, Any]:
    """Lookup a ticker or CA and enroll it into daily tracking immediately."""
    coin = se.lookup_custom_coin(query)
    _, usdt_idr = se.fetch_reku_prices()
    data = load_tracker()
    tracked = data.get("tracked", [])
    sym = str(coin.get("symbol") or "").upper().strip()

    existing = next((t for t in tracked if not t.get("closed") and t.get("symbol") == sym), None)
    if existing is None:
        rec = _build_tracked_record(coin, usdt_idr, now_dt=se.now_wib())
        if not rec:
            raise ValueError(f"Koin '{sym}' tidak valid untuk tracking.")
        tracked.insert(0, rec)
        data["tracked"] = tracked[:MAX_TRACKED_COINS]
        save_tracker(data)

    return update_all_tracked(force=True, fetch_news=True)


def close_tracked_coin(uid: str) -> Dict[str, Any]:
    data = load_tracker()
    for item in data.get("tracked", []):
        if item.get("uid") == uid:
            item["closed"] = True
            if item.get("target_status") == "ACTIVE":
                item["target_status"] = "CLOSED_MANUAL"
            break
    save_tracker(data)
    return update_all_tracked(force=False, fetch_news=False)


def _refresh_single_item(
    item: Dict[str, Any],
    fresh_by_sym: Dict[str, Dict[str, Any]],
    usdt_idr: float,
    today_wib: str,
    now_str: str,
    now_epoch: int,
    fetch_news: bool,
    force: bool,
) -> Dict[str, Any]:
    if item.get("closed"):
        return item

    sym = str(item.get("symbol") or "").upper()
    addr = str(item.get("address") or "").strip()
    chain = str(item.get("chain") or ("sol" if addr else "cex")).lower()

    fresh = fresh_by_sym.get(sym)
    if fresh:
        for k in (
            "market_cap", "liquidity", "float_pct", "vol_mc_ratio",
            "smart_wallets", "renowned_wallets", "top_10_pct", "dev_hold_pct",
            "creator_close", "buys", "sells", "rugcheck_score", "lp_locked_pct",
            "narasi", "catalysts",
        ):
            if k in fresh and fresh[k] not in (None, ""):
                item[k] = fresh[k]

    bars, unified_live_p = se.get_unified_bars_and_live(
        sym,
        address=addr,
        chain=chain,
        cg_id=item.get("cg_id") or sym.lower(),
        limit=120,
    )

    live_p = unified_live_p if unified_live_p > 0 else se.safe_float((fresh or {}).get("price_usd"), 0.0)
    if live_p <= 0:
        live_p = se.safe_float(item.get("current_price_usd") or item.get("entry_price_usd"), 0.0)

    entry_p = max(1e-12, se.safe_float(item.get("entry_price_usd"), live_p))
    # Reject corrupted glitch price spikes (> 50x / +5000% over entry)
    if live_p > entry_p * 51.0:
        live_p = se.safe_float(bars[-1].get("close"), entry_p) if bars else entry_p
        if live_p > entry_p * 51.0:
            live_p = entry_p

    enr_ms = int(item.get("enrolled_epoch") or now_epoch) * 1000
    # Strict post-enrollment candles only (no -1h look-back bias!)
    since_bars = [b for b in bars if b.get("time", 0) >= enr_ms] if bars else []
    since_bars.sort(key=lambda b: b.get("time", 0))

    prev_peak = se.safe_float(item.get("peak_high_usd"), entry_p)
    prev_trough = se.safe_float(item.get("trough_low_usd"), entry_p)
    bar_high = max([se.safe_float(b.get("high"), live_p) for b in since_bars if se.safe_float(b.get("high"), 0.0) <= entry_p * 51.0], default=live_p)
    bar_low = min([se.safe_float(b.get("low"), live_p) for b in since_bars], default=live_p)

    if prev_peak > entry_p * 51.0 or abs(se.safe_float(item.get("peak_pnl_pct"), 0.0)) > MAX_TRACKER_SANITY_PNL_PCT:
        prev_peak = max(bar_high, live_p, entry_p)
        item["hits"] = {"tp1": None, "tp2": None, "tp3": None, "sl": None}
        item["closed"] = False

    peak_high = max(prev_peak, bar_high, live_p, entry_p)
    trough_low = min(prev_trough if prev_trough > 0 else entry_p, bar_low if bar_low > 0 else live_p, live_p, entry_p)

    live_pnl = ((live_p - entry_p) / entry_p) * 100.0
    peak_pnl = ((peak_high - entry_p) / entry_p) * 100.0
    trough_pnl = ((trough_low - entry_p) / entry_p) * 100.0

    hits = item.setdefault("hits", {"tp1": None, "tp2": None, "tp3": None, "sl": None})
    tp1 = se.safe_float(item.get("tp1"), entry_p * 1.15)
    tp2 = se.safe_float(item.get("tp2"), entry_p * 1.32)
    tp3 = se.safe_float(item.get("tp3"), entry_p * 1.55)
    sl = se.safe_float(item.get("sl"), entry_p * 0.90)

    # Chronological TP/SL walk over post-enrollment bars + live price
    sim_bars = list(since_bars) + [{"high": live_p, "low": live_p}]
    for b_tick in sim_bars:
        hi = se.safe_float(b_tick.get("high"), live_p)
        lo = se.safe_float(b_tick.get("low"), live_p)
        if not hits.get("tp1") and not hits.get("sl") and 0 < lo <= sl:
            hits["sl"] = now_str
            break
        if not hits.get("sl"):
            if not hits.get("tp1") and hi >= tp1:
                hits["tp1"] = now_str
            if not hits.get("tp2") and hi >= tp2:
                hits["tp2"] = now_str
            if not hits.get("tp3") and hi >= tp3:
                hits["tp3"] = now_str

    if hits.get("tp3"):
        item["target_status"] = "HIT_TP3"
        item["closed"] = True
    elif hits.get("sl") and not hits.get("tp1"):
        item["target_status"] = "HIT_SL"
        item["closed"] = True
    elif hits.get("tp2"):
        item["target_status"] = "HIT_TP2"
    elif hits.get("tp1"):
        item["target_status"] = "HIT_TP1"
    else:
        item["target_status"] = "ACTIVE"

    wallet_acc = compute_wallet_accumulation(item, bars)
    item["wallet_accumulation"] = wallet_acc

    if fetch_news and (item.get("last_news_date") != today_wib or not item.get("daily_news") or force):
        news = fetch_daily_coin_news(sym, item.get("name", sym), limit=4)
        item["daily_news"] = news
        item["last_news_date"] = today_wib
    item["has_critical_bear_news"] = any(
        isinstance(n, dict) and n.get("critical_bear") for n in (item.get("daily_news") or [])
    )

    item["current_price_usd"] = live_p
    item["current_price_idr"] = live_p * usdt_idr
    item["peak_high_usd"] = peak_high
    item["trough_low_usd"] = trough_low
    item["live_pnl_pct"] = round(live_pnl, 2)
    item["peak_pnl_pct"] = round(peak_pnl, 2)
    item["trough_pnl_pct"] = round(trough_pnl, 2)
    item["days_held"] = max(0, (now_epoch - int(item.get("enrolled_epoch") or now_epoch)) // 86400)
    item["usdt_idr"] = usdt_idr

    log = item.setdefault("daily_log", [])
    snap = {
        "date": today_wib,
        "price_usd": live_p,
        "pnl_pct": round(live_pnl, 2),
        "status": item["target_status"],
        "wallet_label": wallet_acc.get("status_label", "-"),
        "news_count": len(item.get("daily_news") or []),
    }
    if log and log[-1].get("date") == today_wib:
        log[-1] = snap
    else:
        log.append(snap)
        item["daily_log"] = log[-30:]

    return item


def update_all_tracked(
    screen_payload: Optional[Dict[str, Any]] = None,
    force: bool = False,
    fetch_news: bool = True,
    enroll: bool = True,
) -> Dict[str, Any]:
    """Refresh prices, TP/SL lifecycle, wallet accumulation, and daily news for all tracked coins."""
    if screen_payload is None and os.path.exists(SCREEN_PATH):
        try:
            with open(SCREEN_PATH, "r", encoding="utf-8") as f:
                screen_payload = json.load(f)
        except Exception:
            screen_payload = None

    if screen_payload and enroll:
        enroll_from_screening(screen_payload)

    data = load_tracker()
    tracked = data.get("tracked", [])
    now_dt = se.now_wib()
    now_epoch = int(now_dt.timestamp())

    # Sanitize legacy glitch outliers (e.g. +1,000,000% CATE/CLAUDIA/STONK before Sanity Cap existed)
    for t in tracked:
        if (
            abs(se.safe_float(t.get("peak_pnl_pct"), 0.0)) > MAX_TRACKER_SANITY_PNL_PCT
            or abs(se.safe_float(t.get("live_pnl_pct"), 0.0)) > MAX_TRACKER_SANITY_PNL_PCT
        ):
            ep = max(1e-12, se.safe_float(t.get("entry_price_usd"), 0.0))
            t["peak_high_usd"] = ep
            t["current_price_usd"] = ep
            t["peak_pnl_pct"] = 0.0
            t["live_pnl_pct"] = 0.0
            t["closed"] = False
            t["hits"] = {"tp1": None, "tp2": None, "tp3": None, "sl": None}
            t["target_status"] = "ACTIVE"

    if not force and tracked and (now_epoch - int(data.get("last_updated_epoch") or 0) < THROTTLE_SEC) and data.get("summary"):
        return data

    _, usdt_idr = se.fetch_reku_prices()
    fresh_by_sym: Dict[str, Dict[str, Any]] = {}
    if screen_payload:
        for tr in ("multibagger_blueprint", "onchain_alpha", "reku_overnight"):
            for c in screen_payload.get(tr) or []:
                s = str(c.get("symbol") or "").upper()
                if s and s not in fresh_by_sym:
                    fresh_by_sym[s] = c

    today_wib = now_dt.strftime("%Y-%m-%d")
    now_str = now_dt.strftime("%Y-%m-%d %H:%M WIB")

    def worker(it: Dict[str, Any]) -> Dict[str, Any]:
        return _refresh_single_item(it, fresh_by_sym, usdt_idr, today_wib, now_str, now_epoch, fetch_news, force)

    if tracked:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            tracked = list(pool.map(worker, tracked))

    total = len(tracked)
    active_cnt = sum(1 for t in tracked if not t.get("closed"))
    hit_tp1_plus = sum(1 for t in tracked if t.get("target_status") in ("HIT_TP1", "HIT_TP2", "HIT_TP3"))
    hit_tp3 = sum(1 for t in tracked if t.get("target_status") == "HIT_TP3")
    hit_sl = sum(1 for t in tracked if t.get("target_status") == "HIT_SL")
    sane_peaks = [se.safe_float(t.get("peak_pnl_pct"), 0.0) for t in tracked if abs(se.safe_float(t.get("peak_pnl_pct"), 0.0)) <= MAX_TRACKER_SANITY_PNL_PCT]
    sane_lives = [se.safe_float(t.get("live_pnl_pct"), 0.0) for t in tracked if abs(se.safe_float(t.get("live_pnl_pct"), 0.0)) <= MAX_TRACKER_SANITY_PNL_PCT]
    avg_peak = round(sum(sane_peaks) / len(sane_peaks), 2) if sane_peaks else 0.0
    avg_live = round(sum(sane_lives) / len(sane_lives), 2) if sane_lives else 0.0

    data["tracked"] = tracked
    data["summary"] = {
        "total": total,
        "active": active_cnt,
        "hit_tp1_plus": hit_tp1_plus,
        "hit_tp3": hit_tp3,
        "hit_sl": hit_sl,
        "avg_peak_pnl_pct": avg_peak,
        "avg_live_pnl_pct": avg_live,
        "news_updated_at_wib": now_str,
    }
    data["last_updated_epoch"] = now_epoch
    data["updated_at_wib"] = now_str
    save_tracker(data)
    return data
