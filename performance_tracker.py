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
MAX_LEDGER_SIGNALS = 300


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
        "uid": f"{gen_dt.strftime('%Y%m%d_%H%M')}_{track_name}_{sym}",
        "cohort_date": cohort_date,
        "signal_time_wib": gen_dt.strftime("%Y-%m-%d %H:%M WIB"),
        "signal_epoch": int(gen_dt.timestamp()),
        "eval_target_wib": eval_dt.strftime("%Y-%m-%d 09:00 WIB"),
        "eval_target_epoch": int(eval_dt.timestamp()),
        "track": track_name,
        "chain": str(coin.get("chain") or ("sol" if addr else "cex")).lower(),
        "price_source": str(coin.get("price_source") or ("DexScreener + GeckoTerminal" if addr else "Gate.io Spot")),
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


def record_screening_cohort(
    payload: Dict[str, Any],
    top_n_per_track: int = 5,
    only_symbols: Optional[set[str]] = None,
) -> int:
    """Enroll top picks into signal_ledger.json with immutable IDs (no overwrite of active/recent signals)."""
    ledger = load_ledger()
    signals = ledger.get("signals", [])

    gen_str = payload.get("generated_at_wib") or se.now_wib().strftime("%Y-%m-%d %H:%M:%S WIB")
    try:
        gen_dt = _parse_wib_str(gen_str)
    except Exception:
        gen_dt = se.now_wib()

    gen_ep = int(gen_dt.timestamp())
    cohort_date = gen_dt.strftime("%Y-%m-%d")
    active_or_recent_syms = set()
    existing_keys = set()
    for s in signals:
        sym_u = str(s.get("symbol") or "").upper().strip()
        if not sym_u:
            continue
        existing_keys.add((s.get("cohort_date"), sym_u))
        s_ep = int(s.get("signal_epoch") or 0)
        if s.get("eval_status") != "EVALUATED_0900" or (gen_ep - s_ep) < 18 * 3600:
            active_or_recent_syms.add(sym_u)

    usdt_idr = se.safe_float(payload.get("usdt_idr"), 18450.0)
    added = 0
    enrolled_this_call = set()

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
            if not sym:
                continue
            if only_symbols is not None and sym not in only_symbols:
                continue
            if sym in enrolled_this_call or sym in active_or_recent_syms or (cohort_date, sym) in existing_keys:
                continue
            rec = _build_signal_record(coin, gen_dt, track_key, usdt_idr)
            if rec:
                signals.append(rec)
                enrolled_this_call.add(sym)
                existing_keys.add((cohort_date, sym))
                added += 1

    if added > 0:
        signals.sort(key=lambda s: (s.get("signal_epoch", 0), s.get("score", 0)), reverse=True)
        ledger["signals"] = signals[:MAX_LEDGER_SIGNALS]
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
    return se.get_unified_bars_and_live(sym, address=addr, chain=chain, cg_id=cg_id, limit=120)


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

        # Lock finalized 09:00 WIB evaluations (>6h past target) to avoid 72h kline rollover drift
        eval_target_ep = int(sig.get("eval_target_epoch") or 0)
        sig_ep = int(sig.get("signal_epoch") or now_epoch)
        already_finalized = (
            sig.get("eval_status") == "EVALUATED_0900"
            and eval_target_ep > 0
            and now_epoch >= eval_target_ep + 6 * 3600
            and se.safe_float(sig.get("eval_price_usd"), 0.0) > 0
        )
        if already_finalized:
            sig["age_hours"] = round(max(0.0, (eval_target_ep - sig_ep) / 3600.0), 2)
            evaluated_count += 1
            locked_pnl = se.safe_float(sig.get("pnl_0900_pct"), 0.0)
            locked_disc = se.safe_float(sig.get("disciplined_pnl_pct"), locked_pnl)
            locked_peak = se.safe_float(sig.get("peak_pnl_pct"), 0.0)
            locked_hit = str(sig.get("hit_status") or "").upper()
            if locked_disc > 0 or "TP" in locked_hit:
                wins += 1
            pnl_list.append(locked_pnl)
            if best_pick is None or locked_peak > best_pick["peak_pnl_pct"]:
                best_pick = {
                    "symbol": sig["symbol"],
                    "peak_pnl_pct": round(locked_peak, 2),
                    "pnl_pct": round(locked_pnl, 2),
                }
            continue

        bars, live_p = _fetch_eval_bars_and_live(sig)
        if live_p <= 0:
            live_p = se.safe_float(sig.get("current_price_usd"), ref_p)

        sig_ms = sig_ep * 1000
        eval_ms = eval_target_ep * 1000
        is_past_0900 = eval_target_ep > 0 and now_epoch >= eval_target_ep
        age_hours = round(max(0.0, (now_epoch - sig_ep) / 3600.0), 2)

        # Strict post-entry candles only (no -1h look-back bias!)
        since_bars = [b for b in bars if b["time"] >= sig_ms] if bars else []
        since_bars.sort(key=lambda b: b["time"])
        if is_past_0900:
            window_bars = [b for b in since_bars if b["time"] <= eval_ms + 3600_000] or since_bars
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

        prev_peak = se.safe_float(sig.get("peak_high_usd"), 0.0)
        prev_trough = se.safe_float(sig.get("trough_low_usd"), 0.0)
        peak_candidates = [b["high"] for b in window_bars if b.get("high", 0.0) <= ref_p * 51.0] + [eval_p, live_p, ref_p]
        if 0 < prev_peak <= ref_p * 51.0:
            peak_candidates.append(prev_peak)
        peak_high = max(peak_candidates)

        trough_candidates = [b["low"] for b in window_bars if b.get("low", 0.0) > 0] + [eval_p, live_p, ref_p]
        if 0 < prev_trough <= ref_p:
            trough_candidates.append(prev_trough)
        trough_low = min(trough_candidates)

        pnl_pct = ((eval_p - ref_p) / ref_p) * 100.0
        live_pnl_pct = ((live_p - ref_p) / ref_p) * 100.0
        peak_pnl_pct = ((peak_high - ref_p) / ref_p) * 100.0
        trough_pnl_pct = ((trough_low - ref_p) / ref_p) * 100.0
        sim_pnl_idr_1jt = 1_000_000.0 * (pnl_pct / 100.0)

        sl = se.safe_float(sig.get("sl"), ref_p * 0.9)
        tp1 = se.safe_float(sig.get("tp1"), ref_p * 1.1)
        tp2 = se.safe_float(sig.get("tp2"), ref_p * 1.25)
        tp3 = se.safe_float(sig.get("tp3"), ref_p * 1.45)
        entry_mid = se.safe_float(sig.get("entry_mid"), ref_p)
        sl_basis = entry_mid if 0 < entry_mid <= ref_p * 1.05 else ref_p

        # Chronological bar-by-bar execution simulation (no look-ahead bias)
        is_oc = sig.get("track") == "onchain_alpha" or bool(sig.get("address"))
        bep_trigger_px = ref_p * (1.10 if is_oc else 1.06)
        current_sl = sl
        hit_sl = False
        bep_moved = False
        bep_stopped = False
        hit_tp1 = False
        hit_tp2 = False
        hit_tp3 = False

        sim_ticks = list(window_bars) + [{"high": max(eval_p, live_p), "low": min(eval_p, live_p), "close": eval_p}]
        for tb_bar in sim_ticks:
            b_hi = se.safe_float(tb_bar.get("high"), eval_p)
            b_lo = se.safe_float(tb_bar.get("low"), eval_p)
            if b_lo > 0 and b_lo <= current_sl:
                if not hit_tp1 and not bep_moved:
                    hit_sl = True
                else:
                    bep_stopped = True
                break
            if b_hi >= tp1:
                hit_tp1 = True
                bep_moved = True
                current_sl = max(current_sl, ref_p)
            if b_hi >= tp2:
                hit_tp2 = True
                current_sl = max(current_sl, tp1)
            if b_hi >= tp3:
                hit_tp3 = True
                break
            if b_hi >= bep_trigger_px:
                bep_moved = True
                current_sl = max(current_sl, ref_p)

        # Fallback safeguard if historical window_bars missing but trough_low broke sl
        if not (hit_tp1 or hit_tp2 or hit_tp3 or bep_moved) and (trough_low <= sl or eval_p <= sl):
            hit_sl = True

        tp1_pct = ((tp1 - ref_p) / ref_p) * 100.0
        tp2_pct = ((tp2 - ref_p) / ref_p) * 100.0
        tp3_pct = ((tp3 - ref_p) / ref_p) * 100.0
        sl_pct = max(-25.0, ((sl - sl_basis) / max(sl_basis, 1e-12)) * 100.0)

        if hit_tp3:
            hit_status = "HIT TP3 🚀"
            disciplined_pnl_pct = 0.4 * tp1_pct + 0.4 * tp2_pct + 0.2 * tp3_pct
        elif hit_tp2:
            hit_status = "HIT TP2 🎯"
            rem = tp1_pct if bep_stopped else max(0.0, pnl_pct)
            disciplined_pnl_pct = 0.4 * tp1_pct + 0.4 * tp2_pct + 0.2 * rem
        elif hit_tp1:
            hit_status = "HIT TP1 ✅"
            rem = 0.0 if bep_stopped else max(0.0, pnl_pct)
            disciplined_pnl_pct = 0.4 * tp1_pct + 0.6 * rem
        elif hit_sl:
            hit_status = "HIT SL 🛑"
            disciplined_pnl_pct = sl_pct
        elif bep_stopped:
            hit_status = "BEP PROTECTED 🛡️"
            disciplined_pnl_pct = 0.0
        elif age_hours < 1.0 and abs(pnl_pct) <= 0.5:
            hit_status = "BARU / MENUNGGU"
            disciplined_pnl_pct = pnl_pct
        elif pnl_pct > 0.5:
            hit_status = "PROFIT (+)"
            disciplined_pnl_pct = pnl_pct
        elif -0.5 <= pnl_pct <= 0.5:
            hit_status = "FLAT / NETRAL"
            disciplined_pnl_pct = pnl_pct
        else:
            hit_status = "DRAWDOWN (-)"
            disciplined_pnl_pct = pnl_pct

        # Honest EMA20 check (never fabricate EMA20 when 1H candles are absent)
        has_valid_ema = len(bars) >= 20
        ema20 = ref_p
        if has_valid_ema:
            closes = [b["close"] for b in bars[-30:]]
            ema20 = se.compute_ema(closes, min(20, len(closes)))[-1]

        if hit_sl:
            verdict = "🛑 CUT LOSS / KELUAR"
            verdict_tone = "red"
            verdict_reason = "Harga menembus batas Stop Loss. Disiplin keluar & tunggu struktur support baru."
        elif hit_tp2 or pnl_pct >= 18.0:
            verdict = "💰 TAKE PROFIT & TRAIL"
            verdict_tone = "green"
            verdict_reason = f"Puncak mencapai +{peak_pnl_pct:.1f}% (TP2). Kunci 60–80% profit, sisakan 20% moonbag SL=BEP."
        elif hit_tp1 or bep_stopped:
            verdict = "💰 AMAN / SL=BEP"
            verdict_tone = "green"
            verdict_reason = f"Sudah menyentuh TP1/BEP (+{peak_pnl_pct:.1f}%). Sisa posisi dikawal SL impas tanpa risiko."
        elif age_hours < 1.0 and abs(pnl_pct) <= 0.5:
            verdict = "⏳ BARU MASUK / MENUNGGU"
            verdict_tone = "amber"
            verdict_reason = "Sinyal baru dibuka <1 jam dan belum bergerak; pantau antrian Limit Buy & patuhi SL."
        elif pnl_pct > 0.5 and has_valid_ema and eval_p >= ema20 * 0.99:
            verdict = "💎 POTENSI HOLD LANJUT"
            verdict_tone = "cyan"
            verdict_reason = f"Posisi untung ({pnl_pct:+.1f}%) & candle 1H bertahan di atas EMA-20. Layak HOLD ke TP1/TP2 dengan SL=BEP."
        elif pnl_pct > 0.5:
            verdict = "💎 POTENSI HOLD (PROFIT)"
            verdict_tone = "cyan"
            verdict_reason = f"Posisi untung ({pnl_pct:+.1f}%); data candle 1H terbatas sehingga kawal ketat dengan SL=BEP."
        elif -0.5 <= pnl_pct <= 0.5:
            verdict = "⏳ FLAT / PANTAU"
            verdict_tone = "amber"
            verdict_reason = "Harga masih mendatar di area entry; tunggu konfirmasi candle 1H tutup di atas EMA-20."
        elif eval_p >= sl:
            verdict = "🛡️ HOLD KETAT / PANTAU"
            verdict_tone = "amber"
            verdict_reason = f"Masih di atas SL dalam fase konsolidasi ({pnl_pct:+.1f}%). Pantau volume sesi berikutnya; pangkas jika tembus SL."
        else:
            verdict = "🛑 KURANGI RISIKO / EXIT"
            verdict_tone = "red"
            verdict_reason = "Momentum 1H melemah menembus area pertahanan bawah."

        is_win = disciplined_pnl_pct > 0 or hit_tp1
        if is_win:
            wins += 1
        pnl_list.append(pnl_pct)

        if best_pick is None or peak_pnl_pct > best_pick["peak_pnl_pct"]:
            best_pick = {"symbol": sig["symbol"], "peak_pnl_pct": round(peak_pnl_pct, 2), "pnl_pct": round(pnl_pct, 2)}

        sig.update({
            "age_hours": age_hours,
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


def _normalize_pattern(pattern: str) -> str:
    pat = str(pattern or "").upper()
    if "BREAKOUT" in pat:
        return "BREAKOUT"
    if "GOLDEN" in pat or "PULLBACK" in pat:
        return "GOLDEN POCKET / PULLBACK"
    if "BASING" in pat or "AKUMULASI" in pat or "SUPPORT" in pat:
        return "BASING / AKUMULASI"
    return "LAINNYA"


def _summarize_recap_group(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {
            "count": 0,
            "hit_tp": 0,
            "hit_sl": 0,
            "win_count": 0,
            "win_rate_pct": 0.0,
            "avg_disc_pct": 0.0,
            "avg_raw_pct": 0.0,
            "avg_peak_pct": 0.0,
            "total_disc_idr": 0.0,
            "total_raw_idr": 0.0,
            "best": None,
            "worst": None,
        }

    hit_tp = 0
    hit_sl = 0
    win_count = 0
    disc_vals: List[float] = []
    raw_vals: List[float] = []
    peak_vals: List[float] = []
    total_disc_idr = 0.0
    total_raw_idr = 0.0

    for r in rows:
        hs = str(r.get("hit_status") or "").upper()
        disc = se.safe_float(r.get("disciplined_pnl_pct"), se.safe_float(r.get("pnl_0900_pct"), 0.0))
        raw = se.safe_float(r.get("pnl_0900_pct"), se.safe_float(r.get("live_pnl_pct"), 0.0))
        peak = se.safe_float(r.get("peak_pnl_pct"), 0.0)
        disc_vals.append(disc)
        raw_vals.append(raw)
        peak_vals.append(peak)
        total_disc_idr += se.safe_float(r.get("disciplined_idr_1jt"), 1_000_000.0 * (disc / 100.0))
        total_raw_idr += se.safe_float(r.get("sim_pnl_idr_1jt"), 1_000_000.0 * (raw / 100.0))
        if "TP" in hs:
            hit_tp += 1
        elif "SL" in hs:
            hit_sl += 1
        if disc > 0 or "TP" in hs:
            win_count += 1

    best_row = max(
        rows,
        key=lambda r: (
            se.safe_float(r.get("disciplined_pnl_pct"), se.safe_float(r.get("pnl_0900_pct"), 0.0)),
            se.safe_float(r.get("peak_pnl_pct"), 0.0),
        ),
    )
    worst_row = min(
        rows,
        key=lambda r: (
            se.safe_float(r.get("disciplined_pnl_pct"), se.safe_float(r.get("pnl_0900_pct"), 0.0)),
            se.safe_float(r.get("live_pnl_pct"), 0.0),
        ),
    )
    return {
        "count": n,
        "hit_tp": hit_tp,
        "hit_sl": hit_sl,
        "win_count": win_count,
        "win_rate_pct": round((win_count / n) * 100.0, 1),
        "avg_disc_pct": round(sum(disc_vals) / n, 2),
        "avg_raw_pct": round(sum(raw_vals) / n, 2),
        "avg_peak_pct": round(sum(peak_vals) / n, 2),
        "total_disc_idr": round(total_disc_idr, 0),
        "total_raw_idr": round(total_raw_idr, 0),
        "best": {
            "symbol": best_row.get("symbol") or "-",
            "track": best_row.get("track") or "-",
            "cohort_date": best_row.get("cohort_date") or "-",
            "disciplined_pnl_pct": round(se.safe_float(best_row.get("disciplined_pnl_pct"), se.safe_float(best_row.get("pnl_0900_pct"), 0.0)), 2),
            "peak_pnl_pct": round(se.safe_float(best_row.get("peak_pnl_pct"), 0.0), 2),
        },
        "worst": {
            "symbol": worst_row.get("symbol") or "-",
            "track": worst_row.get("track") or "-",
            "cohort_date": worst_row.get("cohort_date") or "-",
            "disciplined_pnl_pct": round(se.safe_float(worst_row.get("disciplined_pnl_pct"), se.safe_float(worst_row.get("pnl_0900_pct"), 0.0)), 2),
            "live_pnl_pct": round(se.safe_float(worst_row.get("live_pnl_pct"), 0.0), 2),
        },
    }


def build_weekly_recap_data(
    ledger_payload: Dict[str, Any],
    mb_tracker: Optional[Dict[str, Any]] = None,
    days: int = 7,
) -> Dict[str, Any]:
    """Aggregate rolling 7-day screening recap by day, category, pattern, and tracker highlights."""
    today = se.now_wib().date()
    start_date = (today - timedelta(days=max(1, days) - 1)).isoformat()
    end_date = today.isoformat()

    all_sigs = ledger_payload.get("signals") or []
    weekly_sigs = []
    for s in all_sigs:
        cdate = str(s.get("cohort_date") or str(s.get("signal_time_wib") or "")[:10]).strip()
        if cdate and cdate >= start_date:
            weekly_sigs.append(s)

    if not weekly_sigs and all_sigs:
        weekly_sigs = list(all_sigs)
        dates_avail = sorted(
            str(s.get("cohort_date") or str(s.get("signal_time_wib") or "")[:10]).strip()
            for s in weekly_sigs
            if str(s.get("cohort_date") or str(s.get("signal_time_wib") or "")[:10]).strip()
        )
        if dates_avail:
            start_date = dates_avail[0]
            end_date = dates_avail[-1]

    by_day_map: Dict[str, List[Dict[str, Any]]] = {}
    for s in weekly_sigs:
        d = str(s.get("cohort_date") or str(s.get("signal_time_wib") or "")[:10]).strip() or end_date
        by_day_map.setdefault(d, []).append(s)
    by_day = []
    for d in sorted(by_day_map.keys(), reverse=True):
        item = {"date": d}
        item.update(_summarize_recap_group(by_day_map[d]))
        by_day.append(item)

    by_category = []
    for tr_key, tr_lbl in (
        ("reku_overnight", "REKU Pribadi"),
        ("multibagger_blueprint", "Multibagger 10x-30x"),
        ("onchain_alpha", "On-Chain Multi-Chain"),
    ):
        grp = [s for s in weekly_sigs if s.get("track") == tr_key]
        item = {"track": tr_key, "label": tr_lbl}
        item.update(_summarize_recap_group(grp))
        by_category.append(item)

    pat_map: Dict[str, List[Dict[str, Any]]] = {}
    for s in weekly_sigs:
        pat_lbl = _normalize_pattern(str(s.get("pattern") or ""))
        pat_map.setdefault(pat_lbl, []).append(s)
    by_pattern = []
    for pat_lbl, grp in pat_map.items():
        if not grp:
            continue
        item = {"pattern": pat_lbl}
        item.update(_summarize_recap_group(grp))
        by_pattern.append(item)
    by_pattern.sort(key=lambda x: (x["avg_disc_pct"], x["count"]), reverse=True)

    tr_items = [
        t for t in ((mb_tracker or {}).get("tracked") or [])
        if str(t.get("enrolled_date") or "") >= start_date
    ]
    if not tr_items:
        tr_items = list((mb_tracker or {}).get("tracked") or [])
    tr_cnt = len(tr_items)
    tr_tp1p = sum(1 for t in tr_items if t.get("target_status") in ("HIT_TP1", "HIT_TP2", "HIT_TP3"))
    tr_tp3 = sum(1 for t in tr_items if t.get("target_status") == "HIT_TP3")
    tr_sl = sum(1 for t in tr_items if t.get("target_status") == "HIT_SL")
    tr_peaks = [se.safe_float(t.get("peak_pnl_pct"), 0.0) for t in tr_items]
    tr_lives = [se.safe_float(t.get("live_pnl_pct"), 0.0) for t in tr_items]
    best_tr = max(tr_items, key=lambda t: se.safe_float(t.get("peak_pnl_pct"), 0.0)) if tr_items else None

    return {
        "period_start": start_date,
        "period_end": end_date,
        "days": days,
        "overall": _summarize_recap_group(weekly_sigs),
        "by_day": by_day,
        "by_category": by_category,
        "by_pattern": by_pattern,
        "tracker_7d": {
            "count": tr_cnt,
            "hit_tp1_plus": tr_tp1p,
            "hit_tp3": tr_tp3,
            "hit_sl": tr_sl,
            "avg_peak_pct": round(sum(tr_peaks) / tr_cnt, 2) if tr_cnt else 0.0,
            "avg_live_pct": round(sum(tr_lives) / tr_cnt, 2) if tr_cnt else 0.0,
            "best_symbol": best_tr.get("symbol") if best_tr else "-",
            "best_peak_pct": round(se.safe_float(best_tr.get("peak_pnl_pct"), 0.0), 2) if best_tr else 0.0,
        },
    }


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
