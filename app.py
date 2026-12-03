# -*- coding: utf-8 -*-
"""
AlphaToken Flask Backend Server (CoinGlass-Style UI + TradingView Lightweight Charts).
Runs on http://127.0.0.1:5055 with automatic WIB scheduling:
  - 09:00 WIB: Morning PnL & Hold vs Take-Profit / Cut-Loss Evaluation
  - 15:00 WIB: Pre-Session Multibagger & REKU Screening
  - 19:30 WIB: Night Session Screening & Signal Ledger Enrollment
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from flask import Flask, jsonify, render_template, request

import performance_tracker as pt
import screener_engine as se
import social_engine as soc
import telegram_bot as tb
import multibagger_tracker as mt

tb.load_dotenv_if_present()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_DIR = os.path.dirname(BASE_DIR)
REPORTS_DIR = os.path.join(WORKSPACE_DIR, "reports")
CACHE_FILE = os.path.join(REPORTS_DIR, "screening_web_latest.json")

WIB = timezone(timedelta(hours=7))
CACHE_MAX_AGE_SEC = 900  # 15 minutes

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)

_SCREEN_LOCK = threading.Lock()
_SCREEN_CACHE: Optional[Dict[str, Any]] = None
_CHART_CACHE: Dict[str, Dict[str, Any]] = {}
_LAST_AUTO_TRIGGER: Dict[str, str] = {}


def load_disk_cache() -> Optional[Dict[str, Any]]:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and "reku_overnight" in data:
                    return data
        except Exception:
            pass
    return None


def save_disk_cache(payload: Dict[str, Any]) -> None:
    os.makedirs(REPORTS_DIR, exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def get_screening_data(force: bool = False) -> Dict[str, Any]:
    global _SCREEN_CACHE
    with _SCREEN_LOCK:
        now = time.time()
        if not force and _SCREEN_CACHE is not None:
            age = now - _SCREEN_CACHE.get("generated_epoch", 0)
            if age < CACHE_MAX_AGE_SEC:
                return _SCREEN_CACHE

        if not force and _SCREEN_CACHE is None:
            disk = load_disk_cache()
            if disk and (now - disk.get("generated_epoch", 0) < CACHE_MAX_AGE_SEC * 2):
                _SCREEN_CACHE = disk
                pt.record_screening_cohort(_SCREEN_CACHE)
                return _SCREEN_CACHE

        payload = se.run_full_screening(max_reku=8, max_multi=8, max_onchain=8)
        _SCREEN_CACHE = payload
        save_disk_cache(payload)
        added = pt.record_screening_cohort(payload)
        if added > 0:
            pt.evaluate_all_signals(force=True)
        return payload


def _scheduler_loop() -> None:
    """Auto-refresh screening at 15:00 & 19:30 WIB, and evaluate 09:00 WIB PnL/Hold daily."""
    while True:
        try:
            now = datetime.now(WIB)
            hhmm = now.strftime("%H:%M")
            day_key = now.strftime("%Y-%m-%d")

            if hhmm in {"09:00", "09:01"} and _LAST_AUTO_TRIGGER.get("0900") != day_key:
                _LAST_AUTO_TRIGGER["0900"] = day_key
                print(f"[scheduler] Running 09:00 WIB Morning PnL & Hold Evaluation at {now.strftime('%H:%M:%S WIB')}")
                ledger_payload = pt.evaluate_all_signals(force=True)
                mb_tracker = mt.update_all_tracked(force=True, fetch_news=True)
                if tb.is_configured():
                    res = tb.send_html_messages(tb.build_0900_telegram_report(ledger_payload, mb_tracker=mb_tracker))
                    print(f"[scheduler] Telegram 09:00 WIB broadcast: {res}")

            if hhmm in {"15:00", "15:01", "19:30", "19:31"}:
                slot = "1500" if hhmm.startswith("15") else "1930"
                if _LAST_AUTO_TRIGGER.get(slot) != day_key:
                    _LAST_AUTO_TRIGGER[slot] = day_key
                    print(f"[scheduler] Auto-screening triggered at {now.strftime('%H:%M:%S WIB')}")
                    screen_payload = get_screening_data(force=True)
                    mb_tracker = mt.update_all_tracked(screen_payload=screen_payload, force=True, fetch_news=True)
                    if slot == "1500" and tb.is_configured():
                        soc_map = {}
                        for tr in ("onchain_alpha", "reku_overnight", "multibagger_blueprint"):
                            for c in screen_payload.get(tr, [])[:3]:
                                try:
                                    sym_key = str(c.get("symbol") or c.get("id") or "")
                                    soc_map[sym_key] = soc.get_coin_social(c["symbol"], c.get("name", c["symbol"]), c.get("twitter", ""))
                                except Exception:
                                    pass
                        res = tb.send_html_messages(tb.build_1500_telegram_report(screen_payload, soc_map, mb_tracker=mb_tracker))
                        print(f"[scheduler] Telegram 15:00 WIB broadcast: {res}")
        except Exception as exc:
            print(f"[scheduler] error: {exc}")
        time.sleep(45)


# ---------------------------------------------------------------------------
# ROUTES
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/screen")
def api_screen():
    force = request.args.get("force", "0") == "1"
    try:
        data = get_screening_data(force=force)
        return jsonify({
            "ok": True,
            "data": data,
            "schedule": {
                "auto_times_wib": [
                    "09:00 WIB (Evaluasi PnL & Hold)",
                    "15:00 WIB (Pra-Sesi)",
                    "19:30 WIB (Sesi Malam)",
                ],
                "cache_ttl_min": CACHE_MAX_AGE_SEC // 60,
            },
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/ledger")
def api_ledger():
    force = request.args.get("force", "0") == "1"
    try:
        ledger = pt.evaluate_all_signals(force=force)
        return jsonify({"ok": True, "data": ledger})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/chart/<track>/<symbol>")
def api_chart(track: str, symbol: str):
    tf = request.args.get("tf", "1h")
    address = request.args.get("address", "").strip()
    chain = request.args.get("chain", "sol").strip().lower()
    cg_id = request.args.get("id", "").strip()
    reku_mid_raw = request.args.get("reku_mid", "")
    reku_mid = float(reku_mid_raw) if reku_mid_raw else None
    is_onchain = bool(address) or track == "onchain_alpha"

    cache_key = f"{track}|{symbol}|{address}|{chain}|{tf}"
    now = time.time()
    if cache_key in _CHART_CACHE and (now - _CHART_CACHE[cache_key]["ts"] < 180):
        return jsonify({"ok": True, "data": _CHART_CACHE[cache_key]["payload"]})

    try:
        reku_map, usdt_idr = se.fetch_reku_prices()
        if not reku_mid and symbol.upper() in reku_map:
            reku_mid = reku_map[symbol.upper()]["mid"]

        if is_onchain and address:
            bars = se.fetch_gmgn_klines(chain or "sol", address, resolution=tf, limit=120)
        else:
            bars = se.fetch_gateio_klines(symbol, timeframe=tf, limit=120, coin_id=cg_id)

        current_p = bars[-1]["close"] if bars else 0.0
        levels = se.analyze_structure(
            bars,
            current_p,
            usdt_idr,
            reku_mid_idr=reku_mid,
            is_onchain=is_onchain,
        ) if bars else {}

        sym_u = symbol.upper()
        tv_symbol = f"GATEIO:{sym_u}USDT" if not address else ""
        dex_embed = f"https://dexscreener.com/{'solana' if chain == 'sol' else chain}/{address}?embed=1&theme=dark&trades=0&info=0" if address else ""

        payload = {
            "symbol": sym_u,
            "timeframe": tf,
            "bars": bars,
            "levels": levels,
            "usdt_idr": usdt_idr,
            "external_urls": {
                "tradingview_symbol": tv_symbol,
                "tradingview_page": f"https://www.tradingview.com/chart/?symbol=BINANCE:{sym_u}USDT" if not address else "",
                "dexscreener_embed": dex_embed,
                "dexscreener_page": f"https://dexscreener.com/{'solana' if chain == 'sol' else chain}/{address}" if address else "",
                "gmgn": f"https://gmgn.ai/{chain}/token/{address}" if address else "",
            },
        }
        _CHART_CACHE[cache_key] = {"ts": now, "payload": payload}
        return jsonify({"ok": True, "data": payload})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/social/<symbol>")
def api_social(symbol: str):
    name = request.args.get("name", symbol)
    twitter_url = request.args.get("twitter_url", "")
    query = request.args.get("query", "")
    force = request.args.get("force", "0") == "1"
    try:
        data = soc.get_coin_social(
            symbol=symbol,
            name=name,
            twitter_url=twitter_url,
            extra_query=query,
            force=force,
        )
        return jsonify({"ok": True, "data": data})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/social/add", methods=["POST"])
def api_social_add():
    body = request.get_json(silent=True) or {}
    symbol = str(body.get("symbol") or "").strip()
    platform = str(body.get("platform") or "twitter").strip()
    url = str(body.get("url") or "").strip()
    title = str(body.get("title") or "").strip()
    note = str(body.get("note") or "").strip()
    custom_query = str(body.get("query") or "").strip()

    if not symbol:
        return jsonify({"ok": False, "error": "Symbol koin wajib diisi."}), 400
    if not (url or title or note or custom_query):
        return jsonify({"ok": False, "error": "Isi link, catatan, atau kata kunci pencarian."}), 400

    try:
        updated = soc.add_custom_social_entry(
            symbol=symbol,
            platform=platform,
            url=url,
            title=title,
            note=note,
            custom_query=custom_query,
        )
        return jsonify({"ok": True, "data": updated})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/lookup", methods=["POST"])
def api_lookup():
    body = request.get_json(silent=True) or {}
    query = str(body.get("query") or "").strip()
    if not query:
        return jsonify({"ok": False, "error": "Masukkan ticker atau Contract Address (CA)."}), 400
    try:
        coin = se.lookup_custom_coin(query)
        return jsonify({"ok": True, "data": coin})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 404


@app.route("/api/multibagger-tracker")
def api_multibagger_tracker():
    force = request.args.get("force", "0") == "1"
    try:
        screen_payload = get_screening_data(force=False)
        data = mt.update_all_tracked(screen_payload=screen_payload, force=force, fetch_news=True)
        return jsonify({"ok": True, "data": data})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/multibagger-tracker/add", methods=["POST"])
def api_multibagger_tracker_add():
    body = request.get_json(silent=True) or {}
    q = str(body.get("query") or "").strip()
    if not q:
        return jsonify({"ok": False, "error": "Masukkan ticker atau CA koin."}), 400
    try:
        data = mt.add_manual_coin(q)
        return jsonify({"ok": True, "data": data})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.route("/api/multibagger-tracker/close", methods=["POST"])
def api_multibagger_tracker_close():
    body = request.get_json(silent=True) or {}
    uid = str(body.get("uid") or "").strip()
    if not uid:
        return jsonify({"ok": False, "error": "uid wajib diisi."}), 400
    try:
        data = mt.close_tracked_coin(uid)
        return jsonify({"ok": True, "data": data})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/telegram/send", methods=["POST"])
def api_telegram_send():
    body = request.get_json(silent=True) or {}
    kind = str(body.get("kind") or "screen").strip().lower()
    if not tb.is_configured():
        return jsonify({"ok": False, "error": "TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID belum diset di .env"}), 400
    try:
        mb_tracker = mt.update_all_tracked(force=False, fetch_news=False)
        if kind == "evaluate":
            ledger_payload = pt.evaluate_all_signals(force=False)
            msgs = tb.build_0900_telegram_report(ledger_payload, mb_tracker=mb_tracker)
        else:
            screen_payload = get_screening_data(force=False)
            soc_map = {}
            for tr in ("onchain_alpha", "reku_overnight", "multibagger_blueprint"):
                for c in screen_payload.get(tr, [])[:3]:
                    try:
                        sym_key = str(c.get("symbol") or c.get("id") or "")
                        soc_map[sym_key] = soc.get_coin_social(c["symbol"], c.get("name", c["symbol"]), c.get("twitter", ""))
                    except Exception:
                        pass
            msgs = tb.build_1500_telegram_report(screen_payload, soc_map, mb_tracker=mb_tracker)
        res = tb.send_html_messages(msgs)
        status_code = 200 if res.get("ok") else 502
        return jsonify(res), status_code
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


def start_background_scheduler() -> None:
    pt.seed_from_historical_reports()
    t = threading.Thread(target=_scheduler_loop, daemon=True, name="alphatoken-scheduler")
    t.start()


if __name__ == "__main__":
    start_background_scheduler()
    print("[AlphaToken] Starting CoinGlass-style terminal on http://127.0.0.1:5055")
    app.run(host="127.0.0.1", port=5055, debug=False, threaded=True, use_reloader=False)
