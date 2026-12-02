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
import json
import os
import shutil

import performance_tracker as pt
import screener_engine as se
import social_engine as soc
import supabase_sync as sb
import telegram_bot as tb

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DOCS_DIR = os.path.join(BASE_DIR, "docs")
DOCS_DATA_DIR = os.path.join(DOCS_DIR, "data")
SCREEN_PATH = os.path.join(DATA_DIR, "screening_web_latest.json")
LEGACY_SCREEN_PATH = os.path.join(os.path.dirname(BASE_DIR), "reports", "screening_web_latest.json")


def _fetch_coin_bundle(item: dict) -> tuple[str, dict, dict | None]:
    sym = item["symbol"]
    addr = item.get("address", "")
    chain = item.get("chain", "sol")
    if addr:
        bars = se.fetch_gmgn_klines(chain, addr, resolution="1h", limit=120)
    else:
        bars = se.fetch_gateio_klines(sym, timeframe="1h", limit=120, coin_id=item.get("cg_id") or item.get("id", ""))
    chart_entry = {
        "symbol": sym,
        "timeframe": "1h",
        "bars": bars,
        "levels": item.get("levels", {}),
    }
    social_entry = None
    try:
        social_entry = soc.get_coin_social(sym, item.get("name", sym), item.get("twitter", ""))
    except Exception:
        pass
    return sym, chart_entry, social_entry


def export_static_docs(screen_payload: dict, ledger_payload: dict) -> tuple[dict, dict]:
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

    # Collect unique coins from screening tracks + recent 09:00 WIB ledger rows
    targets: list[dict] = []
    seen = set()
    for track in ["reku_overnight", "multibagger_blueprint", "onchain_alpha"]:
        for coin in screen_payload.get(track, [])[:8]:
            sym = coin["symbol"]
            if sym not in seen:
                seen.add(sym)
                targets.append(coin)

    for sig in ledger_payload.get("signals", [])[:24]:
        sym = sig["symbol"]
        if sym not in seen and len(targets) < 28:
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
    social_bundle = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for sym, chart_entry, social_entry in pool.map(_fetch_coin_bundle, targets):
            charts_bundle[sym] = chart_entry
            if social_entry is not None:
                social_bundle[sym] = social_entry

    with open(os.path.join(DOCS_DATA_DIR, "charts_1h.json"), "w", encoding="utf-8") as f:
        json.dump(charts_bundle, f, ensure_ascii=False)
    with open(os.path.join(DOCS_DATA_DIR, "social.json"), "w", encoding="utf-8") as f:
        json.dump(social_bundle, f, ensure_ascii=False)
    return charts_bundle, social_bundle


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["all", "screen", "evaluate"], default="all")
    parser.add_argument("--notify-telegram", action="store_true", help="Kirim laporan ke bot Telegram")
    parser.add_argument(
        "--notify-type",
        choices=["auto", "screen", "evaluate", "both"],
        default="auto",
        help="Jenis broadcast Telegram (default auto berdasarkan mode)",
    )
    args = parser.parse_args()

    tb.load_dotenv_if_present()
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(SCREEN_PATH) and os.path.exists(LEGACY_SCREEN_PATH):
        shutil.copy2(LEGACY_SCREEN_PATH, SCREEN_PATH)

    pt.seed_from_historical_reports()

    if args.mode in {"all", "screen"} or not os.path.exists(SCREEN_PATH):
        screen_payload = se.run_full_screening(max_reku=8, max_multi=8, max_onchain=8)
        with open(SCREEN_PATH, "w", encoding="utf-8") as f:
            json.dump(screen_payload, f, indent=2, ensure_ascii=False)
        pt.record_screening_cohort(screen_payload)
    else:
        with open(SCREEN_PATH, "r", encoding="utf-8") as f:
            screen_payload = json.load(f)

    ledger_payload = pt.evaluate_all_signals(force=True)
    if sb.is_configured():
        synced = sb.upsert_signals(ledger_payload.get("signals", []))
        print(f"[cloud] Supabase sync status: {synced}")

    _, social_bundle = export_static_docs(screen_payload, ledger_payload)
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

        if nt in {"screen", "both"}:
            msgs = tb.build_1500_telegram_report(screen_payload, social_bundle)
            res = tb.send_html_messages(msgs)
            print(f"[telegram] 15:00 Screening broadcast: {res}")
        if nt in {"evaluate", "both"}:
            msgs = tb.build_0900_telegram_report(ledger_payload)
            res = tb.send_html_messages(msgs)
            print(f"[telegram] 09:00 Evaluation broadcast: {res}")


if __name__ == "__main__":
    main()
