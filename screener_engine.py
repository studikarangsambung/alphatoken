# -*- coding: utf-8 -*-
"""
Quantitative & On-Chain Forensic Screening Engine for Multibagger & Overnight Crypto Web App.
Combines:
  - REKU API (Live IDR Bid/Ask/Mid & Live USDT/IDR FX)
  - CoinGecko Markets (Top 250 + Extra REKU Tokens + Float % Anti-VC Filter)
  - Gate.io Spot Candlesticks (15m, 1h, 4h, 1d OHLCV for CEX coins)
  - GMGN CLI (Solana & Base On-Chain Trending + 5-Gate Forensics + Klines)
  - Rule of Thumb Fib/EMA/ATR Entry, SL, TP1/TP2/TP3 + SMC Order Block & FVG detector
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

WIB = timezone(timedelta(hours=7))
SSL_CTX = ssl._create_unverified_context()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")

_CACHE_LOCK = threading.Lock()
_RUN_BARS_CACHE: Dict[str, Tuple[List[Dict[str, float]], float]] = {}
_RUN_DS_CACHE: Dict[str, Dict[str, Any]] = {}
_RUN_GATE_TICKERS_CACHE: Optional[Dict[str, Dict[str, float]]] = None


def clear_run_market_cache() -> None:
    """Clear per-run shared market data cache (Single Source of Truth across screener/ledger/tracker)."""
    global _RUN_GATE_TICKERS_CACHE
    with _CACHE_LOCK:
        _RUN_BARS_CACHE.clear()
        _RUN_DS_CACHE.clear()
        _RUN_GATE_TICKERS_CACHE = None

# Explicit dead / post-pump blacklist confirmed by user
EXCLUDED_ADDRESSES = {
    "B34nXKzCgsJb9ChLuSHPRpXLE3WFSWyeT8Cqkzzmpump",  # FIONA (already pumped & collapsed)
}

STABLECOINS = {
    "USDT", "USDC", "DAI", "FDUSD", "TUSD", "USDE", "USD1", "PYUSD", "IDNG", "BUSD",
    "AUSD", "YLDS", "SOFID", "USDY", "USDP", "GUSD", "FRAX", "LUSD", "RLUSD", "EURC",
    "XSGD", "IDRX", "SUSDE", "USR", "USDG", "USDS", "USDD", "CRVUSD", "GHO",
}

# Map special symbol differences between CoinGecko/REKU and Gate.io spot pairs
GATEIO_SYMBOL_OVERRIDES = {
    "HYPE": "HYPE_USDT",
    "LUNC": "LUNC_USDT",
    "RENDER": "RENDER_USDT",
    "POL": "POL_USDT",
    "S": "S_USDT",
    "XAUUSD": "XAUT_USDT",
}

SECTOR_NARRATIVES = {
    "TRX": ("Dominasi Stablecoin TRC-20 & Fee Burn Deflasi", "Aktivitas transfer USDT TRC-20 tertinggi di pasar + pembakaran gas fee harian menjaga suplai deflasi saat pasar volatil."),
    "LUNC": ("Burn Pajak On-Chain & Siklus Pembakaran Binance", "Setiap reli volume memicu lonjakan burn tax LUNC + spekulasi siklus pembakaran bulanan Binance."),
    "SAND": ("Rebound Sektor Metaverse & GameFi High-Float", "Float beredar >97% (minim tekanan unlock VC) menjadikannya kandidat pantulan teknikal cepat saat rotasi altcoin malam hari."),
    "WIF": ("Raja Meme Solana Likuiditas Tinggi (100% Float)", "100% pasokan sudah beredar tanpa vesting VC; menjadi proxy utama aliran dana spekulatif ekosistem Solana di sesi AS."),
    "PEPE": ("Meme Blue-Chip Ethereum High-Beta", "Sensitivitas tinggi terhadap lonjakan risk-on BTC; rasio volume/market cap tebal menyerap order paus dengan cepat."),
    "SHIB": ("Ekosistem Shibarium & Akumulasi Support Ritel", "Kapitalisasi besar dengan basis holder ritel masif, cocok untuk swing konservatif dari area demand."),
    "HYPE": ("Cetak Biru Multibagger: Zero VC + 99% Revenue Buyback", "Hyperliquid menyalurkan hampir seluruh fee transaksi untuk buyback & burn HYPE otomatis, standar emas tokenomics 2026."),
    "AERO": ("Mesin Kas Tunai Base L2 (100% Fee ke Locker)", "Aerodrome membagikan 100% swap fees & bribes ke pemegang veAERO dengan >65% pasokan terkunci jangka panjang."),
    "PENDLE": ("Monopoli Yield Trading & RWA Wall Street", "Float ~98% dengan dominasi pasar tokenisasi imbal hasil obligasi & DeFi institusional."),
    "RUNE": ("Likuiditas Native Cross-Chain & Burn Supply", "Rasio Volume/MC mendekati 1.0x menandakan perputaran modal aktif pada swap native BTC-ETH-SOL tanpa bridge terpusat."),
    "RENDER": ("AI & Decentralized GPU Compute", "Permintaan render AI terdesentralisasi menjaga narasi AI tetap menjadi magnet modal institusi."),
    "TAO": ("Bittensor — L1 AI Subnet Paling Likuid", "Aset flagship sektor AI terdesentralisasi dengan aliran institusional kuat."),
    "KAS": ("Proof-of-Work BlockDAG Kecepatan Tinggi", "Fair-launch tanpa alokasi VC (high float), sering menarik akumulasi miner & investor jangka menengah."),
    "SOL": ("Layer-1 Retail & Memecoin Engine Utama", "Pusat aktivitas DEX on-chain global dengan volume transaksi harian terbesar di luar Ethereum."),
}

# Coin taxonomy mapping (Layer 1, Layer 2, DeFi, Perp DEX / DeFi, AI & DePIN, RWA / DeFi, GameFi, Oracle, BRC-20, Memecoin)
COIN_TYPE_MAP = {
    # Layer 1
    "BTC": "Layer 1", "ETH": "Layer 1", "SOL": "Layer 1", "BNB": "Layer 1", "XRP": "Layer 1",
    "ADA": "Layer 1", "AVAX": "Layer 1", "TRX": "Layer 1", "TON": "Layer 1", "SUI": "Layer 1",
    "APT": "Layer 1", "NEAR": "Layer 1", "DOT": "Layer 1", "ATOM": "Layer 1", "ICP": "Layer 1",
    "KAS": "Layer 1", "SEI": "Layer 1", "INJ": "Layer 1", "FTM": "Layer 1", "S": "Layer 1",
    "TIA": "Layer 1", "ALGO": "Layer 1", "HBAR": "Layer 1", "VET": "Layer 1", "EGLD": "Layer 1",
    "ETC": "Layer 1", "BCH": "Layer 1", "LTC": "Layer 1", "XLM": "Layer 1", "LUNC": "Layer 1",
    "XTZ": "Layer 1", "FLOW": "Layer 1", "KAVA": "Layer 1", "MINA": "Layer 1", "CFX": "Layer 1",
    "CORE": "Layer 1", "RON": "Layer 1", "BERA": "Layer 1", "IP": "Layer 1", "OM": "Layer 1",
    "XMR": "Layer 1", "ZEC": "Layer 1", "DASH": "Layer 1", "KDA": "Layer 1", "ROSE": "Layer 1",
    "ZIL": "Layer 1", "ONE": "Layer 1", "QTUM": "Layer 1", "IOTA": "Layer 1", "EOS": "Layer 1",
    # Layer 2
    "ARB": "Layer 2", "OP": "Layer 2", "POL": "Layer 2", "MATIC": "Layer 2", "STRK": "Layer 2",
    "ZK": "Layer 2", "MNT": "Layer 2", "IMX": "Layer 2", "METIS": "Layer 2", "MANTA": "Layer 2",
    "BLAST": "Layer 2", "SCR": "Layer 2", "MODE": "Layer 2", "LINEA": "Layer 2", "TAIKO": "Layer 2",
    "MOVE": "Layer 2", "STX": "Layer 2", "CELO": "Layer 2", "SKL": "Layer 2", "SYS": "Layer 2",
    "LRC": "Layer 2", "CTSI": "Layer 2",
    # DeFi & Perp DEX
    "UNI": "DeFi", "AAVE": "DeFi", "MKR": "DeFi", "CRV": "DeFi", "LDO": "DeFi",
    "JUP": "DeFi", "RAY": "DeFi", "AERO": "DeFi", "PENDLE": "DeFi", "ENA": "DeFi",
    "RUNE": "DeFi", "CAKE": "DeFi", "SUSHI": "DeFi", "COMP": "DeFi", "SNX": "DeFi",
    "1INCH": "DeFi", "CVX": "DeFi", "FXS": "DeFi", "ETHFI": "DeFi", "EIGEN": "DeFi",
    "MORPHO": "DeFi", "COW": "DeFi", "JTO": "DeFi", "KMNO": "DeFi", "DRIFT": "Perp DEX / DeFi",
    "HYPE": "Perp DEX / DeFi", "GMX": "Perp DEX / DeFi", "DYDX": "Perp DEX / DeFi", "SNT": "DeFi",
    "SYRUP": "DeFi", "SKY": "DeFi", "ZRX": "DeFi", "BAL": "DeFi", "YFI": "DeFi",
    # RWA / DeFi
    "ONDO": "RWA / DeFi", "CFG": "RWA / DeFi", "TRU": "RWA / DeFi", "POLYX": "RWA / DeFi",
    "RSR": "RWA / DeFi", "PLUME": "RWA / DeFi", "MPL": "RWA / DeFi",
    # AI & DePIN
    "TAO": "AI & DePIN", "RENDER": "AI & DePIN", "FET": "AI & DePIN", "RNDR": "AI & DePIN",
    "AKT": "AI & DePIN", "AR": "AI & DePIN", "FIL": "AI & DePIN", "GRT": "AI & DePIN",
    "WLD": "AI & DePIN", "IO": "AI & DePIN", "GRASS": "AI & DePIN", "ATH": "AI & DePIN",
    "VIRTUAL": "AI & DePIN", "AI16Z": "AI & DePIN", "ARC": "AI & DePIN", "HNT": "AI & DePIN",
    "JASMY": "AI & DePIN", "OCEAN": "AI & DePIN", "AGIX": "AI & DePIN", "ARKM": "AI & DePIN",
    "THETA": "AI & DePIN", "GLM": "AI & DePIN", "IOTX": "AI & DePIN",
    # Oracle / Infra
    "LINK": "Oracle / Infra", "PYTH": "Oracle / Infra", "API3": "Oracle / Infra", "BAND": "Oracle / Infra",
    "UMA": "Oracle / Infra", "ENS": "Oracle / Infra", "QNT": "Oracle / Infra", "ZRO": "Oracle / Infra",
    "W": "Oracle / Infra", "AXL": "Oracle / Infra", "TRB": "Oracle / Infra",
    # GameFi / Metaverse
    "SAND": "GameFi / Metaverse", "MANA": "GameFi / Metaverse", "AXS": "GameFi / Metaverse",
    "GALA": "GameFi / Metaverse", "BEAM": "GameFi / Metaverse", "PRIME": "GameFi / Metaverse",
    "PIXEL": "GameFi / Metaverse", "PORTAL": "GameFi / Metaverse", "APE": "GameFi / Metaverse",
    "SUPER": "GameFi / Metaverse", "ILV": "GameFi / Metaverse", "ENJ": "GameFi / Metaverse",
    "YGG": "GameFi / Metaverse", "GMT": "GameFi / Metaverse", "ALICE": "GameFi / Metaverse",
    "MAGIC": "GameFi / Metaverse", "NOT": "GameFi / Metaverse", "HMSTR": "GameFi / Metaverse",
    # BRC-20 / Bitcoin Eco
    "ORDI": "BRC-20 / Bitcoin Eco", "SATS": "BRC-20 / Bitcoin Eco", "DOG": "BRC-20 / Bitcoin Eco",
    "BB": "BRC-20 / Bitcoin Eco", "MERL": "BRC-20 / Bitcoin Eco",
    # Memecoin
    "DOGE": "Memecoin", "SHIB": "Memecoin", "PEPE": "Memecoin", "WIF": "Memecoin",
    "BONK": "Memecoin", "FLOKI": "Memecoin", "BOME": "Memecoin", "MEME": "Memecoin",
    "BRETT": "Memecoin", "POPCAT": "Memecoin", "MEW": "Memecoin", "MOG": "Memecoin",
    "NEIRO": "Memecoin", "TURBO": "Memecoin", "PNUT": "Memecoin", "GOAT": "Memecoin",
    "FARTCOIN": "Memecoin", "SPX": "Memecoin", "PENGU": "Memecoin", "TRUMP": "Memecoin",
    "MELANIA": "Memecoin", "CHILLGUY": "Memecoin", "ACT": "Memecoin", "MOODENG": "Memecoin",
    "DOGS": "Memecoin", "BABYDOGE": "Memecoin", "PEOPLE": "Memecoin", "TOSHI": "Memecoin",
    "GIGA": "Memecoin", "MICHI": "Memecoin", "PONKE": "Memecoin", "ANIME": "Memecoin",
}


def classify_coin_type(symbol: str, name: str = "", track: str = "", chain: str = "") -> str:
    """Classify asset into Layer 1, Layer 2, DeFi, AI & DePIN, GameFi, Memecoin, or On-Chain label."""
    sym = str(symbol or "").upper().lstrip("$").strip()
    if sym in COIN_TYPE_MAP:
        base_type = COIN_TYPE_MAP[sym]
        if track == "onchain_alpha" and base_type == "Memecoin":
            ch_lbl = "Base" if str(chain).lower() == "base" else "Solana"
            return f"Memecoin On-Chain ({ch_lbl})"
        return base_type

    low_name = f"{sym} {name}".lower()
    if any(k in low_name for k in ("swap", "dex", "lend", "yield", "vault", "fi ", "protocol", "stake", "perp")):
        return "DeFi"
    if any(k in low_name for k in ("ai", "agent", "gpu", "compute", "neural", "bot", "depin")):
        return "AI & DePIN"
    if any(k in low_name for k in ("layer 2", "l2", "rollup", "zk", "bridge")):
        return "Layer 2"
    if any(k in low_name for k in ("game", "quest", "metaverse", "guild", "play")):
        return "GameFi / Metaverse"
    if any(k in low_name for k in ("rwa", "treasury", "bond")):
        return "RWA / DeFi"
    if track == "onchain_alpha" or str(chain).lower() in ("sol", "base", "bsc", "eth", "arbitrum", "arb"):
        ch = str(chain).lower()
        ch_map = {"base": "Base", "bsc": "BSC", "eth": "Ethereum", "arbitrum": "Arbitrum", "arb": "Arbitrum"}
        ch_lbl = ch_map.get(ch, "Solana")
        return f"Memecoin On-Chain ({ch_lbl})"
    return "Altcoin / Ekosistem"


def format_network_label(chain: str, dex_id: str = "", address: str = "") -> str:
    ch = str(chain or "").lower()
    if ch == "sol":
        if "pump" in address.lower() or "pump" in dex_id.lower():
            return "Solana (Raydium / Jupiter / Pump.fun)"
        return "Solana (Raydium / Jupiter)"
    if ch == "base":
        return "Base L2 (Aerodrome / Uniswap)"
    if ch == "eth":
        return "Ethereum (Uniswap / CEX)"
    if ch == "bsc":
        return "BNB Chain (PancakeSwap)"
    if ch in {"arbitrum", "arb"}:
        return "Arbitrum L2 (Camelot / Uniswap)"
    return "Spot CEX / Multi-Chain"


def safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        v = float(val)
        return default if (math.isnan(v) or math.isinf(v)) else v
    except (ValueError, TypeError):
        return default


def safe_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return default


def http_get_json(url: str, timeout: int = 15, headers: Optional[Dict[str, str]] = None) -> Any:
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MultibaggerScreener/2.0",
        "Accept": "application/json",
    }
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, context=SSL_CTX, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def now_wib() -> datetime:
    return datetime.now(WIB)


# ---------------------------------------------------------------------------
# 1. REKU LIVE IDR FEED
# ---------------------------------------------------------------------------

def fetch_gateio_all_tickers(use_cache: bool = True) -> Dict[str, Dict[str, float]]:
    """Fetch bulk Gate.io spot USDT tickers once (Single Source of Truth for Global CEX price/vol/chg24)."""
    global _RUN_GATE_TICKERS_CACHE
    if use_cache:
        with _CACHE_LOCK:
            if _RUN_GATE_TICKERS_CACHE is not None:
                return _RUN_GATE_TICKERS_CACHE
    out: Dict[str, Dict[str, float]] = {}
    rev_overrides = {v[:-5].upper(): k for k, v in GATEIO_SYMBOL_OVERRIDES.items() if v.endswith("_USDT")}
    try:
        rows = http_get_json("https://api.gateio.ws/api/v4/spot/tickers", timeout=14)
        if not isinstance(rows, list):
            return out
        for row in rows:
            pair = str(row.get("currency_pair") or "").upper()
            if not pair.endswith("_USDT"):
                continue
            raw_sym = pair[:-5]
            last_px = safe_float(row.get("last"), 0.0)
            if last_px <= 0:
                continue
            info = {
                "last": last_px,
                "chg24": round(safe_float(row.get("change_percentage"), 0.0), 2),
                "vol24": safe_float(row.get("quote_volume"), 0.0),
            }
            out[raw_sym] = info
            if raw_sym in rev_overrides:
                out[rev_overrides[raw_sym]] = info
    except Exception as exc:
        print(f"[screener] Gate bulk tickers error: {exc}")
    if out:
        with _CACHE_LOCK:
            _RUN_GATE_TICKERS_CACHE = out
    return out


def fetch_reku_prices() -> Tuple[Dict[str, Dict[str, Any]], float]:
    """
    Fetch FULL REKU universe:
      - 44 Orderbook Pro pairs (`st='1'`) with exact Bid/Ask from `v2/bidask`
      - 388 Lightning/Instant pairs (`st='6'`) from `v2/coins` priced via Gate.io USDT x REKU USDT/IDR
    Never uses REKU's stale changepct.
    """
    reku_map: Dict[str, Dict[str, Any]] = {}
    usdt_idr = 18450.0
    try:
        data = http_get_json("https://api.reku.id/v2/bidask", timeout=12)
        items = data if isinstance(data, list) else data.get("data", [])
        for row in items:
            code = str(row.get("code") or "").strip().upper()
            if not code:
                continue
            bid = safe_float(row.get("bid"), 0.0)
            ask = safe_float(row.get("ask"), 0.0)
            mid = ((bid + ask) / 2.0) if (bid > 0 and ask > 0) else (bid or ask)
            spread_pct = ((ask - bid) / mid * 100.0) if (bid > 0 and ask > 0 and mid > 0) else 0.0
            reku_map[code] = {
                "bid": bid,
                "ask": ask,
                "mid": mid,
                "spread_pct": round(spread_pct, 3),
                "mode": "Orderbook",
                "name": code,
                "logo": "",
                "gate_usd": 0.0,
                "gate_chg24": None,
                "gate_vol24": 0.0,
            }
        if "USDT" in reku_map and reku_map["USDT"]["mid"] > 10000:
            usdt_idr = reku_map["USDT"]["mid"]
    except Exception as exc:
        print(f"[screener] REKU bidask fetch error: {exc}")

    gate_tickers = fetch_gateio_all_tickers()
    try:
        coins_resp = http_get_json("https://api.reku.id/v2/coins", timeout=14)
        coin_items = coins_resp.get("result", []) if isinstance(coins_resp, dict) else []
        for c in coin_items:
            st = str(c.get("st") or "").strip()
            if st not in {"1", "6"}:
                continue
            code = str(c.get("accountcode") or "").strip().upper()
            if not code or code == "IDR":
                continue
            mode = "Orderbook" if st == "1" else "Lightning"
            cname = str(c.get("accountname") or code).strip()
            clogo = str(c.get("logo") or "").strip()
            gt = gate_tickers.get(code)
            g_usd = gt["last"] if gt else 0.0
            g_chg = gt["chg24"] if gt else None
            g_vol = gt["vol24"] if gt else 0.0

            if code in reku_map:
                reku_map[code]["mode"] = mode
                reku_map[code]["name"] = cname
                reku_map[code]["logo"] = clogo
                reku_map[code]["gate_usd"] = g_usd
                reku_map[code]["gate_chg24"] = g_chg
                reku_map[code]["gate_vol24"] = g_vol
            elif code not in STABLECOINS:
                est_mid = round(g_usd * usdt_idr, 4) if g_usd > 0 else 0.0
                reku_map[code] = {
                    "bid": 0.0,
                    "ask": 0.0,
                    "mid": est_mid,
                    "spread_pct": 0.6,
                    "mode": mode,
                    "name": cname,
                    "logo": clogo,
                    "gate_usd": g_usd,
                    "gate_chg24": g_chg,
                    "gate_vol24": g_vol,
                }
    except Exception as exc:
        print(f"[screener] REKU v2/coins fetch error: {exc}")

    return reku_map, usdt_idr


# ---------------------------------------------------------------------------
# 2. COINGECKO TOP 250 + EXTRA REKU TOKENS
# ---------------------------------------------------------------------------

def fetch_coingecko_universe(reku_codes: List[str], reku_map: Optional[Dict[str, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Fetch CoinGecko Top 250 plus highest-activity REKU coins (Orderbook + Lightning) missing from Top 250."""
    coins: List[Dict[str, Any]] = []
    seen_ids = set()

    url_top = (
        "https://api.coingecko.com/api/v3/coins/markets"
        "?vs_currency=usd&order=market_cap_desc&per_page=250&page=1"
        "&sparkline=false&price_change_percentage=1h,24h,7d"
    )
    try:
        res = http_get_json(url_top, timeout=18)
        if isinstance(res, list):
            for c in res:
                cid = c.get("id")
                if cid and cid not in seen_ids:
                    seen_ids.add(cid)
                    coins.append(c)
    except Exception as exc:
        print(f"[screener] CoinGecko Top 250 error: {exc}")

    present_syms = {str(c.get("symbol", "")).upper() for c in coins}
    missing_reku = [
        sym
        for sym in reku_codes
        if sym not in STABLECOINS and sym not in present_syms and sym not in {"DRX", "CST", "RAI", "IDR"}
    ]
    if reku_map:
        missing_reku.sort(
            key=lambda s: (
                1 if reku_map.get(s, {}).get("mode") == "Orderbook" else 0,
                safe_float(reku_map.get(s, {}).get("gate_chg24"), -50.0) * 0.4
                + min(20.0, safe_float(reku_map.get(s, {}).get("gate_vol24"), 0.0) / 100_000.0),
            ),
            reverse=True,
        )
    if missing_reku:
        try:
            sym_param = urllib.parse.quote(",".join(s.lower() for s in missing_reku[:45]))
            url_extra = (
                f"https://api.coingecko.com/api/v3/coins/markets"
                f"?vs_currency=usd&symbols={sym_param}&order=market_cap_desc"
                f"&per_page=60&page=1&sparkline=false&price_change_percentage=1h,24h,7d"
            )
            extra = http_get_json(url_extra, timeout=15)
            if isinstance(extra, list):
                for c in extra:
                    cid = c.get("id")
                    if cid and cid not in seen_ids:
                        seen_ids.add(cid)
                        coins.append(c)
        except Exception as exc:
            print(f"[screener] CoinGecko extra REKU error: {exc}")

    return coins


# ---------------------------------------------------------------------------
# 3. OHLCV CANDLESTICKS (GATE.IO FOR CEX + GMGN FOR ON-CHAIN)
# ---------------------------------------------------------------------------

def fetch_coingecko_ohlc_fallback(coin_id: str, days: int = 7) -> List[Dict[str, float]]:
    if not coin_id:
        return []
    url = f"https://api.coingecko.com/api/v3/coins/{urllib.parse.quote(coin_id)}/ohlc?vs_currency=usd&days={days}"
    try:
        rows = http_get_json(url, timeout=12)
        if not isinstance(rows, list):
            return []
        bars = []
        seen = set()
        for r in rows:
            if not isinstance(r, (list, tuple)) or len(r) < 5:
                continue
            ts_ms = int(float(r[0]))
            if ts_ms < 1_000_000_000_000:
                ts_ms *= 1000
            if ts_ms in seen:
                continue
            seen.add(ts_ms)
            o, h, l, c = safe_float(r[1]), safe_float(r[2]), safe_float(r[3]), safe_float(r[4])
            if o > 0 and h > 0 and l > 0 and c > 0:
                bars.append({"time": ts_ms, "open": o, "high": h, "low": l, "close": c, "volume": 0.0})
        bars.sort(key=lambda x: x["time"])
        return bars
    except Exception:
        return []


def aggregate_ohlcv_bars(bars: List[Dict[str, float]], target_tf: str) -> List[Dict[str, float]]:
    """Aggregate lower-timeframe OHLCV bars into 4h, 1w (Monday-start), or 1M (calendar month)."""
    if not bars:
        return []
    tf = target_tf.strip()
    if tf == "1W":
        tf = "1w"
    buckets: Dict[int, Dict[str, float]] = {}
    for b in bars:
        ts_ms = int(b["time"])
        dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
        if tf == "4h":
            b_dt = dt.replace(hour=(dt.hour // 4) * 4, minute=0, second=0, microsecond=0)
        elif tf == "1w":
            wk_start = dt - timedelta(days=dt.weekday())
            b_dt = wk_start.replace(hour=0, minute=0, second=0, microsecond=0)
        elif tf == "1M":
            b_dt = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        else:
            b_dt = dt
        b_ms = int(b_dt.timestamp() * 1000)
        cur = buckets.get(b_ms)
        if cur is None:
            buckets[b_ms] = {
                "time": b_ms,
                "open": safe_float(b["open"]),
                "high": safe_float(b["high"]),
                "low": safe_float(b["low"]),
                "close": safe_float(b["close"]),
                "volume": safe_float(b.get("volume"), 0.0),
            }
        else:
            cur["high"] = max(cur["high"], safe_float(b["high"]))
            cur["low"] = min(cur["low"], safe_float(b["low"]))
            cur["close"] = safe_float(b["close"])
            cur["volume"] += safe_float(b.get("volume"), 0.0)
    out = list(buckets.values())
    out.sort(key=lambda x: x["time"])
    return out


def fetch_yahoo_klines(yahoo_symbol: str, interval: str = "1d", rng: str = "5y") -> List[Dict[str, float]]:
    """Fetch OHLCV candles from Yahoo Finance chart API (used for BTC-USD and Gold COMEX GC=F / XAUUSD)."""
    if not yahoo_symbol:
        return []
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(yahoo_symbol)}"
        f"?interval={urllib.parse.quote(interval)}&range={urllib.parse.quote(rng)}"
    )
    try:
        data = http_get_json(url, timeout=14)
        res = (data.get("chart") or {}).get("result") or []
        if not res:
            return []
        r0 = res[0]
        ts_list = r0.get("timestamp") or []
        quote = ((r0.get("indicators") or {}).get("quote") or [{}])[0]
        opens = quote.get("open") or []
        highs = quote.get("high") or []
        lows = quote.get("low") or []
        closes = quote.get("close") or []
        vols = quote.get("volume") or []
        bars: List[Dict[str, float]] = []
        seen_ts = set()
        for i, ts in enumerate(ts_list):
            if ts is None or i >= len(closes):
                continue
            o = safe_float(opens[i] if i < len(opens) else None, 0.0)
            h = safe_float(highs[i] if i < len(highs) else None, 0.0)
            l = safe_float(lows[i] if i < len(lows) else None, 0.0)
            c = safe_float(closes[i], 0.0)
            v = safe_float(vols[i] if i < len(vols) else None, 0.0)
            if o <= 0 or h <= 0 or l <= 0 or c <= 0:
                continue
            ts_ms = int(float(ts)) * 1000
            if ts_ms in seen_ts:
                continue
            seen_ts.add(ts_ms)
            bars.append({"time": ts_ms, "open": o, "high": h, "low": l, "close": c, "volume": v})
        bars.sort(key=lambda x: x["time"])
        return bars
    except Exception:
        return []


def fetch_gateio_klines(symbol: str, timeframe: str = "1h", limit: int = 120, coin_id: str = "") -> List[Dict[str, float]]:
    """
    Fetch Gate.io spot OHLCV with CoinGecko OHLC fallback.
    Gate.io row schema: [ts_sec, quote_vol, close, high, low, open, base_vol, is_closed]
    Supports 15m, 1h, 4h, 1d, 1w, 1M (derives 1w & 1M cleanly from 1d candles).
    """
    if timeframe in {"1w", "1W", "1M"}:
        daily = fetch_gateio_klines(symbol, timeframe="1d", limit=max(600, limit), coin_id=coin_id)
        return aggregate_ohlcv_bars(daily, timeframe)[-limit:]

    sym = symbol.upper().strip()
    pair = GATEIO_SYMBOL_OVERRIDES.get(sym, f"{sym}_USDT")
    tf_map = {"15m": "15m", "1h": "1h", "4h": "4h", "1d": "1d", "1D": "1d"}
    interval = tf_map.get(timeframe, "1h")
    url = f"https://api.gateio.ws/api/v4/spot/candlesticks?currency_pair={pair}&interval={interval}&limit={limit}"
    try:
        rows = http_get_json(url, timeout=12)
        if isinstance(rows, list) and rows:
            bars = []
            seen_ts = set()
            for row in rows:
                if not isinstance(row, (list, tuple)) or len(row) < 6:
                    continue
                ts_ms = int(float(row[0])) * 1000
                if ts_ms in seen_ts:
                    continue
                seen_ts.add(ts_ms)
                c = safe_float(row[2])
                h = safe_float(row[3])
                l = safe_float(row[4])
                o = safe_float(row[5])
                v = safe_float(row[1])  # quote volume in USDT
                if o > 0 and h > 0 and l > 0 and c > 0:
                    bars.append({"time": ts_ms, "open": o, "high": h, "low": l, "close": c, "volume": v})
            bars.sort(key=lambda x: x["time"])
            if bars:
                return bars
    except Exception:
        pass
    return fetch_coingecko_ohlc_fallback(coin_id, days=365 if timeframe in {"1d", "1D"} else (14 if timeframe == "4h" else 7))


def has_gmgn_cli() -> bool:
    return shutil.which("gmgn-cli") is not None


def run_gmgn_json(args: List[str], timeout: int = 25) -> Dict[str, Any]:
    if not has_gmgn_cli():
        return {}
    cmd = ["gmgn-cli"] + args
    try:
        # Windows npm installs gmgn-cli.cmd / gmgn-cli.ps1
        out = subprocess.check_output(
            " ".join(cmd),
            shell=True,
            encoding="utf-8",
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
        start = out.find("{")
        if start == -1:
            return {}
        return json.loads(out[start:])
    except Exception as exc:
        print(f"[screener] gmgn-cli {' '.join(args)} error: {exc}")
        return {}


VALID_QUOTE_SYMBOLS = {"SOL", "WSOL", "USDC", "USDT", "WETH", "ETH", "WBNB", "BNB"}
ONCHAIN_SKIP_MAJOR_SYMBOLS = {
    "SOL", "WSOL", "ETH", "WETH", "BTC", "WBTC", "CBBTC", "BNB", "WBNB",
    "USDC", "USDT", "DAI", "USDS", "FDUSD", "PYUSD", "USD1", "BUSD", "TUSD", "USDE",
    "ARB", "OP", "AVAX", "LINK", "UNI", "AAVE", "CAKE",
}
GOPLUS_CHAIN_IDS = {"eth": "1", "bsc": "56", "base": "8453", "arbitrum": "42161", "arb": "42161"}
GECKOTERMINAL_NET_MAP = {
    "sol": "solana",
    "solana": "solana",
    "base": "base",
    "bsc": "bsc",
    "eth": "eth",
    "arbitrum": "arbitrum",
    "arb": "arbitrum",
}
MAX_ONCHAIN_CHG_1H_PCT = 5000.0
MAX_ONCHAIN_CHG_24H_PCT = 10000.0
MAX_ONCHAIN_MC_USD = 2_000_000_000.0
MAX_ONCHAIN_MC_LIQ_RATIO = 300.0
MIN_ONCHAIN_QUOTE_LIQ_USD = 10_000.0
MIN_ONCHAIN_QUOTE_LIQ_SHARE = 0.10
MAX_ONCHAIN_RUGCHECK_SCORE = 1000
BLOCKED_RUGCHECK_RISK_KEYWORDS = ("copycat", "honeypot", "freeze authority", "mint authority", "low liquidity", "high tax", "closed source")
MAX_PRICE_OHLCV_DIVERGENCE = 3.0


def grade_from_score(score: int) -> str:
    if score >= 85:
        return "A+"
    if score >= 78:
        return "A"
    if score >= 70:
        return "B+"
    if score >= 62:
        return "B"
    return "C"


def fetch_market_regime(btc_pulse: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Fetch Fear & Greed Index + BTC trend to calibrate market regime, strategy playbook, and risk gates."""
    fng_val = 50
    fng_label = "Neutral"
    try:
        fng = http_get_json("https://api.alternative.me/fng/?limit=2", timeout=8)
        rows = fng.get("data") or []
        if rows:
            fng_val = safe_int(rows[0].get("value"), 50)
            fng_label = str(rows[0].get("value_classification") or "Neutral")
    except Exception:
        pass

    bp = btc_pulse or {}
    btc_24h = safe_float(bp.get("chg_24h"), 0.0)
    btc_7d = safe_float(bp.get("chg_7d"), 0.0)

    if fng_val < 20 or btc_24h < -3.5:
        status = "RISK_OFF"
        label = "RISK-OFF / DEFENSIF"
        score_mod = -12
        sizing = "25%–35% (Defensif · Wajib Limit Buy Zona Diskon)"
        strategy = {
            "max_chg24_pct": 20.0,
            "entry_discount_top": 0.98,
            "entry_discount_bottom": 0.95,
            "tp1_cap_cex": 0.10,
            "tp1_cap_onchain": 0.16,
            "bep_trigger_cex": 6.0,
            "bep_trigger_onchain": 10.0,
            "min_onchain_score": 76,
            "onchain_policy": "Ketat (Wajib LP Lock >=50% · NO-TRADE/CASH jika 0 lolos)",
            "playbook_summary": "Defensif (25–35%) · Limit Buy diskon 2–5% di bawah live · Tolak koin +20% 24J · TP1 cepat +8–10% & geser SL=BEP di +6%",
        }
    elif fng_val < 45 or btc_24h < -1.0 or btc_7d < -5.0:
        status = "CAUTION"
        label = "WASPADA / SELEKTIF"
        score_mod = -6
        sizing = "50%–65% (Selektif · Antri Support Kuat)"
        strategy = {
            "max_chg24_pct": 35.0,
            "entry_discount_top": 0.99,
            "entry_discount_bottom": 0.965,
            "tp1_cap_cex": 0.14,
            "tp1_cap_onchain": 0.22,
            "bep_trigger_cex": 8.0,
            "bep_trigger_onchain": 12.0,
            "min_onchain_score": 70,
            "onchain_policy": "Selektif (Wajib LP Lock >=50% & Vol/MC >=5%)",
            "playbook_summary": "Selektif (50–65%) · Antri support/EMA-20 (-1% s/d -3,5%) · Tolak +35% 24J · TP1 +12–14% & geser SL=BEP di +8%",
        }
    else:
        status = "RISK_ON"
        label = "RISK-ON / KONDUSIF"
        score_mod = 0
        sizing = "100% (Normal · Breakout & Retest)"
        strategy = {
            "max_chg24_pct": 65.0,
            "entry_discount_top": 1.004,
            "entry_discount_bottom": 0.975,
            "tp1_cap_cex": 0.20,
            "tp1_cap_onchain": 0.35,
            "bep_trigger_cex": 10.0,
            "bep_trigger_onchain": 16.0,
            "min_onchain_score": 65,
            "onchain_policy": "Aktif (Breakout, BB Squeeze & RVOL >=1.5x)",
            "playbook_summary": "Kondusif (100%) · Breakout + Retest aktif · Prioritas BB Squeeze & lonjakan RVOL · TP1 +16–20% & moonbag TP3",
        }

    return {
        "status": status,
        "label": label,
        "fear_greed_value": fng_val,
        "fear_greed_label": fng_label,
        "btc_chg_24h": round(btc_24h, 2),
        "btc_chg_7d": round(btc_7d, 2),
        "score_mod": score_mod,
        "sizing_guidance": sizing,
        "strategy": strategy,
    }


def load_recent_sl_cooldown(onchain_days: int = 7, cex_days: int = 3) -> Tuple[Set[str], Set[str]]:
    """Return (onchain_blocked_syms, cex_blocked_syms) that recently hit SL or severe drawdown."""
    oc_blocked: Set[str] = set()
    cex_blocked: Set[str] = set()
    now_ep = int(time.time())
    oc_cutoff = now_ep - max(1, onchain_days) * 86400
    cex_cutoff = now_ep - max(1, cex_days) * 86400

    ledger_path = os.path.join(DATA_DIR, "signal_ledger.json")
    if os.path.exists(ledger_path):
        try:
            with open(ledger_path, "r", encoding="utf-8") as f:
                sigs = (json.load(f) or {}).get("signals") or []
            for s in sigs:
                sym = str(s.get("symbol") or "").upper().strip()
                if not sym:
                    continue
                ep = int(s.get("signal_epoch") or 0)
                hs = str(s.get("hit_status") or "").upper()
                trough = safe_float(s.get("trough_pnl_pct"), 0.0)
                raw_p = safe_float(s.get("pnl_0900_pct"), 0.0)
                is_bad = ("SL" in hs) or trough <= -20.0 or raw_p <= -20.0
                if not is_bad:
                    continue
                is_oc = s.get("track") == "onchain_alpha" or bool(s.get("address"))
                if is_oc and ep >= oc_cutoff:
                    oc_blocked.add(sym)
                elif (not is_oc) and ep >= cex_cutoff:
                    cex_blocked.add(sym)
        except Exception:
            pass

    tracker_path = os.path.join(DATA_DIR, "multibagger_tracker.json")
    if os.path.exists(tracker_path):
        try:
            with open(tracker_path, "r", encoding="utf-8") as f:
                items = (json.load(f) or {}).get("tracked") or []
            for t in items:
                sym = str(t.get("symbol") or "").upper().strip()
                if not sym:
                    continue
                ep = int(t.get("enrolled_epoch") or 0)
                ts = str(t.get("target_status") or "").upper()
                trough = safe_float(t.get("trough_pnl_pct"), 0.0)
                if ts == "HIT_SL" or trough <= -22.0:
                    is_oc = t.get("track") == "onchain_alpha" or bool(t.get("address"))
                    if is_oc and ep >= oc_cutoff:
                        oc_blocked.add(sym)
                    elif (not is_oc) and ep >= cex_cutoff:
                        cex_blocked.add(sym)
        except Exception:
            pass

    return oc_blocked, cex_blocked


def evaluate_dexscreener_pool(pair: Dict[str, Any]) -> Tuple[bool, str, float]:
    """
    Validate a DexScreener pool against quote-token whitelist, one-sided fake LP,
    and sanity-cap thresholds. Returns (is_valid, reason, quote_liq_usd).
    """
    liq_obj = pair.get("liquidity") or {}
    liq_usd = safe_float(liq_obj.get("usd"), 0.0)
    px_usd = safe_float(pair.get("priceUsd"), 0.0)
    mc = safe_float(pair.get("marketCap") or pair.get("fdv"), 0.0)
    quote_sym = str((pair.get("quoteToken") or {}).get("symbol") or "").upper()
    pch = pair.get("priceChange") or {}
    ch1h = safe_float(pch.get("h1"), 0.0)
    ch24h = safe_float(pch.get("h24"), 0.0)

    if liq_usd <= 0 or px_usd <= 0:
        return False, "zero_liquidity_or_price", 0.0
    if quote_sym not in VALID_QUOTE_SYMBOLS:
        return False, f"invalid_quote:{quote_sym or 'UNKNOWN'}", 0.0

    liq_quote_amt = safe_float(liq_obj.get("quote"), 0.0)
    liq_base_amt = safe_float(liq_obj.get("base"), 0.0)
    if quote_sym in {"USDC", "USDT"} and liq_quote_amt > 0:
        quote_usd = liq_quote_amt
    elif liq_base_amt > 0:
        base_usd = liq_base_amt * px_usd
        quote_usd = max(0.0, liq_usd - base_usd)
    else:
        quote_usd = liq_usd * 0.5

    if quote_usd < MIN_ONCHAIN_QUOTE_LIQ_USD:
        return False, f"thin_quote_liq:${quote_usd:.0f}", quote_usd
    if liq_usd > 0 and (quote_usd / liq_usd) < MIN_ONCHAIN_QUOTE_LIQ_SHARE:
        return False, f"one_sided_fake_lp:{quote_usd / liq_usd:.3f}", quote_usd
    if abs(ch1h) > MAX_ONCHAIN_CHG_1H_PCT:
        return False, f"sanity_cap_1h:{ch1h:.1f}%", quote_usd
    if abs(ch24h) > MAX_ONCHAIN_CHG_24H_PCT:
        return False, f"sanity_cap_24h:{ch24h:.1f}%", quote_usd
    if mc > MAX_ONCHAIN_MC_USD:
        return False, f"sanity_cap_mc:${mc:,.0f}", quote_usd
    if mc > 0 and liq_usd > 0 and (mc / liq_usd) > MAX_ONCHAIN_MC_LIQ_RATIO:
        return False, f"sanity_cap_mc_liq:{mc / liq_usd:.1f}x", quote_usd

    return True, "ok", quote_usd


def check_onchain_sanity_and_spoof(
    ch1h: float,
    ch24h: float,
    mc: float,
    liq: float,
    rc_score: int = -1,
    rc_risk_names: Optional[List[str]] = None,
    quote_usd: Optional[float] = None,
) -> Tuple[bool, str]:
    """Shared Sanity Cap, One-Sided LP, and RugCheck/Copycat filter for On-Chain Track C."""
    if abs(ch1h) > MAX_ONCHAIN_CHG_1H_PCT:
        return False, f"sanity_cap_1h:{ch1h:.1f}%"
    if abs(ch24h) > MAX_ONCHAIN_CHG_24H_PCT:
        return False, f"sanity_cap_24h:{ch24h:.1f}%"
    if mc > MAX_ONCHAIN_MC_USD:
        return False, f"sanity_cap_mc:${mc:,.0f}"
    if mc > 0 and liq > 0 and (mc / liq) > MAX_ONCHAIN_MC_LIQ_RATIO:
        return False, f"sanity_cap_mc_liq:{mc / liq:.1f}x"
    if quote_usd is not None:
        if quote_usd < MIN_ONCHAIN_QUOTE_LIQ_USD:
            return False, f"thin_quote_liq:${quote_usd:.0f}"
        if liq > 0 and (quote_usd / liq) < MIN_ONCHAIN_QUOTE_LIQ_SHARE:
            return False, f"one_sided_fake_lp:{quote_usd / liq:.3f}"
    if rc_score >= MAX_ONCHAIN_RUGCHECK_SCORE:
        return False, f"rugcheck_high_score:{rc_score}"
    for rname in (rc_risk_names or []):
        rlow = str(rname).lower()
        for kw in BLOCKED_RUGCHECK_RISK_KEYWORDS:
            if kw in rlow:
                return False, f"rugcheck_blocked_risk:{rname}"
    return True, "ok"


def fetch_dexscreener_token(address: str, strict: bool = False) -> Dict[str, Any]:
    """Fetch highest-quality DexScreener pair for a Solana/Base token CA (cached within run)."""
    if not address:
        return {}
    ck = f"{address.strip().lower()}:{1 if strict else 0}"
    with _CACHE_LOCK:
        if ck in _RUN_DS_CACHE:
            return _RUN_DS_CACHE[ck]
    url = f"https://api.dexscreener.com/latest/dex/tokens/{urllib.parse.quote(address.strip())}"
    try:
        data = http_get_json(url, timeout=10)
        pairs = data.get("pairs") or []
        if not pairs:
            return {}
        clean_pools: List[Tuple[float, float, Dict[str, Any]]] = []
        for p in pairs:
            ok, _reason, quote_usd = evaluate_dexscreener_pool(p)
            if ok:
                vol24 = safe_float((p.get("volume") or {}).get("h24"), 0.0)
                clean_pools.append((quote_usd, vol24, p))
        if clean_pools:
            best_quote, _vol, best_pool = max(clean_pools, key=lambda item: (item[0], item[1]))
            out = dict(best_pool)
            out["_quote_liq_usd"] = round(best_quote, 2)
            with _CACHE_LOCK:
                _RUN_DS_CACHE[ck] = out
            return out
        if strict:
            return {}
        # Non-strict fallback (e.g. OHLCV enrichment): only allow valid quote tokens within sanity caps
        safe_fallback = []
        for p in pairs:
            qsym = str((p.get("quoteToken") or {}).get("symbol") or "").upper()
            mc = safe_float(p.get("marketCap") or p.get("fdv"), 0.0)
            pch = p.get("priceChange") or {}
            ch1h = safe_float(pch.get("h1"), 0.0)
            ch24h = safe_float(pch.get("h24"), 0.0)
            if (
                qsym in VALID_QUOTE_SYMBOLS
                and mc <= MAX_ONCHAIN_MC_USD
                and abs(ch1h) <= MAX_ONCHAIN_CHG_1H_PCT
                and abs(ch24h) <= MAX_ONCHAIN_CHG_24H_PCT
            ):
                safe_fallback.append(p)
        if not safe_fallback:
            return {}
        best_fb = max(safe_fallback, key=lambda p: safe_float((p.get("liquidity") or {}).get("usd"), 0.0))
        with _CACHE_LOCK:
            _RUN_DS_CACHE[ck] = best_fb
        return best_fb
    except Exception:
        return {}


def fetch_geckoterminal_klines(chain: str, pool_address: str, timeframe: str = "1h", limit: int = 120) -> List[Dict[str, float]]:
    """
    Fetch GeckoTerminal pool OHLCV (cloud-safe fallback when gmgn-cli is unavailable).
    Supports 15m, 1h, 4h, 1d, 1w, 1M (derives 1w/1M cleanly from daily candles).
    """
    if not pool_address:
        return []
    if timeframe in {"1w", "1W", "1M"}:
        daily = fetch_geckoterminal_klines(chain, pool_address, timeframe="1d", limit=200)
        return aggregate_ohlcv_bars(daily, timeframe)[-limit:]
    net = GECKOTERMINAL_NET_MAP.get(chain.lower(), "solana")
    tf_map = {
        "15m": ("minute", 15),
        "1h": ("hour", 1),
        "4h": ("hour", 4),
        "1d": ("day", 1),
        "1D": ("day", 1),
    }
    unit, agg = tf_map.get(timeframe, ("hour", 1))
    url = f"https://api.geckoterminal.com/api/v2/networks/{net}/pools/{urllib.parse.quote(pool_address)}/ohlcv/{unit}?aggregate={agg}&limit={min(limit, 200)}"
    for attempt in range(2):
        try:
            data = http_get_json(url, timeout=12)
            ohlcv_list = data.get("data", {}).get("attributes", {}).get("ohlcv_list", [])
            bars = []
            seen_ts = set()
            for row in ohlcv_list:
                if not isinstance(row, (list, tuple)) or len(row) < 6:
                    continue
                ts_ms = int(float(row[0])) * 1000
                if ts_ms in seen_ts:
                    continue
                seen_ts.add(ts_ms)
                o, h, l, c, v = safe_float(row[1]), safe_float(row[2]), safe_float(row[3]), safe_float(row[4]), safe_float(row[5])
                if o > 0 and h > 0 and l > 0 and c > 0:
                    bars.append({"time": ts_ms, "open": o, "high": h, "low": l, "close": c, "volume": v})
            bars.sort(key=lambda x: x["time"])
            return bars[-limit:]
        except urllib.error.HTTPError as he:
            if he.code == 429 and attempt == 0:
                time.sleep(1.5)
                continue
            return []
        except Exception:
            return []
    return []


def fetch_gmgn_klines(chain: str, address: str, resolution: str = "1h", limit: int = 120) -> List[Dict[str, float]]:
    tf_map = {"15m": "15m", "1h": "1h", "4h": "4h", "1d": "1d", "1D": "1d"}
    res = tf_map.get(resolution, "1h")
    bars: List[Dict[str, float]] = []
    if has_gmgn_cli():
        data = run_gmgn_json(["market", "kline", "--chain", chain, "--address", address, "--resolution", res, "--raw"], timeout=20)
        raw_list = data.get("list") or data.get("data", {}).get("list") or []
        seen_ts = set()
        for row in raw_list:
            ts = safe_int(row.get("time"), 0)
            if ts <= 0:
                continue
            ts_ms = ts if ts > 1_000_000_000_000 else ts * 1000
            if ts_ms in seen_ts:
                continue
            seen_ts.add(ts_ms)
            o = safe_float(row.get("open"))
            h = safe_float(row.get("high"))
            l = safe_float(row.get("low"))
            c = safe_float(row.get("close"))
            v = safe_float(row.get("volume"))
            if o > 0 and h > 0 and l > 0 and c > 0:
                bars.append({"time": ts_ms, "open": o, "high": h, "low": l, "close": c, "volume": v})
        bars.sort(key=lambda x: x["time"])

    if not bars and address:
        pair = fetch_dexscreener_token(address)
        pool_addr = pair.get("pairAddress", "")
        chain_id = pair.get("chainId") or chain
        if pool_addr:
            bars = fetch_geckoterminal_klines(chain_id, pool_addr, timeframe=res, limit=limit)
    return bars[-limit:]


def get_unified_bars_and_live(
    symbol: str,
    address: str = "",
    chain: str = "cex",
    cg_id: str = "",
    limit: int = 120,
) -> Tuple[List[Dict[str, float]], float]:
    """Single Source of Truth for 1H OHLCV bars + live USD price across Screener, Ledger, and Tracker."""
    sym = str(symbol or "").upper().strip()
    addr = str(address or "").strip()
    ch = str(chain or ("sol" if addr else "cex")).lower().strip()
    ck = f"oc:{ch}:{addr.lower()}" if addr else f"cex:{sym}"

    with _CACHE_LOCK:
        cached = _RUN_BARS_CACHE.get(ck)
    if cached is not None:
        return list(cached[0]), float(cached[1])

    if addr:
        bars = fetch_gmgn_klines(ch or "sol", addr, resolution="1h", limit=limit)
        pair = fetch_dexscreener_token(addr)
        live_p = safe_float(pair.get("priceUsd"), 0.0)
        if live_p <= 0 and bars:
            live_p = safe_float(bars[-1].get("close"), 0.0)
    else:
        bars = fetch_gateio_klines(sym, timeframe="1h", limit=limit, coin_id=cg_id)
        gt = fetch_gateio_all_tickers(use_cache=True).get(sym)
        live_p = safe_float((gt or {}).get("last"), 0.0)
        if live_p <= 0 and bars:
            live_p = safe_float(bars[-1].get("close"), 0.0)

    if bars or live_p > 0:
        with _CACHE_LOCK:
            _RUN_BARS_CACHE[ck] = (list(bars), float(live_p))
    return list(bars), float(live_p)


def fetch_multi_tf_klines(
    symbol: str,
    address: str = "",
    chain: str = "sol",
    coin_id: str = "",
) -> Dict[str, List[Dict[str, float]]]:
    """
    Fetch multi-timeframe OHLCV bundle (`1h`, `4h`, `1d`, `1w`, `1M`) for deep Harmonic,
    Elliott Wave, and Backtesting analysis across CEX and On-Chain tokens.
    """
    if address:
        b_1h = fetch_gmgn_klines(chain, address, resolution="1h", limit=160)
        pair = fetch_dexscreener_token(address)
        pool_addr = pair.get("pairAddress", "")
        chain_id = pair.get("chainId") or chain
        b_1d = fetch_geckoterminal_klines(chain_id, pool_addr, timeframe="1d", limit=200) if pool_addr else []
        if not b_1d and b_1h:
            b_1d = aggregate_ohlcv_bars(b_1h, "1d")
        b_4h = aggregate_ohlcv_bars(b_1h, "4h") if b_1h else []
        b_1w = aggregate_ohlcv_bars(b_1d, "1w") if b_1d else []
        b_1m = aggregate_ohlcv_bars(b_1d, "1M") if b_1d else []
        return {"1h": b_1h, "4h": b_4h, "1d": b_1d, "1w": b_1w, "1M": b_1m}

    if not address and symbol.upper().strip() in {"BTC", "XAUUSD"}:
        sym = symbol.upper().strip()
        yahoo_sym = "BTC-USD" if sym == "BTC" else "GC=F"
        y_1h = fetch_yahoo_klines(yahoo_sym, interval="1h", rng="1mo")
        b_1h = y_1h[-320:] if y_1h else fetch_gateio_klines(sym, timeframe="1h", limit=240, coin_id=coin_id)
        b_4h = aggregate_ohlcv_bars(y_1h, "4h")[-240:] if y_1h else fetch_gateio_klines(sym, timeframe="4h", limit=240, coin_id=coin_id)
        if not b_4h and b_1h:
            b_4h = aggregate_ohlcv_bars(b_1h, "4h")
        y_1d = fetch_yahoo_klines(yahoo_sym, interval="1d", rng="5y")
        if not y_1d:
            y_1d = fetch_gateio_klines(sym, timeframe="1d", limit=1000, coin_id=coin_id)
        b_1d = y_1d[-650:] if y_1d else (aggregate_ohlcv_bars(b_4h, "1d") if b_4h else [])
        src_long = y_1d if y_1d else b_1d
        b_1w = aggregate_ohlcv_bars(src_long, "1w")[-220:] if src_long else []
        b_1m = aggregate_ohlcv_bars(src_long, "1M")[-72:] if src_long else []
        return {"1h": b_1h, "4h": b_4h, "1d": b_1d, "1w": b_1w, "1M": b_1m}

    b_1h = fetch_gateio_klines(symbol, timeframe="1h", limit=180, coin_id=coin_id)
    b_4h = fetch_gateio_klines(symbol, timeframe="4h", limit=240, coin_id=coin_id)
    if not b_4h and b_1h:
        b_4h = aggregate_ohlcv_bars(b_1h, "4h")
    b_1d = fetch_gateio_klines(symbol, timeframe="1d", limit=600, coin_id=coin_id)
    if not b_1d and b_4h:
        b_1d = aggregate_ohlcv_bars(b_4h, "1d")
    b_1w = aggregate_ohlcv_bars(b_1d, "1w") if b_1d else []
    b_1m = aggregate_ohlcv_bars(b_1d, "1M") if b_1d else []
    return {"1h": b_1h, "4h": b_4h, "1d": b_1d, "1w": b_1w, "1M": b_1m}


def build_macro_asset_record(
    symbol: str,
    tfs: Dict[str, List[Dict[str, float]]],
    usdt_idr: float,
    reku_map: Optional[Dict[str, Dict[str, float]]] = None,
) -> Dict[str, Any]:
    """Build structured snapshot + rule-of-thumb levels for dedicated BTC & XAUUSD terminal."""
    sym = symbol.upper().strip()
    b_1h = tfs.get("1h") or []
    b_1d = tfs.get("1d") or []
    ref_bars = b_1h if b_1h else b_1d
    price_usd = safe_float(ref_bars[-1]["close"], 0.0) if ref_bars else 0.0

    chg_1h = 0.0
    if len(b_1h) >= 2 and b_1h[-2]["close"] > 0:
        chg_1h = ((b_1h[-1]["close"] - b_1h[-2]["close"]) / b_1h[-2]["close"]) * 100.0

    chg_24h = 0.0
    if len(b_1h) >= 25 and b_1h[-25]["close"] > 0:
        chg_24h = ((b_1h[-1]["close"] - b_1h[-25]["close"]) / b_1h[-25]["close"]) * 100.0
    elif len(b_1d) >= 2 and b_1d[-2]["close"] > 0:
        chg_24h = ((b_1d[-1]["close"] - b_1d[-2]["close"]) / b_1d[-2]["close"]) * 100.0

    chg_7d = 0.0
    if len(b_1d) >= 8 and b_1d[-8]["close"] > 0:
        chg_7d = ((b_1d[-1]["close"] - b_1d[-8]["close"]) / b_1d[-8]["close"]) * 100.0

    rk = (reku_map or {}).get(sym) if sym == "BTC" else None
    reku_mid = rk["mid"] if (rk and rk.get("mid", 0) > 0) else None
    levels = analyze_structure(
        b_1d or b_1h,
        price_usd,
        usdt_idr,
        reku_mid_idr=reku_mid,
        is_onchain=False,
    )

    if sym == "XAUUSD":
        price_idr_gram = (price_usd * usdt_idr) / 31.1034768 if (price_usd > 0 and usdt_idr > 0) else 0.0
        return {
            "symbol": "XAUUSD",
            "name": "Gold Spot / COMEX (XAU/USD)",
            "track": "macro",
            "coin_type": "Safe-Haven Commodity",
            "tv_symbol": "OANDA:XAUUSD",
            "source_label": "COMEX GC=F / XAUT Fallback",
            "price_usd": round(price_usd, 2),
            "price_idr": round(price_idr_gram, 0),
            "idr_unit": "gram",
            "chg_1h": round(chg_1h, 2),
            "chg_24h": round(chg_24h, 2),
            "chg_7d": round(chg_7d, 2),
            "levels": levels,
        }

    price_idr_btc = reku_mid if reku_mid else price_usd * usdt_idr
    return {
        "symbol": "BTC",
        "name": "Bitcoin (BTC/USD)",
        "track": "macro",
        "coin_type": "Crypto Benchmark",
        "tv_symbol": "BINANCE:BTCUSDT",
        "source_label": "Yahoo BTC-USD / Gate.io",
        "price_usd": round(price_usd, 2),
        "price_idr": round(price_idr_btc, 0),
        "idr_unit": "BTC",
        "reku": rk,
        "chg_1h": round(chg_1h, 2),
        "chg_24h": round(chg_24h, 2),
        "chg_7d": round(chg_7d, 2),
        "levels": levels,
    }


def fetch_rugcheck_summary(address: str) -> Dict[str, Any]:
    """Fetch Solana on-chain forensic audit (real holders, top10, creator balance, LP lock) from RugCheck."""
    if not address or not re.match(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$", address):
        return {}
    data: Dict[str, Any] = {}
    used_full = False
    try:
        full_data = http_get_json(f"https://api.rugcheck.xyz/v1/tokens/{address}/report", timeout=9)
        if isinstance(full_data, dict) and "score" in full_data:
            data = full_data
            used_full = True
    except Exception:
        data = {}

    if not data:
        try:
            sum_data = http_get_json(f"https://api.rugcheck.xyz/v1/tokens/{address}/report/summary", timeout=8)
            if isinstance(sum_data, dict) and "score" in sum_data:
                data = sum_data
        except Exception:
            return {}

    if not data:
        return {}

    risks = data.get("risks") or []
    lp_locked = safe_float(data.get("lpLockedPct"), -1.0)
    if lp_locked < 0 and used_full:
        lp_vals = [
            safe_float(((m.get("lp") or {}).get("lpLockedPct")), 0.0)
            for m in (data.get("markets") or [])
            if isinstance(m, dict)
        ]
        lp_locked = max(lp_vals) if lp_vals else 0.0
    if lp_locked < 0:
        lp_locked = 0.0

    total_holders = safe_int(data.get("totalHolders"), 0)
    creator_bal = safe_float(data.get("creatorBalance"), 0.0)
    supply_raw = safe_float((data.get("token") or {}).get("supply"), 0.0)
    dev_hold_pct = round((creator_bal / supply_raw) * 100.0, 2) if (supply_raw > 0 and creator_bal > 0) else 0.0

    top_holders = data.get("topHolders") or []
    known_acc = data.get("knownAccounts") or {}
    non_amm_pcts: List[float] = []
    for h in top_holders:
        if not isinstance(h, dict):
            continue
        owner = str(h.get("owner") or "")
        k_type = str(((known_acc.get(owner) or {}).get("type") or "")).upper()
        if k_type in {"AMM", "LP", "POOL", "CREATOR_LOCK", "LOCKER"}:
            continue
        non_amm_pcts.append(safe_float(h.get("pct"), 0.0))
        if len(non_amm_pcts) >= 10:
            break
    top_10_pct = round(min(100.0, sum(non_amm_pcts)), 2) if non_amm_pcts else 18.0

    return {
        "rugcheck_score": safe_int(data.get("score"), -1),
        "score_normalised": safe_int(data.get("score_normalised"), -1),
        "lp_locked_pct": round(lp_locked, 1),
        "risks_count": len(risks) if isinstance(risks, list) else 0,
        "risk_names": [str(r.get("name", "")) for r in risks if isinstance(r, dict) and r.get("name")],
        "token_program": str(data.get("tokenProgram") or ""),
        "holder_count": total_holders,
        "top_10_pct": top_10_pct,
        "dev_hold_pct": dev_hold_pct,
        "creator_close": creator_bal == 0.0,
    }


def fetch_goplus_evm_security(chain: str, address: str) -> Dict[str, Any]:
    """Fetch real EVM token security & holder forensics (Base, BSC, ETH, Arbitrum) from GoPlus."""
    cid = GOPLUS_CHAIN_IDS.get(str(chain or "").lower())
    if not cid or not address or not re.match(r"^0x[a-fA-F0-9]{40}$", address):
        return {}
    url = f"https://api.gopluslabs.io/api/v1/token_security/{cid}?contract_addresses={address.lower()}"
    try:
        resp = http_get_json(url, timeout=8)
        res_map = resp.get("result") or {}
        if not isinstance(res_map, dict) or not res_map:
            return {}
        info = res_map.get(address.lower()) or next(iter(res_map.values()), {})
        if not isinstance(info, dict) or not info:
            return {}

        is_hp = 1 if str(info.get("is_honeypot") or "0") == "1" else 0
        is_open = str(info.get("is_open_source") or "1") != "0"
        is_mintable = str(info.get("is_mintable") or "0") == "1"
        buy_tax = round(safe_float(info.get("buy_tax"), 0.0) * 100.0, 2)
        sell_tax = round(safe_float(info.get("sell_tax"), 0.0) * 100.0, 2)
        holders = safe_int(info.get("holder_count"), 0)
        creator_pct = round(safe_float(info.get("creator_percent"), 0.0) * 100.0, 2)

        raw_holders = info.get("holders") or []
        eoa_pcts: List[float] = []
        for h in raw_holders:
            if not isinstance(h, dict):
                continue
            if safe_int(h.get("is_contract"), 0) == 1 or safe_int(h.get("is_locked"), 0) == 1:
                continue
            eoa_pcts.append(safe_float(h.get("percent"), 0.0) * 100.0)
            if len(eoa_pcts) >= 10:
                break
        top_10_pct = round(min(100.0, sum(eoa_pcts)), 2) if eoa_pcts else 25.0

        lp_holders = info.get("lp_holders") or []
        lp_locked_pct = 0.0
        burn_addrs = {"0x000000000000000000000000000000000000dead", "0x0000000000000000000000000000000000000000"}
        for lp in lp_holders:
            if not isinstance(lp, dict):
                continue
            lp_addr = str(lp.get("address") or "").lower()
            if safe_int(lp.get("is_locked"), 0) == 1 or lp_addr in burn_addrs:
                lp_locked_pct += safe_float(lp.get("percent"), 0.0) * 100.0
        lp_locked_pct = round(min(100.0, lp_locked_pct), 1)

        risks: List[str] = []
        if is_hp:
            risks.append("Honeypot")
        if not is_open:
            risks.append("Closed Source")
        if buy_tax > 10.0 or sell_tax > 10.0:
            risks.append(f"High Tax ({buy_tax:.0f}%/{sell_tax:.0f}%)")
        if is_mintable:
            risks.append("Mintable")

        score_penalty = (is_hp * 5000) + (0 if is_open else 2500) + (1500 if (buy_tax > 10.0 or sell_tax > 10.0) else 0) + (10 if is_mintable else 0)
        return {
            "is_honeypot": is_hp,
            "is_open_source": is_open,
            "buy_tax": buy_tax,
            "sell_tax": sell_tax,
            "holder_count": holders,
            "top_10_pct": top_10_pct,
            "dev_hold_pct": creator_pct,
            "creator_close": creator_pct <= 0.1,
            "lp_locked_pct": lp_locked_pct,
            "rugcheck_score": score_penalty,
            "risks_count": len(risks),
            "risk_names": risks,
        }
    except Exception:
        return {}


_CLOUD_ONCHAIN_CACHE: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}


def _fetch_gt_trending_with_retry(url: str) -> List[Dict[str, Any]]:
    for attempt in range(2):
        try:
            gt = http_get_json(url, timeout=12)
            return gt.get("data") or []
        except urllib.error.HTTPError as he:
            if he.code == 429 and attempt == 0:
                time.sleep(3.0)
                continue
            print(f"[screener] GT trending HTTP {he.code} for {url}")
            return []
        except Exception as exc:
            print(f"[screener] GT trending err for {url}: {exc}")
            return []
    return []


def _fetch_dexscreener_chain_fallback_cas(chain_key: str) -> List[str]:
    """Fallback candidate discovery via DexScreener profiles/boosts/search when GeckoTerminal 429s."""
    ds_chain_map = {"sol": "solana", "base": "base", "bsc": "bsc", "eth": "ethereum", "arbitrum": "arbitrum"}
    ds_chain = ds_chain_map.get(chain_key, chain_key)
    cas: List[str] = []
    seen = set()
    for ep in ("https://api.dexscreener.com/token-profiles/latest/v1", "https://api.dexscreener.com/token-boosts/top/v1"):
        try:
            rows = http_get_json(ep, timeout=10)
            if isinstance(rows, list):
                for r in rows:
                    if str(r.get("chainId") or "").lower() == ds_chain:
                        ca = str(r.get("tokenAddress") or "").strip()
                        if ca and ca.lower() not in seen:
                            seen.add(ca.lower())
                            cas.append(ca)
        except Exception:
            pass
    if len(cas) < 6:
        q_map = {"base": "WETH", "bsc": "WBNB", "eth": "WETH", "arbitrum": "WETH", "sol": "SOL"}
        try:
            res = http_get_json(f"https://api.dexscreener.com/latest/dex/search?q={q_map.get(chain_key, 'USDC')}", timeout=10)
            for p in (res.get("pairs") or []):
                if str(p.get("chainId") or "").lower() == ds_chain:
                    ca = str((p.get("baseToken") or {}).get("address") or "").strip()
                    if ca and ca.lower() not in seen:
                        seen.add(ca.lower())
                        cas.append(ca)
        except Exception:
            pass
    return cas[:16]


def fetch_cloud_onchain_trending(
    limit: int = 16,
    chains: Tuple[str, ...] = ("sol", "base", "bsc", "eth", "arbitrum"),
    per_chain_limit: int = 4,
) -> List[Dict[str, Any]]:
    """
    Cloud-autonomous Multi-Chain trending & real forensic scanner via GeckoTerminal + DexScreener + RugCheck/GoPlus
    covering Solana, Base, BSC, Ethereum, and Arbitrum (zero hardcoded dummy smart-money/holder numbers).
    """
    cache_key = f"{','.join(chains)}:{per_chain_limit}"
    now_ts = time.time()
    cached = _CLOUD_ONCHAIN_CACHE.get(cache_key)
    if cached and (now_ts - cached[0]) < 300.0:
        return cached[1][:limit]

    # Single-shot global GeckoTerminal trending request first to conserve rate limits
    global_by_net: Dict[str, List[str]] = {}
    for p in _fetch_gt_trending_with_retry("https://api.geckoterminal.com/api/v2/networks/trending_pools?page=1"):
        pid = str(p.get("id") or "")
        net_prefix = pid.split("_", 1)[0].lower() if "_" in pid else ""
        rel = p.get("relationships") or {}
        base_id = str(((rel.get("base_token") or {}).get("data") or {}).get("id") or "")
        ca = base_id.split("_", 1)[-1] if "_" in base_id else ""
        if net_prefix and ca:
            global_by_net.setdefault(net_prefix, []).append(ca)

    results: List[Dict[str, Any]] = []
    seen_ca = set()
    for ch in chains:
        if len(results) >= limit:
            break
        net = GECKOTERMINAL_NET_MAP.get(ch.lower())
        if not net:
            continue
        chain_key = "arbitrum" if ch.lower() in {"arbitrum", "arb"} else ch.lower()
        chain_hits = 0
        try:
            ca_candidates = list(global_by_net.get(net, []))
            if len(ca_candidates) < 6:
                time.sleep(0.75)
                for p in _fetch_gt_trending_with_retry(f"https://api.geckoterminal.com/api/v2/networks/{net}/trending_pools?page=1"):
                    rel = p.get("relationships") or {}
                    base_id = str(((rel.get("base_token") or {}).get("data") or {}).get("id") or "")
                    ca = base_id.split("_", 1)[-1] if "_" in base_id else ""
                    if ca and ca not in ca_candidates:
                        ca_candidates.append(ca)
            if not ca_candidates:
                ca_candidates = _fetch_dexscreener_chain_fallback_cas(chain_key)

            for ca in ca_candidates[:16]:
                if chain_hits >= per_chain_limit or len(results) >= limit:
                    break
                if not ca or ca in EXCLUDED_ADDRESSES or ca.lower() in seen_ca:
                    continue
                seen_ca.add(ca.lower())

                pair = fetch_dexscreener_token(ca, strict=True)
                if not pair:
                    continue
                base_tok = pair.get("baseToken") or {}
                sym = str(base_tok.get("symbol") or "").strip().upper()
                if not sym or sym == "FIONA" or sym in ONCHAIN_SKIP_MAJOR_SYMBOLS:
                    continue

                liq = safe_float((pair.get("liquidity") or {}).get("usd"), 0.0)
                quote_usd = safe_float(pair.get("_quote_liq_usd"), 0.0)
                mc = safe_float(pair.get("marketCap") or pair.get("fdv"), 0.0)
                vol_obj = pair.get("volume") or {}
                vol24 = safe_float(vol_obj.get("h24"), 0.0)
                vol1h = safe_float(vol_obj.get("h1"), 0.0)
                if liq < 22000 or mc < 60000:
                    continue

                pch = pair.get("priceChange") or {}
                ch1h = safe_float(pch.get("h1"))
                ch5m = safe_float(pch.get("m5"))
                ch24h = safe_float(pch.get("h24"))

                if chain_key == "sol":
                    sec = fetch_rugcheck_summary(ca)
                    fsrc = "RugCheck Full + DexScreener" if sec else "GeckoTerminal + DexScreener"
                    rc_score = sec.get("rugcheck_score", -1)
                    rc_risks = sec.get("risks_count", 0)
                    rc_risk_names = sec.get("risk_names", [])
                    holders = safe_int(sec.get("holder_count"), 0)
                    top10_pct = safe_float(sec.get("top_10_pct"), 18.0)
                    dev_hold_pct = safe_float(sec.get("dev_hold_pct"), 0.0)
                    creator_close = bool(sec.get("creator_close", True))
                    lp_locked = safe_float(sec.get("lp_locked_pct"), 0.0)
                    is_hp = 0
                    rug_ratio = 0.0 if (rc_score <= 15 or rc_score < 0) else min(0.5, rc_score / 100.0)
                else:
                    sec = fetch_goplus_evm_security(chain_key, ca)
                    if not sec:
                        continue
                    fsrc = "GoPlus EVM + DexScreener"
                    rc_score = sec.get("rugcheck_score", 0)
                    rc_risks = sec.get("risks_count", 0)
                    rc_risk_names = sec.get("risk_names", [])
                    holders = safe_int(sec.get("holder_count"), 0)
                    top10_pct = safe_float(sec.get("top_10_pct"), 25.0)
                    dev_hold_pct = safe_float(sec.get("dev_hold_pct"), 0.0)
                    creator_close = bool(sec.get("creator_close", False))
                    lp_locked = safe_float(sec.get("lp_locked_pct"), 0.0)
                    is_hp = safe_int(sec.get("is_honeypot"), 0)
                    if is_hp == 1 or not sec.get("is_open_source", True) or sec.get("buy_tax", 0.0) > 10.0 or sec.get("sell_tax", 0.0) > 10.0:
                        print(f"[screener] rejected EVM token {sym} ({chain_key}): {rc_risk_names}")
                        continue
                    rug_ratio = 0.0 if rc_score <= 15 else 0.35

                ok, reason = check_onchain_sanity_and_spoof(
                    ch1h=ch1h,
                    ch24h=ch24h,
                    mc=mc,
                    liq=liq,
                    rc_score=rc_score,
                    rc_risk_names=rc_risk_names,
                    quote_usd=quote_usd,
                )
                if not ok:
                    print(f"[screener] rejected cloud token {sym} ({chain_key}:{ca[:8]}): {reason}")
                    continue

                tx24 = (pair.get("txns") or {}).get("h24") or {}
                socials = (pair.get("info") or {}).get("socials") or []
                tw = next((s.get("url", "") for s in socials if s.get("type") == "twitter"), "")
                pair_created_ms = safe_float(pair.get("pairCreatedAt"), 0.0)
                pair_age_hours = round(max(0.0, (time.time() * 1000.0 - pair_created_ms) / 3600_000.0), 1) if pair_created_ms > 0 else 0.0
                results.append({
                    "chain": chain_key,
                    "address": ca,
                    "symbol": sym,
                    "name": base_tok.get("name") or sym,
                    "logo": (pair.get("info") or {}).get("imageUrl", ""),
                    "price": safe_float(pair.get("priceUsd")),
                    "market_cap": mc,
                    "liquidity": liq,
                    "quote_liq_usd": quote_usd,
                    "volume": vol24,
                    "volume_1h": vol1h,
                    "dex_id": str(pair.get("dexId") or net),
                    "pair_age_hours": pair_age_hours,
                    "price_change_percent1h": ch1h,
                    "price_change_percent5m": ch5m,
                    "price_change_percent": ch24h,
                    "buys": safe_int(tx24.get("buys"), 0),
                    "sells": safe_int(tx24.get("sells"), 0),
                    "holder_count": holders,
                    "top_10_holder_rate": round(top10_pct / 100.0, 4),
                    "dev_team_hold_rate": round(dev_hold_pct / 100.0, 4),
                    "smart_degen_count": 0,
                    "renowned_count": 0,
                    "rug_ratio": rug_ratio,
                    "is_honeypot": is_hp,
                    "creator_close": creator_close,
                    "cto_flag": 0,
                    "twitter_username": tw,
                    "pool_address": pair.get("pairAddress") or "",
                    "rugcheck_score": rc_score,
                    "lp_locked_pct": lp_locked,
                    "rugcheck_risks_count": rc_risks,
                    "rugcheck_risk_names": rc_risk_names,
                    "forensic_source": fsrc,
                })
                chain_hits += 1
        except Exception as exc:
            print(f"[screener] cloud onchain fallback error ({chain_key}): {exc}")
    if results:
        _CLOUD_ONCHAIN_CACHE[cache_key] = (time.time(), results)
    return results


# ---------------------------------------------------------------------------
# 4. TECHNICAL STRUCTURE: FIB + EMA20 + ATR14 + SMC (OB & FVG) + RULE OF THUMB
# ---------------------------------------------------------------------------

def compute_ema(values: List[float], period: int = 20) -> List[float]:
    if not values:
        return []
    k = 2.0 / (period + 1)
    emas = [values[0]]
    for val in values[1:]:
        emas.append(val * k + emas[-1] * (1.0 - k))
    return emas


def compute_atr(bars: List[Dict[str, float]], period: int = 14) -> float:
    if len(bars) < 2:
        return 0.0
    trs = []
    for i in range(1, len(bars)):
        h = bars[i]["high"]
        l = bars[i]["low"]
        pc = bars[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    recent = trs[-period:] if len(trs) >= period else trs
    return sum(recent) / len(recent) if recent else 0.0


def compute_rsi(closes: List[float], period: int = 14) -> List[float]:
    if not closes:
        return []
    n = len(closes)
    rsis = [50.0] * n
    if n <= period:
        return rsis
    gains = [0.0] * n
    losses = [0.0] * n
    for i in range(1, n):
        diff = closes[i] - closes[i - 1]
        gains[i] = max(0.0, diff)
        losses[i] = max(0.0, -diff)
    avg_g = sum(gains[1 : period + 1]) / period
    avg_l = sum(losses[1 : period + 1]) / period
    for i in range(period, n):
        if i > period:
            avg_g = (avg_g * (period - 1) + gains[i]) / period
            avg_l = (avg_l * (period - 1) + losses[i]) / period
        if avg_l <= 1e-12:
            rsis[i] = 100.0 if avg_g > 0 else 50.0
        else:
            rs = avg_g / avg_l
            rsis[i] = 100.0 - (100.0 / (1.0 + rs))
    return rsis


def compute_bollinger_metrics(closes: List[float], period: int = 20, mult: float = 2.0, is_onchain: bool = False) -> Dict[str, Any]:
    if len(closes) < period:
        p = closes[-1] if closes else 0.0
        return {
            "bb_upper": p * 1.03,
            "bb_mid": p,
            "bb_lower": p * 0.97,
            "bb_width_pct": 0.0,
            "bb_width_pctl": 50.0,
            "bb_pos": 50.0,
            "bb_squeeze": False,
        }
    widths: List[float] = []
    upper = mid = lower = closes[-1]
    for idx in range(period - 1, len(closes)):
        win = closes[idx - period + 1 : idx + 1]
        mean = sum(win) / period
        var = sum((x - mean) ** 2 for x in win) / period
        std = math.sqrt(max(0.0, var))
        u = mean + mult * std
        l = max(0.0, mean - mult * std)
        w_pct = ((u - l) / max(mean, 1e-12)) * 100.0
        widths.append(w_pct)
        if idx == len(closes) - 1:
            upper, mid, lower = u, mean, l
    cur_w = widths[-1]
    recent_w = widths[-48:]
    below = sum(1 for w in recent_w if w <= cur_w)
    pctl = (below / max(1, len(recent_w))) * 100.0
    squeeze_abs = 16.0 if is_onchain else 6.5
    # Exclude flat pegged assets (width < 0.4%) from triggering artificial BB Squeeze
    bb_squeeze = len(widths) >= 5 and cur_w >= 0.4 and (pctl <= 28.0 or cur_w <= squeeze_abs)
    bb_pos = ((closes[-1] - lower) / max(upper - lower, 1e-12)) * 100.0
    return {
        "bb_upper": upper,
        "bb_mid": mid,
        "bb_lower": lower,
        "bb_width_pct": round(cur_w, 2),
        "bb_width_pctl": round(pctl, 1),
        "bb_pos": round(max(0.0, min(100.0, bb_pos)), 1),
        "bb_squeeze": bb_squeeze,
    }


def compute_macd(closes: List[float]) -> Dict[str, Any]:
    if len(closes) < 26:
        return {"macd": 0.0, "signal": 0.0, "hist": 0.0, "turning_up": False}
    e12 = compute_ema(closes, 12)
    e26 = compute_ema(closes, 26)
    macd_line = [a - b for a, b in zip(e12, e26)]
    sig_line = compute_ema(macd_line, 9)
    hist = [m - s for m, s in zip(macd_line, sig_line)]
    turning_up = len(hist) >= 2 and (hist[-1] > hist[-2]) and (hist[-1] > -abs(closes[-1]) * 0.005)
    return {
        "macd": macd_line[-1],
        "signal": sig_line[-1],
        "hist": hist[-1],
        "turning_up": bool(turning_up),
    }


def compute_technical_readiness(bars: List[Dict[str, float]], p: float, is_onchain: bool = False) -> Dict[str, Any]:
    """Compute BB Squeeze + RSI-14 + EMA20/50 + MACD + RVOL + OBV confluence score & readiness badge."""
    if len(bars) < 12:
        return {
            "bb_squeeze": False,
            "bb_width_pct": 0.0,
            "bb_width_pctl": 50.0,
            "bb_pos": 50.0,
            "rsi14": 50.0,
            "rsi_bull_div": False,
            "ema20": p * 0.99,
            "ema50": p * 0.985,
            "above_ema20": False,
            "ema_bull_align": False,
            "macd_turning_up": False,
            "rvol": 1.0,
            "vol_surge": False,
            "obv_rising": False,
            "tech_bonus": 0,
            "tech_tags": ["Data Candle Terbatas"],
            "readiness_code": "WATCH_WAIT",
            "readiness_label": "TUNGGU DATA CANDLE",
        }

    window = bars[-100:]
    closes = [b["close"] for b in window]
    lows = [b["low"] for b in window]
    vols = [max(0.0, b.get("volume", 0.0)) for b in window]
    ema20_arr = compute_ema(closes, min(20, len(closes)))
    ema50_arr = compute_ema(closes, min(50, len(closes)))
    ema20 = ema20_arr[-1]
    ema50 = ema50_arr[-1]
    above_ema20 = p >= ema20 * 0.995
    ema_bull_align = ema20 >= ema50

    rsis = compute_rsi(closes, 14)
    rsi14 = round(rsis[-1], 1) if rsis else 50.0
    rsi_bull_div = False
    if len(window) >= 24:
        mid = len(window) - 10
        i_low1 = min(range(len(window) - 24, mid), key=lambda idx: lows[idx])
        i_low2 = min(range(mid, len(window)), key=lambda idx: lows[idx])
        if lows[i_low2] < lows[i_low1] * 0.995 and rsis[i_low2] > rsis[i_low1] + 2.5 and rsis[-1] <= 55.0:
            rsi_bull_div = True

    bb = compute_bollinger_metrics(closes, 20, 2.0, is_onchain=is_onchain)
    macd = compute_macd(closes)

    # Use last completed bar if current forming bar has tiny partial volume
    ref_vol = vols[-1]
    if len(vols) >= 3 and vols[-2] > 0 and vols[-1] < vols[-2] * 0.25:
        ref_vol = vols[-2]
    vol_hist = vols[-22:-1] if len(vols) >= 6 else vols[:-1]
    avg_vol20 = sum(vol_hist) / max(1, len(vol_hist)) if vol_hist else ref_vol
    rvol = round(ref_vol / max(avg_vol20, 1e-12), 2) if avg_vol20 > 0 else 1.0
    vol_surge = rvol >= 1.5

    obv = [0.0]
    for i in range(1, len(closes)):
        step = vols[i] if closes[i] > closes[i - 1] else (-vols[i] if closes[i] < closes[i - 1] else 0.0)
        obv.append(obv[-1] + step)
    obv_rising = len(obv) >= 6 and obv[-1] > (sum(obv[-6:-1]) / 5.0)

    bonus = 0
    tags: List[str] = []
    if bb["bb_squeeze"]:
        bonus += 5 if bb["bb_pos"] >= 52.0 else 4
        tags.append(f"BB Squeeze ({bb['bb_width_pct']:.1f}%)")
    if rvol >= 1.5:
        bonus += 4
        tags.append(f"RVOL {rvol:.1f}x")
    elif rvol >= 1.25:
        bonus += 2
        tags.append(f"RVOL {rvol:.1f}x")
    if above_ema20:
        bonus += 3
        tags.append("Di Atas EMA-20")
    if ema_bull_align:
        bonus += 2
    if 42.0 <= rsi14 <= 66.0:
        bonus += 3
        tags.append(f"RSI {rsi14:.0f}")
    elif rsi14 < 34.0 and macd["turning_up"]:
        bonus += 2
        tags.append(f"Oversold Rebound ({rsi14:.0f})")
    elif rsi14 > 74.0:
        bonus -= 7
        tags.append(f"Overbought RSI {rsi14:.0f}")
    if macd["turning_up"]:
        bonus += 2
        tags.append("MACD↑")
    if obv_rising:
        bonus += 2
        tags.append("OBV↑")
    if rsi_bull_div:
        bonus += 3
        tags.append("RSI Bull Div")

    is_overbought = rsi14 > 72.0
    if not is_overbought and (
        (bb["bb_squeeze"] and (rvol >= 1.25 or macd["turning_up"] or above_ema20))
        or (above_ema20 and rvol >= 1.45 and 45.0 <= rsi14 <= 68.0 and macd["turning_up"])
    ):
        readiness_code = "READY_PUMP"
        readiness_label = "SIAP NAIK (BB Squeeze / RVOL)"
    elif not is_overbought and (rsi_bull_div or (32.0 <= rsi14 <= 48.0 and macd["turning_up"])):
        readiness_code = "PULLBACK_DISCOUNT"
        readiness_label = "DISKON PULLBACK / REBOUND"
    else:
        readiness_code = "WATCH_WAIT"
        readiness_label = "KONSOLIDASI / PANTAU"

    return {
        "bb_squeeze": bb["bb_squeeze"],
        "bb_width_pct": bb["bb_width_pct"],
        "bb_width_pctl": bb["bb_width_pctl"],
        "bb_pos": bb["bb_pos"],
        "rsi14": rsi14,
        "rsi_bull_div": rsi_bull_div,
        "ema20": ema20,
        "ema50": ema50,
        "above_ema20": above_ema20,
        "ema_bull_align": ema_bull_align,
        "macd_turning_up": macd["turning_up"],
        "rvol": rvol,
        "vol_surge": vol_surge,
        "obv_rising": obv_rising,
        "tech_bonus": int(max(-8, min(14, bonus))),
        "tech_tags": tags[:5],
        "readiness_code": readiness_code,
        "readiness_label": readiness_label,
    }


def detect_smc_zones(bars: List[Dict[str, float]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Detect recent Bullish Order Blocks (OB) and Bullish Fair Value Gaps (FVG)
    for LuxAlgo SMC-style visual overlays on Vela chart.
    """
    if len(bars) < 10:
        return {"fvg": [], "ob": []}

    window = bars[-72:]
    end_time = window[-1]["time"]
    fvgs: List[Dict[str, Any]] = []
    obs: List[Dict[str, Any]] = []

    current_close = window[-1]["close"]

    for i in range(2, len(window)):
        b0 = window[i - 2]
        b1 = window[i - 1]
        b2 = window[i]

        # Bullish Fair Value Gap: candle i-2 high < candle i low with bullish middle body
        if b0["high"] < b2["low"] and b1["close"] > b1["open"]:
            gap_low = b0["high"]
            gap_high = b2["low"]
            # Keep unmitigated or nearby gaps
            if gap_low <= current_close * 1.05 and (gap_high - gap_low) / max(gap_low, 1e-12) > 0.002:
                fvgs.append({
                    "type": "bullish_fvg",
                    "label": "Bullish FVG (Ketidakseimbangan Beli)",
                    "start_time": b1["time"],
                    "end_time": end_time,
                    "low": gap_low,
                    "high": gap_high,
                })

        # Bullish Order Block: last bearish candle followed by strong bullish displacement
        if b1["close"] < b1["open"] and b2["close"] > b2["open"] and b2["close"] > b1["high"]:
            body2 = b2["close"] - b2["open"]
            body1 = max(b1["open"] - b1["close"], 1e-12)
            if body2 >= 1.2 * body1 and b1["low"] <= current_close * 1.02:
                obs.append({
                    "type": "bullish_ob",
                    "label": "Bullish Order Block (Demand Paus)",
                    "start_time": b1["time"],
                    "end_time": end_time,
                    "low": b1["low"],
                    "high": b1["high"],
                })

    return {
        "fvg": fvgs[-2:],
        "ob": obs[-2:],
    }


def analyze_structure(
    bars: List[Dict[str, float]],
    current_price: float,
    usdt_idr: float,
    reku_mid_idr: Optional[float] = None,
    is_onchain: bool = False,
    ath_drawdown_pct: float = 0.0,
    market_regime: Optional[Dict[str, Any]] = None,
    ch1h: float = 0.0,
) -> Dict[str, Any]:
    """
    Calculate deterministic Rule-of-Thumb Entry, SL, TP1/TP2/TP3 in USD & IDR,
    technical readiness (BB Squeeze/RSI/MACD/RVOL), pattern classification, and regime calibration.
    """
    p = current_price if current_price > 0 else (bars[-1]["close"] if bars else 0.0)
    if p <= 0:
        return {}

    idr_rate = (reku_mid_idr / p) if (reku_mid_idr and reku_mid_idr > 0 and p > 0) else usdt_idr
    tech = compute_technical_readiness(bars, p, is_onchain=is_onchain)

    recent = bars[-48:] if len(bars) >= 12 else bars
    if len(recent) >= 6:
        swing_high = max(b["high"] for b in recent)
        swing_low = min(b["low"] for b in recent)
        closes = [b["close"] for b in recent]
        ema20 = compute_ema(closes, min(20, len(closes)))[-1]
        atr14 = compute_atr(recent, 14)
        vol_ratio = tech["rvol"]
    else:
        swing_high = p * (1.18 if is_onchain else 1.06)
        swing_low = p * (0.82 if is_onchain else 0.94)
        ema20 = p * 0.985
        atr14 = p * (0.08 if is_onchain else 0.025)
        vol_ratio = 1.0

    rng = max(swing_high - swing_low, p * 0.03)
    drawdown_from_high = ((swing_high - p) / swing_high * 100.0) if swing_high > 0 else 0.0

    fib_382 = swing_high - 0.382 * rng
    fib_500 = swing_high - 0.500 * rng
    fib_618 = swing_high - 0.618 * rng
    fib_650 = swing_high - 0.650 * rng

    reg_obj = market_regime or {}
    reg_status = str(reg_obj.get("status") or "").upper()
    strategy = reg_obj.get("strategy") or {}

    if reg_status == "RISK_OFF":
        min_risk_pct = 0.09 if is_onchain else 0.035
        max_risk_pct = 0.16 if is_onchain else 0.068
    else:
        min_risk_pct = 0.10 if is_onchain else 0.035
        max_risk_pct = 0.20 if is_onchain else 0.075

    # Tighter pattern classification (no falling knives mislabeled as Golden Pocket)
    if ch1h <= -5.0:
        pattern_code = "FALLING_KNIFE"
        pattern_label = "TEKANAN JUAL / FALLING KNIFE — TUNGGU RECLAIM"
    elif is_onchain and ath_drawdown_pct >= 72.0:
        pattern_code = "POST_PUMP_RECOVERY"
        pattern_label = f"REBOUND PASCA-KOREKSI (-{ath_drawdown_pct:.0f}% dari ATH) — WASPADA"
    elif tech["bb_squeeze"] and vol_ratio >= 1.3 and p >= ema20 * 0.99:
        pattern_code = "BREAKOUT"
        pattern_label = "BB SQUEEZE BREAKOUT (Konfluensi Volume)"
    elif drawdown_from_high <= (4.5 if is_onchain else 2.5) and p >= ema20 and vol_ratio >= 1.1:
        pattern_code = "BREAKOUT"
        pattern_label = "BREAKOUT MOMENTUM AKTIF (Retest Pivot)"
    elif 2.0 <= drawdown_from_high <= 28.0 and p >= fib_650 * 0.98 and p >= ema20 * 0.96 and ch1h > -4.0:
        pattern_code = "GOLDEN_POCKET"
        pattern_label = "GOLDEN POCKET RETEST (Fib 0.618–0.65)"
    else:
        pattern_code = "BASING"
        pattern_label = "BASING / AKUMULASI DEKAT SUPPORT"

    # Guaranteed valid entry_low <= entry_high anchored near actionable discount zone
    disc_top = safe_float(strategy.get("entry_discount_top"), 1.004)
    disc_bot = safe_float(strategy.get("entry_discount_bottom"), 0.975)
    floor_pct = min(0.88 if is_onchain else 0.955, disc_bot * (0.95 if is_onchain else 0.995))

    if pattern_code == "BREAKOUT":
        raw_low = max(ema20 * 0.992, p * (0.935 if is_onchain else 0.975))
        raw_high = p * min(1.004, disc_top)
    elif pattern_code == "GOLDEN_POCKET":
        gp_low = max(min(fib_650, p * (0.94 if is_onchain else disc_bot)), p * floor_pct)
        gp_high = max(min(fib_500, p * disc_top), p * min(0.99, disc_top))
        raw_low = min(gp_low, p * 0.985)
        raw_high = max(raw_low * 1.005, min(gp_high, p * disc_top))
    else:
        raw_low = max(swing_low * 1.01, p * floor_pct)
        raw_high = p * min(1.005, disc_top)

    # In RISK_OFF or CAUTION, enforce genuine Limit Buy discount below current price
    if disc_top < 1.0:
        raw_high = min(raw_high, p * disc_top)
        raw_low = min(raw_low, raw_high * (0.955 if is_onchain else 0.978))

    entry_low = min(raw_low, raw_high)
    entry_high = max(raw_low, raw_high)
    if entry_low >= entry_high:
        entry_low = entry_high * (0.95 if is_onchain else 0.982)
    entry_mid = (entry_low + entry_high) / 2.0

    # Stop loss below swing_low or ATR buffer, clamped inside risk tolerance
    structural_sl = min(swing_low * 0.985, entry_low - 1.25 * atr14)
    sl_min = entry_mid * (1.0 - max_risk_pct)
    sl_max = entry_mid * (1.0 - min_risk_pct)
    sl = max(sl_min, min(structural_sl, sl_max))
    if sl >= entry_low:
        sl = max(sl_min, entry_low * (1.0 - (0.06 if is_onchain else 0.025)))

    risk = max(entry_mid - sl, entry_mid * min_risk_pct)
    risk_pct = (risk / entry_mid) * 100.0

    # Regime-aware TP1 clamping so gains lock before bounce reversals
    tp1_cap = safe_float(strategy.get("tp1_cap_onchain" if is_onchain else "tp1_cap_cex"), 0.35 if is_onchain else 0.20)
    if is_onchain:
        raw_tp1 = max(entry_mid + 1.15 * risk, min(swing_high, entry_mid * (1.0 + tp1_cap)))
        tp1 = min(entry_mid * (1.0 + tp1_cap * 1.15), max(entry_mid * 1.12, raw_tp1))
        raw_tp2 = max(tp1 * 1.22, entry_mid + 2.4 * risk, swing_high + 0.4 * rng)
        tp2 = min(entry_mid * 2.15, max(entry_mid * 1.40, raw_tp2))
        raw_tp3 = max(tp2 * 1.32, entry_mid + 4.0 * risk, swing_high + 0.9 * rng)
        tp3 = min(entry_mid * 3.20, max(entry_mid * 1.95, raw_tp3))
    else:
        tp1_ceil = entry_mid * (1.0 + tp1_cap)
        tp1_floor = min(tp1_ceil, max(entry_mid * 1.065, entry_mid + 1.25 * risk))
        tp1 = min(tp1_ceil, max(tp1_floor, swing_high if swing_high > entry_mid * 1.04 else tp1_floor))
        tp2 = min(entry_mid + 4.2 * risk, max(tp1 * 1.06, entry_mid + 2.5 * risk, swing_high + 0.45 * rng))
        tp3 = min(entry_mid + 6.5 * risk, max(tp2 * 1.08, entry_mid + 4.0 * risk, swing_high + 1.10 * rng))

    rr1 = (tp1 - entry_mid) / risk
    rr2 = (tp2 - entry_mid) / risk
    rr3 = (tp3 - entry_mid) / risk

    smc = detect_smc_zones(bars)

    # Indonesian execution timing & beginner guide (aligned with empirical WIB breakout windows)
    if pattern_code == "BREAKOUT":
        timing_wib = "Masuk bertahap saat retest pivot di jendela optimal 07:35–08:45 WIB (pra-Asia) atau 18:15–20:00 WIB (pra-NY breakout); hindari FOMO 22:00 WIB."
        guide = (
            "Harga sedang mendorong keluar dari resistensi / BB Squeeze 1H dengan dukungan volume. "
            "Antri di kotak biru (Zona Entry), pasang SL otomatis di garis merah, dan jual 40% di garis hijau TP1 lalu geser SL ke BEP."
        )
    elif pattern_code == "GOLDEN_POCKET":
        timing_wib = "Antri Limit Buy bertahap di Zona Golden Pocket pada 07:35–08:45 WIB atau 18:15–19:30 WIB (sebelum lonjakan volume 20:00 WIB & sweep 21:00 WIB)."
        guide = (
            "Koin melakukan koreksi terkendali ke area diskon Fibonacci 0.618–0.65 (kotak biru) di atas EMA-20. "
            "Risiko ke garis merah (SL) tipis sementara ruang pantul ke TP1–TP3 sangat terukur."
        )
    else:
        timing_wib = "Akumulasi bertahap (DCA 2 termin) di area support 1H pada 07:35–08:45 WIB atau 18:15–19:30 WIB; konfirmasi tambahan saat candle 1H tutup di atas EMA-20."
        guide = (
            "Harga sedang membentuk lantai dasar (basing) di dekat Demand Zone / Order Block. "
            "Pasang jaring beli di kotak biru di bawah harga live dan patuhi garis merah SL jika support jebol."
        )

    def to_idr(usd_val: float) -> float:
        return usd_val * idr_rate

    return {
        "pattern_code": pattern_code,
        "pattern": pattern_label,
        "swing_high": swing_high,
        "swing_low": swing_low,
        "ema20": ema20,
        "atr14": atr14,
        "vol_ratio": round(vol_ratio, 2),
        "drawdown_from_high_pct": round(drawdown_from_high, 2),
        "fib_500": fib_500,
        "fib_618": fib_618,
        "fib_650": fib_650,
        "entry_low": entry_low,
        "entry_high": entry_high,
        "entry_mid": entry_mid,
        "sl": sl,
        "risk_pct": round(risk_pct, 2),
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "rr1": round(rr1, 2),
        "rr2": round(rr2, 2),
        "rr3": round(rr3, 2),
        "tech_signals": tech,
        "idr": {
            "current": to_idr(p),
            "entry_low": to_idr(entry_low),
            "entry_high": to_idr(entry_high),
            "sl": to_idr(sl),
            "tp1": to_idr(tp1),
            "tp2": to_idr(tp2),
            "tp3": to_idr(tp3),
        },
        "smc": smc,
        "waktu_entry_wib": timing_wib,
        "cara_baca_singkat": guide,
        "tStart": recent[0]["time"] if recent else int(time.time() * 1000) - 86400_000,
        "tEnd": recent[-1]["time"] if recent else int(time.time() * 1000),
    }


# ---------------------------------------------------------------------------
# 5. MAIN 3-TRACK SCREENING PIPELINE
# ---------------------------------------------------------------------------

def build_narrative_summary(symbol: str, name: str, track: str, metrics: Dict[str, Any]) -> Tuple[str, List[str]]:
    sym = symbol.upper()
    if sym in SECTOR_NARRATIVES:
        narasi, base_cat = SECTOR_NARRATIVES[sym]
    elif track == "onchain_alpha":
        smart_n = int(metrics.get("smart_wallets") or 0)
        ch_lbl = str(metrics.get("chain") or "sol").upper()
        ch_name = {"SOL": "Solana", "BASE": "Base L2", "BSC": "BNB Chain", "ETH": "Ethereum", "ARBITRUM": "Arbitrum L2"}.get(ch_lbl, ch_lbl)
        if smart_n > 0:
            narasi = f"On-Chain {ch_name} Alpha — Akumulasi {smart_n} Smart Wallets"
        else:
            narasi = f"On-Chain {ch_name} Alpha — Audit Likuiditas & Kontrak Bersih"
        holders_n = int(metrics.get("holder_count") or 0)
        if holders_n > 0:
            base_cat = (
                f"Komunitas aktif ({holders_n:,} holders) dengan rasio distribusi terdesentralisasi "
                f"(Top 10 hanya {metrics.get('top_10_pct', 0):.1f}%)."
            )
        else:
            base_cat = f"Distribusi on-chain terdesentralisasi (Top 10 hanya {metrics.get('top_10_pct', 0):.1f}%)."
    elif track == "multibagger_blueprint":
        narasi = f"Kandidat Multibagger Anti-VC (Float {metrics.get('float_pct', 0):.1f}%)"
        base_cat = "Struktur pasokan bersih dari risiko unlock VC masif dengan perputaran volume sehat."
    else:
        narasi = f"Rotasi Likuiditas REKU IDR — {name}"
        base_cat = "Aset teregulasi di pasar spot Rupiah dengan kedalaman orderbook baik untuk sesi malam."

    catalysts = [base_cat]
    vol_mc = metrics.get("vol_mc_ratio", 0)
    if vol_mc >= 0.15:
        catalysts.append(f"Velocity likuiditas tinggi: Volume 24H mencapai {vol_mc*100:.1f}% dari Market Cap.")
    flt = metrics.get("float_pct")
    if flt and flt >= 80:
        catalysts.append(f"Anti-VC Overhang: {flt:.1f}% suplai sudah beredar di pasar.")
    if track == "onchain_alpha":
        if metrics.get("creator_close") or metrics.get("dev_hold_pct", 100) <= 0.5:
            catalysts.append(f"Zero Dev Dump Risk: Dev Hold {metrics.get('dev_hold_pct', 0):.2f}% & Honeypot 0.")
        if metrics.get("cto_flag") == 1:
            catalysts.append("Status CTO (Community Takeover) aktif.")
        if metrics.get("smart_wallets", 0) >= 20:
            catalysts.append(f"Validasi Smart Money: {metrics.get('smart_wallets')} Smart Wallets + {metrics.get('renowned_wallets', 0)} Renowned Wallets terdeteksi.")
    return narasi, catalysts


def run_full_screening(max_reku: int = 8, max_multi: int = 8, max_onchain: int = 8) -> Dict[str, Any]:
    """Run live 3-track screening and return complete JSON-serializable payload."""
    started = time.time()
    clear_run_market_cache()
    reku_map, usdt_idr = fetch_reku_prices()
    gate_tickers = fetch_gateio_all_tickers(use_cache=True)
    cg_coins = fetch_coingecko_universe(list(reku_map.keys()), reku_map=reku_map)

    # Market Pulse (Single Source of Truth: Gate.io USD/24H + REKU IDR + CG 7D)
    cg_by_sym: Dict[str, Dict[str, Any]] = {}
    for c in cg_coins:
        s = str(c.get("symbol", "")).upper()
        if s not in cg_by_sym:
            cg_by_sym[s] = c

    market_pulse = {}
    for sym in ["BTC", "ETH", "SOL"]:
        cg = cg_by_sym.get(sym, {})
        rk = reku_map.get(sym, {})
        gt = gate_tickers.get(sym, {})
        usd_p = safe_float(gt.get("last"), 0.0) or safe_float(cg.get("current_price"), 0.0)
        idr_mid = rk.get("mid") or (usd_p * usdt_idr)
        ch24_val = gt.get("chg24") if gt.get("chg24") is not None else safe_float(cg.get("price_change_percentage_24h"))
        market_pulse[sym] = {
            "symbol": sym,
            "price_usd": usd_p,
            "price_idr": idr_mid,
            "bid_idr": rk.get("bid", idr_mid),
            "ask_idr": rk.get("ask", idr_mid),
            "chg_1h": round(safe_float(cg.get("price_change_percentage_1h_in_currency")), 2),
            "chg_24h": round(safe_float(ch24_val), 2),
            "chg_7d": round(safe_float(cg.get("price_change_percentage_7d_in_currency")), 2),
        }

    market_regime = fetch_market_regime(market_pulse.get("BTC") or {})
    regime_mod = safe_int(market_regime.get("score_mod"), 0)
    strategy = market_regime.get("strategy") or {}
    max_chg24_allowed = safe_float(strategy.get("max_chg24_pct"), 35.0)
    oc_cooldown, cex_cooldown = load_recent_sl_cooldown(onchain_days=7, cex_days=3)

    # --- TRACK A & TRACK B: REKU & MULTIBAGGER BLUEPRINT ---
    reku_scored: List[Dict[str, Any]] = []
    multi_scored: List[Dict[str, Any]] = []
    seen_reku_syms = set()

    for c in cg_coins:
        sym = str(c.get("symbol", "")).upper().strip()
        if not sym or sym in STABLECOINS or (("USD" in sym) and 0.97 <= safe_float(c.get("current_price")) <= 1.03):
            continue
        gt = gate_tickers.get(sym)
        p_usd = safe_float((gt or {}).get("last"), 0.0) or safe_float(c.get("current_price"))
        mc = safe_float(c.get("market_cap"))
        fdv = safe_float(c.get("fully_diluted_valuation"))
        vol24 = safe_float((gt or {}).get("vol24"), 0.0) or safe_float(c.get("total_volume"))
        circ = safe_float(c.get("circulating_supply"))
        tot = safe_float(c.get("total_supply"))
        ch1h = safe_float(c.get("price_change_percentage_1h_in_currency"))
        ch24 = safe_float((gt or {}).get("chg24"), safe_float(c.get("price_change_percentage_24h")))
        ch7d = safe_float(c.get("price_change_percentage_7d_in_currency"))

        if p_usd <= 0 or mc <= 0 or vol24 < 1_000_000:
            continue
        if sym in cex_cooldown:
            continue

        if fdv > 0:
            float_pct = min(100.0, (mc / fdv) * 100.0)
        elif tot > 0 and circ > 0:
            float_pct = min(100.0, (circ / tot) * 100.0)
        else:
            float_pct = 100.0

        vol_mc = vol24 / mc
        in_reku = sym in reku_map and reku_map[sym]["mid"] > 0

        # Track A: REKU Overnight Surge candidate (REKU = access/IDR, Gate.io = Global OHLCV/Vol)
        if in_reku and sym not in {"BTC", "ETH"} and sym not in seen_reku_syms:
            seen_reku_syms.add(sym)
            rk = reku_map[sym]
            eff_ch24 = ch24
            if eff_ch24 > max_chg24_allowed or ch1h < -5.0:
                continue  # Regime-calibrated anti-chasing & no falling knives
            float_adj = 10.0 if float_pct >= 80.0 else (5.0 if float_pct >= 60.0 else (-7.0 if float_pct < 45.0 else 0.0))
            if float_pct < 30.0:
                float_adj = -12.0
            chase_pen = -10.0 if eff_ch24 > 15.0 else (-4.0 if eff_ch24 > 10.0 else 0.0)
            knife_pen = -6.0 if ch1h < -3.0 else 0.0
            momentum_score = (
                50.0
                + max(-6.0, min(8.0, ch1h * 1.8))
                + max(-6.0, min(6.0, eff_ch24 * 0.35))
                + min(vol_mc, 2.0) * 8.0
                + float_adj
                + chase_pen
                + knife_pen
                + (4.0 if rk.get("mode") == "Orderbook" else 0.0)
                - min(6.0, rk["spread_pct"] * 3.5)
                + regime_mod
            )
            reku_scored.append({
                "cg": c,
                "sym": sym,
                "raw_score": momentum_score,
                "float_pct": round(float_pct, 1),
                "vol_mc": round(vol_mc, 3),
                "reku": rk,
                "gt": gt,
            })

        # Track B: Multibagger Blueprint (High-Float Mid-Cap)
        if vol24 >= 2_000_000 and 15_000_000 <= mc <= 1_200_000_000 and float_pct >= 68.0 and vol_mc >= 0.06:
            if ch24 > max_chg24_allowed or ch1h < -5.0:
                continue
            mcap_bonus = 10.0 if 50_000_000 <= mc <= 600_000_000 else 5.0
            chase_pen_mb = -8.0 if ch24 > 15.0 else 0.0
            mb_score = (
                48.0
                + min(14.0, (float_pct - 65.0) * 0.4)
                + min(14.0, vol_mc * 12.0)
                + mcap_bonus
                + max(-6.0, min(8.0, ch1h * 1.5 + ch24 * 0.25 + ch7d * 0.2))
                + (5.0 if in_reku else 0.0)
                + chase_pen_mb
                + regime_mod
            )
            multi_scored.append({
                "cg": c,
                "sym": sym,
                "raw_score": mb_score,
                "float_pct": round(float_pct, 1),
                "vol_mc": round(vol_mc, 3),
                "reku": reku_map.get(sym),
                "in_reku": in_reku,
                "gt": gt,
            })

    # Include high-activity REKU Lightning / Orderbook coins missing from CoinGecko Top 250
    for sym, rk in reku_map.items():
        if sym in seen_reku_syms or sym in STABLECOINS or sym in {"BTC", "ETH", "IDR"} or sym in cex_cooldown:
            continue
        g_usd = safe_float(rk.get("gate_usd"), 0.0)
        g_vol = safe_float(rk.get("gate_vol24"), 0.0)
        g_chg = safe_float(rk.get("gate_chg24"), 0.0)
        if g_usd <= 0 or g_vol < 250_000 or rk.get("mid", 0) <= 0 or g_chg > max_chg24_allowed:
            continue
        seen_reku_syms.add(sym)
        synth_cg = {
            "id": sym.lower(),
            "symbol": sym.lower(),
            "name": rk.get("name") or sym,
            "image": rk.get("logo") or "",
            "current_price": g_usd,
            "market_cap": 0.0,
            "fully_diluted_valuation": 0.0,
            "total_volume": g_vol,
            "price_change_percentage_1h_in_currency": 0.0,
            "price_change_percentage_24h": g_chg,
            "price_change_percentage_7d_in_currency": 0.0,
        }
        vol_proxy = min(1.0, g_vol / 10_000_000.0)
        chase_pen = -10.0 if g_chg > 15.0 else (-4.0 if g_chg > 10.0 else 0.0)
        momentum_score = (
            50.0
            + max(-6.0, min(8.0, g_chg * 0.35))
            + (vol_proxy * 14.0)
            + chase_pen
            + (4.0 if rk.get("mode") == "Orderbook" else 0.0)
            - min(6.0, rk["spread_pct"] * 3.5)
            + regime_mod
        )
        reku_scored.append({
            "cg": synth_cg,
            "sym": sym,
            "raw_score": momentum_score,
            "float_pct": 100.0,
            "vol_mc": round(vol_proxy, 3),
            "reku": rk,
            "gt": gate_tickers.get(sym),
        })

    reku_scored.sort(key=lambda x: x["raw_score"], reverse=True)
    multi_scored.sort(key=lambda x: x["raw_score"], reverse=True)

    # Enrich top candidates with Single-Source-of-Truth Gate.io 1H OHLCV & BB Squeeze Technicals
    def enrich_cex_list(items: List[Dict[str, Any]], track: str, limit: int) -> List[Dict[str, Any]]:
        results = []
        for item in items[: limit + 8]:
            if len(results) >= limit:
                break
            c = item["cg"]
            sym = item["sym"]
            gt = item.get("gt") or gate_tickers.get(sym) or {}
            rk = item.get("reku")
            reku_mid = rk["mid"] if rk else None

            bars, live_gate_p = get_unified_bars_and_live(sym, address="", chain="cex", cg_id=c.get("id", ""), limit=100)
            p_usd = live_gate_p if live_gate_p > 0 else safe_float(c.get("current_price"))
            if p_usd <= 0:
                continue

            ch1h = round(safe_float(c.get("price_change_percentage_1h_in_currency")), 2)
            if bars and len(bars) >= 2 and bars[-2]["close"] > 0:
                ch1h = round(((bars[-1]["close"] - bars[-2]["close"]) / bars[-2]["close"]) * 100.0, 2)
            if ch1h < -5.0:
                continue  # Reject live falling knife on 1H Gate.io candle

            ch24 = round(safe_float(gt.get("chg24"), safe_float(c.get("price_change_percentage_24h"))), 2)
            if ch24 > max_chg24_allowed:
                continue

            levels = analyze_structure(
                bars,
                p_usd,
                usdt_idr,
                reku_mid_idr=reku_mid,
                is_onchain=False,
                market_regime=market_regime,
                ch1h=ch1h,
            )
            tech = levels.get("tech_signals") or {}
            norm_score = int(max(45, min(94, round(item["raw_score"] + safe_int(tech.get("tech_bonus"), 0)))))
            grade = grade_from_score(norm_score)
            ch7d = round(safe_float(c.get("price_change_percentage_7d_in_currency")), 2)
            mc = safe_float(c.get("market_cap"))
            fdv = safe_float(c.get("fully_diluted_valuation"))
            vol24 = safe_float(gt.get("vol24"), 0.0) or safe_float(c.get("total_volume"))

            # Gate.io row[1] in `bars` is ALREADY quote volume in USDT — do NOT multiply by close!
            raw_bar_v = 0.0
            if bars:
                raw_bar_v = bars[-2]["volume"] if (len(bars) >= 2 and bars[-1].get("volume", 0.0) < bars[-2].get("volume", 0.0) * 0.25) else bars[-1].get("volume", 0.0)
            vol1h = round(raw_bar_v, 2) if raw_bar_v > 0 else round(vol24 / 24.0, 2)

            coin_name = c.get("name", sym)
            coin_type = classify_coin_type(sym, coin_name, track, "cex")
            reku_mode = (rk or {}).get("mode", "Orderbook" if (rk and rk.get("bid", 0) > 0) else "Lightning")
            price_source = "Gate.io Spot + REKU IDR" if (rk and rk.get("mid", 0) > 0) else "Gate.io Global Spot"

            metrics_info = {
                "vol_mc_ratio": round(vol24 / max(mc, 1.0), 3) if mc > 0 else item["vol_mc"],
                "float_pct": item["float_pct"],
            }
            narasi, catalysts = build_narrative_summary(sym, coin_name, track, metrics_info)
            if tech.get("tech_tags"):
                catalysts.append(f"Konfluensi Teknikal: {', '.join(tech['tech_tags'])}")

            results.append({
                "id": c.get("id", sym.lower()),
                "track": track,
                "chain": "cex",
                "coin_type": coin_type,
                "network_label": f"Spot REKU IDR ({reku_mode})" if (rk and rk.get("mid", 0) > 0) else "Spot CEX Global (Gate.io)",
                "price_source": price_source,
                "address": "",
                "symbol": sym,
                "name": coin_name,
                "image": c.get("image") or (rk or {}).get("logo", ""),
                "score": norm_score,
                "grade": grade,
                "price_usd": p_usd,
                "price_idr": reku_mid if reku_mid else p_usd * usdt_idr,
                "market_cap": mc,
                "mc_idr_miliar": round((mc * usdt_idr) / 1_000_000_000.0, 2) if mc > 0 else 0.0,
                "fdv": fdv,
                "float_pct": item["float_pct"],
                "volume_24h": vol24,
                "volume_1h": vol1h,
                "vol_mc_ratio": metrics_info["vol_mc_ratio"],
                "chg_1h": ch1h,
                "chg_24h": ch24,
                "chg_7d": ch7d,
                "in_reku": bool(rk and rk.get("mid", 0) > 0),
                "reku_mode": reku_mode if (rk and rk.get("mid", 0) > 0) else None,
                "reku": rk,
                "narasi": narasi,
                "catalysts": catalysts,
                "twitter": "",
                "website": "",
                "levels": levels,
                "readiness_code": tech.get("readiness_code", "WATCH_WAIT"),
                "readiness_label": tech.get("readiness_label", "-"),
                "tech_tags": tech.get("tech_tags") or [],
                "pillars": {
                    "float_pass": item["float_pct"] >= 70.0,
                    "velocity_pass": metrics_info["vol_mc_ratio"] >= 0.08,
                    "mcap_sweet_spot": 20_000_000 <= mc <= 850_000_000,
                    "reku_available": bool(rk and rk.get("mid", 0) > 0),
                },
                "bars_count": len(bars),
            })
        results.sort(key=lambda x: x["score"], reverse=True)
        return results

    reku_candidates = enrich_cex_list(reku_scored, "reku_overnight", max_reku)
    reku_chosen_syms = {r["symbol"] for r in reku_candidates}
    multi_scored_dedup = [m for m in multi_scored if m["sym"] not in reku_chosen_syms]
    multi_candidates = enrich_cex_list(multi_scored_dedup, "multibagger_blueprint", max_multi)

    # --- TRACK C: MULTI-CHAIN ON-CHAIN (SOLANA, BASE, BSC, ETH, ARBITRUM) ---
    sol_1h = run_gmgn_json(["market", "trending", "--chain", "sol", "--interval", "1h", "--limit", "35"]).get("data", {}).get("rank", [])
    sol_6h = run_gmgn_json(["market", "trending", "--chain", "sol", "--interval", "6h", "--limit", "35"]).get("data", {}).get("rank", [])

    # Always cover Base, BSC, ETH, Arbitrum (and Solana if GMGN CLI absent) via GeckoTerminal/DexScreener + RugCheck/GoPlus
    cloud_chains = ["base", "bsc", "eth", "arbitrum"] if (len(sol_1h) + len(sol_6h) >= 3) else ["sol", "base", "bsc", "eth", "arbitrum"]
    cloud_multi = fetch_cloud_onchain_trending(
        limit=20,
        chains=tuple(cloud_chains),
        per_chain_limit=4,
    )

    seen_ca = set()
    onchain_pool: List[Tuple[float, Dict[str, Any]]] = []

    for tok in (sol_1h + sol_6h + cloud_multi):
        addr = str(tok.get("address") or "").strip()
        if not addr or addr.lower() in seen_ca or addr in EXCLUDED_ADDRESSES:
            continue
        seen_ca.add(addr.lower())

        sym = str(tok.get("symbol") or "").upper().strip()
        if not sym or sym == "FIONA" or sym in ONCHAIN_SKIP_MAJOR_SYMBOLS or sym in oc_cooldown:
            continue

        chain = str(tok.get("chain") or "sol").lower()
        mc = safe_float(tok.get("market_cap"), 0.0)
        liq = safe_float(tok.get("liquidity"), 0.0)
        vol24 = safe_float(tok.get("volume"), 0.0)
        top10 = round(safe_float(tok.get("top_10_holder_rate"), 1.0) * 100.0, 2)
        dev_hold = round(safe_float(tok.get("dev_team_hold_rate"), 1.0) * 100.0, 2)
        smart = safe_int(tok.get("smart_degen_count"), 0)
        renowned = safe_int(tok.get("renowned_count"), 0)
        holders = safe_int(tok.get("holder_count"), 0)
        rug = safe_float(tok.get("rug_ratio"), 1.0)
        hp = safe_int(tok.get("is_honeypot"), 1)
        cc = bool(tok.get("creator_close"))
        cto = safe_int(tok.get("cto_flag"), 0)
        ath_mc = safe_float(tok.get("history_highest_market_cap"), 0.0)
        ch1h = safe_float(tok.get("price_change_percent1h"), 0.0)
        ch5m = safe_float(tok.get("price_change_percent5m"), 0.0)
        ch24h = safe_float(tok.get("price_change_percent"), 0.0)
        buys = safe_int(tok.get("buys"), 0)
        sells = safe_int(tok.get("sells"), 0)
        buy_ratio = buys / max(1, buys + sells)
        fsrc_pre = str(tok.get("forensic_source") or "")
        pair_age_h = safe_float(tok.get("pair_age_hours"), 0.0)
        vol_mc_loc = vol24 / max(mc, 1.0)

        # Liquidity turnover & momentum gates (kills dry pools like DRB 0.69% & falling knives like AGENC -9.4%)
        if vol24 < 50_000 or vol_mc_loc < 0.05:
            print(f"[screener] rejected onchain {sym} ({chain}): low_vol_mc={vol_mc_loc:.3f} vol24=${vol24:,.0f}")
            continue
        if ch1h < -5.0 or ch24h > max_chg24_allowed:
            print(f"[screener] rejected onchain {sym} ({chain}): momentum_out_of_regime 1h={ch1h:.1f}% 24h={ch24h:.1f}%")
            continue
        if market_regime.get("status") == "RISK_OFF" and chain in {"eth", "bsc"}:
            if liq < 500_000 or safe_float(tok.get("lp_locked_pct"), 0.0) < 80.0 or (0 < pair_age_h < 168.0):
                print(f"[screener] rejected onchain {sym} ({chain}): RISK_OFF high-slippage chain block")
                continue

        rc_score_pre = safe_int(tok.get("rugcheck_score"), -1)
        rc_risk_names_pre = tok.get("rugcheck_risk_names") or []
        quote_usd_pre = tok.get("quote_liq_usd")
        ok_sanity, sanity_reason = check_onchain_sanity_and_spoof(
            ch1h=ch1h,
            ch24h=ch24h,
            mc=mc,
            liq=liq,
            rc_score=rc_score_pre,
            rc_risk_names=rc_risk_names_pre,
            quote_usd=quote_usd_pre,
        )
        if not ok_sanity:
            print(f"[screener] rejected onchain candidate {sym} ({chain}:{addr[:8]}): {sanity_reason}")
            continue

        # Chain-aware Forensic Gates (GMGN Smart Money OR Cloud RugCheck/GoPlus Real Audit)
        is_cloud_audit = ("RugCheck" in fsrc_pre or "GoPlus" in fsrc_pre) and smart == 0
        if is_cloud_audit:
            gate1 = holders >= 150 and buys >= 40
            gate2 = hp == 0 and rug <= 0.35
            gate3 = top10 <= 35.0
            gate4 = dev_hold <= 5.0 or cc
            gate5 = liq >= 22000 and mc >= 60000
        else:
            gate1 = smart >= 5
            gate2 = hp == 0 and rug <= 0.20
            gate3 = top10 <= (28.0 if (liq >= 80000 and cto == 1) else 25.0)
            gate4 = dev_hold <= 2.5 or cc
            gate5 = liq >= 22000 and mc >= 60000

        if not (gate1 and gate2 and gate3 and gate4 and gate5):
            continue

        # Anti-post-pump check
        ath_dd = ((ath_mc - mc) / ath_mc * 100.0) if ath_mc > mc and ath_mc > 0 else 0.0
        if ath_dd > 75.0 and not (ch1h >= 20.0 and buy_ratio >= 0.54):
            continue

        # Calibrated Score composite (0..94, anti-inflation + regime + anti-chasing)
        vol_mc_loc = vol24 / max(mc, 1.0)
        smart_pts = (min(smart, 220) * 0.08 + min(renowned, 20) * 0.5) if smart > 0 else (min(holders / 1500.0, 12.0) + (6.0 if tok.get("lp_locked_pct", 0.0) >= 60.0 else 2.0))
        knife_pen = -10.0 if ch1h < -10.0 else (-4.0 if ch1h < -4.0 else 0.0)
        chase_pen = -8.0 if ch24h > 150.0 else (-4.0 if ch24h > 80.0 else 0.0)
        score_val = (
            48.0
            + smart_pts
            + min(liq / 15000.0, 10.0) * 1.1
            + min(vol_mc_loc, 2.0) * 5.0
            + (6.0 if cc or dev_hold == 0 else 1.5)
            + (4.0 if cto == 1 else 0.0)
            + (5.0 if buy_ratio >= 0.52 else 0.0)
            + max(-4.0, min(8.0, ch1h * 0.25))
            + knife_pen
            + chase_pen
            - (ath_dd * 0.14)
            + regime_mod
        )
        onchain_pool.append((score_val, tok))

    onchain_pool.sort(key=lambda x: x[0], reverse=True)

    # Multi-chain diversity pass: cap single chain if other chains have qualifying candidates
    max_per_chain = max(4, max_onchain - 3)
    chain_counts: Dict[str, int] = {}
    diverse_pool: List[Tuple[float, Dict[str, Any]]] = []
    overflow_pool: List[Tuple[float, Dict[str, Any]]] = []
    for item in onchain_pool:
        ch_k = str(item[1].get("chain") or "sol").lower()
        if chain_counts.get(ch_k, 0) < max_per_chain:
            chain_counts[ch_k] = chain_counts.get(ch_k, 0) + 1
            diverse_pool.append(item)
        else:
            overflow_pool.append(item)
    ordered_pool = diverse_pool + overflow_pool

    onchain_candidates: List[Dict[str, Any]] = []
    for raw_sc, tok in ordered_pool:
        if len(onchain_candidates) >= max_onchain:
            break
        chain = str(tok.get("chain") or "sol").lower()
        addr = str(tok.get("address") or "")
        sym = str(tok.get("symbol") or "").upper().strip()
        name = str(tok.get("name") or sym)
        p_usd = safe_float(tok.get("price"), 0.0)
        mc = safe_float(tok.get("market_cap"), 0.0)
        liq = safe_float(tok.get("liquidity"), 0.0)
        vol24 = safe_float(tok.get("volume"), 0.0)
        vol1h = safe_float(tok.get("volume_1h"), 0.0)
        top10 = round(safe_float(tok.get("top_10_holder_rate"), 0.0) * 100.0, 2)
        dev_hold = round(safe_float(tok.get("dev_team_hold_rate"), 0.0) * 100.0, 2)
        smart = safe_int(tok.get("smart_degen_count"), 0)
        renowned = safe_int(tok.get("renowned_count"), 0)
        holders = safe_int(tok.get("holder_count"), 0)
        rug = round(safe_float(tok.get("rug_ratio"), 0.0), 3)
        hp = safe_int(tok.get("is_honeypot"), 0)
        cc = bool(tok.get("creator_close"))
        cto = safe_int(tok.get("cto_flag"), 0)
        rat = round(safe_float(tok.get("rat_trader_amount_rate"), 0.0) * 100.0, 2)
        bundler = round(safe_float(tok.get("bundler_rate"), 0.0) * 100.0, 2)
        ath_mc = safe_float(tok.get("history_highest_market_cap"), 0.0)
        ath_dd = ((ath_mc - mc) / ath_mc * 100.0) if ath_mc > mc and ath_mc > 0 else 0.0
        ch1h_tok = safe_float(tok.get("price_change_percent1h"), 0.0)
        ch24h_tok = safe_float(tok.get("price_change_percent"), 0.0)
        quote_usd_tok = tok.get("quote_liq_usd")

        rc_score = safe_int(tok.get("rugcheck_score"), -1)
        lp_locked = safe_float(tok.get("lp_locked_pct"), 0.0)
        rc_risks = safe_int(tok.get("rugcheck_risks_count"), 0)
        rc_risk_names = list(tok.get("rugcheck_risk_names") or [])
        if rc_score < 0 and chain == "sol":
            rc = fetch_rugcheck_summary(addr)
            if rc:
                rc_score = rc.get("rugcheck_score", -1)
                lp_locked = rc.get("lp_locked_pct", 0.0)
                rc_risks = rc.get("risks_count", 0)
                rc_risk_names = list(rc.get("risk_names") or [])
                if holders <= 0:
                    holders = safe_int(rc.get("holder_count"), 0)
        elif rc_score < 0 and chain in GOPLUS_CHAIN_IDS:
            gp = fetch_goplus_evm_security(chain, addr)
            if gp:
                rc_score = gp.get("rugcheck_score", 0)
                lp_locked = gp.get("lp_locked_pct", 0.0)
                rc_risks = gp.get("risks_count", 0)
                rc_risk_names = list(gp.get("risk_names") or [])
                if holders <= 0:
                    holders = safe_int(gp.get("holder_count"), 0)

        ok_rc, rc_reason = check_onchain_sanity_and_spoof(
            ch1h=ch1h_tok,
            ch24h=ch24h_tok,
            mc=mc,
            liq=liq,
            rc_score=rc_score,
            rc_risk_names=rc_risk_names,
            quote_usd=quote_usd_tok,
        )
        if not ok_rc:
            print(f"[screener] rejected {sym} ({addr[:8]}) post-rugcheck: {rc_reason}")
            continue

        bars, live_ds_p = get_unified_bars_and_live(sym, address=addr, chain=chain, limit=100)
        ds_pair = fetch_dexscreener_token(addr)
        pair_age_h = safe_float(tok.get("pair_age_hours"), 0.0)
        if pair_age_h <= 0 and ds_pair.get("pairCreatedAt"):
            pair_age_h = round(max(0.0, (time.time() * 1000.0 - safe_float(ds_pair.get("pairCreatedAt"), 0.0)) / 3600_000.0), 1)
        if pair_age_h > 0 and pair_age_h < 48.0:
            print(f"[screener] rejected {sym} ({chain}:{addr[:8]}): fresh_pool_age={pair_age_h:.1f}h < 48h")
            continue

        # Hard LP Lock gate (prevent LP Lock 0% rugpull exposure; narrow exception only for mature Base/Arbitrum bluechips)
        mature_l2_ok = (chain in {"base", "arbitrum"} and pair_age_h >= 336.0 and liq >= 250_000 and holders >= 5000)
        if lp_locked < 50.0 and not mature_l2_ok:
            print(f"[screener] rejected {sym} ({chain}:{addr[:8]}): unprotected_lp_lock={lp_locked:.1f}% age={pair_age_h:.0f}h")
            continue

        if live_ds_p > 0:
            p_usd = live_ds_p
        if p_usd <= 0 and bars:
            p_usd = bars[-1]["close"]
        if bars and bars[-1].get("close", 0.0) > 0 and p_usd > 0:
            last_close = bars[-1]["close"]
            div = max(p_usd / last_close, last_close / p_usd)
            if div > MAX_PRICE_OHLCV_DIVERGENCE:
                print(f"[screener] rejected {sym} ({addr[:8]}): price_vs_ohlcv_divergence={div:.1f}x")
                continue

        vol1h = safe_float((ds_pair.get("volume") or {}).get("h1"), 0.0) or vol1h
        if vol1h <= 0 and bars:
            vol1h = round(bars[-1]["volume"], 2) if bars[-1].get("volume", 0) > 0 else 0.0
        dex_id = str(ds_pair.get("dexId") or tok.get("dex_id") or "")

        forensic_src = str(tok.get("forensic_source") or ("GMGN + RugCheck Live Audit" if (has_gmgn_cli() and rc_score >= 0) else ("GMGN Live Audit" if has_gmgn_cli() else "RugCheck + DexScreener")))
        coin_type = classify_coin_type(sym, name, "onchain_alpha", chain)

        levels = analyze_structure(
            bars,
            p_usd,
            usdt_idr,
            reku_mid_idr=None,
            is_onchain=True,
            ath_drawdown_pct=ath_dd,
            market_regime=market_regime,
            ch1h=ch1h_tok,
        )
        tech = levels.get("tech_signals") or {}
        oc_score = int(max(50, min(94, round(raw_sc + safe_int(tech.get("tech_bonus"), 0)))))
        min_oc_req = safe_int(strategy.get("min_onchain_score"), 65)
        if oc_score < min_oc_req:
            print(f"[screener] rejected {sym} ({chain}): score {oc_score} < regime floor {min_oc_req}")
            continue

        tw_url = str(tok.get("twitter_username") or "")
        if tw_url and not tw_url.startswith("http"):
            tw_url = f"https://x.com/{tw_url.lstrip('@')}"

        metrics_info = {
            "chain": chain,
            "vol_mc_ratio": round(vol24 / max(mc, 1.0), 3),
            "smart_wallets": smart,
            "renowned_wallets": renowned,
            "holder_count": holders,
            "top_10_pct": top10,
            "dev_hold_pct": dev_hold,
            "creator_close": cc,
            "cto_flag": cto,
        }
        narasi, catalysts = build_narrative_summary(sym, name, "onchain_alpha", metrics_info)
        if tech.get("tech_tags"):
            catalysts.append(f"Konfluensi Teknikal: {', '.join(tech['tech_tags'])}")

        onchain_candidates.append({
            "id": addr,
            "track": "onchain_alpha",
            "chain": chain,
            "coin_type": coin_type,
            "network_label": format_network_label(chain, dex_id, addr),
            "price_source": "DexScreener + GeckoTerminal",
            "address": addr,
            "symbol": sym,
            "name": name,
            "image": tok.get("logo", ""),
            "score": oc_score,
            "grade": grade_from_score(oc_score),
            "price_usd": p_usd,
            "price_idr": p_usd * usdt_idr,
            "market_cap": mc,
            "mc_idr_miliar": round((mc * usdt_idr) / 1_000_000_000.0, 2) if mc > 0 else 0.0,
            "liquidity": liq,
            "volume_24h": vol24,
            "volume_1h": vol1h,
            "vol_mc_ratio": round(vol24 / max(mc, 1.0), 2),
            "chg_1h": round(safe_float(tok.get("price_change_percent1h")), 2),
            "chg_5m": round(safe_float(tok.get("price_change_percent5m")), 2),
            "chg_24h": round(safe_float(tok.get("price_change_percent")), 2),
            "holder_count": holders,
            "smart_wallets": smart,
            "renowned_wallets": renowned,
            "top_10_pct": top10,
            "dev_hold_pct": dev_hold,
            "creator_close": cc,
            "cto_flag": cto,
            "rat_trader_pct": rat,
            "bundler_pct": bundler,
            "rug_ratio": rug,
            "is_honeypot": hp,
            "rugcheck_score": rc_score,
            "lp_locked_pct": lp_locked,
            "pair_age_hours": pair_age_h,
            "rugcheck_risks_count": rc_risks,
            "rugcheck_risk_names": rc_risk_names,
            "forensic_source": forensic_src,
            "buys": safe_int(tok.get("buys")),
            "sells": safe_int(tok.get("sells")),
            "ath_drawdown_pct": round(ath_dd, 1),
            "in_reku": False,
            "twitter": tw_url,
            "website": str(tok.get("website") or ""),
            "narasi": narasi,
            "catalysts": catalysts,
            "levels": levels,
            "readiness_code": tech.get("readiness_code", "WATCH_WAIT"),
            "readiness_label": tech.get("readiness_label", "-"),
            "tech_tags": tech.get("tech_tags") or [],
            "bars_count": len(bars),
        })

    onchain_candidates.sort(key=lambda x: x["score"], reverse=True)

    # Build live Top 15 REKU Gainers across all 432 Orderbook + Lightning coins
    reku_gainers_pool: List[Dict[str, Any]] = []
    ob_count = 0
    lt_count = 0
    for sym, rk in reku_map.items():
        if sym in STABLECOINS or sym == "IDR":
            continue
        if rk.get("mode") == "Orderbook":
            ob_count += 1
        else:
            lt_count += 1
        cg = cg_by_sym.get(sym, {})
        g_usd = safe_float(rk.get("gate_usd"), 0.0) or safe_float(cg.get("current_price"), 0.0)
        g_vol = safe_float(rk.get("gate_vol24"), 0.0) or safe_float(cg.get("total_volume"), 0.0)
        g_chg = rk.get("gate_chg24")
        if g_chg is None and cg.get("price_change_percentage_24h") is not None:
            g_chg = round(safe_float(cg.get("price_change_percentage_24h")), 2)
        if g_chg is None or rk.get("mid", 0) <= 0 or g_usd <= 0 or g_vol < 50_000:
            continue
        cname = str(rk.get("name") or cg.get("name") or sym)
        reku_gainers_pool.append({
            "symbol": sym,
            "name": cname,
            "coin_type": classify_coin_type(sym, cname, "reku_overnight", "cex"),
            "reku_mode": rk.get("mode", "Lightning"),
            "price_idr": rk["mid"],
            "price_usd": g_usd,
            "chg_24h": round(float(g_chg), 2),
            "volume_24h": round(g_vol, 0),
            "spread_pct": rk.get("spread_pct", 0.6),
            "image": rk.get("logo") or cg.get("image") or "",
        })
    reku_gainers_pool.sort(key=lambda x: x["chg_24h"], reverse=True)

    return {
        "generated_at_wib": now_wib().strftime("%Y-%m-%d %H:%M:%S WIB"),
        "generated_epoch": int(time.time()),
        "elapsed_sec": round(time.time() - started, 2),
        "usdt_idr": round(usdt_idr, 2),
        "market_pulse": market_pulse,
        "market_regime": market_regime,
        "reku_overnight": reku_candidates,
        "reku_top_gainers": reku_gainers_pool[:15],
        "reku_universe": {
            "total": ob_count + lt_count,
            "orderbook": ob_count,
            "lightning": lt_count,
        },
        "multibagger_blueprint": multi_candidates,
        "onchain_alpha": onchain_candidates,
        "counts": {
            "reku": len(reku_candidates),
            "reku_gainers": len(reku_gainers_pool[:15]),
            "multibagger": len(multi_candidates),
            "onchain": len(onchain_candidates),
        },
    }


def lookup_custom_coin(query: str) -> Dict[str, Any]:
    """
    Instant on-demand audit for any ticker (e.g. AERO, PEPE, HYPE)
    or Solana/Base contract address pasted by the user.
    """
    q = query.strip()
    if not q:
        raise ValueError("Masukkan ticker koin atau Contract Address (CA) terlebih dahulu.")

    reku_map, usdt_idr = fetch_reku_prices()
    is_sol_ca = bool(re.match(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$", q))
    is_evm_ca = bool(re.match(r"^0x[a-fA-F0-9]{40}$", q))

    if is_sol_ca or is_evm_ca:
        chain = "sol" if is_sol_ca else "base"
        info = run_gmgn_json(["token", "info", "--chain", chain, "--address", q, "--raw"], timeout=20)
        tok = info.get("data", {}).get("token", info.get("token", info))
        if not tok or not tok.get("symbol"):
            pair = fetch_dexscreener_token(q)
            if not pair or not (pair.get("baseToken") or {}).get("symbol"):
                raise ValueError(f"Token dengan alamat {q} tidak ditemukan di GMGN maupun DexScreener ({chain.upper()}).")
            bt = pair.get("baseToken") or {}
            socials = (pair.get("info") or {}).get("socials") or []
            tw = next((s.get("url", "") for s in socials if s.get("type") == "twitter"), "")
            tok = {
                "symbol": bt.get("symbol"),
                "name": bt.get("name"),
                "price": pair.get("priceUsd"),
                "market_cap": pair.get("marketCap") or pair.get("fdv"),
                "liquidity": (pair.get("liquidity") or {}).get("usd"),
                "volume": (pair.get("volume") or {}).get("h24"),
                "price_change_percent1h": (pair.get("priceChange") or {}).get("h1"),
                "price_change_percent": (pair.get("priceChange") or {}).get("h24"),
                "logo": (pair.get("info") or {}).get("imageUrl", ""),
                "twitter_username": tw,
                "is_honeypot": 0,
                "rug_ratio": 0.0,
            }

        sym = str(tok.get("symbol") or "").upper()
        name = str(tok.get("name") or sym)
        p_usd = safe_float(tok.get("price"), 0.0)
        mc = safe_float(tok.get("market_cap"), 0.0)
        liq = safe_float(tok.get("liquidity"), 0.0)
        vol24 = safe_float(tok.get("volume"), 0.0)
        dev_info = tok.get("dev") or {}
        sec_info = tok.get("security") or tok
        top10 = round(safe_float(tok.get("top_10_holder_rate") or sec_info.get("top_10_holder_rate"), 0.0) * 100.0, 2)
        dev_hold = round(safe_float(dev_info.get("creator_token_balance_rate") or tok.get("dev_team_hold_rate"), 0.0) * 100.0, 2)
        smart = safe_int(tok.get("smart_degen_count"), 0)
        renowned = safe_int(tok.get("renowned_count"), 0)
        rug = round(safe_float(tok.get("rug_ratio") or sec_info.get("rug_ratio"), 0.0), 3)
        hp = safe_int(tok.get("is_honeypot") or sec_info.get("is_honeypot"), 0)
        cc = bool(dev_info.get("creator_close") or tok.get("creator_close"))
        cto = safe_int(dev_info.get("cto_flag") or tok.get("cto_flag"), 0)

        bars = fetch_gmgn_klines(chain, q, "1h", limit=100)
        if p_usd <= 0 and bars:
            p_usd = bars[-1]["close"]
        ds_pair = fetch_dexscreener_token(q)
        vol1h = safe_float((ds_pair.get("volume") or {}).get("h1"), 0.0)
        if vol1h <= 0 and bars:
            vol1h = round(bars[-1]["volume"] * p_usd, 2) if bars[-1].get("volume", 0) > 0 else 0.0
        dex_id = str(ds_pair.get("dexId") or "")
        rc = fetch_rugcheck_summary(q) if chain == "sol" else {}

        levels = analyze_structure(bars, p_usd, usdt_idr, is_onchain=True)
        tw_url = str((tok.get("social_links") or {}).get("twitter_username") or tok.get("twitter_username") or "")
        if tw_url and not tw_url.startswith("http"):
            tw_url = f"https://x.com/{tw_url.lstrip('@')}"

        narasi, catalysts = build_narrative_summary(sym, name, "onchain_alpha", {
            "smart_wallets": smart,
            "renowned_wallets": renowned,
            "holder_count": safe_int(tok.get("holder_count")),
            "top_10_pct": top10,
            "dev_hold_pct": dev_hold,
            "creator_close": cc,
            "cto_flag": cto,
            "vol_mc_ratio": round(vol24 / max(mc, 1.0), 2),
        })

        return {
            "id": q,
            "track": "onchain_alpha",
            "chain": chain,
            "coin_type": classify_coin_type(sym, name, "onchain_alpha", chain),
            "network_label": format_network_label(chain, dex_id, q),
            "address": q,
            "symbol": sym,
            "name": name,
            "image": tok.get("logo", ""),
            "score": 82 if (hp == 0 and rug <= 0.2 and top10 <= 25) else 54,
            "price_usd": p_usd,
            "price_idr": p_usd * usdt_idr,
            "market_cap": mc,
            "mc_idr_miliar": round((mc * usdt_idr) / 1_000_000_000.0, 2) if mc > 0 else 0.0,
            "liquidity": liq,
            "volume_24h": vol24,
            "volume_1h": vol1h,
            "vol_mc_ratio": round(vol24 / max(mc, 1.0), 2),
            "chg_1h": round(safe_float(tok.get("price_change_percent1h")), 2),
            "chg_24h": round(safe_float(tok.get("price_change_percent")), 2),
            "holder_count": safe_int(tok.get("holder_count")),
            "smart_wallets": smart,
            "renowned_wallets": renowned,
            "top_10_pct": top10,
            "dev_hold_pct": dev_hold,
            "creator_close": cc,
            "cto_flag": cto,
            "rug_ratio": rug,
            "is_honeypot": hp,
            "rugcheck_score": rc.get("rugcheck_score", -1),
            "lp_locked_pct": rc.get("lp_locked_pct", 0.0),
            "rugcheck_risks_count": rc.get("risks_count", 0),
            "forensic_source": "GMGN + RugCheck Live Audit" if (has_gmgn_cli() and rc) else ("GMGN Live Audit" if has_gmgn_cli() else "RugCheck + DexScreener"),
            "in_reku": False,
            "twitter": tw_url,
            "narasi": narasi,
            "catalysts": catalysts,
            "levels": levels,
            "bars_count": len(bars),
        }

    # Ticker symbol lookup via CoinGecko + Gate.io + REKU
    sym = q.upper().lstrip("$")
    cg_url = (
        f"https://api.coingecko.com/api/v3/coins/markets"
        f"?vs_currency=usd&symbols={urllib.parse.quote(sym.lower())}&order=market_cap_desc"
        f"&per_page=5&page=1&sparkline=false&price_change_percentage=1h,24h,7d"
    )
    cg_list = http_get_json(cg_url, timeout=12)
    c = cg_list[0] if (isinstance(cg_list, list) and cg_list) else {}
    bars = fetch_gateio_klines(sym, "1h", limit=100, coin_id=c.get("id", ""))
    p_usd = safe_float(c.get("current_price"), 0.0) or (bars[-1]["close"] if bars else 0.0)
    if p_usd <= 0:
        raise ValueError(f"Koin '{sym}' tidak ditemukan di CoinGecko maupun Gate.io.")

    rk = reku_map.get(sym)
    reku_mid = rk["mid"] if rk else None
    mc = safe_float(c.get("market_cap"), 0.0)
    fdv = safe_float(c.get("fully_diluted_valuation"), 0.0)
    vol24 = safe_float(c.get("total_volume"), 0.0)
    float_pct = round(min(100.0, (mc / fdv) * 100.0), 1) if (mc > 0 and fdv > 0) else 100.0
    vol_mc = round(vol24 / mc, 3) if mc > 0 else 0.0
    track = "reku_overnight" if rk else "multibagger_blueprint"

    coin_name = c.get("name", sym)
    raw_bar_v = 0.0
    if bars:
        raw_bar_v = bars[-2]["volume"] if (len(bars) >= 2 and bars[-1].get("volume", 0.0) < bars[-2].get("volume", 0.0) * 0.25) else bars[-1].get("volume", 0.0)
    vol1h = round(raw_bar_v, 2) if raw_bar_v > 0 else round(vol24 / 24.0, 2)
    levels = analyze_structure(bars, p_usd, usdt_idr, reku_mid_idr=reku_mid, is_onchain=False)
    narasi, catalysts = build_narrative_summary(sym, coin_name, track, {
        "vol_mc_ratio": vol_mc,
        "float_pct": float_pct,
    })

    return {
        "id": c.get("id", sym.lower()),
        "track": track,
        "chain": "cex",
        "coin_type": classify_coin_type(sym, coin_name, track, "cex"),
        "network_label": "Spot REKU IDR / Gate.io" if rk else "Spot CEX Global (Gate.io / CoinGecko)",
        "address": "",
        "symbol": sym,
        "name": coin_name,
        "image": c.get("image", ""),
        "score": 84 if float_pct >= 75 else 68,
        "price_usd": p_usd,
        "price_idr": reku_mid if reku_mid else p_usd * usdt_idr,
        "market_cap": mc,
        "mc_idr_miliar": round((mc * usdt_idr) / 1_000_000_000.0, 2) if mc > 0 else 0.0,
        "fdv": fdv,
        "float_pct": float_pct,
        "volume_24h": vol24,
        "volume_1h": vol1h,
        "vol_mc_ratio": vol_mc,
        "chg_1h": round(safe_float(c.get("price_change_percentage_1h_in_currency")), 2),
        "chg_24h": round(safe_float(c.get("price_change_percentage_24h")), 2),
        "chg_7d": round(safe_float(c.get("price_change_percentage_7d_in_currency")), 2),
        "in_reku": bool(rk and rk.get("mid", 0) > 0),
        "reku": rk,
        "narasi": narasi,
        "catalysts": catalysts,
        "twitter": "",
        "website": "",
        "levels": levels,
        "pillars": {
            "float_pass": float_pct >= 70.0,
            "velocity_pass": vol_mc >= 0.08,
            "mcap_sweet_spot": 20_000_000 <= mc <= 850_000_000,
            "reku_available": bool(rk and rk.get("mid", 0) > 0),
        },
        "bars_count": len(bars),
    }


if __name__ == "__main__":
    res = run_full_screening(max_reku=4, max_multi=4, max_onchain=4)
    print(json.dumps({
        "generated_at_wib": res["generated_at_wib"],
        "usdt_idr": res["usdt_idr"],
        "counts": res["counts"],
        "sample_reku": [x["symbol"] for x in res["reku_overnight"]],
        "sample_multi": [x["symbol"] for x in res["multibagger_blueprint"]],
        "sample_onchain": [x["symbol"] for x in res["onchain_alpha"]],
    }, indent=2))
