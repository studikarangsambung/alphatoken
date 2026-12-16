# -*- coding: utf-8 -*-
"""
Autonomous Cloud Runner for AlphaToken (GitHub Actions / Laptop-Free Mode).
Runs:
  1) 3-Track Screening (REKU IDR, Multibagger, Cloud On-Chain)
  2) Signal Ledger Enrollment & 09:00 WIB Morning PnL/Hold Evaluation
  3) Parallel Pre-computed 1H OHLCV charts & Twitter/X + Reddit Buzz snapshots
  4) Exports complete static site bundle to `docs/` for GitHub Pages!
"""

from __future__ import annotations

import argparse
import concurrent.futures
from datetime import datetime
import json
import os
import re
import shutil
from typing import Any, Dict

import performance_tracker as pt
import screener_engine as se
import sheets_exporter as shx
import social_engine as soc
import supabase_sync as sb
import telegram_bot as tb
import multibagger_tracker as mt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DOCS_DIR = os.path.join(BASE_DIR, "docs")
DOCS_DATA_DIR = os.path.join(DOCS_DIR, "data")
SCREEN_PATH = os.path.join(DATA_DIR, "screening_web_latest.json")
LEGACY_SCREEN_PATH = os.path.join(os.path.dirname(BASE_DIR), "reports", "screening_web_latest.json")
DISPATCH_LOG_PATH = os.path.join(DATA_DIR, "telegram_dispatch_log.json")


def _load_dispatch_log() -> Dict[str, Any]:
    if os.path.exists(DISPATCH_LOG_PATH):
        try:
            with open(DISPATCH_LOG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("sent"), dict):
                    return data
        except Exception:
            pass
    return {"sent": {}}


def _save_dispatch_log(log: Dict[str, Any]) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    sent = log.get("sent") or {}
    if len(sent) > 90:
        keys = sorted(sent.keys())[-90:]
        sent = {k: sent[k] for k in keys}
    with open(DISPATCH_LOG_PATH, "w", encoding="utf-8") as f:
        json.dump({"sent": sent}, f, indent=2, ensure_ascii=False)


def _is_stale_schedule_window(nt: str, now_wib: datetime) -> bool:
    """Return True if a delayed GitHub schedule trigger fired outside its valid WIB window."""
    if nt == "evaluate":
        return not (6 <= now_wib.hour <= 11)
    if nt == "screen":
        return not (16 <= now_wib.hour <= 22)
    if nt == "weekly":
        return not (now_wib.weekday() == 6 and 18 <= now_wib.hour <= 23)
    return False


def _safe_sym_slug(symbol: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(symbol or "UNK").upper().strip()) or "UNK"


def _fetch_coin_bundle(item: dict) -> tuple[str, dict, dict, dict | None]:
    sym = item["symbol"]
    addr = item.get("address", "")
    chain = item.get("chain", "sol")
    tfs = se.fetch_multi_tf_klines(
        sym,
        address=addr,
        chain=chain,
        coin_id=item.get("cg_id") or item.get("id", ""),
    )
    bars_1h = tfs.get("1h") or []
    chart_1h_entry = {
        "symbol": sym,
        "timeframe": "1h",
        "bars": bars_1h[-120:],
        "levels": item.get("levels", {}),
    }
    chart_multi_entry = {
        "symbol": sym,
        "levels": item.get("levels", {}),
        "tfs": tfs,
    }
    social_entry = None
    try:
        social_entry = soc.get_coin_social(sym, item.get("name", sym), item.get("twitter", ""), address=addr, is_onchain=bool(addr))
    except Exception:
        pass
    return sym, chart_1h_entry, chart_multi_entry, social_entry


def export_static_docs(screen_payload: dict, ledger_payload: dict, mb_tracker: dict | None = None) -> tuple[dict, dict]:
    os.makedirs(DOCS_DATA_DIR, exist_ok=True)
    os.makedirs(os.path.join(DOCS_DIR, "static"), exist_ok=True)

    # Copy static CSS/JS/Vendor into docs/static/
    src_static = os.path.join(BASE_DIR, "static")
    dst_static = os.path.join(DOCS_DIR, "static")
    shutil.copytree(src_static, dst_static, dirs_exist_ok=True)

    # Rewrite static/ paths cleanly for GitHub Pages root using strict UTF-8
    with open(os.path.join(BASE_DIR, "templates", "index.html"), "r", encoding="utf-8") as f:
        html = f.read()
    html = html.replace('href="/static/', 'href="./static/').replace('src="/static/', 'src="./static/')
    with open(os.path.join(DOCS_DIR, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    with open(os.path.join(DOCS_DIR, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")

    with open(os.path.join(DOCS_DATA_DIR, "screen.json"), "w", encoding="utf-8") as f:
        json.dump(screen_payload, f, indent=2, ensure_ascii=False)
    with open(os.path.join(DOCS_DATA_DIR, "ledger.json"), "w", encoding="utf-8") as f:
        json.dump(ledger_payload, f, indent=2, ensure_ascii=False)
    if mb_tracker is not None:
        with open(os.path.join(DOCS_DATA_DIR, "multibagger_tracker.json"), "w", encoding="utf-8") as f:
            json.dump(mb_tracker, f, indent=2, ensure_ascii=False)

    # Collect unique coins from screening tracks + majors (BTC/ETH/SOL) + tracked multibaggers + 09:00 ledger
    targets: list[dict] = []
    seen = set()
    for major_sym, major_name, major_id in [
        ("BTC", "Bitcoin (BTC/USD)", "bitcoin"),
        ("XAUUSD", "Gold Spot / COMEX (XAU/USD)", ""),
        ("ETH", "Ethereum", "ethereum"),
        ("SOL", "Solana", "solana"),
    ]:
        seen.add(major_sym)
        targets.append({"symbol": major_sym, "name": major_name, "address": "", "chain": "cex", "cg_id": major_id, "levels": {}})

    for track in ["reku_overnight", "multibagger_blueprint", "onchain_alpha"]:
        for coin in screen_payload.get(track, [])[:10]:
            sym = coin["symbol"]
            if sym not in seen:
                seen.add(sym)
                targets.append(coin)

    for gainer in screen_payload.get("reku_top_gainers", [])[:8]:
        sym = gainer.get("symbol", "")
        if sym and sym not in seen:
            seen.add(sym)
            targets.append({
                "symbol": sym,
                "name": gainer.get("name", sym),
                "address": "",
                "chain": "cex",
                "cg_id": sym.lower(),
                "levels": {},
            })

    if mb_tracker:
        for tr_coin in mb_tracker.get("tracked", [])[:16]:
            sym = tr_coin.get("symbol", "")
            if sym and sym not in seen and len(targets) < 42:
                seen.add(sym)
                targets.append({
                    "symbol": sym,
                    "name": tr_coin.get("name", sym),
                    "address": tr_coin.get("address", ""),
                    "chain": tr_coin.get("chain", "sol" if tr_coin.get("address") else "cex"),
                    "cg_id": tr_coin.get("cg_id", ""),
                    "levels": {
                        "pattern": tr_coin.get("pattern", ""),
                        "entry_low": tr_coin.get("entry_low"),
                        "entry_high": tr_coin.get("entry_high"),
                        "entry_mid": tr_coin.get("entry_mid"),
                        "sl": tr_coin.get("sl"),
                        "tp1": tr_coin.get("tp1"),
                        "tp2": tr_coin.get("tp2"),
                        "tp3": tr_coin.get("tp3"),
                    },
                })

    for sig in ledger_payload.get("signals", [])[:24]:
        sym = sig["symbol"]
        if sym not in seen and len(targets) < 42:
            seen.add(sym)
            targets.append({
                "symbol": sym,
                "name": sig.get("name", sym),
                "address": sig.get("address", ""),
                "chain": sig.get("chain", "sol" if sig.get("address") else "cex"),
                "cg_id": sig.get("cg_id", ""),
                "levels": {
                    "pattern": sig.get("pattern", ""),
                    "entry_low": sig.get("entry_low"),
                    "entry_high": sig.get("entry_high"),
                    "entry_mid": sig.get("entry_mid"),
                    "sl": sig.get("sl"),
                    "tp1": sig.get("tp1"),
                    "tp2": sig.get("tp2"),
                    "tp3": sig.get("tp3"),
                },
            })

    charts_bundle = {}
    chart_multi_by_sym = {}
    social_bundle = {}
    charts_dir = os.path.join(DOCS_DATA_DIR, "charts")
    os.makedirs(charts_dir, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for sym, chart_1h_entry, chart_multi_entry, social_entry in pool.map(_fetch_coin_bundle, targets):
            charts_bundle[sym] = chart_1h_entry
            chart_multi_by_sym[sym] = chart_multi_entry
            if social_entry is not None:
                social_bundle[sym] = social_entry

    # Build dedicated BTC & XAUUSD macro snapshots + attach structured levels to chart JSONs
    reku_map, live_usdt_idr = se.fetch_reku_prices()
    usdt_idr = float(screen_payload.get("usdt_idr") or live_usdt_idr or 16800.0)
    macro_assets = []
    for macro_sym in ("BTC", "XAUUSD"):
        m_entry = chart_multi_by_sym.get(macro_sym) or {"symbol": macro_sym, "levels": {}, "tfs": {}}
        rec = se.build_macro_asset_record(macro_sym, m_entry.get("tfs") or {}, usdt_idr, reku_map)
        macro_assets.append(rec)
        if not m_entry.get("levels"):
            m_entry["levels"] = rec.get("levels") or {}
        if macro_sym in charts_bundle and not charts_bundle[macro_sym].get("levels"):
            charts_bundle[macro_sym]["levels"] = rec.get("levels") or {}
    screen_payload["macro_assets"] = macro_assets

    for sym, chart_multi_entry in chart_multi_by_sym.items():
        slug = _safe_sym_slug(sym)
        with open(os.path.join(charts_dir, f"{slug}.json"), "w", encoding="utf-8") as cf:
            json.dump(chart_multi_entry, cf, ensure_ascii=False)

    with open(os.path.join(DOCS_DATA_DIR, "screen.json"), "w", encoding="utf-8") as f:
        json.dump(screen_payload, f, indent=2, ensure_ascii=False)
    with open(SCREEN_PATH, "w", encoding="utf-8") as f:
        json.dump(screen_payload, f, indent=2, ensure_ascii=False)

    with open(os.path.join(DOCS_DATA_DIR, "charts_1h.json"), "w", encoding="utf-8") as f:
        json.dump(charts_bundle, f, ensure_ascii=False)
    with open(os.path.join(DOCS_DATA_DIR, "social.json"), "w", encoding="utf-8") as f:
        json.dump(social_bundle, f, ensure_ascii=False)
    shx.export_sheets_csvs(
        screen_payload=screen_payload,
        ledger_payload=ledger_payload,
        mb_tracker=mb_tracker,
        social_bundle=social_bundle,
        out_dir=os.path.join(DOCS_DATA_DIR, "sheets"),
    )
    return charts_bundle, social_bundle


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["all", "screen", "evaluate"], default="all")
    parser.add_argument("--notify-telegram", action="store_true", help="Kirim laporan ke bot Telegram")
    parser.add_argument(
        "--notify-type",
        choices=["auto", "screen", "evaluate", "both", "weekly"],
        default="auto",
        help="Jenis broadcast Telegram (default auto berdasarkan mode)",
    )
    parser.add_argument(
        "--from-schedule",
        action="store_true",
        help="Tandai run berasal dari GitHub schedule cron",
    )
    args = parser.parse_args()

    tb.load_dotenv_if_present()
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(DISPATCH_LOG_PATH):
        _save_dispatch_log({"sent": {}})
    if not os.path.exists(SCREEN_PATH) and os.path.exists(LEGACY_SCREEN_PATH):
        shutil.copy2(LEGACY_SCREEN_PATH, SCREEN_PATH)

    pt.seed_from_historical_reports()

    if args.mode in {"all", "screen"} or not os.path.exists(SCREEN_PATH):
        screen_payload = se.run_full_screening(max_reku=10, max_multi=8, max_onchain=8)
        with open(SCREEN_PATH, "w", encoding="utf-8") as f:
            json.dump(screen_payload, f, indent=2, ensure_ascii=False)
        pt.record_screening_cohort(screen_payload)
    else:
        with open(SCREEN_PATH, "r", encoding="utf-8") as f:
            screen_payload = json.load(f)

    ledger_payload = pt.evaluate_all_signals(force=True)
    mb_tracker = mt.update_all_tracked(screen_payload=screen_payload, force=True, fetch_news=True)
    if sb.is_configured():
        synced = sb.upsert_signals(ledger_payload.get("signals", []))
        print(f"[cloud] Supabase sync status: {synced}")

    _, social_bundle = export_static_docs(screen_payload, ledger_payload, mb_tracker)
    print(f"[cloud] Done! Exported static bundle to {DOCS_DIR}")

    if args.notify_telegram:
        if not tb.is_configured():
            print("[telegram] Skipped: TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not configured.")
            return
        nt = args.notify_type
        if nt == "auto":
            if args.mode == "evaluate":
                nt = "evaluate"
            elif args.mode == "screen":
                nt = "screen"
            else:
                nt = "screen" if se.now_wib().hour >= 12 else "evaluate"

        now_wib = se.now_wib()
        today_str = now_wib.strftime("%Y-%m-%d")
        slot_key = f"{today_str}:{nt}"
        dlog = _load_dispatch_log()

        if args.from_schedule:
            if slot_key in dlog.get("sent", {}):
                print(
                    f"[telegram] Skipped duplicate scheduled slot {slot_key} "
                    f"(already sent at {dlog['sent'][slot_key]})"
                )
                return
            if _is_stale_schedule_window(nt, now_wib):
                print(
                    f"[telegram] Skipped stale delayed GitHub schedule "
                    f"({nt} fired at {now_wib.strftime('%Y-%m-%d %H:%M WIB')})"
                )
                return

        if nt in {"screen", "both"}:
            msgs = tb.build_1500_telegram_report(screen_payload, social_bundle, mb_tracker=mb_tracker)
            res = tb.send_html_messages(msgs)
            print(f"[telegram] 15:00 Screening broadcast: {res}")
            if res.get("ok"):
                dlog.setdefault("sent", {})[f"{today_str}:screen"] = now_wib.strftime("%Y-%m-%d %H:%M:%S WIB")
                _save_dispatch_log(dlog)
        if nt in {"evaluate", "both"}:
            msgs = tb.build_0900_telegram_report(ledger_payload, mb_tracker=mb_tracker, screen_payload=screen_payload)
            res = tb.send_html_messages(msgs)
            print(f"[telegram] Morning 07:35 WIB Evaluation & Watchlist broadcast: {res}")
            if res.get("ok"):
                dlog.setdefault("sent", {})[f"{today_str}:evaluate"] = now_wib.strftime("%Y-%m-%d %H:%M:%S WIB")
                _save_dispatch_log(dlog)
        if nt == "weekly":
            msgs = tb.build_weekly_telegram_report(ledger_payload, mb_tracker=mb_tracker, screen_payload=screen_payload)
            res = tb.send_html_messages(msgs)
            print(f"[telegram] Weekly Recap broadcast: {res}")
            if res.get("ok"):
                dlog.setdefault("sent", {})[f"{today_str}:weekly"] = now_wib.strftime("%Y-%m-%d %H:%M:%S WIB")
                _save_dispatch_log(dlog)


if __name__ == "__main__":
    main()
