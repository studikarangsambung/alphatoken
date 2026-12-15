# -*- coding: utf-8 -*-
"""
Google Sheets Cloud Auto-Rekap CSV Exporter (Pure Python Stdlib)
Generates 4 UTF-8 CSV endpoints under `docs/data/sheets/` on every GitHub Actions run
for live `=IMPORTDATA(...)` ingestion into Google Sheets:
  - dashboard_summary.csv
  - screening_latest.csv
  - evaluasi_ledger.csv
  - multibagger_tracker.csv

Currency Rule:
  - IDR ONLY for coins available on REKU (`in_reku == True` or `track == "reku_overnight"`).
  - Native USD ONLY for all non-REKU coins (Solana, Base, BSC, Ethereum, Arbitrum, Global CEX).
"""

from __future__ import annotations

import csv
import json
import os
from typing import Any, Dict, List, Optional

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


def _is_reku(coin: Dict[str, Any]) -> bool:
    return bool(coin.get("in_reku")) or str(coin.get("track") or "") == "reku_overnight"


def _fmt_price_native(coin: Dict[str, Any], usd_val: Any, idr_val: Any = None, usdt_idr: float = 18450.0) -> str:
    if _is_reku(coin):
        v = se.safe_float(idr_val, 0.0) if idr_val not in (None, "", 0) else se.safe_float(usd_val, 0.0) * usdt_idr
        return tb.fmt_idr(v)
    return tb.fmt_usd(usd_val)


def export_sheets_csvs(
    screen_payload: Dict[str, Any],
    ledger_payload: Dict[str, Any],
    mb_tracker: Optional[Dict[str, Any]],
    social_bundle: Optional[Dict[str, Any]],
    out_dir: str,
) -> Dict[str, str]:
    """Export all 4 CSV datasets into `out_dir` (docs/data/sheets/) and return file map."""
    os.makedirs(out_dir, exist_ok=True)
    usdt_idr = se.safe_float(screen_payload.get("usdt_idr"), 18464.0)
    gen_wib = str(screen_payload.get("generated_at_wib") or se.now_wib().strftime("%Y-%m-%d %H:%M:%S WIB"))
    reg = screen_payload.get("market_regime") or {}
    pulse = screen_payload.get("market_pulse") or {}
    l_sum = ledger_payload.get("summary") or {}
    mb_sum = (mb_tracker or {}).get("summary") or {}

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
        ["Kurs USDT / IDR", tb.fmt_idr(usdt_idr), "Live REKU FX"],
        ["BTC Live", tb.fmt_usd(btc.get("price_usd")), f"24H: {se.safe_float(btc.get('chg_24h')):+.2f}%"],
        ["ETH Live", tb.fmt_usd(eth.get("price_usd")), f"24H: {se.safe_float(eth.get('chg_24h')):+.2f}%"],
        ["SOL Live", tb.fmt_usd(sol.get("price_usd")), f"24H: {se.safe_float(sol.get('chg_24h')):+.2f}%"],
        ["Win Rate Sinyal 24J", f"{se.safe_float(l_sum.get('win_rate_pct')):.1f}%", f"Total Sinyal: {l_sum.get('total_signals', 0)}"],
        ["Rata-Rata PnL Disiplin (TP/SL)", f"{se.safe_float(l_sum.get('avg_disciplined_pnl_pct')):+.2f}%", f"Raw PnL: {se.safe_float(l_sum.get('avg_pnl_pct')):+.2f}%"],
        ["Multibagger Aktif / Hit TP1+", f"{mb_sum.get('active', 0)} Aktif / {mb_sum.get('hit_tp1_plus', 0)} Hit TP1+", f"Hit SL: {mb_sum.get('hit_sl', 0)} | Total: {mb_sum.get('total', 0)}"],
        ["Rata-Rata Peak Tracker Bersih", f"{se.safe_float(mb_sum.get('avg_peak_pnl_pct')):+.2f}%", f"Rata2 Live: {se.safe_float(mb_sum.get('avg_live_pnl_pct')):+.2f}%"],
        ["Jadwal Auto-Update WIB", "07:33 WIB & 18:13 WIB (+ 23:43 WIB)", "GitHub Actions Off-Peak Cron"],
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
        "Contract_Address",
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
            is_rk = _is_reku(c)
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
                _fmt_price_native(c, c.get("price_usd"), c.get("price_idr"), usdt_idr),
                round(se.safe_float(c.get("chg_1h")), 2),
                round(se.safe_float(c.get("chg_24h")), 2),
                round(se.safe_float(c.get("market_cap")), 0),
                round(liq_or_vol, 0),
                _fmt_price_native(c, lv.get("entry_low"), idr_lv.get("entry_low"), usdt_idr),
                _fmt_price_native(c, lv.get("entry_high"), idr_lv.get("entry_high"), usdt_idr),
                _fmt_price_native(c, lv.get("sl"), idr_lv.get("sl"), usdt_idr),
                round(se.safe_float(lv.get("risk_pct")), 2),
                _fmt_price_native(c, lv.get("tp1"), idr_lv.get("tp1"), usdt_idr),
                _fmt_price_native(c, lv.get("tp2"), idr_lv.get("tp2"), usdt_idr),
                _fmt_price_native(c, lv.get("tp3"), idr_lv.get("tp3"), usdt_idr),
                round(se.safe_float(lv.get("rr1")), 2),
                lv.get("pattern") or "-",
                lv.get("waktu_entry_wib") or "-",
                audit_txt,
                (soc.get("analysis_x") or c.get("narasi") or "-")[:220],
                (soc.get("analysis_reddit") or "-")[:220],
                c.get("address") or "-",
            ])
    p_scr = os.path.join(out_dir, "screening_latest.csv")
    _write_csv(p_scr, scr_headers, scr_rows)

    # 3. evaluasi_ledger.csv
    led_headers = [
        "Waktu_Sinyal_WIB", "Target_Evaluasi_WIB", "Track", "Chain", "Simbol",
        "Jenis_Koin", "Mata_Uang", "Harga_Sinyal", "Harga_Audit", "Peak_PnL_Pct",
        "PnL_Raw_Pct", "PnL_Disiplin_Pct", "Status_Target", "Keputusan", "Alasan",
    ]
    sigs = sorted(
        ledger_payload.get("signals") or [],
        key=lambda x: int(x.get("signal_epoch") or 0),
        reverse=True,
    )
    led_rows: List[List[Any]] = []
    for s in sigs:
        is_rk = _is_reku(s)
        ccy = "IDR" if is_rk else "USD"
        rate = se.safe_float(s.get("usdt_idr_at_signal"), usdt_idr)
        led_rows.append([
            s.get("signal_time_wib") or "-",
            s.get("eval_target_wib") or "-",
            s.get("track") or "-",
            "REKU" if is_rk else str(s.get("chain") or "cex").upper(),
            s.get("symbol") or "-",
            s.get("coin_type") or "-",
            ccy,
            _fmt_price_native(s, s.get("signal_price_usd"), s.get("signal_price_idr"), rate),
            _fmt_price_native(s, s.get("eval_price_usd") or s.get("signal_price_usd"), s.get("eval_price_idr"), rate),
            round(se.safe_float(s.get("peak_pnl_pct")), 2),
            round(se.safe_float(s.get("pnl_0900_pct")), 2),
            round(se.safe_float(s.get("disciplined_pnl_pct")), 2),
            s.get("hit_status") or "-",
            s.get("verdict") or "-",
            (s.get("verdict_reason") or "-")[:200],
        ])
    p_led = os.path.join(out_dir, "evaluasi_ledger.csv")
    _write_csv(p_led, led_headers, led_rows)

    # 4. multibagger_tracker.csv
    mb_headers = [
        "Tanggal_Masuk", "Simbol", "Track", "Chain", "Jenis_Koin", "Mata_Uang",
        "Harga_Entry", "Harga_Live", "Peak_PnL_Pct", "Live_PnL_Pct",
        "Status_Target", "Hari_Hold", "Akumulasi_Wallet", "Berita_Harian",
    ]
    mb_items = (mb_tracker or {}).get("tracked") or []
    mb_rows: List[List[Any]] = []
    for t in mb_items:
        is_rk = _is_reku(t)
        ccy = "IDR" if is_rk else "USD"
        rate = se.safe_float(t.get("usdt_idr"), usdt_idr)
        w = t.get("wallet_accumulation") or {}
        news = t.get("daily_news") or []
        news_title = news[0].get("title", "") if news and isinstance(news[0], dict) else "-"
        mb_rows.append([
            t.get("enrolled_date") or "-",
            t.get("symbol") or "-",
            t.get("track") or "-",
            "REKU" if is_rk else str(t.get("chain") or "cex").upper(),
            t.get("coin_type") or "-",
            ccy,
            _fmt_price_native(t, t.get("entry_price_usd"), None, rate),
            _fmt_price_native(t, t.get("current_price_usd"), t.get("current_price_idr"), rate),
            round(se.safe_float(t.get("peak_pnl_pct")), 2),
            round(se.safe_float(t.get("live_pnl_pct")), 2),
            t.get("target_status") or "-",
            int(t.get("days_held") or 0),
            w.get("status_label") or w.get("mode") or "-",
            news_title[:180],
        ])
    p_mb = os.path.join(out_dir, "multibagger_tracker.csv")
    _write_csv(p_mb, mb_headers, mb_rows)

    return {
        "dashboard_summary": p_sum,
        "screening_latest": p_scr,
        "evaluasi_ledger": p_led,
        "multibagger_tracker": p_mb,
    }
