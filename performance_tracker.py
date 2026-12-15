# -*- coding: utf-8 -*-
"""
Screening Signal Ledger & 09:00 WIB Next-Morning Performance / Hold Evaluator.
Records recommended coins from every screening cohort and evaluates:
  - Overnight / 09:00 WIB Profit/Loss (% & simulated Rp 1,000,000 outcome)
  - Peak High & Trough Low (TP1 / TP2 / TP3 / SL hit detection)
  - Quantitative Hold vs Take-Profit vs Cut-Loss verdict based on EMA-20 & structure
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import screener_engine as se

WIB = timezone(timedelta(hours=7))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_DIR = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")
REPORTS_DIR = os.path.join(WORKSPACE_DIR, "reports")
LEDGER_PATH = os.path.join(DATA_DIR, "signal_ledger.json")


def _ensure_dir() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)


def _next_0900_wib(dt_wib: datetime) -> datetime:
    """Return the 09:00:00 WIB evaluation timestamp following dt_wib."""
    nine_am_same_day = dt_wib.replace(hour=9, minute=0, second=0, microsecond=0)
    if dt_wib < nine_am_same_day:
        return nine_am_same_day
    return nine_am_same_day + timedelta(days=1)


def _parse_wib_str(ts_str: str) -> datetime:
    clean = ts_str.replace(" WIB", "").strip()
    dt = datetime.strptime(clean, "%Y-%m-%d %H:%M:%S")
    return dt.replace(tzinfo=WIB)


def load_ledger() -> Dict[str, Any]:
    _ensure_dir()
    if os.path.exists(LEDGER_PATH):
        try:
            with open(LEDGER_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("signals"), list):
                    return data
        except Exception:
            pass
    return {"signals": [], "summary": {}, "updated_at_wib": ""}


def save_ledger(ledger: Dict[str, Any]) -> None:
    _ensure_dir()
    with open(LEDGER_PATH, "w", encoding="utf-8") as f:
        json.dump(ledger, f, indent=2, ensure_ascii=False)


def _build_signal_record(coin: Dict[str, Any], gen_dt: datetime, track_name: str, usdt_idr: float) -> Optional[Dict[str, Any]]:
    sym = str(coin.get("symbol") or "").upper().strip()
    if not sym or sym == "FIONA":
        return None
    addr = str(coin.get("address") or "").strip()
    if addr in se.EXCLUDED_ADDRESSES:
        return None

    lv = coin.get("levels") or {}
    p_usd = se.safe_float(coin.get("price_usd"), 0.0)
    if p_usd <= 0:
        return None

    p_idr = se.safe_float(coin.get("price_idr"), p_usd * usdt_idr)
    entry_low = se.safe_float(lv.get("entry_low"), p_usd * 0.97)
    entry_high = se.safe_float(lv.get("entry_high"), p_usd * 1.005)
    entry_mid = (entry_low + entry_high) / 2.0
    sl = se.safe_float(lv.get("sl"), entry_mid * 0.92)
    tp1 = se.safe_float(lv.get("tp1"), entry_mid * 1.12)
    tp2 = se.safe_float(lv.get("tp2"), entry_mid * 1.25)
    tp3 = se.safe_float(lv.get("tp3"), entry_mid * 1.45)

    eval_dt = _next_0900_wib(gen_dt)
    cohort_date = gen_dt.strftime("%Y-%m-%d")

    return {
        "uid": f"{cohort_date}_{track_name}_{sym}",
        "cohort_date": cohort_date,
        "signal_time_wib": gen_dt.strftime("%Y-%m-%d %H:%M WIB"),
        "signal_epoch": int(gen_dt.timestamp()),
        "eval_target_wib": eval_dt.strftime("%Y-%m-%d 09:00 WIB"),
        "eval_target_epoch": int(eval_dt.timestamp()),
        "track": track_name,
        "chain": str(coin.get("chain") or ("sol" if addr else "cex")).lower(),
        "coin_type": str(coin.get("coin_type") or se.classify_coin_type(sym, str(coin.get("name") or sym), track_name, str(coin.get("chain") or ("sol" if addr else "cex")))),
        "address": addr,
        "cg_id": str(coin.get("id") or sym.lower()) if not addr else "",
        "symbol": sym,
        "name": str(coin.get("name") or sym),
        "signal_price_usd": p_usd,
        "signal_price_idr": p_idr,
        "usdt_idr_at_signal": usdt_idr,
        "entry_low": entry_low,
        "entry_high": entry_high,
        "entry_mid": entry_mid,
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "pattern": str(lv.get("pattern") or "STRUKTUR AKUMULASI"),
        "waktu_entry_wib": str(lv.get("waktu_entry_wib") or ""),
        "score": int(coin.get("score") or 75),
        "in_reku": bool(coin.get("in_reku")),
        "smart_wallets": int(coin.get("smart_wallets") or 0),
    }


def record_screening_cohort(payload: Dict[str, Any], top_n_per_track: int = 5) -> int:
    """Enroll top picks from a screening run into signal_ledger.json (dedup by cohort_date + symbol)."""
    ledger = load_ledger()
    signals = ledger.get("signals", [])
    existing_keys = {(s.get("cohort_date"), s.get("symbol")) for s in signals}

    gen_str = payload.get("generated_at_wib") or se.now_wib().strftime("%Y-%m-%d %H:%M:%S WIB")
    try:
        gen_dt = _parse_wib_str(gen_str)
    except Exception:
        gen_dt = se.now_wib()

    usdt_idr = se.safe_float(payload.get("usdt_idr"), 18450.0)
    added = 0

    for track_key, field_candidates in [
        ("reku_overnight", ["reku_overnight", "reku_top_candidates"]),
        ("multibagger_blueprint", ["multibagger_blueprint", "multibagger_midcap_candidates"]),
        ("onchain_alpha", ["onchain_alpha", "onchain_solana_candidates"]),
    ]:
        items = []
        for fn in field_candidates:
            if isinstance(payload.get(fn), list) and payload.get(fn):
                items = payload[fn]
                break
        for coin in items[:top_n_per_track]:
            sym = str(coin.get("symbol") or "").upper().strip()
            key = (gen_dt.strftime("%Y-%m-%d"), sym)
            if not sym or key in existing_keys:
                continue
            rec = _build_signal_record(coin, gen_dt, track_key, usdt_idr)
            if rec:
                signals.append(rec)
                existing_keys.add(key)
                added += 1

    if added > 0:
        signals.sort(key=lambda s: (s.get("signal_epoch", 0), s.get("score", 0)), reverse=True)
        ledger["signals"] = signals[:60]
        ledger["updated_at_wib"] = se.now_wib().strftime("%Y-%m-%d %H:%M:%S WIB")
        save_ledger(ledger)
    return added


def seed_from_historical_reports() -> int:
    """Seed signal_ledger.json on cold start from local data/ or historical report JSON files."""
    ledger = load_ledger()
    if ledger.get("signals"):
        return 0

    total_added = 0
    candidate_paths = [
        os.path.join(DATA_DIR, "screening_web_latest.json"),
        os.path.join(REPORTS_DIR, "screening_20261130_2054.json"),
        os.path.join(REPORTS_DIR, "screening_web_latest.json"),
    ]
    for fpath in candidate_paths:
        if os.path.exists(fpath):
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                total_added += record_screening_cohort(data, top_n_per_track=5)
            except Exception as exc:
                print(f"[tracker] Seed {os.path.basename(fpath)} error: {exc}")
    return total_added


def _fetch_eval_bars_and_live(sig: Dict[str, Any]) -> tuple[list[dict[str, float]], float]:
    addr = sig.get("address", "")
    chain = sig.get("chain", "cex")
    sym = sig.get("symbol", "")
    cg_id = sig.get("cg_id", "")

    if addr:
        bars = se.fetch_gmgn_klines(chain or "sol", addr, resolution="1h", limit=72)
        pair = se.fetch_dexscreener_token(addr)
        live_p = se.safe_float(pair.get("priceUsd"), 0.0)
        if live_p <= 0 and bars:
            live_p = bars[-1]["close"]
        return bars, live_p
    else:
        bars = se.fetch_gateio_klines(sym, timeframe="1h", limit=72, coin_id=cg_id)
        live_p = bars[-1]["close"] if bars else 0.0
        return bars, live_p


def evaluate_all_signals(force: bool = False) -> Dict[str, Any]:
    """
    Evaluate every signal in signal_ledger.json against 09:00 WIB target (or live price
    if target 09:00 WIB is tomorrow), calculating PnL %, Peak/Trough, TP/SL hit, and Hold verdict.
    """
    seed_from_historical_reports()
    ledger = load_ledger()
    signals = ledger.get("signals", [])
    now_epoch = int(time.time())

    # Throttle full network re-eval unless forced or older than 5 minutes
    last_eval_ts = int(ledger.get("last_eval_epoch") or 0)
    if not force and last_eval_ts > 0 and (now_epoch - last_eval_ts < 300) and ledger.get("summary"):
        return ledger

    _, usdt_idr = se.fetch_reku_prices()

    evaluated_count = 0
    active_count = 0
    wins = 0
    pnl_list = []
    best_pick = None

    for sig in signals:
        if not sig.get("coin_type"):
            sig["coin_type"] = se.classify_coin_type(
                sig.get("symbol", ""),
                sig.get("name", ""),
                sig.get("track", ""),
                sig.get("chain", ""),
            )
        ref_p = se.safe_float(sig.get("signal_price_usd"), 0.0)
        if ref_p <= 0:
            continue

        bars, live_p = _fetch_eval_bars_and_live(sig)
        if live_p <= 0:
            live_p = se.safe_float(sig.get("current_price_usd"), ref_p)

        sig_ms = int(sig.get("signal_epoch", 0)) * 1000
        eval_ms = int(sig.get("eval_target_epoch", 0)) * 1000
        is_past_0900 = now_epoch >= int(sig.get("eval_target_epoch", 0))

        since_bars = [b for b in bars if b["time"] >= sig_ms - 3600_000] if bars else []
        if is_past_0900:
            window_bars = [b for b in since_bars if b["time"] <= eval_ms + 3600_000] or since_bars
            # Bar closest to 09:00 WIB
            if since_bars:
                closest = min(since_bars, key=lambda b: abs(b["time"] - eval_ms))
                eval_p = closest["close"] if abs(closest["time"] - eval_ms) <= 6 * 3600_000 else live_p
            else:
                eval_p = live_p
            eval_status = "EVALUATED_0900"
            evaluated_count += 1
        else:
            window_bars = since_bars
            eval_p = live_p
            eval_status = "LIVE_TO_0900"
            active_count += 1

        peak_high = max([b["high"] for b in window_bars] + [eval_p, live_p]) if window_bars else max(eval_p, live_p, ref_p)
        trough_low = min([b["low"] for b in window_bars] + [eval_p, live_p]) if window_bars else min(eval_p, live_p, ref_p)

        pnl_pct = ((eval_p - ref_p) / ref_p) * 100.0
        live_pnl_pct = ((live_p - ref_p) / ref_p) * 100.0
        peak_pnl_pct = ((peak_high - ref_p) / ref_p) * 100.0
        trough_pnl_pct = ((trough_low - ref_p) / ref_p) * 100.0
        sim_pnl_idr_1jt = 1_000_000.0 * (pnl_pct / 100.0)

        sl = se.safe_float(sig.get("sl"), ref_p * 0.9)
        tp1 = se.safe_float(sig.get("tp1"), ref_p * 1.1)
        tp2 = se.safe_float(sig.get("tp2"), ref_p * 1.25)
        tp3 = se.safe_float(sig.get("tp3"), ref_p * 1.45)
        entry_low = se.safe_float(sig.get("entry_low"), ref_p * 0.96)

        if peak_high >= tp3:
            hit_status = "HIT TP3 🚀"
        elif peak_high >= tp2:
            hit_status = "HIT TP2 🎯"
        elif peak_high >= tp1:
            hit_status = "HIT TP1 ✅"
        elif trough_low <= sl and eval_p < entry_low:
            hit_status = "HIT SL 🛑"
        elif pnl_pct >= 0:
            hit_status = "PROFIT (+)"
        else:
            hit_status = "DRAWDOWN (-)"

        # EMA20 check on recent 1H bars for 09:00 WIB Hold Verdict
        ema20 = ref_p
        if bars:
            closes = [b["close"] for b in bars[-30:]]
            ema20 = se.compute_ema(closes, min(20, len(closes)))[-1]

        if trough_low <= sl and eval_p < entry_low:
            verdict = "🛑 CUT LOSS / KELUAR"
            verdict_tone = "red"
            verdict_reason = "Harga menembus batas Stop Loss. Disiplin keluar & tunggu struktur support baru."
        elif peak_high >= tp2 or pnl_pct >= 18.0:
            verdict = "💰 TAKE PROFIT & TRAIL"
            verdict_tone = "green"
            verdict_reason = f"Puncak mencapai +{peak_pnl_pct:.1f}% (TP2). Kunci 60–80% profit di 09:00 WIB, sisakan 20% moonbag SL=BEP."
        elif eval_p >= ref_p and eval_p >= ema20 * 0.99:
            verdict = "💎 POTENSI HOLD LANJUT"
            verdict_tone = "cyan"
            verdict_reason = f"Posisi untung ({pnl_pct:+.1f}%) & candle 1H bertahan di atas EMA-20. Layak HOLD ke TP1/TP2 dengan SL=BEP."
        elif eval_p >= sl:
            verdict = "🛡️ HOLD KETAT / PANTAU"
            verdict_tone = "amber"
            verdict_reason = f"Masih di atas SL dalam fase konsolidasi ({pnl_pct:+.1f}%). Pantau volume sesi pagi; pangkas jika gagal tembus EMA-20."
        else:
            verdict = "🛑 KURANGI RISIKO / EXIT"
            verdict_tone = "red"
            verdict_reason = "Momentum 1H melemah di bawah area beli."

        tp1_pct = ((tp1 - ref_p) / ref_p) * 100.0
        tp2_pct = ((tp2 - ref_p) / ref_p) * 100.0
        sl_pct = ((sl - ref_p) / ref_p) * 100.0  # negative

        # Simulate disciplined Rule-of-Thumb execution (TP1 40% + BEP, TP2 40%, SL cap)
        if peak_high >= tp2:
            disciplined_pnl_pct = 0.4 * tp1_pct + 0.4 * tp2_pct + 0.2 * max(0.0, pnl_pct)
        elif peak_high >= tp1:
            disciplined_pnl_pct = 0.4 * tp1_pct + 0.6 * max(0.0, pnl_pct)
        elif trough_low <= sl:
            disciplined_pnl_pct = sl_pct
        else:
            disciplined_pnl_pct = pnl_pct

        is_win = pnl_pct > 0 or peak_high >= tp1
        if is_win:
            wins += 1
        pnl_list.append(pnl_pct)

        if best_pick is None or peak_pnl_pct > best_pick["peak_pnl_pct"]:
            best_pick = {"symbol": sig["symbol"], "peak_pnl_pct": round(peak_pnl_pct, 2), "pnl_pct": round(pnl_pct, 2)}

        sig.update({
            "eval_status": eval_status,
            "eval_price_usd": eval_p,
            "eval_price_idr": eval_p * usdt_idr,
            "current_price_usd": live_p,
            "current_price_idr": live_p * usdt_idr,
            "peak_high_usd": peak_high,
            "trough_low_usd": trough_low,
            "pnl_0900_pct": round(pnl_pct, 2),
            "disciplined_pnl_pct": round(disciplined_pnl_pct, 2),
            "live_pnl_pct": round(live_pnl_pct, 2),
            "peak_pnl_pct": round(peak_pnl_pct, 2),
            "trough_pnl_pct": round(trough_pnl_pct, 2),
            "sim_pnl_idr_1jt": round(sim_pnl_idr_1jt, 0),
            "disciplined_idr_1jt": round(1_000_000.0 * (disciplined_pnl_pct / 100.0), 0),
            "hit_status": hit_status,
            "verdict": verdict,
            "verdict_tone": verdict_tone,
            "verdict_reason": verdict_reason,
        })

    total = len(pnl_list)
    win_rate = round((wins / total) * 100.0, 1) if total > 0 else 0.0
    avg_pnl = round(sum(pnl_list) / total, 2) if total > 0 else 0.0
    avg_disc = round(sum(se.safe_float(s.get("disciplined_pnl_pct"), 0.0) for s in signals) / total, 2) if total > 0 else 0.0
    total_sim_idr = round(sum(se.safe_float(s.get("sim_pnl_idr_1jt"), 0.0) for s in signals), 0)
    total_disc_idr = round(sum(se.safe_float(s.get("disciplined_idr_1jt"), 0.0) for s in signals), 0)

    ledger["signals"] = signals
    ledger["summary"] = {
        "total_signals": total,
        "evaluated_0900_count": evaluated_count,
        "active_tracking_count": active_count,
        "win_rate_pct": win_rate,
        "avg_pnl_pct": avg_pnl,
        "avg_disciplined_pnl_pct": avg_disc,
        "total_sim_profit_idr": total_sim_idr,
        "total_disciplined_profit_idr": total_disc_idr,
        "best_pick": best_pick,
    }
    ledger["last_eval_epoch"] = now_epoch
    ledger["updated_at_wib"] = se.now_wib().strftime("%Y-%m-%d %H:%M:%S WIB")
    save_ledger(ledger)
    return ledger


if __name__ == "__main__":
    out = evaluate_all_signals(force=True)
    print(json.dumps({
        "updated_at_wib": out["updated_at_wib"],
        "summary": out["summary"],
        "sample_rows": [
            {
                "sym": s["symbol"],
                "status": s["eval_status"],
                "pnl": s["pnl_0900_pct"],
                "peak": s["peak_pnl_pct"],
                "verdict": s["verdict"],
            }
            for s in out["signals"][:8]
        ],
    }, indent=2, ensure_ascii=False))
