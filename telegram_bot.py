"""
AlphaToken Telegram Notification & Dossier Formatter (Pure Python Stdlib)
- Sends 15:00 WIB GMGN On-Chain + REKU recommendations in JIMMY-style A/B/C dossier format
- Sends 09:00 WIB overnight PnL + Hold/TP/SL verdict evaluation report
"""

import html
import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

import screener_engine as se

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SITE_URL = "https://studikarangsambung.github.io/alphatoken/"
SHEET_META_PATH = os.path.join(BASE_DIR, "data", "sheet_meta.json")
MAX_TG_LEN = 3850


def get_sheet_url() -> str:
    try:
        if os.path.exists(SHEET_META_PATH):
            with open(SHEET_META_PATH, "r", encoding="utf-8") as f:
                return str(json.load(f).get("url") or "").strip()
    except Exception:
        pass
    return ""


def is_reku_coin(coin: Dict[str, Any]) -> bool:
    return bool(coin.get("in_reku")) or str(coin.get("track") or "") == "reku_overnight"


def load_dotenv_if_present(env_path: Optional[str] = None) -> None:
    """Load key=value pairs from .env without overriding existing process env vars."""
    target = env_path or os.path.join(BASE_DIR, ".env")
    if not os.path.exists(target):
        return
    try:
        with open(target, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                key = k.strip()
                val = v.strip().strip('"').strip("'")
                if key:
                    os.environ.setdefault(key, val)
    except Exception:
        pass


def get_telegram_config() -> Tuple[str, str]:
    load_dotenv_if_present()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    return token, chat_id


def is_configured() -> bool:
    token, chat_id = get_telegram_config()
    return bool(token and chat_id)


def _esc(val: Any) -> str:
    txt = str(val or "")
    # Neutralize @handle mentions so Telegram does not auto-link X handles to t.me/
    txt = re.sub(r"(?<!\w)@([A-Za-z0-9_]{2,})", "@\u200b\\1", txt)
    return html.escape(txt, quote=False)


def fmt_usd(val: Any) -> str:
    v = se.safe_float(val, 0.0)
    if v <= 0:
        return "$0"
    if v >= 1000:
        return f"${v:,.2f}"
    if v >= 1:
        return f"${v:,.4f}".rstrip("0").rstrip(".")
    if v >= 0.01:
        return f"${v:.5f}".rstrip("0").rstrip(".")
    if v >= 0.0001:
        return f"${v:.7f}".rstrip("0").rstrip(".")
    if v >= 1e-8:
        return f"${v:.10f}".rstrip("0").rstrip(".")
    out = f"${v:.12f}".rstrip("0").rstrip(".")
    if out in {"$", "$0", "$0."}:
        return f"${v:.2e}"
    return out


def fmt_native(
    coin: Dict[str, Any],
    usd_val: Any,
    idr_val: Any = None,
    usdt_idr: float = 18450.0,
) -> str:
    """Use IDR only for coins available on REKU; use native USD for all other coins."""
    if is_reku_coin(coin):
        val = idr_val if idr_val not in (None, "", 0) else se.safe_float(usd_val, 0.0) * usdt_idr
        return fmt_idr(val)
    return fmt_usd(usd_val)


def fmt_idr(val: Any) -> str:
    v = se.safe_float(val, 0.0)
    if v <= 0:
        return "Rp 0"
    if v >= 1000:
        return f"Rp {v:,.0f}".replace(",", ".")
    if v >= 1:
        return f"Rp {v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    if v >= 0.01:
        return f"Rp {v:.4f}".replace(".", ",").rstrip("0").rstrip(",")
    return f"Rp {v:.6f}".replace(".", ",").rstrip("0").rstrip(",")


def fmt_signed_idr(val: Any) -> str:
    v = se.safe_float(val, 0.0)
    if abs(v) < 0.5:
        return "Rp 0"
    sign = "+" if v > 0 else "-"
    return f"{sign}{fmt_idr(abs(v))}"


def fmt_compact_usd(val: Any) -> str:
    v = se.safe_float(val, 0.0)
    if v <= 0:
        return "$0"
    if v >= 1_000_000_000:
        return f"${v / 1_000_000_000:.2f}B"
    if v >= 1_000_000:
        return f"${v / 1_000_000:.2f} Juta"
    if v >= 1_000:
        return f"${v:,.0f}".replace(",", ".")
    return f"${v:.2f}"


def fmt_mc_idr_miliar(mc_usd: float, usdt_idr: float) -> str:
    if mc_usd <= 0 or usdt_idr <= 0:
        return "-"
    miliar = (mc_usd * usdt_idr) / 1_000_000_000.0
    if miliar >= 1000:
        return f"~Rp {miliar / 1000.0:.2f} Triliun"
    return f"~Rp {miliar:.2f} Miliar"


def _chunk_html_messages(blocks: List[str], max_len: int = MAX_TG_LEN) -> List[str]:
    chunks: List[str] = []
    cur = ""
    for block in blocks:
        b = block.strip()
        if not b:
            continue
        if len(b) > max_len:
            if cur:
                chunks.append(cur)
                cur = ""
            lines = b.splitlines()
            sub = ""
            for ln in lines:
                cand = f"{sub}\n{ln}" if sub else ln
                if len(cand) > max_len and sub:
                    chunks.append(sub)
                    sub = ln
                else:
                    sub = cand
            if sub:
                chunks.append(sub)
            continue

        cand = f"{cur}\n\n{b}" if cur else b
        if len(cand) > max_len:
            chunks.append(cur)
            cur = b
        else:
            cur = cand
    if cur:
        chunks.append(cur)
    return chunks


def send_html_messages(
    messages: List[str],
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Send one or more HTML-formatted Telegram messages with retry & backoff."""
    cfg_token, cfg_chat = get_telegram_config()
    token = (bot_token or cfg_token).strip()
    cid = (chat_id or cfg_chat).strip()
    if not token or not cid:
        return {"ok": False, "sent": 0, "error": "TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID belum diset."}

    chunks = _chunk_html_messages(messages)
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    sent = 0
    for idx, msg in enumerate(chunks):
        payload = json.dumps({
            "chat_id": cid,
            "text": msg,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }).encode("utf-8")

        last_err = None
        for attempt in range(3):
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": "AlphaTokenBot/1.0"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=20, context=se.SSL_CTX) as resp:
                    body = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    if body.get("ok"):
                        sent += 1
                        last_err = None
                        break
                    last_err = body.get("description") or "Telegram API returned ok=false"
            except urllib.error.HTTPError as e:
                err_txt = ""
                try:
                    err_txt = e.read().decode("utf-8", errors="ignore")[:240]
                except Exception:
                    pass
                last_err = f"HTTP {e.code}: {err_txt}"
                if e.code in {429, 500, 502, 503, 504} and attempt < 2:
                    time.sleep(1.2 * (attempt + 1))
                    continue
                break
            except Exception as e:
                last_err = str(e)
                if attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                break

        if last_err:
            return {"ok": False, "sent": sent, "error": last_err}
        if idx < len(chunks) - 1:
            time.sleep(0.35)

    return {"ok": True, "sent": sent, "error": None}


def format_coin_dossier_html(
    coin: Dict[str, Any],
    idx: int,
    social_info: Optional[Dict[str, Any]] = None,
    usdt_idr: float = 18450.0,
) -> str:
    """Format a coin candidate in JIMMY-style A/B/C dossier HTML."""
    sym = _esc(coin.get("symbol", ""))
    name = _esc(coin.get("name", sym))
    coin_type = _esc(coin.get("coin_type") or se.classify_coin_type(
        coin.get("symbol", ""), coin.get("name", ""), coin.get("track", ""), coin.get("chain", "")
    ))
    track = coin.get("track", "")
    net_lbl = _esc(coin.get("network_label") or se.format_network_label(coin.get("chain", ""), address=coin.get("address", "")))
    addr = str(coin.get("address") or "").strip()
    lv = coin.get("levels") or {}
    idr_lv = lv.get("idr") or {}

    p_usd = se.safe_float(coin.get("price_usd"), 0.0)
    p_idr = se.safe_float(coin.get("price_idr"), p_usd * usdt_idr)
    ch1h = se.safe_float(coin.get("chg_1h"), 0.0)
    ch24 = se.safe_float(coin.get("chg_24h"), 0.0)
    mc = se.safe_float(coin.get("market_cap"), 0.0)
    liq = se.safe_float(coin.get("liquidity"), 0.0)
    vol24 = se.safe_float(coin.get("volume_24h"), 0.0)
    vol1h = se.safe_float(coin.get("volume_1h"), 0.0)

    sc_val = int(coin.get("score") or 0)
    grade = _esc(coin.get("grade") or se.grade_from_score(sc_val))
    ch_key = str(coin.get("chain") or "cex").upper()
    ch_badge = "REKU IDR" if track != "onchain_alpha" else {"SOL": "Solana", "BASE": "Base", "BSC": "BSC", "ETH": "Ethereum", "ARBITRUM": "Arbitrum"}.get(ch_key, ch_key)
    headline = f"{idx}. <b>{sym} ({name})</b> — [{ch_badge} · {coin_type}] (Skor {sc_val}/100 · Grade <b>{grade}</b>)"
    lines = [
        headline,
        f"• <b>Jaringan:</b> {net_lbl}",
    ]
    if addr:
        lines.append(f"• <b>CA:</b> <code>{_esc(addr)}</code>")

    is_reku = is_reku_coin(coin)
    if is_reku:
        lines.append(
            f"• <b>Harga Live (REKU IDR):</b> {fmt_idr(p_idr)} | {fmt_usd(p_usd)} "
            f"(1J: {ch1h:+.2f}% | 24J: {ch24:+.2f}%)"
        )
    else:
        lines.append(
            f"• <b>Harga Live (USD):</b> {fmt_usd(p_usd)} "
            f"(1J: {ch1h:+.2f}% | 24J: {ch24:+.2f}%)"
        )

    if track == "onchain_alpha":
        mc_str = f"{fmt_compact_usd(mc)} ({fmt_mc_idr_miliar(mc, usdt_idr)})" if is_reku else fmt_compact_usd(mc)
        lines.append(
            f"• <b>Market Cap:</b> {mc_str} "
            f"| <b>Likuiditas Pool:</b> {fmt_compact_usd(liq)}"
        )
    else:
        flt = se.safe_float(coin.get("float_pct"), 100.0)
        mc_str = f"{fmt_compact_usd(mc)} ({fmt_mc_idr_miliar(mc, usdt_idr)})" if is_reku else fmt_compact_usd(mc)
        lines.append(
            f"• <b>Market Cap:</b> {mc_str} "
            f"| <b>Float Beredar:</b> {flt:.1f}%"
        )

    lines.append(
        f"• <b>Volume 24 Jam:</b> {fmt_compact_usd(vol24)} | <b>Volume 1 Jam Terakhir:</b> {fmt_compact_usd(vol1h)}"
    )

    # A. Narasi Sosial (Twitter/X & Reddit) — prioritize pre-analyzed social_engine summaries
    soc = social_info or {}
    bs = soc.get("buzz_stats") or {}
    x_cnt = se.safe_int(bs.get("twitter_24h"), se.safe_int(bs.get("twitter_total_7d"), 0))
    rd_cnt = se.safe_int(bs.get("reddit_24h"), se.safe_int(bs.get("reddit_total_7d"), 0))
    buzz_lbl = str(bs.get("buzz_status") or "RADAR AWAL")

    raw_ax = str(soc.get("analysis_x") or "").strip()
    raw_ar = str(soc.get("analysis_reddit") or "").strip()
    cats = coin.get("catalysts") or []
    cat_summary = _esc("; ".join(str(c) for c in cats[:2])) if cats else _esc(coin.get("narasi", ""))

    if raw_ax:
        x_line = _esc(raw_ax[:260])
    else:
        x_line = f"{_esc(coin.get('narasi', ''))} — {cat_summary} (Buzz: {x_cnt} mention X, {_esc(buzz_lbl)})."

    if raw_ar:
        rd_line = _esc(raw_ar[:260])
    else:
        reddit_posts = soc.get("reddit") or []
        if reddit_posts and isinstance(reddit_posts[0], dict):
            sub = reddit_posts[0].get("source") or reddit_posts[0].get("subreddit") or "Reddit"
            ttl = reddit_posts[0].get("title", "")[:90]
            rd_line = f"({rd_cnt} thread 24J) {_esc(sub)} menyorot: \"{_esc(ttl)}\""
        else:
            rd_line = f"({rd_cnt} thread 24J) Struktur {_esc(lv.get('pattern', 'akumulasi 1H'))} & Vol/MC {se.safe_float(coin.get('vol_mc_ratio'), 0):.2f}x."

    lines.extend([
        "",
        "<b>A. Pantauan Narasi Sosial (Twitter/X &amp; Reddit)</b>",
        f"• <b>X (Twitter):</b> {x_line}",
        f"• <b>Reddit:</b> {rd_line}",
        f"• <b>Katalis Inti:</b> {cat_summary}",
    ])

    # B. Analisis Forensik On-Chain / Tokenomics
    lines.append("")
    if track == "onchain_alpha":
        smart = se.safe_int(coin.get("smart_wallets"), 0)
        renowned = se.safe_int(coin.get("renowned_wallets"), 0)
        dev_hold = se.safe_float(coin.get("dev_hold_pct"), 0.0)
        cc_txt = "creator_close" if coin.get("creator_close") else "aktif"
        top10 = se.safe_float(coin.get("top_10_pct"), 0.0)
        holders = se.safe_int(coin.get("holder_count"), 0)
        rat = se.safe_float(coin.get("rat_trader_pct"), 0.0)
        cto = se.safe_int(coin.get("cto_flag"), 0)
        rc_sc = se.safe_int(coin.get("rugcheck_score"), -1)
        lp_lock = se.safe_float(coin.get("lp_locked_pct"), 0.0)
        age_h = se.safe_float(coin.get("pair_age_hours"), 0.0)
        fsrc = _esc(coin.get("forensic_source") or "GMGN / RugCheck Live Audit")
        age_txt = f" | Umur Pool: {age_h:.0f}j" if age_h > 0 else ""
        rc_lbl = "Bersih" if rc_sc == 0 else ("Waspada" if rc_sc > 0 else "N/A")
        rc_str = f" | Risk Score: {rc_sc} ({rc_lbl}) | LP Lock: {lp_lock:.1f}%{age_txt}" if rc_sc >= 0 else f" | LP Lock: {lp_lock:.1f}%{age_txt}"
        smart_line = (
            f"• <b>Smart Money:</b> {smart} Smart Wallets + {renowned} Renowned Wallets."
            if smart > 0
            else f"• <b>Audit Komunitas ({fsrc}):</b> {holders:,} Holders | Sumber real non-dummy."
        )
        tech_sig = lv.get("tech_signals") or {}
        tech_tags = coin.get("tech_tags") or tech_sig.get("tech_tags") or []
        tech_str = _esc(", ".join(tech_tags)) if tech_tags else "-"
        readiness_lbl = _esc(coin.get("readiness_label") or tech_sig.get("readiness_label") or "-")
        lines.extend([
            f"<b>B. Analisis Forensik On-Chain ({fsrc})</b>",
            smart_line,
            f"• <b>Integritas Developer:</b> {dev_hold:.2f}% Dev Hold (status: {cc_txt}) | Honeypot: {se.safe_int(coin.get('is_honeypot'), 0)}.",
            f"• <b>Konsentrasi Top 10 Holder:</b> {top10:.1f}% ({holders:,} holders) | Rat Trader: {rat:.2f}% | CTO: {cto}{rc_str}.",
            f"• <b>Teknikal 1H &amp; BB Squeeze:</b> {readiness_lbl} | {tech_str}.",
        ])
    else:
        flt = se.safe_float(coin.get("float_pct"), 100.0)
        vmc = se.safe_float(coin.get("vol_mc_ratio"), 0.0)
        reku_txt = "Terdaftar di REKU IDR (Orderbook Langsung)" if coin.get("in_reku") else "Gate.io Global Spot"
        tech_sig = lv.get("tech_signals") or {}
        tech_tags = coin.get("tech_tags") or tech_sig.get("tech_tags") or []
        tech_str = _esc(", ".join(tech_tags)) if tech_tags else "-"
        readiness_lbl = _esc(coin.get("readiness_label") or tech_sig.get("readiness_label") or "-")
        lines.extend([
            "<b>B. Audit Tokenomics &amp; Likuiditas CEX</b>",
            f"• <b>Pasokan Beredar (Float):</b> {flt:.1f}% | <b>Rasio Vol/MC:</b> {vmc:.2f}x | <b>Akses:</b> {reku_txt}.",
            f"• <b>Pola Teknikal 1H:</b> {_esc(lv.get('pattern', '-'))} | RVOL: {se.safe_float(lv.get('vol_ratio'), 1):.2f}x.",
            f"• <b>Kesiapan &amp; Indikator:</b> {readiness_lbl} ({tech_str}).",
        ])

    # C. Setup Eksekusi Trading (IDR khusus REKU, selain itu USD asli)
    el_idr = idr_lv.get("entry_low") or se.safe_float(lv.get("entry_low")) * usdt_idr
    eh_idr = idr_lv.get("entry_high") or se.safe_float(lv.get("entry_high")) * usdt_idr
    sl_idr = idr_lv.get("sl") or se.safe_float(lv.get("sl")) * usdt_idr
    tp1_idr = idr_lv.get("tp1") or se.safe_float(lv.get("tp1")) * usdt_idr
    tp2_idr = idr_lv.get("tp2") or se.safe_float(lv.get("tp2")) * usdt_idr
    tp3_idr = idr_lv.get("tp3") or se.safe_float(lv.get("tp3")) * usdt_idr

    if is_reku:
        entry_txt = f"{fmt_idr(el_idr)} – {fmt_idr(eh_idr)} ({fmt_usd(lv.get('entry_low'))} – {fmt_usd(lv.get('entry_high'))})"
        sl_txt = f"{fmt_idr(sl_idr)} ({fmt_usd(lv.get('sl'))})"
        tp1_txt = f"{fmt_idr(tp1_idr)} ({fmt_usd(lv.get('tp1'))})"
        tp2_txt = f"{fmt_idr(tp2_idr)} ({fmt_usd(lv.get('tp2'))})"
        tp3_txt = f"{fmt_idr(tp3_idr)} ({fmt_usd(lv.get('tp3'))})"
    else:
        entry_txt = f"{fmt_usd(lv.get('entry_low'))} – {fmt_usd(lv.get('entry_high'))}"
        sl_txt = fmt_usd(lv.get("sl"))
        tp1_txt = fmt_usd(lv.get("tp1"))
        tp2_txt = fmt_usd(lv.get("tp2"))
        tp3_txt = fmt_usd(lv.get("tp3"))

    lines.extend([
        "",
        "<b>C. Setup Eksekusi Trading</b>",
        f"• <b>Kapan Entry:</b> {entry_txt}",
        f"  <i>Waktu: {_esc(lv.get('waktu_entry_wib', '07:35–08:45 / 18:15–19:30 WIB'))}</i>",
        f"• <b>Stop Loss (SL):</b> {sl_txt} — Risiko: ~{se.safe_float(lv.get('risk_pct'), 0):.1f}%",
        f"• <b>TP 1 (40% posisi):</b> {tp1_txt} | R:R = 1 : {se.safe_float(lv.get('rr1'), 1.6):.1f}",
        f"• <b>TP 2 (40% posisi):</b> {tp2_txt} | R:R = 1 : {se.safe_float(lv.get('rr2'), 3.2):.1f}",
        f"• <b>TP 3 (20% moonbag):</b> {tp3_txt} | R:R = 1 : {se.safe_float(lv.get('rr3'), 5.2):.1f}",
    ])
    return "\n".join(lines)


def format_multibagger_tracker_summary(mb_tracker: Optional[Dict[str, Any]]) -> str:
    """Summarize daily tracked Multibagger coins, wallet accumulation, news, and TP/SL status."""
    if not mb_tracker or not mb_tracker.get("tracked"):
        return ""
    sm = mb_tracker.get("summary") or {}
    lines = [
        "━━━━━━━━━━━━━━━━━━━━",
        "🚀 <b>UPDATE TRACKER MULTIBAGGER HARIAN</b>",
        f"• Total: <b>{sm.get('total', 0)}</b> | Aktif: <b>{sm.get('active', 0)}</b> | "
        f"Hit TP1+: <b>{sm.get('hit_tp1_plus', 0)}</b> | Kena SL: <b>{sm.get('hit_sl', 0)}</b> | "
        f"Rata2 Peak: <b>{se.safe_float(sm.get('avg_peak_pnl_pct')):+.1f}%</b>",
    ]
    for idx, t in enumerate((mb_tracker.get("tracked") or [])[:4], start=1):
        sym = _esc(t.get("symbol", ""))
        ctype = _esc(t.get("coin_type", "Altcoin"))
        st = _esc(t.get("target_status", "ACTIVE"))
        live_pnl = se.safe_float(t.get("live_pnl_pct"), 0.0)
        peak_pnl = se.safe_float(t.get("peak_pnl_pct"), 0.0)
        w = t.get("wallet_accumulation") or {}
        w_lbl = _esc(w.get("status_label") or w.get("mode") or "-")
        news = t.get("daily_news") or []
        news_str = f"\n  📰 <i>{_esc(news[0].get('title', '')[:85])}</i>" if news else ""
        lines.append(
            f"\n{idx}. <b>{sym}</b> [{ctype}] • Status: <b>{st}</b> (H+{int(t.get('days_held') or 0)})\n"
            f"  • PnL Live: <b>{live_pnl:+.2f}%</b> (Peak: <b>{peak_pnl:+.2f}%</b>) | Akumulasi: {w_lbl}{news_str}"
        )
    return "\n".join(lines)


def build_1500_telegram_report(
    screen_payload: Dict[str, Any],
    social_bundle: Optional[Dict[str, Any]] = None,
    site_url: str = DEFAULT_SITE_URL,
    mb_tracker: Optional[Dict[str, Any]] = None,
    regime_change: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Build Executive Summary + Multi-Chain & REKU Screening Telegram broadcast."""
    usdt_idr = se.safe_float(screen_payload.get("usdt_idr"), 18450.0)
    gen_wib = _esc(screen_payload.get("generated_at_wib") or se.now_wib().strftime("%Y-%m-%d %H:%M WIB"))
    pulse = screen_payload.get("market_pulse") or {}
    btc = pulse.get("BTC") or {}
    eth = pulse.get("ETH") or {}
    sol = pulse.get("SOL") or {}
    reg = screen_payload.get("market_regime") or {}
    reg_lbl = _esc(reg.get("label") or "SELEKTIF")
    fng_v = reg.get("fear_greed_value", "-")
    fng_l = _esc(reg.get("fear_greed_label") or "-")
    sizing = _esc(reg.get("sizing_guidance") or "50%–75% · Wajib Limit Buy")
    strat_sum = _esc((reg.get("strategy") or {}).get("playbook_summary") or sizing)

    onchain_list = screen_payload.get("onchain_alpha") or []
    reku_list = screen_payload.get("reku_overnight") or []
    multi_list = screen_payload.get("multibagger_blueprint") or []

    # Compact Executive Summary (Top 3 Conviction Picks across deduplicated tracks)
    seen_top = set()
    pool_top = []
    for c in (list(reku_list[:4]) + list(multi_list[:4]) + list(onchain_list[:4])):
        sym_u = str(c.get("symbol") or "").upper()
        if sym_u and sym_u not in seen_top:
            seen_top.add(sym_u)
            pool_top.append(c)
    top_picks = sorted(pool_top, key=lambda c: int(c.get("score") or 0), reverse=True)[:3]

    exec_lines = []
    for idx, c in enumerate(top_picks, start=1):
        lv = c.get("levels") or {}
        idr_lv = lv.get("idr") or {}
        el_s = fmt_native(c, lv.get("entry_low"), idr_lv.get("entry_low"), usdt_idr)
        eh_s = fmt_native(c, lv.get("entry_high"), idr_lv.get("entry_high"), usdt_idr)
        tp1_s = fmt_native(c, lv.get("tp1"), idr_lv.get("tp1"), usdt_idr)
        sl_s = fmt_native(c, lv.get("sl"), idr_lv.get("sl"), usdt_idr)
        ch_tag = "REKU" if c.get("track") != "onchain_alpha" else str(c.get("chain") or "SOL").upper()
        rdy = " ⚡SIAP" if c.get("readiness_code") == "READY_PUMP" else ""
        exec_lines.append(
            f"{idx}. <b>{_esc(c.get('symbol'))}</b> [{ch_tag} · Grade {_esc(c.get('grade') or se.grade_from_score(int(c.get('score') or 0)))} {int(c.get('score') or 0)}{rdy}] "
            f"→ Entry {el_s}–{eh_s} | SL {sl_s} | TP1 {tp1_s}"
        )
    exec_block = "\n".join(exec_lines) if exec_lines else "• MODE NO-TRADE / CASH: Belum ada sinyal memenuhi ambang kualitas."

    sheet_url = get_sheet_url()
    sheet_line = [f"📊 Google Sheets Auto-Rekap: {sheet_url}"] if sheet_url else []
    shift_line = []
    if regime_change and regime_change.get("changed"):
        shift_line.append(
            f"🚨 <b>PERUBAHAN REZIM PASAR:</b> {_esc(regime_change.get('prev_label'))} → <b>{reg_lbl}</b> (Strategi otomatis disesuaikan!)"
        )

    header = "\n".join([
        "🚀 <b>ALPHATOKEN — RINGKASAN EKSEKUTIF &amp; SCREENING KOIN</b>",
        *shift_line,
        f"🕒 Update: {gen_wib} | Kurs USDT/IDR: {fmt_idr(usdt_idr)}",
        f"🧭 <b>Rezim Makro:</b> <b>{reg_lbl}</b> (F&amp;G: <b>{fng_v}</b> — {fng_l})",
        f"⚖️ <b>Strategi Aktif:</b> {strat_sum}",
        f"📊 Pulse: BTC {fmt_usd(btc.get('price_usd'))} ({se.safe_float(btc.get('chg_24h')):+.1f}%) | "
        f"ETH {fmt_usd(eth.get('price_usd'))} ({se.safe_float(eth.get('chg_24h')):+.1f}%) | "
        f"SOL {fmt_usd(sol.get('price_usd'))} ({se.safe_float(sol.get('chg_24h')):+.1f}%)",
        "",
        "🏆 <b>TOP 3 CONVICTION PICK SESI INI:</b>",
        exec_block,
        f"🌐 Dashboard &amp; Chart Interaktif: {site_url}",
        *sheet_line,
    ])

    soc_map = social_bundle or {}
    blocks: List[str] = [header]

    if onchain_list:
        blocks.append("━━━━━━━━━━━━━━━━━━━━\n🧬 <b>KATEGORI 1: ON-CHAIN MULTI-CHAIN (SOL / BASE / BSC / ETH / ARB)</b>")
        for idx, coin in enumerate(onchain_list[:3], start=1):
            soc_item = soc_map.get(str(coin.get("symbol") or "")) or soc_map.get(str(coin.get("id") or ""))
            blocks.append(format_coin_dossier_html(coin, idx, soc_item, usdt_idr))
    else:
        blocks.append(
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🛡️ <b>KATEGORI 1: ON-CHAIN — MODE NO-TRADE / CASH</b>\n"
            "• <i>Belum ada token on-chain yang lolos filter LP Lock &gt;=50%, Vol/MC &gt;=5%, umur pool &gt;=48 jam &amp; ambang rezim saat ini. Kas dijaga aman.</i>"
        )

    if reku_list:
        blocks.append("━━━━━━━━━━━━━━━━━━━━\n🇮🇩 <b>KATEGORI 2: REKU PRIBADI (RUPIAH SPOT)</b>")
        for idx, coin in enumerate(reku_list[:2], start=1):
            soc_item = soc_map.get(str(coin.get("symbol") or "")) or soc_map.get(str(coin.get("id") or ""))
            blocks.append(format_coin_dossier_html(coin, idx, soc_item, usdt_idr))

    if multi_list:
        blocks.append("━━━━━━━━━━━━━━━━━━━━\n💎 <b>KATEGORI 3: MULTIBAGGER 10x–30x (HIGH-FLOAT)</b>")
        for idx, coin in enumerate(multi_list[:1], start=1):
            soc_item = soc_map.get(str(coin.get("symbol") or "")) or soc_map.get(str(coin.get("id") or ""))
            blocks.append(format_coin_dossier_html(coin, idx, soc_item, usdt_idr))

    mb_block = format_multibagger_tracker_summary(mb_tracker)
    if mb_block:
        blocks.append(mb_block)

    blocks.append("⚠️ <i>Disclaimer: Sinyal berbasis rezim makro, audit kontrak &amp; likuiditas live. Disiplin gunakan Limit Buy &amp; Stop Loss otomatis.</i>")
    return _chunk_html_messages(blocks)


def build_0900_telegram_report(
    ledger_payload: Dict[str, Any],
    site_url: str = DEFAULT_SITE_URL,
    mb_tracker: Optional[Dict[str, Any]] = None,
    screen_payload: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Build morning evaluation PnL + optional Pre-Asia Top 3 Watchlist broadcast (07:35 WIB)."""
    summary = ledger_payload.get("summary") or {}
    signals = ledger_payload.get("signals") or []
    updated_wib = _esc(ledger_payload.get("updated_at_wib") or se.now_wib().strftime("%Y-%m-%d %H:%M WIB"))

    best = summary.get("best_pick") or {}
    best_txt = f"{_esc(best.get('symbol', '-'))} (Peak {se.safe_float(best.get('peak_pnl_pct')):+.1f}%)" if best else "-"
    tot_sim = se.safe_float(summary.get("total_sim_profit_idr"), 0.0)
    tot_disc = se.safe_float(summary.get("total_disciplined_profit_idr"), 0.0)

    header = "\n".join([
        "📊 <b>ALPHATOKEN — EVALUASI 24J &amp; WATCHLIST PAGI (07:35 WIB)</b>",
        f"🕒 Waktu Audit: {updated_wib}",
        f"• Total Sinyal Terlacak: <b>{summary.get('total_signals', 0)}</b> (Evaluasi 09:00: {summary.get('evaluated_0900_count', 0)}, Aktif: {summary.get('active_tracking_count', 0)})",
        f"• Win Rate: <b>{se.safe_float(summary.get('win_rate_pct')):.1f}%</b> | Rata-Rata PnL: <b>{se.safe_float(summary.get('avg_pnl_pct')):+.2f}%</b>",
        f"• PnL Disiplin (TP1/TP2/SL): <b>{se.safe_float(summary.get('avg_disciplined_pnl_pct')):+.2f}%</b> | Puncak Terbaik: {best_txt}",
        f"• Simulasi Modal Rp 1 Jt/koin: <b>{fmt_signed_idr(tot_sim)}</b> (Disiplin: <b>{fmt_signed_idr(tot_disc)}</b>)",
        f"🌐 Ledger Lengkap: {site_url}",
    ])

    blocks: List[str] = [header]

    # Strictly evaluate mature signals (age >= 6h, prioritizing yesterday's cohort) — never 0-minute fresh signals
    now_ep = int(time.time())
    def _sig_age_h(sig: Dict[str, Any]) -> float:
        if sig.get("age_hours") is not None:
            return se.safe_float(sig.get("age_hours"), 0.0)
        ep = int(sig.get("signal_epoch") or now_ep)
        return max(0.0, (now_ep - ep) / 3600.0)

    mature_sigs = [s for s in signals if _sig_age_h(s) >= 6.0]
    if not mature_sigs:
        mature_sigs = [s for s in signals if _sig_age_h(s) >= 2.0]
    if not mature_sigs:
        mature_sigs = list(signals)

    sorted_sigs = sorted(
        mature_sigs,
        key=lambda s: (
            int(s.get("signal_epoch") or 0),
            1 if s.get("track") == "onchain_alpha" else 0,
            se.safe_float(s.get("peak_pnl_pct"), 0.0),
        ),
        reverse=True,
    )

    row_lines: List[str] = ["━━━━━━━━━━━━━━━━━━━━\n<b>RINGKASAN HASIL &amp; KEPUTUSAN HOLD PAGI (SINYAL &gt;= 6 JAM):</b>"]
    audited_syms = set()
    for idx, s in enumerate(sorted_sigs[:10], start=1):
        sym_raw = str(s.get("symbol") or "").upper()
        audited_syms.add(sym_raw)
        sym = _esc(sym_raw)
        ctype = _esc(s.get("coin_type") or se.classify_coin_type(sym_raw, str(s.get("name") or ""), str(s.get("track") or ""), str(s.get("chain") or "")))
        ch_u = str(s.get("chain") or "sol").upper()
        track_lbl = f"On-Chain {ch_u}" if s.get("track") == "onchain_alpha" else ("REKU IDR" if s.get("track") == "reku_overnight" else "Multibagger")
        pnl = se.safe_float(s.get("pnl_0900_pct"), 0.0)
        peak = se.safe_float(s.get("peak_pnl_pct"), 0.0)
        age_h = _sig_age_h(s)
        ref_s = fmt_native(s, s.get("signal_price_usd"), s.get("signal_price_idr"))
        eval_s = fmt_native(s, s.get("eval_price_usd") or s.get("signal_price_usd"), s.get("eval_price_idr"))
        hit = _esc(s.get("hit_status", "-"))
        verdict = _esc(s.get("verdict", "-"))
        reason = _esc(s.get("verdict_reason", ""))
        cohort = _esc(s.get("cohort_date", ""))

        row_lines.append(
            f"\n{idx}. <b>{sym}</b> [{ctype}] • {track_lbl} ({cohort} · umur {age_h:.1f}j)\n"
            f"• Harga Sinyal: {ref_s} → Audit: {eval_s} (<b>{pnl:+.2f}%</b> | Peak: <b>{peak:+.2f}%</b>)\n"
            f"• Status: {hit} | Keputusan: <b>{verdict}</b> — <i>{reason}</i>"
        )

    blocks.extend(row_lines)

    # Anti-contradiction filter: exclude any symbol already in audited list, active ledger, or open MB tracker
    active_hold_syms = set(audited_syms)
    for s in signals:
        if s.get("eval_status") != "EVALUATED_0900" or "HOLD" in str(s.get("verdict") or "").upper() or "SL" in str(s.get("hit_status") or "").upper():
            active_hold_syms.add(str(s.get("symbol") or "").upper())
    for t in ((mb_tracker or {}).get("tracked") or []):
        if not t.get("closed"):
            active_hold_syms.add(str(t.get("symbol") or "").upper())

    if screen_payload:
        usdt_idr = se.safe_float(screen_payload.get("usdt_idr"), 18450.0)
        reg = screen_payload.get("market_regime") or {}
        seen_wl = set()
        raw_pool = list(screen_payload.get("reku_overnight") or []) + list(screen_payload.get("multibagger_blueprint") or []) + list(screen_payload.get("onchain_alpha") or [])
        wl_candidates = []
        for c in raw_pool:
            sym_u = str(c.get("symbol") or "").upper()
            if not sym_u or sym_u in active_hold_syms or sym_u in seen_wl:
                continue
            seen_wl.add(sym_u)
            wl_candidates.append(c)
        morning_pool = sorted(wl_candidates, key=lambda c: int(c.get("score") or 0), reverse=True)[:3]
        if morning_pool:
            m_lines = [
                "━━━━━━━━━━━━━━━━━━━━",
                f"🌅 <b>TOP 3 WATCHLIST PRA-ASIA (Kandidat Baru Non-Hold)</b> | Rezim: <b>{_esc(reg.get('label') or '-')}</b>",
            ]
            for idx, c in enumerate(morning_pool, start=1):
                lv = c.get("levels") or {}
                idr_lv = lv.get("idr") or {}
                el_s = fmt_native(c, lv.get("entry_low"), idr_lv.get("entry_low"), usdt_idr)
                eh_s = fmt_native(c, lv.get("entry_high"), idr_lv.get("entry_high"), usdt_idr)
                tp1_s = fmt_native(c, lv.get("tp1"), idr_lv.get("tp1"), usdt_idr)
                sl_s = fmt_native(c, lv.get("sl"), idr_lv.get("sl"), usdt_idr)
                ch_tag = "REKU" if c.get("track") != "onchain_alpha" else str(c.get("chain") or "SOL").upper()
                m_lines.append(
                    f"{idx}. <b>{_esc(c.get('symbol'))}</b> [{ch_tag} · Grade {_esc(c.get('grade') or '-')} {int(c.get('score') or 0)}] "
                    f"→ Entry {el_s}–{eh_s} | SL {sl_s} | TP1 {tp1_s}"
                )
            blocks.append("\n".join(m_lines))

    mb_block = format_multibagger_tracker_summary(mb_tracker)
    if mb_block:
        blocks.append(mb_block)
    return _chunk_html_messages(blocks)


def build_ready_alert_telegram_report(
    ready_coins: List[Dict[str, Any]],
    screen_payload: Dict[str, Any],
    social_bundle: Optional[Dict[str, Any]] = None,
    site_url: str = DEFAULT_SITE_URL,
) -> List[str]:
    """Build targeted sniper alert when specific coin(s) trigger BB Squeeze + RVOL + Narrative readiness."""
    usdt_idr = se.safe_float(screen_payload.get("usdt_idr"), 18450.0)
    gen_wib = _esc(screen_payload.get("generated_at_wib") or se.now_wib().strftime("%Y-%m-%d %H:%M WIB"))
    reg = screen_payload.get("market_regime") or {}
    reg_lbl = _esc(reg.get("label") or "-")
    fng_v = reg.get("fear_greed_value", "-")
    strat_sum = _esc((reg.get("strategy") or {}).get("playbook_summary") or reg.get("sizing_guidance") or "-")

    header = "\n".join([
        "⚡ <b>ALPHATOKEN — SINYAL SPESIFIK SIAP NAIK (SNIPER ALERT)</b>",
        f"🕒 Trigger: {gen_wib} | Rezim: <b>{reg_lbl}</b> (F&amp;G: <b>{fng_v}</b>)",
        f"⚖️ <b>Strategi Eksekusi:</b> {strat_sum}",
        f"🌐 Chart &amp; Konfirmasi: {site_url}",
    ])
    soc_map = social_bundle or {}
    blocks: List[str] = [header]
    for idx, coin in enumerate(ready_coins[:2], start=1):
        soc_item = soc_map.get(str(coin.get("symbol") or "")) or soc_map.get(str(coin.get("id") or ""))
        blocks.append("━━━━━━━━━━━━━━━━━━━━\n" + format_coin_dossier_html(coin, idx, soc_item, usdt_idr))
    blocks.append("⚠️ <i>Sinyal hanya dikirim saat Bollinger Squeeze / RVOL surge + filter keamanan &amp; berita negatif bersih. Wajib pasang Limit Buy &amp; SL.</i>")
    return _chunk_html_messages(blocks)


def build_weekly_telegram_report(
    ledger_payload: Dict[str, Any],
    mb_tracker: Optional[Dict[str, Any]] = None,
    screen_payload: Optional[Dict[str, Any]] = None,
    site_url: str = DEFAULT_SITE_URL,
) -> List[str]:
    """Build Sunday 20:03 WIB rolling 7-day weekly recap Telegram report."""
    import performance_tracker as pt

    wk = pt.build_weekly_recap_data(ledger_payload, mb_tracker=mb_tracker, days=7)
    ov = wk.get("overall") or {}
    best = ov.get("best") or {}
    worst = ov.get("worst") or {}
    tr_wk = wk.get("tracker_7d") or {}
    reg = (screen_payload or {}).get("market_regime") or {}
    reg_line = (
        f"🧭 <b>Rezim Makro:</b> {_esc(reg.get('label') or '-')} (F&amp;G: {reg.get('fear_greed_value', '-')})"
        if reg else ""
    )

    sheet_url = get_sheet_url()
    sheet_line = f"\n📊 Google Sheet (<code>Rekap_Mingguan</code>): {sheet_url}" if sheet_url else ""

    best_txt = (
        f"<b>{_esc(best.get('symbol'))}</b> ({_esc(best.get('cohort_date'))} | "
        f"Disiplin {se.safe_float(best.get('disciplined_pnl_pct')):+.1f}%, Peak {se.safe_float(best.get('peak_pnl_pct')):+.1f}%)"
        if best else "-"
    )
    worst_txt = (
        f"<b>{_esc(worst.get('symbol'))}</b> ({_esc(worst.get('cohort_date'))} | "
        f"Disiplin {se.safe_float(worst.get('disciplined_pnl_pct')):+.1f}%)"
        if worst else "-"
    )

    header_lines = [
        "📅 <b>ALPHATOKEN — RAPOR REKAP MINGGUAN (7 HARI)</b>",
        f"🗓️ Periode: <b>{_esc(wk.get('period_start'))}</b> s/d <b>{_esc(wk.get('period_end'))}</b>",
    ]
    if reg_line:
        header_lines.append(reg_line)
    header_lines.extend([
        f"• Total Sinyal: <b>{ov.get('count', 0)}</b> | Hit TP: <b>{ov.get('hit_tp', 0)}</b> | Kena SL: <b>{ov.get('hit_sl', 0)}</b>",
        f"• Win Rate Disiplin: <b>{se.safe_float(ov.get('win_rate_pct')):.1f}%</b> | Rata2 Peak: <b>{se.safe_float(ov.get('avg_peak_pct')):+.2f}%</b>",
        f"• Avg PnL Disiplin: <b>{se.safe_float(ov.get('avg_disc_pct')):+.2f}%</b> (Raw 09:00: <b>{se.safe_float(ov.get('avg_raw_pct')):+.2f}%</b>)",
        f"• Simulasi Rp 1 Jt/koin: <b>{fmt_signed_idr(ov.get('total_disc_idr'))}</b> (Raw: {fmt_signed_idr(ov.get('total_raw_idr'))})",
        f"• 🏆 Best Pick: {best_txt}",
        f"• 🛑 Worst Pick: {worst_txt}",
        f"🌐 Dashboard Web: {site_url}{sheet_line}",
    ])

    blocks: List[str] = ["\n".join(header_lines)]

    cat_lines = ["━━━━━━━━━━━━━━━━━━━━\n📊 <b>PERFORMA PER KATEGORI:</b>"]
    for c in (wk.get("by_category") or []):
        cat_lines.append(
            f"• <b>{_esc(c.get('label'))}</b> ({c.get('count', 0)} sinyal): "
            f"WR <b>{se.safe_float(c.get('win_rate_pct')):.1f}%</b> | "
            f"Disiplin <b>{se.safe_float(c.get('avg_disc_pct')):+.2f}%</b> | "
            f"Peak {se.safe_float(c.get('avg_peak_pct')):+.1f}% | TP/SL {c.get('hit_tp', 0)}/{c.get('hit_sl', 0)}"
        )
    blocks.append("\n".join(cat_lines))

    pat_rows = wk.get("by_pattern") or []
    if pat_rows:
        pat_lines = ["━━━━━━━━━━━━━━━━━━━━\n📐 <b>PERFORMA PER POLA:</b>"]
        for p in pat_rows:
            pat_lines.append(
                f"• <b>{_esc(p.get('pattern'))}</b> ({p.get('count', 0)} sinyal): "
                f"WR <b>{se.safe_float(p.get('win_rate_pct')):.1f}%</b> | "
                f"Disiplin <b>{se.safe_float(p.get('avg_disc_pct')):+.2f}%</b> | "
                f"Peak {se.safe_float(p.get('avg_peak_pct')):+.1f}%"
            )
        blocks.append("\n".join(pat_lines))

    day_rows = wk.get("by_day") or []
    if day_rows:
        day_lines = ["━━━━━━━━━━━━━━━━━━━━\n🗓️ <b>RINCIAN HARIAN:</b>"]
        for d in day_rows[:7]:
            day_lines.append(
                f"• <b>{_esc(d.get('date'))}</b>: {d.get('count', 0)} sinyal | "
                f"WR {se.safe_float(d.get('win_rate_pct')):.0f}% | "
                f"Disiplin <b>{se.safe_float(d.get('avg_disc_pct')):+.2f}%</b> | "
                f"Peak {se.safe_float(d.get('avg_peak_pct')):+.1f}% (TP {d.get('hit_tp', 0)} / SL {d.get('hit_sl', 0)})"
            )
        blocks.append("\n".join(day_lines))

    blocks.append(
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🚀 <b>TRACKER MULTIBAGGER (7 HARI):</b> {tr_wk.get('count', 0)} koin | "
        f"Hit TP1+: <b>{tr_wk.get('hit_tp1_plus', 0)}</b> (TP3: {tr_wk.get('hit_tp3', 0)}) | "
        f"Hit SL: {tr_wk.get('hit_sl', 0)} | Rata2 Peak: <b>{se.safe_float(tr_wk.get('avg_peak_pct')):+.1f}%</b> | "
        f"Top: <b>{_esc(tr_wk.get('best_symbol', '-'))}</b> ({se.safe_float(tr_wk.get('best_peak_pct')):+.1f}%)"
    )
    return _chunk_html_messages(blocks)
