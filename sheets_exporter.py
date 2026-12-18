# -*- coding: utf-8 -*-
"""
Google Sheets Cloud Auto-Rekap CSV Exporter (Pure Python Stdlib)
Generates 5 UTF-8 CSV endpoints under `docs/data/sheets/` on every GitHub Actions run
for live `=IMPORTDATA(...)` ingestion into Google Sheets:
  - dashboard_summary.csv
  - screening_latest.csv
  - evaluasi_ledger.csv (Rekap Tanggal Masuk, Jam Entry Plan, TP/SL Plan %, Hold, Sudah TP %, Kena SL & Alasan)
  - multibagger_tracker.csv (Rekap Harian Lengkap dengan Tanggal Masuk, Jam Entry Plan, TP/SL Plan %, Hold, Sudah TP %, Kena SL & Alasan)
  - rekap_mingguan.csv (Rekap 7 Hari per Hari, per Kategori, per Pola, Best/Worst Pick & Simulasi Modal)

Currency Rule:
  - IDR ONLY for coins available on REKU (`in_reku == True` or `track == "reku_overnight"`).
  - Native USD ONLY for all non-REKU coins (Solana, Base, BSC, Ethereum, Arbitrum, Global CEX).
"""

from __future__ import annotations

import csv
import json
import os
from typing import Any, Dict, List, Optional, Set, Tuple

import performance_tracker as pt
import screener_engine as se
import telegram_bot as tb


def _clean_cell(val: Any) -> str:
    if val is None:
        return ""
    return str(val).replace("\r", " ").replace("\n", " ").strip()


def _write_csv(path: str, headers: List[str], rows: List[List[Any]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for r in rows:
            writer.writerow([_clean_cell(x) for x in r])


def _is_reku(coin: Dict[str, Any], reku_syms: Optional[Set[str]] = None) -> bool:
    if bool(coin.get("in_reku")) or bool((coin.get("pillars") or {}).get("reku_available")):
        return True
    if str(coin.get("track") or "") == "reku_overnight":
        return True
    sym = str(coin.get("symbol") or "").upper()
    if reku_syms and sym in reku_syms and str(coin.get("track") or "") != "onchain_alpha":
        return True
    return False


def _fmt_price_native(
    coin: Dict[str, Any],
    usd_val: Any,
    idr_val: Any = None,
    usdt_idr: float = 18450.0,
    reku_syms: Optional[Set[str]] = None,
) -> str:
    if _is_reku(coin, reku_syms):
        v = se.safe_float(idr_val, 0.0) if idr_val not in (None, "", 0) else se.safe_float(usd_val, 0.0) * usdt_idr
        return tb.fmt_idr(v)
    return tb.fmt_usd(usd_val)


def _infer_entry_window_wib(pattern: str, explicit_window: str = "") -> str:
    exp = str(explicit_window or "").strip()
    if exp:
        return exp
    pat = str(pattern or "").upper()
    if "BREAKOUT" in pat:
        return "07:35–08:45 / 18:15–20:00 WIB (Retest Pivot)"
    if "GOLDEN" in pat:
        return "07:35–08:45 / 18:15–19:30 WIB (Limit Golden Pocket)"
    return "07:35–08:45 / 18:15–19:30 WIB (DCA Support 1H)"


def _compute_plan_pcts(
    entry_p: float,
    tp1: float,
    tp2: float,
    tp3: float,
    sl: float,
) -> Tuple[str, str, float, float, float, float]:
    ep = max(entry_p, 1e-12)
    tp1_pct = max(0.0, ((tp1 - ep) / ep) * 100.0) if tp1 > 0 else 15.0
    tp2_pct = max(tp1_pct, ((tp2 - ep) / ep) * 100.0) if tp2 > 0 else 30.0
    tp3_pct = max(tp2_pct, ((tp3 - ep) / ep) * 100.0) if tp3 > 0 else 50.0
    sl_pct = min(-1.0, ((sl - ep) / ep) * 100.0) if sl > 0 else -7.5
    tp_plan_str = f"TP1 +{tp1_pct:.1f}% | TP2 +{tp2_pct:.1f}% | TP3 +{tp3_pct:.1f}%"
    sl_plan_str = f"{sl_pct:+.1f}%"
    return tp_plan_str, sl_plan_str, tp1_pct, tp2_pct, tp3_pct, sl_pct


def _build_trade_status_fields(
    entry_p: float,
    live_p: float,
    peak_p: float,
    trough_p: float,
    tp1: float,
    tp2: float,
    tp3: float,
    sl: float,
    live_pnl: float,
    peak_pnl: float,
    trough_pnl: float,
    tp1_pct: float,
    tp2_pct: float,
    tp3_pct: float,
    sl_pct: float,
    hit_status: str = "",
    target_status: str = "",
    hits: Optional[Dict[str, Any]] = None,
    verdict: str = "",
    verdict_reason: str = "",
) -> Tuple[str, str, str, str]:
    hits_d = hits or {}
    hs = str(hit_status or "").upper()
    ts = str(target_status or "").upper()

    is_tp3 = bool(hits_d.get("tp3")) or "TP3" in hs or ts == "HIT_TP3" or (tp3 > 0 and peak_p >= tp3)
    is_tp2 = bool(hits_d.get("tp2")) or "TP2" in hs or ts == "HIT_TP2" or (tp2 > 0 and peak_p >= tp2)
    is_tp1 = bool(hits_d.get("tp1")) or "TP1" in hs or ts == "HIT_TP1" or (tp1 > 0 and peak_p >= tp1)
    is_bep = "BEP PROTECTED" in hs
    is_sl = (not is_tp1 and not is_tp2 and not is_tp3 and not is_bep) and (
        bool(hits_d.get("sl")) or "HIT SL" in hs or "STOP LOSS" in hs or ts == "HIT_SL" or (sl > 0 and trough_p <= sl and trough_p > 0)
    )

    if is_tp3:
        ket_hold = "SELESAI - FULL TP (TP3)"
        sudah_tp = f"TP3 (+{tp3_pct:.1f}%)"
        kena_sl = "TIDAK"
        when = f" pada {hits_d.get('tp3')}" if hits_d.get("tp3") else ""
        alasan = f"Tembus target penuh TP3 (+{tp3_pct:.1f}%){when}; Peak tercatat {peak_pnl:+.2f}%, posisi live {live_pnl:+.2f}%."
    elif is_tp2:
        ket_hold = "HOLD MOONBAG 20% (SL di TP1)"
        sudah_tp = f"TP2 (+{tp2_pct:.1f}%)"
        kena_sl = "TIDAK"
        when = f" pada {hits_d.get('tp2')}" if hits_d.get("tp2") else ""
        alasan = f"Sudah TP1+TP2 (80% posisi diamankan di +{tp2_pct:.1f}%){when}; sisa 20% moonbag ke TP3 (+{tp3_pct:.1f}%). Live {live_pnl:+.2f}%."
    elif is_tp1:
        ket_hold = "HOLD SISA 60% (SL Geser BEP)"
        sudah_tp = f"TP1 (+{tp1_pct:.1f}%)"
        kena_sl = "TIDAK"
        when = f" pada {hits_d.get('tp1')}" if hits_d.get("tp1") else ""
        alasan = f"Sudah TP1 (40% posisi diamankan di +{tp1_pct:.1f}%){when}; sisa 60% HOLD ke TP2 (+{tp2_pct:.1f}%) dengan SL aman di BEP. Live {live_pnl:+.2f}%."
    elif is_bep:
        ket_hold = "SELESAI - BEP PROTECTED (0%)"
        sudah_tp = "0% (Impas BEP)"
        kena_sl = "BEP (0%)"
        alasan = f"Sempat naik Peak {peak_pnl:+.2f}% hingga pemicu BEP lalu berbalik ke harga impas (SL=BEP melindungi modal). Live {live_pnl:+.2f}%."
    elif is_sl:
        ket_hold = "CUT LOSS / SELESAI (KENA SL)"
        sudah_tp = "0% (Belum TP)"
        kena_sl = f"YA ({sl_pct:.1f}%)"
        when = f" pada {hits_d.get('sl')}" if hits_d.get("sl") else ""
        if verdict_reason and any(k in verdict_reason.lower() for k in ("sl", "cut", "turun", "jebol", "stop")):
            alasan = f"Kena SL{when} (Trough {trough_pnl:+.2f}%, Live {live_pnl:+.2f}%). {verdict_reason.strip()}"
        else:
            alasan = f"Harga menyentuh batas SL ({sl_pct:.1f}%){when} dengan Trough {trough_pnl:+.2f}% sehingga aturan disiplin memicu cut-loss otomatis (Live {live_pnl:+.2f}%)."
    else:
        kena_sl = "TIDAK"
        if "BARU" in hs or "FLAT" in hs or abs(live_pnl) <= 0.5:
            ket_hold = "MENUNGGU / FLAT (Area Entry)"
            sudah_tp = "0% (Menunggu)"
        elif live_pnl > 0.5:
            ket_hold = f"HOLD LANJUT (Floating +{live_pnl:.1f}%)"
            sudah_tp = f"0% (Floating +{live_pnl:.1f}%)"
        else:
            ket_hold = f"HOLD KETAT / PANTAU (Live {live_pnl:+.1f}%)"
            sudah_tp = "0% (Belum TP)"
        dist_tp1 = max(0.0, ((tp1 - live_p) / max(live_p, 1e-12)) * 100.0) if tp1 > 0 and live_p > 0 else tp1_pct
        dist_sl = ((live_p - sl) / max(live_p, 1e-12)) * 100.0 if sl > 0 and live_p > 0 else abs(sl_pct)
        base_rsn = verdict_reason.strip() if verdict_reason else "Masih berada di dalam koridor plan antara Zona Entry & TP1."
        alasan = f"Belum menyentuh TP1 (+{tp1_pct:.1f}%, jarak +{dist_tp1:.1f}%) maupun SL ({sl_pct:.1f}%, buffer {dist_sl:.1f}%). Peak {peak_pnl:+.2f}%. {base_rsn}"

    return ket_hold, sudah_tp, kena_sl, alasan[:240]


def export_sheets_csvs(
    screen_payload: Dict[str, Any],
    ledger_payload: Dict[str, Any],
    mb_tracker: Optional[Dict[str, Any]],
    social_bundle: Optional[Dict[str, Any]],
    out_dir: str,
) -> Dict[str, str]:
    """Export all 5 CSV datasets into `out_dir` (docs/data/sheets/) and return file map."""
    os.makedirs(out_dir, exist_ok=True)
    usdt_idr = se.safe_float(screen_payload.get("usdt_idr"), 18464.0)
    gen_wib = str(screen_payload.get("generated_at_wib") or se.now_wib().strftime("%Y-%m-%d %H:%M:%S WIB"))
    reg = screen_payload.get("market_regime") or {}
    pulse = screen_payload.get("market_pulse") or {}
    l_sum = ledger_payload.get("summary") or {}
    mb_sum = (mb_tracker or {}).get("summary") or {}

    reku_syms: Set[str] = {
        str(c.get("symbol") or "").upper()
        for c in ((screen_payload.get("reku_overnight") or []) + (screen_payload.get("reku_top_gainers") or []))
        if c.get("symbol")
    }
    for c in (screen_payload.get("multibagger_blueprint") or []):
        if c.get("in_reku") and c.get("symbol"):
            reku_syms.add(str(c["symbol"]).upper())

    sheet_meta_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(out_dir))), "data", "sheet_meta.json")
    sheet_url = ""
    if os.path.exists(sheet_meta_path):
        try:
            with open(sheet_meta_path, "r", encoding="utf-8") as mf:
                sheet_url = str(json.load(mf).get("url") or "")
        except Exception:
            pass

    # 1. dashboard_summary.csv
    btc = pulse.get("BTC") or {}
    eth = pulse.get("ETH") or {}
    sol = pulse.get("SOL") or {}
    sum_rows = [
        ["Update Terakhir (WIB)", gen_wib, "Sinkronisasi Otomatis Cloud 24/7"],
        ["Rezim Makro Saat Ini", reg.get("label") or "-", f"Status: {reg.get('status') or '-'}"],
        ["Fear & Greed Index", f"{reg.get('fear_greed_value', '-')} ({reg.get('fear_greed_label', '-')})", reg.get("sizing_guidance") or "-"],
        ["Strategi Rezim Aktif", (reg.get("strategy") or {}).get("playbook_summary") or reg.get("sizing_guidance") or "-", (reg.get("strategy") or {}).get("onchain_policy") or "Dinamis mengikuti F&G + BTC"],
        ["Sumber Data Harga", "Gate.io Spot (Global CEX) + REKU (Whitelist/IDR) + DexScreener/GeckoTerminal", "Single Source of Truth"],
        ["Kurs USDT / IDR", tb.fmt_idr(usdt_idr), "Live REKU FX (IDR hanya untuk koin REKU)"],
        ["BTC Live", tb.fmt_usd(btc.get("price_usd")), f"24H: {se.safe_float(btc.get('chg_24h')):+.2f}%"],
        ["ETH Live", tb.fmt_usd(eth.get("price_usd")), f"24H: {se.safe_float(eth.get('chg_24h')):+.2f}%"],
        ["SOL Live", tb.fmt_usd(sol.get("price_usd")), f"24H: {se.safe_float(sol.get('chg_24h')):+.2f}%"],
        ["Win Rate Sinyal 24J", f"{se.safe_float(l_sum.get('win_rate_pct')):.1f}%", f"Total Sinyal: {l_sum.get('total_signals', 0)}"],
        ["Rata-Rata PnL Disiplin (TP/SL)", f"{se.safe_float(l_sum.get('avg_disciplined_pnl_pct')):+.2f}%", f"Raw PnL: {se.safe_float(l_sum.get('avg_pnl_pct')):+.2f}%"],
        ["Multibagger Aktif / Hit TP1+", f"{mb_sum.get('active', 0)} Aktif / {mb_sum.get('hit_tp1_plus', 0)} Hit TP1+", f"Hit SL: {mb_sum.get('hit_sl', 0)} | Total: {mb_sum.get('total', 0)}"],
        ["Rata-Rata Peak Tracker Bersih", f"{se.safe_float(mb_sum.get('avg_peak_pnl_pct')):+.2f}%", f"Rata2 Live: {se.safe_float(mb_sum.get('avg_live_pnl_pct')):+.2f}%"],
        ["Jadwal Auto-Update WIB", "07:33, 18:13, 23:43 WIB + Minggu 20:03 WIB", "GitHub Actions Off-Peak Cron"],
        ["Dashboard Web AlphaToken", tb.DEFAULT_SITE_URL, sheet_url or "Google Sheets Linked"],
    ]
    p_sum = os.path.join(out_dir, "dashboard_summary.csv")
    _write_csv(p_sum, ["Metrik", "Nilai", "Keterangan"], sum_rows)

    # 2. screening_latest.csv
    soc_map = social_bundle or {}
    scr_headers = [
        "Update_WIB", "Rezim_Makro", "Kategori", "Chain_Bursa", "Simbol", "Nama",
        "Jenis_Koin", "Grade", "Skor", "Mata_Uang", "Harga_Live", "Chg_1H_Pct",
        "Chg_24H_Pct", "Market_Cap_USD", "Liq_atau_Vol24_USD", "Entry_Low",
        "Entry_High", "Stop_Loss", "Risk_Pct", "TP1", "TP2", "TP3", "RR_TP1",
        "Pola_1H", "Waktu_Entry_WIB", "Audit_Forensik", "Narasi_X", "Narasi_Reddit",
        "Contract_Address", "Kesiapan_Teknikal", "LP_Lock_Pct",
    ]
    scr_rows: List[List[Any]] = []
    for tr_key, tr_lbl in (
        ("onchain_alpha", "On-Chain Multi-Chain"),
        ("reku_overnight", "REKU Pribadi"),
        ("multibagger_blueprint", "Multibagger 10x-30x"),
    ):
        for c in (screen_payload.get(tr_key) or []):
            lv = c.get("levels") or {}
            idr_lv = lv.get("idr") or {}
            is_rk = _is_reku(c, reku_syms)
            ccy = "IDR" if is_rk else "USD"
            sym = str(c.get("symbol") or "")
            soc = soc_map.get(sym) or soc_map.get(str(c.get("id") or "")) or {}
            chain_bursa = (
                f"REKU ({c.get('reku_mode') or 'Spot'})" if is_rk
                else (str(c.get("chain") or "SOL").upper() if tr_key == "onchain_alpha" else "Global CEX")
            )
            liq_or_vol = se.safe_float(c.get("liquidity"), 0.0) if tr_key == "onchain_alpha" else se.safe_float(c.get("volume_24h"), 0.0)
            if tr_key == "onchain_alpha":
                audit_txt = (
                    f"{c.get('smart_wallets', 0)} Smart | {c.get('holder_count', 0)} Holders | "
                    f"Top10 {c.get('top_10_pct', 0)}% | Dev {c.get('dev_hold_pct', 0)}% | {c.get('forensic_source', '-')}"
                )
            else:
                audit_txt = f"Float {c.get('float_pct', 100)}% | Vol/MC {c.get('vol_mc_ratio', 0)}x"

            scr_rows.append([
                gen_wib,
                reg.get("status") or "-",
                tr_lbl,
                chain_bursa,
                sym,
                c.get("name") or sym,
                c.get("coin_type") or "-",
                c.get("grade") or se.grade_from_score(int(c.get("score") or 0)),
                int(c.get("score") or 0),
                ccy,
                _fmt_price_native(c, c.get("price_usd"), c.get("price_idr"), usdt_idr, reku_syms),
                round(se.safe_float(c.get("chg_1h")), 2),
                round(se.safe_float(c.get("chg_24h")), 2),
                round(se.safe_float(c.get("market_cap")), 0),
                round(liq_or_vol, 0),
                _fmt_price_native(c, lv.get("entry_low"), idr_lv.get("entry_low"), usdt_idr, reku_syms),
                _fmt_price_native(c, lv.get("entry_high"), idr_lv.get("entry_high"), usdt_idr, reku_syms),
                _fmt_price_native(c, lv.get("sl"), idr_lv.get("sl"), usdt_idr, reku_syms),
                round(se.safe_float(lv.get("risk_pct")), 2),
                _fmt_price_native(c, lv.get("tp1"), idr_lv.get("tp1"), usdt_idr, reku_syms),
                _fmt_price_native(c, lv.get("tp2"), idr_lv.get("tp2"), usdt_idr, reku_syms),
                _fmt_price_native(c, lv.get("tp3"), idr_lv.get("tp3"), usdt_idr, reku_syms),
                round(se.safe_float(lv.get("rr1")), 2),
                lv.get("pattern") or "-",
                lv.get("waktu_entry_wib") or "-",
                audit_txt,
                (soc.get("analysis_x") or c.get("narasi") or "-")[:220],
                (soc.get("analysis_reddit") or "-")[:220],
                c.get("address") or "-",
                f"{c.get('readiness_label') or (lv.get('tech_signals') or {}).get('readiness_label') or '-'} ({', '.join(c.get('tech_tags') or [])})"[:160],
                f"{se.safe_float(c.get('lp_locked_pct'), 0.0):.1f}%" if tr_key == "onchain_alpha" else "-",
            ])
    p_scr = os.path.join(out_dir, "screening_latest.csv")
    _write_csv(p_scr, scr_headers, scr_rows)

    # 3. evaluasi_ledger.csv (Rekap Lengkap 24J sesuai permintaan user + Signal_ID & Umur_Jam)
    led_headers = [
        "Tanggal_Masuk", "Jam_Sinyal_WIB", "Jam_Entry_Sesuai_Plan", "Simbol", "Kategori",
        "Chain_Bursa", "Mata_Uang", "Harga_Entry_Plan", "Harga_Live_Terbaru",
        "TP_Plan_Pct", "SL_Plan_Pct", "Live_PnL_Pct", "Peak_PnL_Pct",
        "Keterangan_Hold", "Sudah_TakeProfit_Pct", "Kena_SL", "Alasan_Detail",
        "Signal_ID", "Umur_Jam", "Status_Audit", "Sumber_Data",
    ]
    sigs = sorted(
        ledger_payload.get("signals") or [],
        key=lambda x: int(x.get("signal_epoch") or 0),
        reverse=True,
    )
    led_rows: List[List[Any]] = []
    for s in sigs:
        is_rk = _is_reku(s, reku_syms)
        ccy = "IDR" if is_rk else "USD"
        rate = se.safe_float(s.get("usdt_idr_at_signal"), usdt_idr)
        sig_time = str(s.get("signal_time_wib") or "")
        tgl_masuk = str(s.get("cohort_date") or (sig_time.split(" ")[0] if sig_time else "-"))
        jam_sinyal = sig_time.split(" ", 1)[1] if " " in sig_time else sig_time or "-"
        jam_entry_plan = _infer_entry_window_wib(str(s.get("pattern") or ""), str(s.get("waktu_entry_wib") or ""))

        entry_p = se.safe_float(s.get("entry_mid") or s.get("signal_price_usd"), 0.0)
        sig_p = se.safe_float(s.get("signal_price_usd"), entry_p)
        live_p = se.safe_float(s.get("current_price_usd") or s.get("eval_price_usd") or sig_p, sig_p)
        peak_p = se.safe_float(s.get("peak_high_usd"), live_p)
        trough_p = se.safe_float(s.get("trough_low_usd"), live_p)
        tp1 = se.safe_float(s.get("tp1"), 0.0)
        tp2 = se.safe_float(s.get("tp2"), 0.0)
        tp3 = se.safe_float(s.get("tp3"), 0.0)
        sl = se.safe_float(s.get("sl"), 0.0)

        tp_plan_str, sl_plan_str, tp1_pct, tp2_pct, tp3_pct, sl_pct = _compute_plan_pcts(sig_p, tp1, tp2, tp3, sl)
        if 0 < entry_p <= sig_p * 1.05 and sl > 0:
            sl_pct = max(-25.0, ((sl - entry_p) / max(entry_p, 1e-12)) * 100.0)
            sl_plan_str = f"{sl_pct:+.1f}%"
        live_pnl = se.safe_float(s.get("live_pnl_pct"), ((live_p - sig_p) / max(sig_p, 1e-12)) * 100.0)
        peak_pnl = se.safe_float(s.get("peak_pnl_pct"), ((peak_p - sig_p) / max(sig_p, 1e-12)) * 100.0)
        trough_pnl = se.safe_float(s.get("trough_pnl_pct"), ((trough_p - sig_p) / max(sig_p, 1e-12)) * 100.0)

        ket_hold, sudah_tp, kena_sl, alasan = _build_trade_status_fields(
            entry_p=sig_p, live_p=live_p, peak_p=peak_p, trough_p=trough_p,
            tp1=tp1, tp2=tp2, tp3=tp3, sl=sl,
            live_pnl=live_pnl, peak_pnl=peak_pnl, trough_pnl=trough_pnl,
            tp1_pct=tp1_pct, tp2_pct=tp2_pct, tp3_pct=tp3_pct, sl_pct=sl_pct,
            hit_status=str(s.get("hit_status") or ""),
            target_status="",
            hits=None,
            verdict=str(s.get("verdict") or ""),
            verdict_reason=str(s.get("verdict_reason") or ""),
        )

        cat_lbl = (
            "On-Chain Multi-Chain" if s.get("track") == "onchain_alpha"
            else ("REKU Pribadi" if s.get("track") == "reku_overnight" else "Multibagger 10x-30x")
        )
        led_rows.append([
            tgl_masuk,
            jam_sinyal,
            jam_entry_plan,
            s.get("symbol") or "-",
            cat_lbl,
            "REKU" if is_rk else str(s.get("chain") or "cex").upper(),
            ccy,
            _fmt_price_native(s, sig_p, s.get("signal_price_idr"), rate, reku_syms),
            _fmt_price_native(s, live_p, s.get("current_price_idr") or s.get("eval_price_idr"), usdt_idr, reku_syms),
            tp_plan_str,
            sl_plan_str,
            f"{live_pnl:+.2f}%",
            f"{peak_pnl:+.2f}%",
            ket_hold,
            sudah_tp,
            kena_sl,
            alasan,
            s.get("uid") or "-",
            f"{se.safe_float(s.get('age_hours'), 0.0):.1f}",
            s.get("hit_status") or s.get("eval_status") or "-",
            s.get("price_source") or ("DexScreener + GeckoTerminal" if s.get("track") == "onchain_alpha" else "Gate.io Spot"),
        ])
    p_led = os.path.join(out_dir, "evaluasi_ledger.csv")
    _write_csv(p_led, led_headers, led_rows)

    # 4. multibagger_tracker.csv (Rekap Tracker Harian Lengkap)
    mb_headers = [
        "Tanggal_Masuk", "Jam_Entry_Sesuai_Plan", "Simbol", "Kategori", "Chain_Bursa",
        "Mata_Uang", "Harga_Entry_Plan", "Harga_Live_Terbaru", "TP_Plan_Pct", "SL_Plan_Pct",
        "Live_PnL_Pct", "Peak_PnL_Pct", "Keterangan_Hold", "Sudah_TakeProfit_Pct",
        "Kena_SL", "Alasan_Detail", "Hari_Hold", "Akumulasi_Wallet", "Berita_Harian",
    ]
    mb_items = (mb_tracker or {}).get("tracked") or []
    mb_rows: List[List[Any]] = []
    for t in mb_items:
        is_rk = _is_reku(t, reku_syms)
        ccy = "IDR" if is_rk else "USD"
        rate = se.safe_float(t.get("usdt_idr"), usdt_idr)
        jam_entry_plan = _infer_entry_window_wib(str(t.get("pattern") or ""), str(t.get("waktu_entry_wib") or ""))

        entry_p = se.safe_float(t.get("entry_price_usd"), 0.0)
        live_p = se.safe_float(t.get("current_price_usd"), entry_p)
        peak_p = se.safe_float(t.get("peak_high_usd"), live_p)
        trough_p = se.safe_float(t.get("trough_low_usd"), live_p)
        tp1 = se.safe_float(t.get("tp1"), 0.0)
        tp2 = se.safe_float(t.get("tp2"), 0.0)
        tp3 = se.safe_float(t.get("tp3"), 0.0)
        sl = se.safe_float(t.get("sl"), 0.0)

        tp_plan_str, sl_plan_str, tp1_pct, tp2_pct, tp3_pct, sl_pct = _compute_plan_pcts(entry_p, tp1, tp2, tp3, sl)
        live_pnl = se.safe_float(t.get("live_pnl_pct"), 0.0)
        peak_pnl = se.safe_float(t.get("peak_pnl_pct"), 0.0)
        trough_pnl = se.safe_float(t.get("trough_pnl_pct"), 0.0)

        ket_hold, sudah_tp, kena_sl, alasan = _build_trade_status_fields(
            entry_p=entry_p, live_p=live_p, peak_p=peak_p, trough_p=trough_p,
            tp1=tp1, tp2=tp2, tp3=tp3, sl=sl,
            live_pnl=live_pnl, peak_pnl=peak_pnl, trough_pnl=trough_pnl,
            tp1_pct=tp1_pct, tp2_pct=tp2_pct, tp3_pct=tp3_pct, sl_pct=sl_pct,
            hit_status="",
            target_status=str(t.get("target_status") or "ACTIVE"),
            hits=t.get("hits") or {},
            verdict="",
            verdict_reason=str(t.get("narasi") or ""),
        )

        w = t.get("wallet_accumulation") or {}
        news = t.get("daily_news") or []
        news_title = news[0].get("title", "") if news and isinstance(news[0], dict) else "-"
        cat_lbl = (
            "On-Chain Multi-Chain" if t.get("track") == "onchain_alpha"
            else ("REKU Pribadi" if t.get("track") == "reku_overnight" else "Multibagger 10x-30x")
        )
        mb_rows.append([
            t.get("enrolled_date") or "-",
            jam_entry_plan,
            t.get("symbol") or "-",
            cat_lbl,
            "REKU" if is_rk else str(t.get("chain") or "cex").upper(),
            ccy,
            _fmt_price_native(t, entry_p, t.get("entry_price_idr"), rate, reku_syms),
            _fmt_price_native(t, live_p, t.get("current_price_idr"), usdt_idr, reku_syms),
            tp_plan_str,
            sl_plan_str,
            f"{live_pnl:+.2f}%",
            f"{peak_pnl:+.2f}%",
            ket_hold,
            sudah_tp,
            kena_sl,
            alasan,
            int(t.get("days_held") or 0),
            w.get("status_label") or w.get("mode") or "-",
            news_title[:180],
        ])
    p_mb = os.path.join(out_dir, "multibagger_tracker.csv")
    _write_csv(p_mb, mb_headers, mb_rows)

    # 5. rekap_mingguan.csv (Rekap 7 Hari per Hari, Kategori, & Pola)
    wk = pt.build_weekly_recap_data(ledger_payload, mb_tracker=mb_tracker, days=7)
    wk_headers = [
        "Bagian", "Kelompok", "Jumlah_Sinyal", "Hit_TP", "Kena_SL",
        "Win_Rate_Pct", "Avg_PnL_Disiplin_Pct", "Avg_PnL_Raw_Pct",
        "Avg_Peak_Pct", "Simulasi_1Jt_Disiplin_dan_Highlight",
    ]
    wk_rows: List[List[Any]] = []
    ov = wk.get("overall") or {}
    best_wk = ov.get("best") or {}
    worst_wk = ov.get("worst") or {}
    tr_wk = wk.get("tracker_7d") or {}

    wk_rows.append([
        "RINGKASAN 7 HARI",
        f"Total ({wk.get('period_start')} s/d {wk.get('period_end')})",
        ov.get("count", 0),
        ov.get("hit_tp", 0),
        ov.get("hit_sl", 0),
        f"{se.safe_float(ov.get('win_rate_pct')):.1f}%",
        f"{se.safe_float(ov.get('avg_disc_pct')):+.2f}%",
        f"{se.safe_float(ov.get('avg_raw_pct')):+.2f}%",
        f"{se.safe_float(ov.get('avg_peak_pct')):+.2f}%",
        f"Simulasi Rp 1 Jt/koin: {tb.fmt_signed_idr(ov.get('total_disc_idr'))} (Raw: {tb.fmt_signed_idr(ov.get('total_raw_idr'))})",
    ])
    if best_wk:
        wk_rows.append([
            "RINGKASAN 7 HARI",
            f"Best Pick: {best_wk.get('symbol', '-')} ({best_wk.get('cohort_date', '-')})",
            1, 1, 0, "100.0%",
            f"{se.safe_float(best_wk.get('disciplined_pnl_pct')):+.2f}%",
            "-",
            f"{se.safe_float(best_wk.get('peak_pnl_pct')):+.2f}%",
            f"Track: {best_wk.get('track', '-')}",
        ])
    if worst_wk:
        wk_rows.append([
            "RINGKASAN 7 HARI",
            f"Worst Pick: {worst_wk.get('symbol', '-')} ({worst_wk.get('cohort_date', '-')})",
            1, 0, 1, "0.0%",
            f"{se.safe_float(worst_wk.get('disciplined_pnl_pct')):+.2f}%",
            f"{se.safe_float(worst_wk.get('live_pnl_pct')):+.2f}%",
            "-",
            f"Track: {worst_wk.get('track', '-')}",
        ])
    wk_rows.append([
        "RINGKASAN 7 HARI",
        "Tracker Multibagger (7 Hari)",
        tr_wk.get("count", 0),
        f"{tr_wk.get('hit_tp1_plus', 0)} (TP3: {tr_wk.get('hit_tp3', 0)})",
        tr_wk.get("hit_sl", 0),
        "-",
        "-",
        f"{se.safe_float(tr_wk.get('avg_live_pct')):+.2f}%",
        f"{se.safe_float(tr_wk.get('avg_peak_pct')):+.2f}%",
        f"Top Peak: {tr_wk.get('best_symbol', '-')} ({se.safe_float(tr_wk.get('best_peak_pct')):+.2f}%)",
    ])

    for d in (wk.get("by_day") or []):
        b = d.get("best") or {}
        wk_rows.append([
            "REKAP PER HARI",
            d.get("date", "-"),
            d.get("count", 0),
            d.get("hit_tp", 0),
            d.get("hit_sl", 0),
            f"{se.safe_float(d.get('win_rate_pct')):.1f}%",
            f"{se.safe_float(d.get('avg_disc_pct')):+.2f}%",
            f"{se.safe_float(d.get('avg_raw_pct')):+.2f}%",
            f"{se.safe_float(d.get('avg_peak_pct')):+.2f}%",
            f"Best: {b.get('symbol', '-')} ({se.safe_float(b.get('disciplined_pnl_pct')):+.1f}%)",
        ])

    for c_row in (wk.get("by_category") or []):
        b = c_row.get("best") or {}
        wk_rows.append([
            "REKAP PER KATEGORI",
            c_row.get("label", "-"),
            c_row.get("count", 0),
            c_row.get("hit_tp", 0),
            c_row.get("hit_sl", 0),
            f"{se.safe_float(c_row.get('win_rate_pct')):.1f}%",
            f"{se.safe_float(c_row.get('avg_disc_pct')):+.2f}%",
            f"{se.safe_float(c_row.get('avg_raw_pct')):+.2f}%",
            f"{se.safe_float(c_row.get('avg_peak_pct')):+.2f}%",
            f"Simulasi: {tb.fmt_signed_idr(c_row.get('total_disc_idr'))} | Best: {b.get('symbol', '-')}",
        ])

    for p_row in (wk.get("by_pattern") or []):
        b = p_row.get("best") or {}
        wk_rows.append([
            "REKAP PER POLA",
            p_row.get("pattern", "-"),
            p_row.get("count", 0),
            p_row.get("hit_tp", 0),
            p_row.get("hit_sl", 0),
            f"{se.safe_float(p_row.get('win_rate_pct')):.1f}%",
            f"{se.safe_float(p_row.get('avg_disc_pct')):+.2f}%",
            f"{se.safe_float(p_row.get('avg_raw_pct')):+.2f}%",
            f"{se.safe_float(p_row.get('avg_peak_pct')):+.2f}%",
            f"Best: {b.get('symbol', '-')} ({se.safe_float(b.get('disciplined_pnl_pct')):+.1f}%)",
        ])

    p_wk = os.path.join(out_dir, "rekap_mingguan.csv")
    _write_csv(p_wk, wk_headers, wk_rows)

    return {
        "dashboard_summary": p_sum,
        "screening_latest": p_scr,
        "evaluasi_ledger": p_led,
        "multibagger_tracker": p_mb,
        "rekap_mingguan": p_wk,
    }
