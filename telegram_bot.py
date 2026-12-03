"""
AlphaToken Telegram Notification & Dossier Formatter (Pure Python Stdlib)
- Sends 15:00 WIB GMGN On-Chain + REKU recommendations in JIMMY-style A/B/C dossier format
- Sends 09:00 WIB overnight PnL + Hold/TP/SL verdict evaluation report
"""

import html
import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

import screener_engine as se

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SITE_URL = "https://studikarangsambung.github.io/alphatoken/"
MAX_TG_LEN = 3850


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
    return html.escape(str(val or ""), quote=False)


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
    return f"${v:.8f}".rstrip("0").rstrip(".")


def fmt_idr(val: Any) -> str:
    v = se.safe_float(val, 0.0)
    if v <= 0:
        return "Rp 0"
    if v >= 1000:
        return f"Rp {v:,.0f}".replace(",", ".")
    return f"Rp {v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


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

    headline = f"{idx}. <b>{sym} ({name})</b> — [{coin_type}] (Skor {int(coin.get('score') or 0)}/100)"
    lines = [
        headline,
        f"• <b>Jenis Koin:</b> {coin_type}",
        f"• <b>Jaringan:</b> {net_lbl}",
    ]
    if addr:
        lines.append(f"• <b>CA:</b> <code>{_esc(addr)}</code>")

    lines.append(
        f"• <b>Harga Live:</b> {fmt_usd(p_usd)} | {fmt_idr(p_idr)} "
        f"(1J: {ch1h:+.2f}% | 24J: {ch24:+.2f}%)"
    )
    if track == "onchain_alpha":
        lines.append(
            f"• <b>Market Cap:</b> {fmt_compact_usd(mc)} ({fmt_mc_idr_miliar(mc, usdt_idr)}) "
            f"| <b>Likuiditas Pool:</b> {fmt_compact_usd(liq)}"
        )
    else:
        flt = se.safe_float(coin.get("float_pct"), 100.0)
        lines.append(
            f"• <b>Market Cap:</b> {fmt_compact_usd(mc)} ({fmt_mc_idr_miliar(mc, usdt_idr)}) "
            f"| <b>Float Beredar:</b> {flt:.1f}%"
        )

    lines.append(
        f"• <b>Volume 24 Jam:</b> {fmt_compact_usd(vol24)} | <b>Volume 1 Jam Terakhir:</b> {fmt_compact_usd(vol1h)}"
    )

    # A. Narasi Sosial (Twitter/X & Reddit)
    soc = social_info or {}
    bs = soc.get("buzz_stats") or {}
    x_cnt = se.safe_int(bs.get("twitter_24h"), se.safe_int(bs.get("twitter_total_7d"), 0))
    rd_cnt = se.safe_int(bs.get("reddit_24h"), se.safe_int(bs.get("reddit_total_7d"), 0))
    buzz_lbl = str(bs.get("buzz_status") or "RADAR AWAL")
    reddit_posts = soc.get("reddit") or []
    reddit_hint = ""
    if reddit_posts and isinstance(reddit_posts[0], dict):
        sub = reddit_posts[0].get("source") or reddit_posts[0].get("subreddit") or "Reddit"
        ttl = reddit_posts[0].get("title", "")[:90]
        reddit_hint = f"{_esc(sub)} menyorot: \"{_esc(ttl)}\""
    else:
        reddit_hint = f"Pantauan struktur { _esc(lv.get('pattern', 'akumulasi 1H')) } & rasio Vol/MC {se.safe_float(coin.get('vol_mc_ratio'), 0):.2f}x."

    cats = coin.get("catalysts") or []
    cat_summary = _esc("; ".join(str(c) for c in cats[:2])) if cats else _esc(coin.get("narasi", ""))
    lines.extend([
        "",
        "<b>A. Pantauan Narasi Sosial (Twitter/X &amp; Reddit)</b>",
        f"• <b>X (Twitter):</b> {_esc(coin.get('narasi', ''))} — {cat_summary} (Buzz: {x_cnt} mention X, {_esc(buzz_lbl)}).",
        f"• <b>Reddit ({rd_cnt} thread 24J):</b> {reddit_hint}",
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
        fsrc = _esc(coin.get("forensic_source") or "GMGN / RugCheck Live Audit")
        rc_str = f" | RugCheck Score: {rc_sc} (LP Lock {lp_lock:.1f}%)" if rc_sc >= 0 else ""
        lines.extend([
            f"<b>B. Analisis Forensik On-Chain ({fsrc})</b>",
            f"• <b>Smart Money:</b> {smart} Smart Wallets + {renowned} Renowned Wallets.",
            f"• <b>Integritas Developer:</b> {dev_hold:.2f}% Dev Hold (status: {cc_txt}) | Honeypot: {se.safe_int(coin.get('is_honeypot'), 0)}.",
            f"• <b>Konsentrasi Top 10 Holder:</b> {top10:.1f}% ({holders:,} holders) | Rat Trader: {rat:.2f}% | CTO Flag: {cto}{rc_str}.",
        ])
    else:
        flt = se.safe_float(coin.get("float_pct"), 100.0)
        vmc = se.safe_float(coin.get("vol_mc_ratio"), 0.0)
        reku_txt = "Terdaftar di REKU IDR (Orderbook Langsung)" if coin.get("in_reku") else "Gate.io / Global Spot"
        lines.extend([
            "<b>B. Audit Tokenomics &amp; Likuiditas CEX</b>",
            f"• <b>Pasokan Beredar (Float):</b> {flt:.1f}% | <b>Rasio Vol/MC:</b> {vmc:.2f}x | <b>Akses:</b> {reku_txt}.",
            f"• <b>Pola Teknikal 1H:</b> {_esc(lv.get('pattern', '-'))} | Rasio Volume vs Rata-Rata: {se.safe_float(lv.get('vol_ratio'), 1):.2f}x.",
        ])

    # C. Setup Eksekusi Trading
    el_idr = idr_lv.get("entry_low") or se.safe_float(lv.get("entry_low")) * usdt_idr
    eh_idr = idr_lv.get("entry_high") or se.safe_float(lv.get("entry_high")) * usdt_idr
    sl_idr = idr_lv.get("sl") or se.safe_float(lv.get("sl")) * usdt_idr
    tp1_idr = idr_lv.get("tp1") or se.safe_float(lv.get("tp1")) * usdt_idr
    tp2_idr = idr_lv.get("tp2") or se.safe_float(lv.get("tp2")) * usdt_idr
    tp3_idr = idr_lv.get("tp3") or se.safe_float(lv.get("tp3")) * usdt_idr

    lines.extend([
        "",
        "<b>C. Setup Eksekusi Trading</b>",
        f"• <b>Kapan Entry:</b> {fmt_usd(lv.get('entry_low'))} – {fmt_usd(lv.get('entry_high'))} ({fmt_idr(el_idr)} – {fmt_idr(eh_idr)})",
        f"  <i>Waktu: {_esc(lv.get('waktu_entry_wib', '19:30–22:00 WIB'))}</i>",
        f"• <b>Stop Loss (SL):</b> {fmt_usd(lv.get('sl'))} ({fmt_idr(sl_idr)}) — Risiko: ~{se.safe_float(lv.get('risk_pct'), 0):.1f}%",
        f"• <b>TP 1 (40% posisi):</b> {fmt_usd(lv.get('tp1'))} ({fmt_idr(tp1_idr)}) | R:R = 1 : {se.safe_float(lv.get('rr1'), 1.6):.1f}",
        f"• <b>TP 2 (40% posisi):</b> {fmt_usd(lv.get('tp2'))} ({fmt_idr(tp2_idr)}) | R:R = 1 : {se.safe_float(lv.get('rr2'), 3.2):.1f}",
        f"• <b>TP 3 (20% moonbag):</b> {fmt_usd(lv.get('tp3'))} ({fmt_idr(tp3_idr)}) | R:R = 1 : {se.safe_float(lv.get('rr3'), 5.2):.1f}",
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
    for idx, t in enumerate((mb_tracker.get("tracked") or [])[:6], start=1):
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
) -> List[str]:
    """Build 15:00 WIB Telegram broadcast covering GMGN On-Chain, REKU & Multibagger."""
    usdt_idr = se.safe_float(screen_payload.get("usdt_idr"), 18450.0)
    gen_wib = _esc(screen_payload.get("generated_at_wib") or se.now_wib().strftime("%Y-%m-%d %H:%M WIB"))
    pulse = screen_payload.get("market_pulse") or {}
    btc = pulse.get("BTC") or {}
    eth = pulse.get("ETH") or {}
    sol = pulse.get("SOL") or {}

    header = "\n".join([
        "🚀 <b>ALPHATOKEN — SCREENING KOIN 15:00 WIB (GMGN ON-CHAIN &amp; REKU)</b>",
        f"🕒 Update: {gen_wib} | Kurs USDT/IDR: {fmt_idr(usdt_idr)}",
        f"📊 Pulse: BTC {fmt_usd(btc.get('price_usd'))} ({se.safe_float(btc.get('chg_24h')):+.1f}%) | "
        f"ETH {fmt_usd(eth.get('price_usd'))} ({se.safe_float(eth.get('chg_24h')):+.1f}%) | "
        f"SOL {fmt_usd(sol.get('price_usd'))} ({se.safe_float(sol.get('chg_24h')):+.1f}%)",
        f"🌐 Dashboard Live &amp; Chart Interaktif: {site_url}",
    ])

    soc_map = social_bundle or {}
    blocks: List[str] = [header]

    onchain_list = screen_payload.get("onchain_alpha") or []
    if onchain_list:
        blocks.append("━━━━━━━━━━━━━━━━━━━━\n🧬 <b>KATEGORI 1: KOIN ON-CHAIN (GMGN / SOLANA &amp; BASE)</b>")
        for idx, coin in enumerate(onchain_list[:3], start=1):
            soc_item = soc_map.get(str(coin.get("symbol") or "")) or soc_map.get(str(coin.get("id") or ""))
            blocks.append(format_coin_dossier_html(coin, idx, soc_item, usdt_idr))

    reku_list = screen_payload.get("reku_overnight") or []
    if reku_list:
        blocks.append("━━━━━━━━━━━━━━━━━━━━\n🇮🇩 <b>KATEGORI 2: REKU PRIBADI (RUPIAH SPOT)</b>")
        for idx, coin in enumerate(reku_list[:3], start=1):
            soc_item = soc_map.get(str(coin.get("symbol") or "")) or soc_map.get(str(coin.get("id") or ""))
            blocks.append(format_coin_dossier_html(coin, idx, soc_item, usdt_idr))

    multi_list = screen_payload.get("multibagger_blueprint") or []
    if multi_list:
        blocks.append("━━━━━━━━━━━━━━━━━━━━\n💎 <b>KATEGORI 3: MULTIBAGGER 10x–30x (HIGH-FLOAT)</b>")
        for idx, coin in enumerate(multi_list[:2], start=1):
            soc_item = soc_map.get(str(coin.get("symbol") or "")) or soc_map.get(str(coin.get("id") or ""))
            blocks.append(format_coin_dossier_html(coin, idx, soc_item, usdt_idr))

    mb_block = format_multibagger_tracker_summary(mb_tracker)
    if mb_block:
        blocks.append(mb_block)

    blocks.append("⚠️ <i>Disclaimer: Sinyal berbasis data kuantitatif &amp; on-chain live. Disiplin gunakan Stop Loss otomatis sesuai profil risiko.</i>")
    return _chunk_html_messages(blocks)


def build_0900_telegram_report(
    ledger_payload: Dict[str, Any],
    site_url: str = DEFAULT_SITE_URL,
    mb_tracker: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Build 09:00 WIB overnight PnL & Hold/Take-Profit/Cut-Loss evaluation broadcast."""
    summary = ledger_payload.get("summary") or {}
    signals = ledger_payload.get("signals") or []
    updated_wib = _esc(ledger_payload.get("updated_at_wib") or se.now_wib().strftime("%Y-%m-%d %H:%M WIB"))

    best = summary.get("best_pick") or {}
    best_txt = f"{_esc(best.get('symbol', '-'))} (Peak {se.safe_float(best.get('peak_pnl_pct')):+.1f}%)" if best else "-"
    tot_sim = se.safe_float(summary.get("total_sim_profit_idr"), 0.0)
    tot_disc = se.safe_float(summary.get("total_disciplined_profit_idr"), 0.0)

    header = "\n".join([
        "📊 <b>ALPHATOKEN — EVALUASI HASIL BESOK JAM 09:00 WIB</b>",
        f"🕒 Waktu Audit: {updated_wib}",
        f"• Total Sinyal Terlacak: <b>{summary.get('total_signals', 0)}</b> (Evaluasi 09:00: {summary.get('evaluated_0900_count', 0)}, Aktif: {summary.get('active_tracking_count', 0)})",
        f"• Win Rate: <b>{se.safe_float(summary.get('win_rate_pct')):.1f}%</b> | Rata-Rata PnL 09:00: <b>{se.safe_float(summary.get('avg_pnl_pct')):+.2f}%</b>",
        f"• PnL Disiplin (TP1/TP2/SL): <b>{se.safe_float(summary.get('avg_disciplined_pnl_pct')):+.2f}%</b> | Puncak Terbaik: {best_txt}",
        f"• Simulasi Modal Rp 1 Jt/koin: <b>{fmt_idr(tot_sim)}</b> (Disiplin: <b>{fmt_idr(tot_disc)}</b>)",
        f"🌐 Ledger Lengkap: {site_url}",
    ])

    blocks: List[str] = [header]

    # Prioritize latest cohort / on-chain + REKU rows (up to 15 rows)
    sorted_sigs = sorted(
        signals,
        key=lambda s: (str(s.get("cohort_date", "")), 1 if s.get("track") == "onchain_alpha" else 0, se.safe_float(s.get("peak_pnl_pct"), 0.0)),
        reverse=True,
    )

    row_lines: List[str] = ["━━━━━━━━━━━━━━━━━━━━\n<b>RINGKASAN HASIL &amp; KEPUTUSAN HOLD 09:00 WIB:</b>"]
    for idx, s in enumerate(sorted_sigs[:14], start=1):
        sym = _esc(s.get("symbol", ""))
        ctype = _esc(s.get("coin_type") or se.classify_coin_type(sym, str(s.get("name") or ""), str(s.get("track") or ""), str(s.get("chain") or "")))
        track_lbl = "GMGN On-Chain" if s.get("track") == "onchain_alpha" else ("REKU IDR" if s.get("track") == "reku_overnight" else "Multibagger")
        pnl = se.safe_float(s.get("pnl_0900_pct"), 0.0)
        peak = se.safe_float(s.get("peak_pnl_pct"), 0.0)
        ref_p = se.safe_float(s.get("signal_price_usd"), 0.0)
        eval_p = se.safe_float(s.get("eval_price_usd"), ref_p)
        hit = _esc(s.get("hit_status", "-"))
        verdict = _esc(s.get("verdict", "-"))
        reason = _esc(s.get("verdict_reason", ""))
        cohort = _esc(s.get("cohort_date", ""))

        row_lines.append(
            f"\n{idx}. <b>{sym}</b> [{ctype}] • {track_lbl} ({cohort})\n"
            f"• Harga Sinyal: {fmt_usd(ref_p)} → Jam 09:00: {fmt_usd(eval_p)} (<b>{pnl:+.2f}%</b> | Peak: <b>{peak:+.2f}%</b>)\n"
            f"• Status Target: {hit}\n"
            f"• Keputusan: <b>{verdict}</b> — <i>{reason}</i>"
        )

    blocks.extend(row_lines)
    mb_block = format_multibagger_tracker_summary(mb_tracker)
    if mb_block:
        blocks.append(mb_block)
    return _chunk_html_messages(blocks)
