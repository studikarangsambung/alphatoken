# -*- coding: utf-8 -*-
"""
Optional Supabase REST Sync Helper for AlphaToken.
Activated automatically only when SUPABASE_URL and SUPABASE_KEY environment variables are set.
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Dict, List


def is_configured() -> bool:
    return bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_KEY"))


def upsert_signals(signals: List[Dict[str, Any]]) -> bool:
    if not is_configured() or not signals:
        return False
    base_url = os.environ["SUPABASE_URL"].rstrip("/")
    api_key = os.environ["SUPABASE_KEY"]
    endpoint = f"{base_url}/rest/v1/screening_signals?on_conflict=uid"

    rows = [
        {
            "uid": s.get("uid"),
            "cohort_date": s.get("cohort_date"),
            "signal_time_wib": s.get("signal_time_wib"),
            "eval_target_wib": s.get("eval_target_wib"),
            "track": s.get("track"),
            "chain": s.get("chain"),
            "address": s.get("address", ""),
            "symbol": s.get("symbol"),
            "name": s.get("name"),
            "signal_price_usd": s.get("signal_price_usd"),
            "signal_price_idr": s.get("signal_price_idr"),
            "entry_low": s.get("entry_low"),
            "entry_high": s.get("entry_high"),
            "sl": s.get("sl"),
            "tp1": s.get("tp1"),
            "tp2": s.get("tp2"),
            "tp3": s.get("tp3"),
            "eval_status": s.get("eval_status"),
            "eval_price_usd": s.get("eval_price_usd"),
            "pnl_0900_pct": s.get("pnl_0900_pct"),
            "disciplined_pnl_pct": s.get("disciplined_pnl_pct"),
            "peak_pnl_pct": s.get("peak_pnl_pct"),
            "hit_status": s.get("hit_status"),
            "verdict": s.get("verdict"),
            "verdict_reason": s.get("verdict_reason"),
        }
        for s in signals
        if s.get("uid")
    ]

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(rows).encode("utf-8"),
        method="POST",
        headers={
            "apikey": api_key,
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return 200 <= r.status < 300
    except Exception as exc:
        print(f"[supabase_sync] upsert_signals failed: {exc}")
        return False
