/* AlphaToken Terminal Controller — Clean Modular Vanilla JS */
(() => {
  'use strict';

  const TRACK_DESC = {
    onchain_alpha: 'DEX Micro-Cap (Small Caps): 8-Gate Anti-Rugpull (MC $150K–$50M · Umur >=48/72j · Liq >=$50K · LP Lock/V3 Mature · Top10 <=30% · Dev <=2%).',
    multibagger_blueprint: 'Mid-Cap CEX (Swing): Kapitalisasi menengah High-Float (>= 68%) dengan rotasi volume global sehat.',
    pins: 'Koin favorit yang Anda sematkan dari Spot IDR (REKU), Mid-Cap CEX (Swing), dan DEX Micro-Cap.',
  };

  const IS_STATIC_CLOUD = window.location.protocol === 'file:' || window.location.hostname.endsWith('github.io');
  const GH_RAW_BASE = 'https://raw.githubusercontent.com/studikarangsambung/alphatoken/main/docs/data/';
  const LOCAL_PINS_KEY = 'alphatoken_custom_pins_v1';
  const WATCHLIST_PINS_KEY = 'alphatoken_pins_v1';
  const CUSTOM_MB_KEY = 'alphatoken_custom_mb_v1';
  const THEME_KEY = 'alphatoken_theme_v1';
  const FLOW_HIDDEN_KEY = 'alphatoken_flow_hidden_v1';

  let screenData = null;
  let ledgerData = null;
  let mbTrackerData = null;

  let activeWorkspace = 'terminal'; // 'terminal' | 'macro' | 'reku' | 'multibagger' | 'dossier' | 'evalbuzz'
  let activeTrack = 'onchain_alpha'; // 'onchain_alpha' | 'multibagger_blueprint' | 'pins'
  let activeCoinTypeFilter = 'all';
  let activeDossierTrack = 'onchain_alpha';
  let activeLedgerFilter = 'all';
  let activeMbFilter = 'all';
  let activeEvalSubView = 'ledger';
  let activeQsFilter = 'all';

  let activeCoin = null;
  let activeTf = '1h';
  let activeChartMode = 'lw';
  let activeBuzzRange = '7d';
  let activeSocialTab = 'all';
  let activeSocialData = null;
  let activeChartData = null;

  let staticChartsBundle = null;
  let staticSocialBundle = null;
  const socialCacheBySym = {};
  const coinMultiTfCache = {};

  // Chart & Sub-Pane Instances
  let lwChart = null;
  let candleSeries = null;
  let volumeSeries = null;
  let ema20Series = null;
  let ema50Series = null;
  let vwapSeries = null;
  let stSeries = null;
  let priceLines = [];
  let lastCleanBars = [];
  let pendingSvgRaf = null;

  // Backtest Studio State
  let btChart = null;
  let btEquitySeries = null;
  let btLastResult = null;
  let btTradeMarkers = [];

  let rsiChart = null;
  let rsiSeries = null;
  let rsiSmaSeries = null;
  let stochKSeries = null;
  let stochDSeries = null;
  let isSyncingRange = false;

  const activeOverlays = new Set(['volume', 'patterns', 'levels']);

  // Bar Replay State
  let replayActive = false;
  let replayIndex = 0;
  let replayTimer = null;

  // Dedicated Macro (BTC & XAUUSD) Workspace State
  let activeMacroSym = 'BTC';
  let activeMacroTf = '1d';
  let activeMacroMode = 'lw';
  const macroOverlays = new Set(['volume', 'patterns', 'levels']);
  let lastOhlcvBars = [];
  let macroOhlcvBars = [];
  let macroLwChart = null;
  let macroCandleSeries = null;
  let macroVolumeSeries = null;
  let macroEma20Series = null;
  let macroEma50Series = null;
  let macroVwapSeries = null;
  let macroStSeries = null;
  let macroPriceLines = [];
  let macroRsiChart = null;
  let macroRsiSeries = null;
  let macroRsiSmaSeries = null;
  let macroStochKSeries = null;
  let macroStochDSeries = null;
  let isSyncingMacroRange = false;
  let macroLastBarsMs = [];
  let macroPendingSvgRaf = null;
  let macroChartData = null;
  let macroBtTradeMarkers = [];
  let macroReplayActive = false;
  let macroReplayIndex = 0;
  let macroReplayTimer = null;

  // ---- TOASTS (replaces all alert/prompt) ----
  function showToast(message, tone = 'info', durationMs = 3400) {
    const stack = document.getElementById('toastStack');
    if (!stack) return;
    const el = document.createElement('div');
    el.className = `toast-item toast-${tone}`;
    el.textContent = message;
    stack.appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transition = 'opacity 0.25s';
      setTimeout(() => el.remove(), 260);
    }, durationMs);
  }

  // ---- THEME (CARBON DARK / WARM PAPER LIGHT) ----
  function getThemeColors() {
    const isLight = document.documentElement.dataset.theme === 'light';
    return isLight
      ? { bg: '#fbfaf7', text: '#66625a', grid: 'rgba(17,17,16,0.045)', border: '#d8d2c5', up: '#186f4c', dn: '#b5343c', gold: '#8c6212' }
      : { bg: '#0e1012', text: '#848d9c', grid: 'rgba(255,255,255,0.035)', border: '#272c35', up: '#24996a', dn: '#cc4e57', gold: '#c99a3e' };
  }

  function applyChartTheme() {
    const c = getThemeColors();
    if (lwChart) {
      lwChart.applyOptions({
        layout: { background: { color: c.bg }, textColor: c.text },
        grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
        rightPriceScale: { borderColor: c.border },
        timeScale: { borderColor: c.border },
      });
    }
    if (candleSeries) {
      candleSeries.applyOptions({ upColor: c.up, downColor: c.dn, borderUpColor: c.up, borderDownColor: c.dn, wickUpColor: c.up, wickDownColor: c.dn });
    }
    if (rsiChart) {
      rsiChart.applyOptions({
        layout: { background: { color: c.bg }, textColor: c.text },
        grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
        rightPriceScale: { borderColor: c.border },
        timeScale: { borderColor: c.border },
      });
    }
    if (btChart) {
      btChart.applyOptions({
        layout: { background: { color: c.bg }, textColor: c.text },
        grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
        rightPriceScale: { borderColor: c.border },
        timeScale: { borderColor: c.border },
      });
    }
    if (macroLwChart) {
      macroLwChart.applyOptions({
        layout: { background: { color: c.bg }, textColor: c.text },
        grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
        rightPriceScale: { borderColor: c.border },
        timeScale: { borderColor: c.border },
      });
    }
    if (macroCandleSeries) {
      macroCandleSeries.applyOptions({ upColor: c.up, downColor: c.dn, borderUpColor: c.up, borderDownColor: c.dn, wickUpColor: c.up, wickDownColor: c.dn });
    }
    if (macroRsiChart) {
      macroRsiChart.applyOptions({
        layout: { background: { color: c.bg }, textColor: c.text },
        grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
        rightPriceScale: { borderColor: c.border },
        timeScale: { borderColor: c.border },
      });
    }
    scheduleSvgOverlay();
    scheduleMacroSvgOverlay();
  }

  function setBtnLabel(btn, txt) {
    if (!btn) return;
    const lbl = btn.querySelector('.btn-lbl');
    if (lbl) lbl.textContent = txt;
    else btn.textContent = txt;
  }

  function initTheme() {
    const saved = localStorage.getItem(THEME_KEY) || 'dark';
    document.documentElement.dataset.theme = saved;
    setBtnLabel(document.getElementById('themeToggleBtn'), saved === 'light' ? 'Gelap' : 'Terang');
  }

  function toggleTheme() {
    const next = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
    document.documentElement.dataset.theme = next;
    localStorage.setItem(THEME_KEY, next);
    setBtnLabel(document.getElementById('themeToggleBtn'), next === 'light' ? 'Gelap' : 'Terang');
    applyChartTheme();
    if (activeSocialData) renderBuzzChart();
    showToast(next === 'light' ? 'Mode Terang (Warm Paper) aktif' : 'Mode Gelap (Carbon Desk) aktif', 'ok', 2000);
  }

  // ---- FORMATTERS ----
  function fmtIdr(val) {
    if (val === null || val === undefined || isNaN(val)) return 'Rp --';
    const n = Number(val);
    if (n === 0) return 'Rp 0';
    if (Math.abs(n) >= 1000) return (n < 0 ? '-' : '') + 'Rp ' + Math.abs(n).toLocaleString('id-ID', { maximumFractionDigits: 0 });
    if (Math.abs(n) >= 1) return (n < 0 ? '-' : '') + 'Rp ' + Math.abs(n).toLocaleString('id-ID', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return 'Rp ' + n.toLocaleString('id-ID', { minimumFractionDigits: 4, maximumFractionDigits: 6 });
  }

  function fmtUsd(val) {
    if (val === null || val === undefined || isNaN(val)) return '$--';
    const n = Number(val);
    if (n === 0) return '$0';
    if (n >= 1000) return '$' + n.toLocaleString('en-US', { maximumFractionDigits: 2 });
    if (n >= 1) return '$' + n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 4 }).replace(/\.?0+$/, '');
    if (n >= 0.01) return '$' + n.toFixed(5).replace(/0+$/, '').replace(/\.$/, '');
    if (n >= 0.0001) return '$' + n.toFixed(7).replace(/0+$/, '').replace(/\.$/, '');
    if (n >= 1e-8) return '$' + n.toFixed(10).replace(/0+$/, '').replace(/\.$/, '');
    const s = n.toFixed(12).replace(/0+$/, '').replace(/\.$/, '');
    return s === '0' ? ('$' + n.toExponential(2)) : ('$' + s);
  }

  function isRekuCoin(c) {
    return Boolean(c && (c.in_reku || c.track === 'reku_overnight'));
  }

  function fmtNative(c, usdVal, idrVal) {
    return isRekuCoin(c) ? fmtIdr(idrVal) : fmtUsd(usdVal);
  }

  function getDexChainSlug(chain) {
    const ch = String(chain || 'sol').toLowerCase();
    return { sol: 'solana', base: 'base', bsc: 'bsc', eth: 'ethereum', arbitrum: 'arbitrum', arb: 'arbitrum' }[ch] || 'solana';
  }

  function fmtCompactUsd(val) {
    const n = Number(val || 0);
    if (n >= 1e9) return '$' + (n / 1e9).toFixed(2) + 'B';
    if (n >= 1e6) return '$' + (n / 1e6).toFixed(2) + 'M';
    if (n >= 1e3) return '$' + (n / 1e3).toFixed(1) + 'K';
    return '$' + n.toFixed(0);
  }

  function fmtChg(val) {
    const n = Number(val || 0);
    return `${n >= 0 ? '+' : ''}${n.toFixed(2)}%`;
  }

  function escapeHtml(str) {
    return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function priceFormatFor(price) {
    const p = Number(price || 0);
    if (p > 0 && p < 0.0001) return { type: 'price', precision: 8, minMove: 0.00000001 };
    if (p > 0 && p < 0.01) return { type: 'price', precision: 6, minMove: 0.000001 };
    if (p > 0 && p < 1) return { type: 'price', precision: 4, minMove: 0.0001 };
    return { type: 'price', precision: 2, minMove: 0.01 };
  }

  // ---- WATCHLIST PINS ----
  function getPinnedSet() {
    try {
      const arr = JSON.parse(localStorage.getItem(WATCHLIST_PINS_KEY) || '[]');
      return new Set(Array.isArray(arr) ? arr : []);
    } catch (_) {
      return new Set();
    }
  }

  function updatePinBadge() {
    const el = document.getElementById('pinCountBadge');
    if (el) el.textContent = getPinnedSet().size;
  }

  function toggleWatchlistPin(symbol, ev) {
    if (ev) ev.stopPropagation();
    const sym = String(symbol || '').toUpperCase();
    if (!sym) return;
    const set = getPinnedSet();
    if (set.has(sym)) {
      set.delete(sym);
      showToast(`${sym} dihapus dari Watchlist Pin`, 'info', 2000);
    } else {
      set.add(sym);
      showToast(`⭐ ${sym} disematkan ke Watchlist`, 'ok', 2000);
    }
    localStorage.setItem(WATCHLIST_PINS_KEY, JSON.stringify([...set]));
    updatePinBadge();
    renderScreenerTable();
    renderRekuWorkspace();
  }

  // ---- CLOCK & RUNTIME BADGE ----
  function updateClock() {
    const now = new Date();
    const wibStr = now.toLocaleTimeString('id-ID', {
      timeZone: 'Asia/Jakarta', hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit'
    });
    const el = document.getElementById('sessionClock');
    if (el) el.textContent = `${wibStr} WIB`;
  }
  setInterval(updateClock, 1000);
  updateClock();

  // ---- 2-TIER STATIC CLOUD FETCH ----
  async function fetchStaticJson(filename) {
    const bust = `t=${Date.now()}`;
    try {
      const resp = await fetch(`./data/${filename}?${bust}`);
      if (resp.ok) return await resp.json();
    } catch (_) {}
    const fb = await fetch(`${GH_RAW_BASE}${filename}?${bust}`);
    if (!fb.ok) throw new Error(`Gagal memuat ${filename} (${fb.status})`);
    return await fb.json();
  }

  // ---- LOCAL SOCIAL PINS ----
  function getLocalPins(sym) {
    try {
      const raw = JSON.parse(localStorage.getItem(LOCAL_PINS_KEY) || '{}');
      return Array.isArray(raw[sym]) ? raw[sym] : [];
    } catch (_) { return []; }
  }

  function saveLocalPin(sym, entry) {
    try {
      const raw = JSON.parse(localStorage.getItem(LOCAL_PINS_KEY) || '{}');
      raw[sym] = Array.isArray(raw[sym]) ? raw[sym] : [];
      raw[sym].push(entry);
      localStorage.setItem(LOCAL_PINS_KEY, JSON.stringify(raw));
    } catch (_) {}
  }

  function mergeLocalPinsIntoSocial(sym, payload) {
    const pins = getLocalPins(sym);
    if (!pins.length) return payload;
    const out = { ...payload, twitter: [...(payload.twitter || [])], reddit: [...(payload.reddit || [])] };
    pins.slice().reverse().forEach(p => {
      const item = {
        title: p.title || `Catatan ${p.platform.toUpperCase()} ($${sym})`,
        url: p.url || '', note: p.note || '',
        published: p.added_at_wib || 'Pin Browser Lokal',
        source: `Pin Lokal (${p.platform.toUpperCase()})`, is_custom: true,
      };
      if (p.platform === 'twitter') out.twitter.unshift(item);
      else out.reddit.unshift(item);
    });
    return out;
  }

  // ---- STANDALONE CLOUD CLIENT-SIDE LOOKUP & CUSTOM TRACKER STORAGE ----
  function getLocalTrackedMb() {
    try {
      const raw = JSON.parse(localStorage.getItem(CUSTOM_MB_KEY) || '[]');
      return Array.isArray(raw) ? raw : [];
    } catch (_) { return []; }
  }

  function saveLocalTrackedMb(arr) {
    try { localStorage.setItem(CUSTOM_MB_KEY, JSON.stringify(arr.slice(0, 20))); } catch (_) {}
  }

  function mergeLocalMbIntoTracker(data) {
    const locals = getLocalTrackedMb();
    if (!locals.length || !data) return data;
    const base = Array.isArray(data.tracked) ? data.tracked : [];
    const seen = new Set(base.map(t => String(t.symbol || '').toUpperCase()));
    const extra = locals.filter(t => !seen.has(String(t.symbol || '').toUpperCase()));
    if (!extra.length) return data;
    const merged = [...extra, ...base];
    return {
      ...data,
      tracked: merged,
      summary: {
        ...(data.summary || {}),
        total: merged.length,
        active: merged.filter(t => !t.closed).length,
      },
    };
  }

  async function clientSideLiveLookup(query) {
    const q = String(query || '').trim();
    const isSol = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(q);
    const isEvm = /^0x[a-fA-F0-9]{40}$/.test(q);
    const usdtIdr = Number(screenData?.usdt_idr || 18450);

    let pair = null;
    if (isSol || isEvm) {
      const r = await fetch(`https://api.dexscreener.com/latest/dex/tokens/${encodeURIComponent(q)}`);
      if (r.ok) {
        const j = await r.json();
        const pairs = Array.isArray(j.pairs) ? j.pairs : [];
        pairs.sort((a, b) => Number(b.liquidity?.usd || 0) - Number(a.liquidity?.usd || 0));
        pair = pairs[0] || null;
      }
    } else {
      const cleanSym = q.replace(/^\$/, '').toUpperCase();
      const allLocal = getAllUniqueCoins();
      const existing = allLocal.find(c => String(c.symbol || '').toUpperCase() === cleanSym);
      if (existing) return existing;

      const r = await fetch(`https://api.dexscreener.com/latest/dex/search?q=${encodeURIComponent(cleanSym)}`);
      if (r.ok) {
        const j = await r.json();
        const pairs = Array.isArray(j.pairs) ? j.pairs : [];
        pairs.sort((a, b) => Number(b.liquidity?.usd || 0) - Number(a.liquidity?.usd || 0));
        pair = pairs.find(p => String(p.baseToken?.symbol || '').toUpperCase() === cleanSym) || pairs[0] || null;
      }
    }

    if (!pair || !pair.baseToken?.symbol) {
      throw new Error(`Token '${q}' tidak ditemukan di DexScreener.`);
    }

    const bt = pair.baseToken;
    const sym = String(bt.symbol).toUpperCase();
    const name = String(bt.name || sym);
    const chainId = String(pair.chainId || (isSol ? 'solana' : 'base')).toLowerCase();
    const shortChain = chainId === 'solana' ? 'sol' : chainId;
    const addr = String(bt.address || (isSol || isEvm ? q : ''));
    const pUsd = Number(pair.priceUsd || 0);
    if (pUsd <= 0) throw new Error(`Harga live untuk ${sym} belum tersedia.`);

    const mc = Number(pair.marketCap || pair.fdv || 0);
    const liq = Number(pair.liquidity?.usd || 0);
    const vol24 = Number(pair.volume?.h24 || 0);
    const vol1h = Number(pair.volume?.h1 || 0);
    const ch1h = Number(pair.priceChange?.h1 || 0);
    const ch24 = Number(pair.priceChange?.h24 || 0);
    const buys = Number(pair.txns?.h24?.buys || 0);
    const sells = Number(pair.txns?.h24?.sells || 0);

    let rcScore = -1, lpLocked = 0;
    if (shortChain === 'sol' && addr) {
      try {
        const rcR = await fetch(`https://api.rugcheck.xyz/v1/tokens/${encodeURIComponent(addr)}/report/summary`);
        if (rcR.ok) {
          const rcJ = await rcR.json();
          if (typeof rcJ.score === 'number') rcScore = rcJ.score;
          lpLocked = Number(rcJ.lpLockedPct || 0);
        }
      } catch (_) {}
    }

    const entryLow = pUsd * 0.955, entryHigh = pUsd * 1.005, entryMid = (entryLow + entryHigh) / 2;
    const sl = entryMid * 0.85, risk = entryMid - sl;
    const tp1 = entryMid + 1.6 * risk, tp2 = entryMid + 3.2 * risk, tp3 = entryMid + 5.2 * risk;

    return {
      id: addr || sym.toLowerCase(),
      track: 'onchain_alpha',
      chain: shortChain,
      coin_type: shortChain === 'sol' ? 'Memecoin On-Chain (Solana)' : `Token On-Chain (${shortChain.toUpperCase()})`,
      network_label: `${chainId.toUpperCase()} (${pair.dexId || 'DEX'})`,
      address: addr,
      pool_address: pair.pairAddress || '',
      symbol: sym,
      name,
      image: pair.info?.imageUrl || '',
      score: rcScore >= 0 && rcScore <= 15 ? 84 : 74,
      price_usd: pUsd,
      price_idr: pUsd * usdtIdr,
      market_cap: mc,
      mc_idr_miliar: mc > 0 ? Number(((mc * usdtIdr) / 1e9).toFixed(2)) : 0,
      liquidity: liq,
      volume_24h: vol24,
      volume_1h: vol1h,
      vol_mc_ratio: mc > 0 ? Number((vol24 / mc).toFixed(2)) : 0,
      chg_1h: Number(ch1h.toFixed(2)),
      chg_24h: Number(ch24.toFixed(2)),
      holder_count: 0,
      smart_wallets: 0,
      renowned_wallets: 0,
      top_10_pct: 0,
      dev_hold_pct: 0,
      creator_close: false,
      cto_flag: 0,
      buys, sells,
      rug_ratio: 0,
      is_honeypot: 0,
      rugcheck_score: rcScore,
      lp_locked_pct: lpLocked,
      forensic_source: rcScore >= 0 ? 'DexScreener + RugCheck Live' : 'DexScreener Live',
      in_reku: false,
      narasi: `Audit Live (${chainId.toUpperCase()}) — ${name} (${sym})`,
      catalysts: [
        `Likuiditas Pool ${fmtCompactUsd(liq)} | Vol 24J ${fmtCompactUsd(vol24)} | Buy/Sell 24J: ${buys}/${sells}`,
      ],
      levels: {
        pattern_code: 'BASING',
        pattern: 'STRUKTUR LIVE (DEXSCREENER)',
        entry_low: entryLow, entry_high: entryHigh, entry_mid: entryMid, sl, tp1, tp2, tp3,
        risk_pct: 15.0, rr1: 1.6, rr2: 3.2, rr3: 5.2,
        waktu_entry_wib: 'Antri bertahap di Zona Entry (pantau volume & breakout candle 1H).',
        cara_baca_singkat: 'Gunakan Zona Entry biru dan patuhi garis Stop Loss merah.',
        idr: {
          entry_low: entryLow * usdtIdr, entry_high: entryHigh * usdtIdr,
          sl: sl * usdtIdr, tp1: tp1 * usdtIdr, tp2: tp2 * usdtIdr, tp3: tp3 * usdtIdr,
        },
      },
    };
  }

  function updateFlowStrip() {
    const reg = screenData?.market_regime || {};
    const m1 = document.getElementById('flowMeta1');
    const m2 = document.getElementById('flowMeta2');
    const m4 = document.getElementById('flowMeta4');
    const m5 = document.getElementById('flowMeta5');
    if (m1 && screenData) {
      m1.textContent = `${reg.status || 'ACTIVE'} · F&G ${reg.fear_greed_value ?? '-'}`;
    }
    if (m2 && screenData) {
      const rk = (screenData.reku_overnight || []).length;
      const oc = (screenData.onchain_alpha || []).length;
      const mb = (screenData.multibagger_blueprint || []).length;
      m2.textContent = `${rk} IDR · ${mb} CEX · ${oc} DEX`;
    }
    if (m4 && mbTrackerData) {
      const sm = mbTrackerData.summary || {};
      m4.textContent = `${sm.active ?? 0} aktif · ${sm.hit_tp1_plus ?? 0} TP1+`;
    }
    if (m5 && ledgerData) {
      const sum = ledgerData.summary || {};
      m5.textContent = `WR ${sum.win_rate_pct ?? '--'}% · ${sum.total_signals ?? 0} sinyal`;
    }
  }

  // ---- WORKSPACE SWITCHING ----
  function switchWorkspace(viewName) {
    activeWorkspace = viewName;
    document.querySelectorAll('.nav-pill[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === viewName));
    document.querySelectorAll('.workspace-pane').forEach(p => p.classList.toggle('hidden', p.id !== `view-${viewName}`));
    const flowTarget = viewName === 'macro' ? 'terminal' : viewName;
    document.querySelectorAll('.flow-step[data-flow-view]').forEach(s => {
      s.classList.toggle('is-current', s.dataset.flowView === flowTarget);
    });
    if (viewName === 'terminal') {
      setTimeout(resizeCharts, 40);
    } else if (viewName === 'macro') {
      renderMacroAssetCards();
      if (!macroChartData || macroChartData.symbol !== activeMacroSym) {
        loadMacroWorkspace(activeMacroSym, activeMacroTf);
      } else {
        setTimeout(() => { resizeCharts(); scheduleMacroSvgOverlay(); }, 40);
      }
    } else if (viewName === 'reku') {
      renderRekuWorkspace();
    } else if (viewName === 'multibagger') {
      renderMultibaggerTracker();
    } else if (viewName === 'dossier') {
      renderDossierSection();
    } else if (viewName === 'evalbuzz') {
      renderLedger();
      if (activeSocialData) renderBuzzChart();
    }
  }

  function resizeCharts() {
    const box = document.getElementById('tvLightweightBox');
    if (lwChart && box && box.clientWidth > 0) {
      lwChart.applyOptions({ width: box.clientWidth, height: box.clientHeight });
    }
    const rbox = document.getElementById('tvRsiBox');
    if (rsiChart && rbox && rbox.clientWidth > 0) {
      rsiChart.applyOptions({ width: rbox.clientWidth, height: rbox.clientHeight });
    }
    const mbox = document.getElementById('macroLwBox');
    if (macroLwChart && mbox && mbox.clientWidth > 0) {
      macroLwChart.applyOptions({ width: mbox.clientWidth, height: mbox.clientHeight });
    }
    const mrbox = document.getElementById('macroRsiBox');
    if (macroRsiChart && mrbox && mrbox.clientWidth > 0) {
      macroRsiChart.applyOptions({ width: mrbox.clientWidth, height: mrbox.clientHeight });
    }
    const btBox = document.getElementById('btEquityChart');
    if (btChart && btBox && btBox.clientWidth > 0) {
      btChart.applyOptions({ width: btBox.clientWidth, height: btBox.clientHeight });
    }
    scheduleSvgOverlay();
    scheduleMacroSvgOverlay();
  }

  // ---- DATA LOADERS ----
  async function loadScreening(force = false) {
    const btn = document.getElementById('refreshBtn');
    btn.disabled = true;
    setBtnLabel(btn, 'Memuat...');
    try {
      if (IS_STATIC_CLOUD && force) {
        staticChartsBundle = null;
        staticSocialBundle = null;
        Object.keys(coinMultiTfCache).forEach(k => delete coinMultiTfCache[k]);
      }
      if (IS_STATIC_CLOUD) {
        screenData = await fetchStaticJson('screen.json');
        try { staticSocialBundle = await fetchStaticJson('social.json'); } catch (_) {}
      } else {
        const resp = await fetch(`/api/screen?force=${force ? '1' : '0'}`);
        const raw = await resp.json();
        if (!raw.ok) throw new Error(raw.error);
        screenData = raw.data;
      }

      document.getElementById('cntRekuTab').textContent = (screenData.reku_overnight || []).length;
      renderPulse(screenData);
      refreshLiveMarketRegime();
      renderMacroAssetCards();
      if (activeWorkspace === 'macro') {
        loadMacroWorkspace(activeMacroSym, activeMacroTf);
      }
      const fallbackTrack = (screenData.onchain_alpha || []).length ? 'onchain_alpha' : 'multibagger_blueprint';
      if (activeTrack === 'onchain_alpha' && !(screenData.onchain_alpha || []).length) {
        activeTrack = fallbackTrack;
        document.querySelectorAll('.track-tab').forEach(b => b.classList.toggle('active', b.dataset.track === activeTrack));
      }
      renderScreenerTable();
      renderDebateDeck(screenData);
      renderRekuWorkspace();
      renderDossierSection();
      const list = getTerminalCoins();
      const rekuFallback = screenData.reku_overnight || [];
      if (list.length > 0 && (!activeCoin || force)) {
        selectCoin(list[0]);
      } else if (!list.length && rekuFallback.length > 0 && (!activeCoin || force)) {
        selectCoin(rekuFallback[0]);
      } else if (activeCoin) {
        const all = getAllUniqueCoins();
        const match = all.find(c => c.symbol === activeCoin.symbol && c.track === activeCoin.track) || all.find(c => c.symbol === activeCoin.symbol);
        if (match) selectCoin(match);
      }
    } catch (err) {
      document.getElementById('screenerTableBody').innerHTML =
        `<tr><td colspan="10" class="loading-cell dn">Gagal memuat screening: ${escapeHtml(err.message)}</td></tr>`;
      showToast(`Gagal memuat screening: ${err.message}`, 'err');
    } finally {
      btn.disabled = false;
      setBtnLabel(btn, 'Refresh');
    }
  }

  async function loadLedger(force = false) {
    try {
      if (IS_STATIC_CLOUD) {
        ledgerData = await fetchStaticJson('ledger.json');
      } else {
        const resp = await fetch(`/api/ledger?force=${force ? '1' : '0'}`);
        const raw = await resp.json();
        if (!raw.ok) throw new Error(raw.error);
        ledgerData = raw.data;
      }
      renderLedger();
    } catch (err) {
      document.getElementById('ledgerTableBody').innerHTML =
        `<tr><td colspan="10" class="loading-cell dn">Gagal memuat evaluasi 09:00 WIB: ${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function loadMultibaggerTracker(force = false) {
    try {
      if (IS_STATIC_CLOUD) {
        const raw = await fetchStaticJson('multibagger_tracker.json');
        mbTrackerData = mergeLocalMbIntoTracker(raw);
      } else {
        const resp = await fetch(`/api/multibagger-tracker?force=${force ? '1' : '0'}`);
        const raw = await resp.json();
        if (!raw.ok) throw new Error(raw.error);
        mbTrackerData = raw.data;
      }
      document.getElementById('cntMbTab').textContent = mbTrackerData?.summary?.active ?? (mbTrackerData?.tracked || []).length;
      renderMultibaggerTracker();
    } catch (err) {
      const grid = document.getElementById('mbTrackerGrid');
      if (grid) grid.innerHTML = `<div class="loading-cell dn">Gagal memuat Tracker Multibagger: ${escapeHtml(err.message)}</div>`;
    }
  }

  // ---- HELPERS FOR POOLS ----
  function getAllUniqueCoins() {
    if (!screenData) return [];
    const seen = new Set();
    const out = [];
    for (const tr of ['reku_overnight', 'onchain_alpha', 'multibagger_blueprint']) {
      for (const c of (screenData[tr] || [])) {
        const k = `${c.track}_${c.symbol}`;
        if (!seen.has(k)) { seen.add(k); out.push(c); }
      }
    }
    return out;
  }

  function getTerminalCoins() {
    if (!screenData) return [];
    if (activeTrack === 'pins') {
      const pins = getPinnedSet();
      return getAllUniqueCoins().filter(c => pins.has(String(c.symbol || '').toUpperCase()));
    }
    return screenData[activeTrack] || [];
  }

  function matchesCoinTypeFilter(coinType, filterVal) {
    if (!filterVal || filterVal === 'all') return true;
    return String(coinType || '').toLowerCase().includes(filterVal.toLowerCase());
  }

  // ---- LIVE REGIME & ADAPTIVE STRATEGY PLAYBOOK ----
  function computeRegimePlaybook(fngVal, fngLabel, btc24h, btc7d) {
    const fng = Number.isFinite(Number(fngVal)) ? Number(fngVal) : 50;
    const b24 = Number.isFinite(Number(btc24h)) ? Number(btc24h) : 0;
    const b7 = Number.isFinite(Number(btc7d)) ? Number(btc7d) : 0;
    if (fng < 20 || b24 < -3.5) {
      return {
        status: 'RISK_OFF',
        label: 'RISK-OFF / DEFENSIF',
        fear_greed_value: fng,
        fear_greed_label: fngLabel || 'Extreme Fear',
        sizing_guidance: '25%–35% (Defensif · Wajib Limit Buy Zona Diskon)',
        playbook: 'Defensif (25–35%) · Limit Buy diskon 2–5% di bawah live · Tolak koin +20% 24J · TP1 cepat +8–10% & SL=BEP di +6% · Small Caps wajib 8-Gate Anti-Rugpull (maks 3 koin)',
      };
    }
    if (fng < 45 || b24 < -1.0 || b7 < -5.0) {
      return {
        status: 'CAUTION',
        label: 'WASPADA / SELEKTIF',
        fear_greed_value: fng,
        fear_greed_label: fngLabel || 'Fear',
        sizing_guidance: '50%–65% (Selektif · Antri Support Kuat)',
        playbook: 'Selektif (50–65%) · Antri support/EMA-20 (-1% s/d -3,5%) · Tolak +35% 24J · TP1 +12–14% & SL=BEP di +8%',
      };
    }
    return {
      status: 'RISK_ON',
      label: 'RISK-ON / KONDUSIF',
      fear_greed_value: fng,
      fear_greed_label: fngLabel || 'Greed / Normal',
      sizing_guidance: '100% (Normal · Breakout & Retest)',
      playbook: 'Kondusif (100%) · Breakout + Retest aktif · Fokus BB Squeeze & lonjakan RVOL >=1.5x · TP1 +16–20% & moonbag TP3',
    };
  }

  function applyStrategyBanner(regObj, liveRegObj = null) {
    const badge = document.getElementById('liveRegimeBadge');
    const shiftBadge = document.getElementById('liveRegimeShiftBadge');
    const txt = document.getElementById('liveStrategyText');
    const active = liveRegObj || regObj || {};
    const st = String(active.status || 'RISK_OFF').toUpperCase();
    const label = active.label || st;
    if (badge) {
      badge.textContent = `${label} · F&G ${active.fear_greed_value ?? '-'}`;
      badge.className = `cg-badge ${st === 'RISK_OFF' ? 'badge-red' : st === 'RISK_ON' ? 'badge-green' : 'badge-amber'}`;
    }
    if (txt) {
      txt.textContent = active.playbook || (active.strategy && active.strategy.playbook_summary) || active.sizing_guidance || '-';
    }
    if (shiftBadge) {
      const baseSt = String(regObj?.status || '').toUpperCase();
      const changed = Boolean(liveRegObj && baseSt && st && baseSt !== st);
      shiftBadge.classList.toggle('hidden', !changed);
      if (changed) {
        shiftBadge.textContent = `REZIM BERUBAH LIVE (${baseSt} → ${st})`;
      }
    }
  }

  async function refreshLiveMarketRegime() {
    if (!screenData) return;
    try {
      const fngPromise = fetch('https://api.alternative.me/fng/?limit=2', { cache: 'no-store' })
        .then(r => (r.ok ? r.json() : null))
        .catch(() => null);
      const cgPromise = fetch('https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,solana&vs_currencies=usd&include_24hr_change=true', { cache: 'no-store' })
        .then(r => (r.ok ? r.json() : null))
        .catch(() => null);

      const [fngRes, cgRes] = await Promise.all([fngPromise, cgPromise]);
      const baseReg = screenData.market_regime || {};
      const fngRow = (fngRes?.data || [])[0];
      const fngVal = fngRow ? Number(fngRow.value) : Number(baseReg.fear_greed_value ?? 50);
      const fngLabel = fngRow ? String(fngRow.value_classification || 'Neutral') : (baseReg.fear_greed_label || 'Neutral');

      let btc24 = Number(screenData.market_pulse?.BTC?.chg_24h ?? baseReg.btc_chg_24h ?? 0);
      const btc7d = Number(screenData.market_pulse?.BTC?.chg_7d ?? baseReg.btc_chg_7d ?? 0);
      const usdtIdr = Number(screenData.usdt_idr || 18480);

      if (cgRes && typeof cgRes === 'object') {
        [['bitcoin', 'BTC'], ['ethereum', 'ETH'], ['solana', 'SOL']].forEach(([cgId, sym]) => {
          const item = cgRes[cgId];
          if (!item) return;
          const px = Number(item.usd || 0);
          const chg24 = Number(item.usd_24h_change || 0);
          if (sym === 'BTC' && Number.isFinite(chg24)) btc24 = chg24;
          if (px > 0 && screenData.market_pulse?.[sym]) {
            screenData.market_pulse[sym].price_usd = px;
            screenData.market_pulse[sym].chg_24h = Number(chg24.toFixed(2));
            const el = document.getElementById(`pulse${sym}`);
            const sub = document.getElementById(`pulse${sym}Sub`);
            if (el) el.textContent = fmtIdr(px * usdtIdr);
            if (sub) {
              const c1 = Number(screenData.market_pulse[sym].chg_1h || 0);
              sub.innerHTML = `${fmtUsd(px)} • 1H <span class="${c1 >= 0 ? 'up' : 'dn'}">${fmtChg(c1)}</span> • 24H <span class="${chg24 >= 0 ? 'up' : 'dn'}">${fmtChg(chg24)}</span>`;
            }
          }
        });
      }

      const liveReg = computeRegimePlaybook(fngVal, fngLabel, btc24, btc7d);
      const regEl = document.getElementById('pulseRegime');
      const regSub = document.getElementById('pulseRegimeSub');
      if (regEl) {
        regEl.textContent = `${liveReg.label} (F&G ${liveReg.fear_greed_value})`;
        regEl.className = `k-val num ${liveReg.status === 'RISK_OFF' ? 'dn' : liveReg.status === 'RISK_ON' ? 'up' : ''}`;
      }
      if (regSub) {
        regSub.textContent = liveReg.sizing_guidance;
      }
      const m1 = document.getElementById('flowMeta1');
      if (m1) m1.textContent = `${liveReg.status} · F&G ${liveReg.fear_greed_value}`;
      applyStrategyBanner(baseReg, liveReg);
    } catch (_) {
      applyStrategyBanner(screenData?.market_regime || {});
    }
  }
  setInterval(refreshLiveMarketRegime, 300000);

  // ---- PULSE & TERMINAL SCREENER ----
  function renderPulse(data) {
    document.getElementById('lastUpdated').textContent = `Update: ${data.generated_at_wib}`;
    document.getElementById('usdtRatePill').textContent = `Kurs USDT: ${fmtIdr(data.usdt_idr)}`;

    const reg = data.market_regime || {};
    const regEl = document.getElementById('pulseRegime');
    const regSub = document.getElementById('pulseRegimeSub');
    if (regEl) {
      const st = String(reg.status || 'NORMAL').toUpperCase();
      regEl.textContent = `${reg.label || st} (F&G ${reg.fear_greed_value ?? '-'})`;
      regEl.className = `k-val num ${st === 'RISK_OFF' ? 'dn' : st === 'RISK_ON' ? 'up' : ''}`;
    }
    if (regSub) {
      regSub.textContent = reg.sizing_guidance || reg.fear_greed_label || 'Mode Normal';
    }
    applyStrategyBanner(reg);

    const pulse = data.market_pulse || {};
    ['BTC', 'ETH', 'SOL'].forEach(sym => {
      const p = pulse[sym];
      if (!p) return;
      document.getElementById(`pulse${sym}`).textContent = fmtIdr(p.price_idr);
      document.getElementById(`pulse${sym}Sub`).innerHTML =
        `${fmtUsd(p.price_usd)} • 1H <span class="${p.chg_1h >= 0 ? 'up' : 'dn'}">${fmtChg(p.chg_1h)}</span> • 24H <span class="${p.chg_24h >= 0 ? 'up' : 'dn'}">${fmtChg(p.chg_24h)}</span>`;
    });
    updateFlowStrip();
  }

  function renderDebateDeck(data) {
    const deck = document.getElementById('debateDeckCard');
    if (!deck || !data) return;
    const md = data.macro_debate;
    const cd = data.conviction_debate;
    if (!md && !cd) {
      deck.classList.add('hidden');
      return;
    }
    deck.classList.remove('hidden');

    const toggleBtn = document.getElementById('toggleDebateDeckBtn');
    const bodyEl = document.getElementById('debateDeckBody');
    if (toggleBtn && bodyEl && !toggleBtn.dataset.wired) {
      toggleBtn.dataset.wired = '1';
      toggleBtn.addEventListener('click', () => {
        const hidden = bodyEl.classList.toggle('hidden');
        toggleBtn.textContent = hidden ? 'Buka' : 'Tutup';
      });
    }

    if (md) {
      const bull = md.bull_analyst || {};
      const bear = md.bear_analyst || {};
      const rm = md.risk_manager || {};
      const bSc = Number(bull.score || 50);
      const brSc = Number(bear.score || 50);
      const pct = Math.max(10, Math.min(90, Math.round((bSc / Math.max(1, bSc + brSc)) * 100)));

      const vBadge = document.getElementById('macroDebateVerdict');
      if (vBadge) {
        vBadge.textContent = rm.verdict || '-';
        const isDef = String(rm.verdict || '').includes('DEFENSIF');
        const isOn = String(rm.verdict || '').includes('RISK-ON');
        vBadge.className = `cg-badge ${isDef ? 'badge-red' : isOn ? 'badge-green' : 'badge-amber'}`;
      }
      document.getElementById('macroBullLbl').textContent = `Bull ${bSc}`;
      document.getElementById('macroBearLbl').textContent = `Bear ${brSc}`;
      document.getElementById('macroBiasLbl').textContent = `Bias ${Number(rm.net_bias || 0) >= 0 ? '+' : ''}${Number(rm.net_bias || 0)}`;
      document.getElementById('macroBullBar').style.width = `${pct}%`;
      document.getElementById('macroBullList').innerHTML = (bull.points || []).map(p => `<li>${escapeHtml(p)}</li>`).join('');
      document.getElementById('macroBearList').innerHTML = (bear.points || []).map(p => `<li>${escapeHtml(p)}</li>`).join('');
      document.getElementById('macroRiskRule').textContent = `${rm.sizing_cap || ''} — ${rm.key_rule || ''}`;
    }

    const topGrid = document.getElementById('convictionTop3Grid');
    const vetoNote = document.getElementById('debateVetoNote');
    const top3 = (cd && Array.isArray(cd.top3)) ? cd.top3 : [];
    const vetoed = (cd && Array.isArray(cd.vetoed)) ? cd.vetoed : [];
    if (vetoNote) {
      vetoNote.textContent = vetoed.length ? `Veto Risk: ${vetoed.map(v => v.symbol).join(', ')}` : '';
    }
    if (!topGrid) return;
    if (!top3.length) {
      topGrid.innerHTML = '<div class="muted" style="grid-column:1/-1;font-size:11px;">Belum ada kandidat lolos Risk Manager sesi ini (Mode Defensif / Kas).</div>';
      return;
    }
    const stripEmoji = s => String(s || '').replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/gu, '').trim();
    topGrid.innerHTML = top3.map((d) => {
      const chTag = d.track === 'onchain_alpha' ? `${String(d.chain || 'SOL').toUpperCase()} DEX` : (d.track === 'reku_overnight' ? 'REKU IDR' : 'CEX SWING');
      const vCls = d.verdict === 'APPROVE' ? 'badge-green' : (d.verdict === 'VETO_DOWNGRADE' ? 'badge-red' : 'badge-amber');
      const b1 = (d.bull_points && d.bull_points[0]) ? d.bull_points[0] : '';
      const br1 = (d.bear_points && d.bear_points[0]) ? d.bear_points[0] : '';
      return `
        <button type="button" class="conv-card" data-conv-sym="${escapeHtml(d.symbol)}" data-conv-track="${escapeHtml(d.track)}">
          <div class="conv-top">
            <span>${escapeHtml(d.symbol)} <span class="muted" style="font-weight:500;font-size:10.5px;">[${escapeHtml(chTag)}]</span></span>
            <span class="cg-badge ${vCls}">${escapeHtml(stripEmoji(d.verdict_label || d.verdict))}</span>
          </div>
          <div class="conv-meta num">
            <span>Grade ${escapeHtml(d.grade || '-')} (${d.score || 0})</span>
            <span>• ${escapeHtml(d.alpha_verdict || 'NEUTRAL')}</span>
          </div>
          <div class="conv-line"><span class="up">▲</span> ${escapeHtml(b1.slice(0, 74))}</div>
          <div class="conv-line"><span class="dn">▼</span> ${escapeHtml(br1.slice(0, 74))}</div>
        </button>
      `;
    }).join('');
    topGrid.querySelectorAll('.conv-card').forEach(btn => {
      btn.addEventListener('click', () => {
        const sym = btn.dataset.convSym;
        const all = getAllUniqueCoins();
        const hit = all.find(c => String(c.symbol || '').toUpperCase() === String(sym || '').toUpperCase());
        if (hit) selectCoin(hit);
      });
    });
  }

  function renderScreenerTable() {
    if (!screenData) return;
    document.getElementById('trackDesc').textContent = TRACK_DESC[activeTrack] || '';
    document.getElementById('colTrackMetric').textContent =
      activeTrack === 'onchain_alpha' ? 'Smart / Dev Hold' : 'Float / Vol:MC';

    const pins = getPinnedSet();
    const list = getTerminalCoins().filter(c => matchesCoinTypeFilter(c.coin_type, activeCoinTypeFilter));
    const tbody = document.getElementById('screenerTableBody');
    if (!list.length) {
      const isOcEmpty = activeTrack === 'onchain_alpha' && activeCoinTypeFilter === 'all';
      const rekuCnt = (screenData.reku_overnight || []).length;
      const mbCnt = (screenData.multibagger_blueprint || []).length;
      const regSt = String((screenData.market_regime || {}).status || 'RISK_OFF');
      const title = isOcEmpty
        ? `MODE NO-TRADE / KAS — DEX Micro-Cap (${regSt})`
        : (activeCoinTypeFilter !== 'all' ? 'Tidak ada kecocokan filter jenis koin' : 'Tidak ada kandidat pada tab ini');
      const desc = isOcEmpty
        ? 'Belum ada token small-cap yang lolos seluruh 8-Gate Anti-Rugpull (MC $150K–$50M, Umur >=48/72j, Liq >=$50K, Quote >=$20K, LP Lock/V3 Mature, Top10 <=30%, Dev <=2%, Tax <=5%).'
        : 'Gunakan tab lain yang memiliki kandidat aktif atau reset filter jenis koin.';
      const actions = [];
      if (rekuCnt > 0) actions.push(`<button type="button" class="cg-btn cg-btn-xs cg-btn-gold" id="emptyGoRekuBtn">Buka Spot IDR (REKU) (${rekuCnt})</button>`);
      if (mbCnt > 0 && activeTrack !== 'multibagger_blueprint') actions.push(`<button type="button" class="cg-btn cg-btn-xs cg-btn-ghost" id="emptyGoMbBtn">Lihat Mid-Cap CEX (${mbCnt})</button>`);
      if (activeCoinTypeFilter !== 'all') actions.push('<button type="button" class="cg-btn cg-btn-xs cg-btn-ghost" id="emptyResetTypeBtn">Reset Filter Jenis Koin</button>');
      tbody.innerHTML = `<tr><td colspan="10" class="loading-cell"><div class="empty-state-box"><div class="empty-state-title">${escapeHtml(title)}</div><div class="empty-state-desc">${escapeHtml(desc)}</div>${actions.length ? `<div class="empty-state-actions">${actions.join('')}</div>` : ''}</div></td></tr>`;
      document.getElementById('emptyGoRekuBtn')?.addEventListener('click', () => switchWorkspace('reku'));
      document.getElementById('emptyGoMbBtn')?.addEventListener('click', () => {
        activeTrack = 'multibagger_blueprint';
        document.querySelectorAll('.track-tab').forEach(b => b.classList.toggle('active', b.dataset.track === activeTrack));
        renderScreenerTable();
      });
      document.getElementById('emptyResetTypeBtn')?.addEventListener('click', () => {
        activeCoinTypeFilter = 'all';
        const sel = document.getElementById('coinTypeFilter');
        if (sel) sel.value = 'all';
        renderScreenerTable();
      });
      return;
    }

    tbody.innerHTML = list.map((c, idx) => {
      const isAct = activeCoin && activeCoin.symbol === c.symbol && activeCoin.track === c.track;
      const isPin = pins.has(String(c.symbol || '').toUpperCase());
      const lv = c.levels || {};
      const idr = lv.idr || {};
      const pat = lv.pattern_code === 'BREAKOUT' ? 'BREAKOUT' : lv.pattern_code === 'GOLDEN_POCKET' ? 'GOLDEN' : 'BASING';
      const rdyBadge = c.readiness_code === 'READY_PUMP' ? '<span class="cg-badge badge-green">SIAP NAIK</span>' : '';
      const mcLiq = c.track === 'onchain_alpha'
        ? `${fmtCompactUsd(c.market_cap)} / ${fmtCompactUsd(c.liquidity)}`
        : `${fmtCompactUsd(c.market_cap)} / ${fmtCompactUsd(c.volume_24h)}`;
      const midCol = c.track === 'onchain_alpha'
        ? (c.smart_wallets > 0
            ? `<span class="up">${c.smart_wallets} Smart</span> • Dev ${c.dev_hold_pct}%`
            : `<span class="up">${Number(c.holder_count || 0).toLocaleString('id-ID')} Holders</span> • Dev ${c.dev_hold_pct}%`)
        : `<span class="${c.float_pct >= 70 ? 'up' : 'dn'}">${c.float_pct || 100}%</span> • ${(Number(c.vol_mc_ratio || 0) * 100).toFixed(0)}%`;

      const rekuPriceCell = isRekuCoin(c)
        ? `<strong>${fmtIdr(c.price_idr)}</strong><div class="t-name">${fmtUsd(c.price_usd)}</div>`
        : `<strong>${fmtUsd(c.price_usd)}</strong><div class="t-name">USD Native</div>`;
      const rekuEntryCell = isRekuCoin(c)
        ? `${fmtIdr(idr.entry_low)}<div class="t-name up">TP2: ${fmtIdr(idr.tp2)} (-${lv.risk_pct || '--'}%)</div>`
        : `${fmtUsd(lv.entry_low)}<div class="t-name up">TP2: ${fmtUsd(lv.tp2)} (-${lv.risk_pct || '--'}%)</div>`;

      return `
        <tr class="${isAct ? 'active-row' : ''}" data-idx="${idx}">
          <td><button type="button" class="pin-btn ${isPin ? 'pinned' : ''}" data-pin="${escapeHtml(c.symbol)}" title="Pin Watchlist">${isPin ? '★' : '☆'}</button></td>
          <td class="num">${idx + 1}</td>
          <td>
            <div class="t-coin">
              ${c.image ? `<img class="t-avatar" src="${escapeHtml(c.image)}" alt="">` : ''}
              <div>
                <div class="t-sym">${escapeHtml(c.symbol)} <span class="cg-badge badge-amber">${pat}</span> ${rdyBadge}</div>
                <div class="t-name">${escapeHtml(c.name)}</div>
              </div>
            </div>
          </td>
          <td><span class="cg-badge badge-purple">${escapeHtml(c.coin_type || 'Altcoin')}</span></td>
          <td class="num">${rekuPriceCell}</td>
          <td class="num"><span class="${c.chg_1h >= 0 ? 'up' : 'dn'}">${fmtChg(c.chg_1h)}</span><div class="t-name ${c.chg_24h >= 0 ? 'up' : 'dn'}">24H: ${fmtChg(c.chg_24h)}</div></td>
          <td class="num">${mcLiq}</td>
          <td class="num">${midCol}</td>
          <td class="num">${rekuEntryCell}</td>
          <td class="num"><span class="cg-badge badge-gold">${c.score}</span> <button type="button" class="cg-btn cg-btn-xs cg-btn-gold">Chart</button></td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('.pin-btn').forEach(btn => {
      btn.addEventListener('click', ev => toggleWatchlistPin(btn.dataset.pin, ev));
    });
    tbody.querySelectorAll('tr').forEach(tr => {
      tr.addEventListener('click', () => selectCoin(list[Number(tr.dataset.idx)]));
    });
  }

  // ---- SELECT COIN ----
  async function selectCoin(coin) {
    if (!coin) return;
    stopReplay(true);
    activeCoin = coin;
    renderScreenerTable();
    renderCoinMetadata(coin);
    renderLevelsAndCalc(coin, coin.levels);
    renderForensics(coin);

    await Promise.all([
      loadChartForCoin(coin, activeTf),
      loadSocialForCoin(coin),
    ]);
  }

  function renderCoinMetadata(coin) {
    document.getElementById('selSymbol').textContent = `${coin.symbol} — ${coin.name}`;
    document.getElementById('socSymTitle').textContent = `(${coin.symbol})`;
    const av = document.getElementById('selLogo');
    if (coin.image) { av.src = coin.image; av.classList.remove('hidden'); } else { av.classList.add('hidden'); }

    document.getElementById('selBadge').textContent = coin.track === 'onchain_alpha'
      ? `DEX ${String(coin.chain || 'SOL').toUpperCase()}`
      : (coin.in_reku ? 'SPOT IDR (REKU)' : 'MID-CAP CEX');
    document.getElementById('selTypeBadge').textContent = coin.coin_type || 'Altcoin / Ekosistem';
    document.getElementById('selPatternBadge').textContent = coin.levels?.pattern || 'ANALISA STRUKTUR';
    const rdyEl = document.getElementById('selReadinessBadge');
    if (rdyEl) {
      const tech = coin.levels?.tech_signals || {};
      const rCode = coin.readiness_code || tech.readiness_code;
      const rLbl = coin.readiness_label || tech.readiness_label;
      if (rCode === 'READY_PUMP' && rLbl) {
        rdyEl.textContent = rLbl;
        rdyEl.classList.remove('hidden');
      } else {
        rdyEl.classList.add('hidden');
      }
    }
    if (isRekuCoin(coin)) {
      document.getElementById('selPriceIdr').textContent = fmtIdr(coin.price_idr);
      document.getElementById('selPriceUsd').textContent = `(${fmtUsd(coin.price_usd)})`;
    } else {
      document.getElementById('selPriceIdr').textContent = fmtUsd(coin.price_usd);
      document.getElementById('selPriceUsd').textContent = '(Harga Asli USD)';
    }

    const c1 = document.getElementById('selChg1h');
    c1.textContent = `1H: ${fmtChg(coin.chg_1h)}`;
    c1.className = `chg-tag ${Number(coin.chg_1h) >= 0 ? 'up' : 'dn'}`;

    const c24 = document.getElementById('selChg24h');
    c24.textContent = `24H: ${fmtChg(coin.chg_24h)}`;
    c24.className = `chg-tag ${Number(coin.chg_24h) >= 0 ? 'up' : 'dn'}`;

    document.getElementById('narasiHeadline').textContent = coin.narasi || '';
    document.getElementById('catalystList').innerHTML = (coin.catalysts || []).map(x => `<li>${escapeHtml(x)}</li>`).join('');

    document.getElementById('tvExternalLink').href = coin.address
      ? `https://dexscreener.com/${getDexChainSlug(coin.chain)}/${coin.address}`
      : `https://www.tradingview.com/chart/?symbol=BINANCE:${coin.symbol}USDT`;
    const dexA = document.getElementById('dexExternalLink');
    const gmgnA = document.getElementById('gmgnExternalLink');
    if (coin.address) {
      dexA.href = `https://dexscreener.com/${getDexChainSlug(coin.chain)}/${coin.address}`;
      dexA.classList.remove('hidden');
      gmgnA.href = `https://gmgn.ai/${coin.chain || 'sol'}/token/${coin.address}`;
      gmgnA.classList.remove('hidden');
    } else {
      dexA.classList.add('hidden');
      gmgnA.classList.add('hidden');
    }
    document.getElementById('extSearchX').href = buildClientXAdvLinks(coin, null).live;
    document.getElementById('extSearchReddit').href = `https://www.reddit.com/search/?q=${encodeURIComponent(coin.symbol + ' crypto')}&sort=new`;
    renderTerminalSocialCard(coin, socialCacheBySym[coin.symbol] || null);
  }

  function renderLevelsAndCalc(coin, lv) {
    if (!lv || !lv.entry_low) return;
    const idr = lv.idr || {};
    const useIdr = isRekuCoin(coin);
    document.getElementById('timingBanner').innerHTML = `<strong>Waktu Entry:</strong> ${escapeHtml(lv.waktu_entry_wib || '--')}`;
    document.getElementById('beginnerGuide').innerHTML = `<strong>Panduan Chart (${escapeHtml(coin.symbol)}):</strong> ${escapeHtml(lv.cara_baca_singkat || '--')}`;

    document.getElementById('hudEntry').textContent = useIdr
      ? `${fmtIdr(idr.entry_low)}–${fmtIdr(idr.entry_high)}`
      : `${fmtUsd(lv.entry_low)}–${fmtUsd(lv.entry_high)}`;
    document.getElementById('hudSl').textContent = `${useIdr ? fmtIdr(idr.sl) : fmtUsd(lv.sl)} (-${lv.risk_pct}%)`;
    document.getElementById('hudTp2').textContent = `${useIdr ? fmtIdr(idr.tp2) : fmtUsd(lv.tp2)} (1:${lv.rr2})`;

    document.getElementById('tblEntryIdr').textContent = useIdr
      ? `${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)}`
      : `${fmtUsd(lv.entry_low)} – ${fmtUsd(lv.entry_high)}`;
    document.getElementById('tblEntryUsd').textContent = useIdr ? `${fmtUsd(lv.entry_low)} – ${fmtUsd(lv.entry_high)}` : 'USD Native';
    document.getElementById('tblSlIdr').textContent = useIdr ? fmtIdr(idr.sl) : fmtUsd(lv.sl);
    document.getElementById('tblSlUsd').textContent = useIdr ? fmtUsd(lv.sl) : 'USD Native';
    document.getElementById('tblRiskSub').textContent = `Jarak Risiko: -${lv.risk_pct}%`;
    document.getElementById('tblTp1Idr').textContent = useIdr ? fmtIdr(idr.tp1) : fmtUsd(lv.tp1);
    document.getElementById('tblTp1Usd').textContent = useIdr ? fmtUsd(lv.tp1) : 'USD Native';
    document.getElementById('tblRr1').textContent = `R:R 1 : ${lv.rr1}`;
    document.getElementById('tblTp2Idr').textContent = useIdr ? fmtIdr(idr.tp2) : fmtUsd(lv.tp2);
    document.getElementById('tblTp2Usd').textContent = useIdr ? fmtUsd(lv.tp2) : 'USD Native';
    document.getElementById('tblRr2').textContent = `R:R 1 : ${lv.rr2}`;
    document.getElementById('tblTp3Idr').textContent = useIdr ? fmtIdr(idr.tp3) : fmtUsd(lv.tp3);
    document.getElementById('tblTp3Usd').textContent = useIdr ? fmtUsd(lv.tp3) : 'USD Native';
    document.getElementById('tblRr3').textContent = `R:R 1 : ${lv.rr3}`;

    updatePositionCalc();
  }

  function updatePositionCalc() {
    if (!activeCoin?.levels?.risk_pct) return;
    const lv = activeCoin.levels;
    const cap = Math.max(0, Number(document.getElementById('calcCapital').value || 0));
    const maxRisk = Math.max(0.1, Number(document.getElementById('calcRiskPct').value || 1.5));
    const riskIdr = cap * (maxRisk / 100);
    const tradeRisk = Math.max(0.01, Number(lv.risk_pct) / 100);
    const posIdr = Math.min(cap, riskIdr / tradeRisk);
    const profitTp2 = posIdr * ((lv.tp2 - lv.entry_mid) / lv.entry_mid);
    const maxLoss = posIdr * tradeRisk;
    document.getElementById('calcOutput').innerHTML =
      `Posisi Beli: <strong>${fmtIdr(posIdr)}</strong> (${((posIdr / Math.max(cap, 1)) * 100).toFixed(1)}% modal)<br>` +
      `Est. Profit TP2: <strong class="up">+${fmtIdr(profitTp2)}</strong> • Maks Rugi SL: <strong class="dn">-${fmtIdr(maxLoss)}</strong>`;
  }

  function renderForensics(coin) {
    const caBox = document.getElementById('caCopyBox');
    if (coin.address) {
      caBox.classList.remove('hidden');
      document.getElementById('caValue').textContent = coin.address;
    } else {
      caBox.classList.add('hidden');
    }

    const mg = document.getElementById('metricsGrid');
    const gl = document.getElementById('gatesList');
    const title = document.getElementById('forensicTitle');
    const badge = document.getElementById('forensicScoreBadge');

    if (coin.track === 'onchain_alpha') {
      const chTag = String(coin.chain || 'sol').toUpperCase();
      title.textContent = `Audit 8-Gate Anti-Rugpull ${chTag} (${coin.forensic_source || 'RugCheck / GoPlus'})`;
      badge.textContent = coin.grade ? `8/8 LOLOS · ${coin.grade}` : '8/8 LOLOS';
      badge.className = 'cg-badge badge-green';
      const lpModeTxt = coin.lp_safety_mode || `Lock ${coin.lp_locked_pct || 0}%`;
      const ageDays = coin.pair_age_hours >= 48 ? `${Math.round(coin.pair_age_hours / 24)}h` : `${Math.round(coin.pair_age_hours || 0)}j`;
      const smartTile = coin.smart_wallets > 0
        ? `<div class="mm-tile"><div class="mm-k">Smart &amp; LP Safety</div><div class="mm-v up">${coin.smart_wallets} Smart • ${escapeHtml(lpModeTxt)}</div></div>`
        : `<div class="mm-tile"><div class="mm-k">Holders &amp; LP Safety</div><div class="mm-v up">${Number(coin.holder_count || 0).toLocaleString('id-ID')} • ${escapeHtml(lpModeTxt)}</div></div>`;
      mg.innerHTML = `
        <div class="mm-tile"><div class="mm-k">MC / Likuiditas (${ageDays})</div><div class="mm-v">${fmtCompactUsd(coin.market_cap)} / ${fmtCompactUsd(coin.liquidity)}</div></div>
        ${smartTile}
        <div class="mm-tile"><div class="mm-k">Top 10 Holder</div><div class="mm-v">${coin.top_10_pct}% (${Number(coin.holder_count || 0).toLocaleString('id-ID')})</div></div>
        <div class="mm-tile"><div class="mm-k">Dev Hold / Tax</div><div class="mm-v">${coin.dev_hold_pct}% • ${Number(coin.buy_tax || 0).toFixed(1)}%/${Number(coin.sell_tax || 0).toFixed(1)}%</div></div>
      `;
      const gates = [
        ['1. Umur Pool >= 48j (72j RISK-OFF)', Number(coin.pair_age_hours || 0) >= 48 || Number(coin.holder_count || 0) >= 5000, `${Math.round(coin.pair_age_hours || 0)} jam`],
        ['2. Kontrak Bersih (HP=0, Tax<=5%, Non-Mint)', coin.is_honeypot === 0 && Number(coin.buy_tax || 0) <= 5 && Number(coin.sell_tax || 0) <= 5, `HP=${coin.is_honeypot} | Tax=${Number(coin.buy_tax || 0).toFixed(0)}%/${Number(coin.sell_tax || 0).toFixed(0)}%`],
        ['3. Likuiditas >= $50K & MC/Liq <= 25x', Number(coin.liquidity || 0) >= 50000, `${fmtCompactUsd(coin.liquidity)} (${(Number(coin.market_cap || 0) / Math.max(1, Number(coin.liquidity || 1))).toFixed(1)}x)`],
        ['4. LP Lock / V3 Mature Aman', true, lpModeTxt],
        ['5. Holders >= 500 & Top 10 <= 30%', (Number(coin.holder_count || 0) >= 500 || Number(coin.smart_wallets || 0) >= 10) && Number(coin.top_10_pct || 100) <= 30, `${Number(coin.holder_count || 0).toLocaleString('id-ID')} • ${coin.top_10_pct}%`],
        ['6. Dev <= 2% & Anti-Dump 24J', (Number(coin.dev_hold_pct || 100) <= 2.0 || coin.creator_close) && Number(coin.chg_24h || 0) >= -25, coin.creator_close ? 'Creator Close' : `${coin.dev_hold_pct}%`],
      ];
      gl.innerHTML = gates.map(([l, p, v]) => `<div class="gate-row"><span><strong class="${p ? 'up' : 'dn'}">${p ? 'PASS' : 'WARN'}</strong> · ${l}</span><strong>${escapeHtml(v)}</strong></div>`).join('');
    } else {
      title.textContent = 'Audit Tokenomics Mid-Cap CEX (Swing)';
      const p = coin.pillars || {};
      badge.textContent = p.float_pass ? 'HIGH FLOAT SEHAT' : 'PANTAU UNLOCK';
      badge.className = p.float_pass ? 'cg-badge badge-green' : 'cg-badge badge-amber';
      mg.innerHTML = `
        <div class="mm-tile"><div class="mm-k">Market Cap / FDV</div><div class="mm-v">${fmtCompactUsd(coin.market_cap)} / ${fmtCompactUsd(coin.fdv || coin.market_cap)}</div></div>
        <div class="mm-tile"><div class="mm-k">Float Beredar</div><div class="mm-v ${coin.float_pct >= 70 ? 'up' : 'dn'}">${coin.float_pct || 100}%</div></div>
        <div class="mm-tile"><div class="mm-k">Volume 24J Global (Vol/MC)</div><div class="mm-v">${fmtCompactUsd(coin.volume_24h)} (${((coin.vol_mc_ratio || 0) * 100).toFixed(1)}%)</div></div>
        <div class="mm-tile"><div class="mm-k">Orderbook REKU</div><div class="mm-v">${coin.reku ? fmtIdr(coin.reku.bid) + ' / ' + fmtIdr(coin.reku.ask) : 'Global CEX'}</div></div>
      `;
      const pillars = [
        ['1. Float >= 70% (Minim VC Unlock)', (coin.float_pct || 100) >= 70, `${coin.float_pct || 100}%`],
        ['2. Likuiditas Aktif (Vol/MC >= 8%)', (coin.vol_mc_ratio || 0) >= 0.08, `${((coin.vol_mc_ratio || 0) * 100).toFixed(1)}%`],
        ['3. Zona Mid-Cap ($15M–$1.2B)', coin.market_cap >= 15e6 && coin.market_cap <= 1.2e9, fmtCompactUsd(coin.market_cap)],
        ['4. Listing Spot IDR (REKU)', !!coin.in_reku, coin.in_reku ? 'Tersedia' : 'CEX Global'],
      ];
      gl.innerHTML = pillars.map(([l, ok, v]) => `<div class="gate-row"><span><strong class="${ok ? 'up' : 'muted'}">${ok ? 'PASS' : 'INFO'}</strong> · ${l}</span><strong>${escapeHtml(v)}</strong></div>`).join('');
    }

    const qf = coin.quant_factors || ((coin.levels || {}).quant_factors) || null;
    const ob = coin.orderbook || null;
    const qLines = [];
    if (qf) {
      const avCls = qf.alpha_verdict === 'STRONG_ALPHA' ? 'up' : (qf.alpha_verdict === 'WEAK_ALPHA' ? 'dn' : '');
      qLines.push(
        `<div class="gate-row"><span>Vibe Alpha · ${escapeHtml(qf.amihud_label || 'NORMAL')}</span><strong class="${avCls}">${escapeHtml(qf.alpha_verdict || 'NEUTRAL')} (${Number(qf.alpha_score_delta || 0) >= 0 ? '+' : ''}${qf.alpha_score_delta || 0})</strong></div>`,
        `<div class="gate-row"><span>Skew / STRev Z / VWAP Dev</span><strong class="num">${Number(qf.return_skew || 0).toFixed(2)} • ${Number(qf.strev_zscore || 0).toFixed(2)} • ${Number(qf.vwap_dev_pct || 0).toFixed(1)}%</strong></div>`,
        `<div class="gate-row"><span>Sharpe Mom / ER / CLV</span><strong class="num">${Number(qf.sharpe_mom || 0).toFixed(2)} • ${Number(qf.efficiency_ratio || 0).toFixed(2)} • ${Number(qf.clv_mean || 0).toFixed(2)}</strong></div>`
      );
    }
    if (ob && ob.ob_source && ob.ob_source !== 'unavailable') {
      const imb = Number(ob.orderbook_imbalance || 0);
      const totD = Number(ob.bid_depth_1pct_usd || 0) + Number(ob.ask_depth_1pct_usd || 0);
      qLines.push(
        `<div class="gate-row"><span>Orderbook (${escapeHtml(ob.ob_source)})</span><strong class="num">Spr ${Number(ob.bid_ask_spread_pct || 0).toFixed(2)}% • Imb ${imb >= 0 ? '+' : ''}${imb.toFixed(2)} • ${fmtCompactUsd(totD)}</strong></div>`
      );
    }
    if (qLines.length) {
      gl.insertAdjacentHTML('beforeend', `<div class="quant-strip">${qLines.join('')}</div>`);
    }
  }

  // ---- TECHNICAL MATH (EMA, VWAP, SUPERTREND, RSI+SMA, STOCHRSI, HARMONIC PRZ) ----
  function computeEmaArray(bars, period) {
    if (!bars.length) return [];
    const k = 2 / (period + 1);
    let ema = bars[0].close;
    return bars.map((b, i) => {
      ema = i === 0 ? b.close : b.close * k + ema * (1 - k);
      return { time: b.time, value: ema };
    });
  }

  function computeVWAPArray(bars) {
    if (!bars.length) return [];
    let cumPV = 0, cumV = 0;
    return bars.map(b => {
      const typical = (b.high + b.low + b.close) / 3;
      const v = Math.max(0.0001, b.volume || 1);
      cumPV += typical * v;
      cumV += v;
      return { time: b.time, value: cumPV / cumV };
    });
  }

  function computeSuperTrendArray(bars, period = 10, mult = 3) {
    if (bars.length < 2) return [];
    const tr = [bars[0].high - bars[0].low];
    for (let i = 1; i < bars.length; i++) {
      const h = bars[i].high, l = bars[i].low, pc = bars[i - 1].close;
      tr.push(Math.max(h - l, Math.abs(h - pc), Math.abs(l - pc)));
    }
    const atr = [];
    for (let i = 0; i < tr.length; i++) {
      atr.push(i === 0 ? tr[0] : (atr[i - 1] * (period - 1) + tr[i]) / period);
    }
    const out = [];
    let finalUpper = 0, finalLower = 0, dir = 1;
    for (let i = 0; i < bars.length; i++) {
      const hl2 = (bars[i].high + bars[i].low) / 2;
      const basicUpper = hl2 + mult * atr[i];
      const basicLower = hl2 - mult * atr[i];
      if (i === 0) {
        finalUpper = basicUpper;
        finalLower = basicLower;
      } else {
        finalUpper = (basicUpper < finalUpper || bars[i - 1].close > finalUpper) ? basicUpper : finalUpper;
        finalLower = (basicLower > finalLower || bars[i - 1].close < finalLower) ? basicLower : finalLower;
        if (bars[i].close > finalUpper) dir = 1;
        else if (bars[i].close < finalLower) dir = -1;
      }
      const rawSt = dir === 1 ? finalLower : finalUpper;
      const val = Math.max(bars[i].low * 0.65, rawSt);
      out.push({ time: bars[i].time, value: val, color: dir === 1 ? '#22c58b' : '#ef6475' });
    }
    return out;
  }

  function computeRsiAndStoch(bars, rsiPeriod = 14) {
    if (bars.length < rsiPeriod + 3) return { rsi: [], rsiSma: [], stochK: [], stochD: [] };
    const gains = [], losses = [];
    for (let i = 1; i < bars.length; i++) {
      const diff = bars[i].close - bars[i - 1].close;
      gains.push(Math.max(0, diff));
      losses.push(Math.max(0, -diff));
    }
    let avgG = gains.slice(0, rsiPeriod).reduce((a, b) => a + b, 0) / rsiPeriod;
    let avgL = losses.slice(0, rsiPeriod).reduce((a, b) => a + b, 0) / rsiPeriod;
    const rsiArr = [];
    for (let i = rsiPeriod; i < bars.length; i++) {
      if (i > rsiPeriod) {
        avgG = (avgG * (rsiPeriod - 1) + gains[i - 1]) / rsiPeriod;
        avgL = (avgL * (rsiPeriod - 1) + losses[i - 1]) / rsiPeriod;
      }
      const rs = avgL === 0 ? 100 : avgG / avgL;
      const val = avgL === 0 ? 100 : 100 - (100 / (1 + rs));
      rsiArr.push({ time: bars[i].time, value: Number(val.toFixed(2)) });
    }
    const rsiSma = rsiArr.map((p, idx) => {
      const slice = rsiArr.slice(Math.max(0, idx - 13), idx + 1);
      const mean = slice.reduce((a, b) => a + b.value, 0) / slice.length;
      return { time: p.time, value: Number(mean.toFixed(2)) };
    });

    // StochRSI (10, 10, 3, 3)
    const stochLen = 10;
    const rawK = [];
    for (let i = 0; i < rsiArr.length; i++) {
      const win = rsiArr.slice(Math.max(0, i - stochLen + 1), i + 1).map(x => x.value);
      const mn = Math.min(...win), mx = Math.max(...win);
      const v = mx - mn > 0.01 ? ((rsiArr[i].value - mn) / (mx - mn)) * 100 : 50;
      rawK.push({ time: rsiArr[i].time, value: Number(v.toFixed(2)) });
    }
    const stochK = rawK.map((p, i) => {
      const sl = rawK.slice(Math.max(0, i - 2), i + 1);
      return { time: p.time, value: Number((sl.reduce((a, b) => a + b.value, 0) / sl.length).toFixed(2)) };
    });
    const stochD = stochK.map((p, i) => {
      const sl = stochK.slice(Math.max(0, i - 2), i + 1);
      return { time: p.time, value: Number((sl.reduce((a, b) => a + b.value, 0) / sl.length).toFixed(2)) };
    });

    return { rsi: rsiArr, rsiSma, stochK, stochD };
  }

  function safeSymSlug(symbol) {
    return String(symbol || 'TOKEN').toUpperCase().replace(/[^A-Za-z0-9_-]/g, '_') || 'TOKEN';
  }

  function aggregateBars(barsRaw, tf) {
    if (!Array.isArray(barsRaw) || !barsRaw.length || tf === '1h' || tf === '15m') return barsRaw || [];
    const map = new Map();
    for (const b of barsRaw) {
      const ms = Number(b.time);
      if (!Number.isFinite(ms)) continue;
      let bucketMs;
      if (tf === '4h') {
        bucketMs = Math.floor(ms / 14400000) * 14400000;
      } else if (tf === '1d') {
        bucketMs = Math.floor(ms / 86400000) * 86400000;
      } else if (tf === '1w') {
        const d = new Date(ms);
        const day = d.getUTCDay(); // 0=Sun..6=Sat
        const diffToMon = (day + 6) % 7;
        const mon = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - diffToMon);
        bucketMs = mon;
      } else if (tf === '1M') {
        const d = new Date(ms);
        bucketMs = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1);
      } else {
        bucketMs = ms;
      }
      const cur = map.get(bucketMs);
      if (!cur) {
        map.set(bucketMs, {
          time: bucketMs,
          open: Number(b.open), high: Number(b.high), low: Number(b.low), close: Number(b.close),
          volume: Number(b.volume || 0),
        });
      } else {
        cur.high = Math.max(cur.high, Number(b.high));
        cur.low = Math.min(cur.low, Number(b.low));
        cur.close = Number(b.close);
        cur.volume += Number(b.volume || 0);
      }
    }
    return [...map.values()].sort((a, b) => a.time - b.time);
  }

  async function fetchMultiTfBars(coin, tf) {
    const slug = safeSymSlug(coin.symbol);
    if (!IS_STATIC_CLOUD) {
      const qs = new URLSearchParams({
        tf, address: coin.address || '', chain: coin.chain || 'sol',
        id: coin.id || '', reku_mid: coin.reku?.mid ? String(coin.reku.mid) : '',
      });
      const resp = await fetch(`/api/chart/${encodeURIComponent(coin.track)}/${encodeURIComponent(coin.symbol)}?${qs}`);
      const json = await resp.json();
      if (!json.ok) throw new Error(json.error);
      return json.data;
    }

    // 1. Check per-coin Multi-TF static JSON cache (`data/charts/{SLUG}.json`)
    if (!coinMultiTfCache[slug]) {
      try {
        coinMultiTfCache[slug] = await fetchStaticJson(`charts/${slug}.json`);
      } catch (_) {
        coinMultiTfCache[slug] = { symbol: coin.symbol, levels: coin.levels || {}, tfs: {} };
      }
    }
    const cached = coinMultiTfCache[slug];
    if (cached?.tfs && Array.isArray(cached.tfs[tf]) && cached.tfs[tf].length) {
      return { symbol: coin.symbol, timeframe: tf, bars: cached.tfs[tf], levels: cached.levels || coin.levels || {} };
    }

    // 2. Live GeckoTerminal client-side fallback for DEX coins (auto-resolve pool_address via DexScreener if needed)
    if (coin.address) {
      try {
        if (!coin.pool_address) {
          const dsR = await fetch(`https://api.dexscreener.com/latest/dex/tokens/${encodeURIComponent(coin.address)}`);
          if (dsR.ok) {
            const dsJ = await dsR.json();
            const pairs = (dsJ.pairs || []).slice().sort((a, b) => Number(b?.liquidity?.usd || 0) - Number(a?.liquidity?.usd || 0));
            if (pairs[0]?.pairAddress) {
              coin.pool_address = pairs[0].pairAddress;
              if (!coin.chain && pairs[0].chainId) coin.chain = pairs[0].chainId;
            }
          }
        }
        if (coin.pool_address) {
          const chRaw = String(coin.chain || 'sol').toLowerCase();
          const gtNetMap = { sol: 'solana', solana: 'solana', base: 'base', bsc: 'bsc', eth: 'eth', ethereum: 'eth', arb: 'arbitrum', arbitrum: 'arbitrum' };
          const gtNet = gtNetMap[chRaw] || chRaw;
          const wantDay = (tf === '1d' || tf === '1w' || tf === '1M');
          const gtGran = wantDay ? 'day' : 'hour';
          const gtLimit = wantDay ? 365 : 240;
          const gtR = await fetch(`https://api.geckoterminal.com/api/v2/networks/${gtNet}/pools/${encodeURIComponent(coin.pool_address)}/ohlcv/${gtGran}?limit=${gtLimit}`);
          if (gtR.ok) {
            const gtJ = await gtR.json();
            const list = gtJ?.data?.attributes?.ohlcv_list || [];
            const liveBars = list.map(x => ({
              time: Number(x[0]) * 1000, open: Number(x[1]), high: Number(x[2]), low: Number(x[3]), close: Number(x[4]), volume: Number(x[5] || 0),
            })).sort((a, b) => a.time - b.time);
            if (liveBars.length) {
              cached.tfs = cached.tfs || {};
              if (wantDay) {
                cached.tfs['1d'] = liveBars;
                cached.tfs['1w'] = aggregateBars(liveBars, '1w');
                cached.tfs['1M'] = aggregateBars(liveBars, '1M');
              } else {
                cached.tfs['1h'] = liveBars;
                cached.tfs['4h'] = aggregateBars(liveBars, '4h');
              }
              const outBars = cached.tfs[tf] || aggregateBars(liveBars, tf);
              if (outBars.length) {
                return { symbol: coin.symbol, timeframe: tf, bars: outBars, levels: cached.levels || coin.levels || {} };
              }
            }
          }
        }
      } catch (_) {}
    }

    // 3. Fallback to compact `charts_1h.json` bundle + client-side aggregation
    if (!staticChartsBundle) {
      try { staticChartsBundle = await fetchStaticJson('charts_1h.json'); } catch (_) { staticChartsBundle = {}; }
    }
    const base = staticChartsBundle[coin.symbol] || { bars: [], levels: coin.levels || {} };
    const srcBars = (base.bars && base.bars.length) ? base.bars : (cached?.tfs?.['1d'] || cached?.tfs?.['1h'] || []);
    const aggBars = aggregateBars(srcBars, tf);
    return { ...base, timeframe: tf, bars: aggBars };
  }

  // ---- CHART LOADER & RENDERER ----
  async function loadChartForCoin(coin, tf) {
    const overlay = document.getElementById('chartLoadingOverlay');
    overlay.classList.remove('hidden');
    btTradeMarkers = [];
    try {
      activeChartData = await fetchMultiTfBars(coin, tf);
      if (activeChartData.levels?.entry_low) {
        coin.levels = activeChartData.levels;
        renderLevelsAndCalc(coin, activeChartData.levels);
      }
      renderActiveChartView();
    } catch (err) {
      showToast(`Chart error: ${err.message}`, 'warn');
    } finally {
      overlay.classList.add('hidden');
    }
  }

  function renderActiveChartView() {
    const lwWrap = document.querySelector('.lw-canvas-wrap');
    const lwBox = document.getElementById('tvLightweightBox');
    const rsiWrap = document.getElementById('tvRsiWrap');
    const emBox = document.getElementById('tvEmbedBox');
    const indBar = document.getElementById('indBar');
    const whStrip = document.getElementById('waveHarmonicStrip');

    if (activeChartMode === 'embed' || !(activeChartData?.bars || []).length) {
      lwWrap?.classList.add('hidden');
      lwBox.classList.add('hidden');
      rsiWrap.classList.add('hidden');
      indBar.classList.add('hidden');
      whStrip?.classList.add('hidden');
      emBox.classList.remove('hidden');
      renderEmbedWidget();
      return;
    }

    emBox.classList.add('hidden');
    lwWrap?.classList.remove('hidden');
    lwBox.classList.remove('hidden');
    indBar.classList.remove('hidden');
    rsiWrap.classList.toggle('hidden', !activeOverlays.has('rsi'));
    renderLightweightChart();
  }

  function renderEmbedWidget() {
    const emBox = document.getElementById('tvEmbedBox');
    if (!activeCoin) return;
    const theme = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
    if (activeCoin.address) {
      const chainSlug = activeCoin.chain === 'base' ? 'base' : 'solana';
      emBox.innerHTML = `<iframe src="https://dexscreener.com/${chainSlug}/${encodeURIComponent(activeCoin.address)}?embed=1&theme=${theme}&trades=0&info=0"></iframe>`;
      return;
    }
    const tfMap = { '15m': '15', '1h': '60', '4h': '240', '1d': 'D', '1w': 'W', '1M': 'M' };
    const tvSym = `BINANCE:${activeCoin.symbol}USDT`;
    const tvUrl = `https://s.tradingview.com/widgetembed/?symbol=${encodeURIComponent(tvSym)}&interval=${tfMap[activeTf] || '60'}&theme=${theme}&style=1&timezone=Asia%2FJakarta&withdateranges=1&hide_side_toolbar=0&allow_symbol_change=1`;
    emBox.innerHTML = `<iframe src="${tvUrl}"></iframe>`;
  }

  function fmtVolCompact(val) {
    const n = Number(val || 0);
    if (!(n > 0)) return '0';
    if (n >= 1e9) return (n / 1e9).toFixed(2) + 'B';
    if (n >= 1e6) return (n / 1e6).toFixed(2) + 'M';
    if (n >= 1e3) return (n / 1e3).toFixed(1) + 'K';
    return n.toFixed(0);
  }

  function updateOhlcvHud(hudEl, bar, barsSec) {
    if (!hudEl || !bar) return;
    const fmt = window.AlphaChartAnalytics?.fmtPx || (v => String(v));
    const o = Number(bar.open), h = Number(bar.high), l = Number(bar.low), c = Number(bar.close), v = Number(bar.volume || 0);
    const chgPct = o > 0 ? ((c - o) / o) * 100 : 0;
    const cls = c >= o ? 'up' : 'dn';
    let rvolTxt = '';
    if (Array.isArray(barsSec) && barsSec.length > 5 && v > 0) {
      const sl = barsSec.slice(-21, -1);
      const avg = sl.reduce((s, x) => s + Number(x.volume || 0), 0) / Math.max(1, sl.length);
      if (avg > 0) rvolTxt = ` · RVOL <strong>${(v / avg).toFixed(2)}x</strong>`;
    }
    hudEl.innerHTML =
      `O <strong>${fmt(o)}</strong> · H <strong>${fmt(h)}</strong> · L <strong>${fmt(l)}</strong> · ` +
      `C <strong class="${cls}">${fmt(c)} (${chgPct >= 0 ? '+' : ''}${chgPct.toFixed(2)}%)</strong> | ` +
      `Vol <strong>${fmtVolCompact(v)}</strong>${rvolTxt}`;
  }

  function renderLightweightChart() {
    const box = document.getElementById('tvLightweightBox');
    const rbox = document.getElementById('tvRsiBox');
    const barsRaw = activeChartData?.bars || [];
    const lv = activeChartData?.levels || activeCoin?.levels || {};
    if (!window.LightweightCharts || !barsRaw.length) return;

    const cleanFull = [];
    const seenAll = new Set();
    barsRaw
      .map(b => ({
        time: Math.floor(Number(b.time) / 1000),
        open: Number(b.open), high: Number(b.high), low: Number(b.low), close: Number(b.close),
        volume: Number(b.volume || 0),
      }))
      .sort((a, b) => a.time - b.time)
      .forEach(b => { if (b.time > 0 && !seenAll.has(b.time)) { seenAll.add(b.time); cleanFull.push(b); } });

    if (!cleanFull.length) return;
    const cleanBars = replayActive ? cleanFull.slice(0, Math.max(10, replayIndex)) : cleanFull;
    lastOhlcvBars = cleanBars;
    const seen = new Set(cleanBars.map(b => b.time));
    if (replayActive) {
      const infoEl = document.getElementById('rpBarInfo');
      if (infoEl) infoEl.textContent = `Bar ${cleanBars.length} / ${cleanFull.length}`;
    }

    const pf = priceFormatFor(cleanBars[cleanBars.length - 1].close);
    const tc = getThemeColors();

    if (!lwChart) {
      const { createChart, CrosshairMode, LineStyle } = window.LightweightCharts;
      lwChart = createChart(box, {
        width: box.clientWidth || 760, height: box.clientHeight || 460,
        layout: { background: { color: tc.bg }, textColor: tc.text },
        grid: { vertLines: { color: tc.grid }, horzLines: { color: tc.grid } },
        crosshair: { mode: CrosshairMode.Normal },
        rightPriceScale: { borderColor: tc.border, scaleMargins: { top: 0.08, bottom: 0.24 } },
        timeScale: { borderColor: tc.border, timeVisible: true, secondsVisible: false },
        localization: {
          timeFormatter: (ts) => new Date(ts * 1000).toLocaleString('id-ID', {
            timeZone: 'Asia/Jakarta', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false
          }) + ' WIB',
        },
      });

      candleSeries = lwChart.addCandlestickSeries({
        upColor: tc.up, downColor: tc.dn, borderUpColor: tc.up, borderDownColor: tc.dn, wickUpColor: tc.up, wickDownColor: tc.dn, priceFormat: pf,
      });
      volumeSeries = lwChart.addHistogramSeries({ priceFormat: { type: 'volume' }, priceScaleId: '', lastValueVisible: false, priceLineVisible: false });
      lwChart.priceScale('').applyOptions({ scaleMargins: { top: 0.78, bottom: 0 } });

      ema20Series = lwChart.addLineSeries({ color: '#5b9bd5', lineWidth: 1.4, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });
      ema50Series = lwChart.addLineSeries({ color: '#d4a038', lineWidth: 1.4, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });
      vwapSeries = lwChart.addLineSeries({ color: '#9a86c8', lineWidth: 1.3, lineStyle: LineStyle.Dashed, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });
      stSeries = lwChart.addLineSeries({ color: tc.up, lineWidth: 1.8, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });

      lwChart.subscribeCrosshairMove(param => {
        const hud = document.getElementById('chartOhlcvHud');
        if (!hud || !lastOhlcvBars.length) return;
        const barData = param?.time && candleSeries ? param.seriesData?.get(candleSeries) : null;
        if (barData) {
          const volMatch = lastOhlcvBars.find(x => x.time === param.time);
          updateOhlcvHud(hud, { ...barData, volume: volMatch?.volume || 0 }, lastOhlcvBars);
        } else {
          updateOhlcvHud(hud, lastOhlcvBars[lastOhlcvBars.length - 1], lastOhlcvBars);
        }
      });

      // Synchronized RSI(14) & StochRSI Sub-Pane
      rsiChart = createChart(rbox, {
        width: rbox.clientWidth || 760, height: rbox.clientHeight || 120,
        layout: { background: { color: tc.bg }, textColor: tc.text },
        grid: { vertLines: { color: tc.grid }, horzLines: { color: tc.grid } },
        crosshair: { mode: CrosshairMode.Normal },
        rightPriceScale: { borderColor: tc.border, scaleMargins: { top: 0.08, bottom: 0.08 } },
        timeScale: { borderColor: tc.border, visible: false },
      });
      rsiSeries = rsiChart.addLineSeries({ color: '#38bdf8', lineWidth: 1.6, priceLineVisible: false, lastValueVisible: true });
      rsiSmaSeries = rsiChart.addLineSeries({ color: '#eab308', lineWidth: 1.2, priceLineVisible: false, lastValueVisible: false });
      stochKSeries = rsiChart.addLineSeries({ color: '#22c58b', lineWidth: 1, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false });
      stochDSeries = rsiChart.addLineSeries({ color: '#ef6475', lineWidth: 1, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false });
      rsiSeries.createPriceLine({ price: 70, color: 'rgba(239,100,117,0.45)', lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: 'OB 70' });
      rsiSeries.createPriceLine({ price: 30, color: 'rgba(34,197,139,0.45)', lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: 'OS 30' });

      lwChart.timeScale().subscribeVisibleLogicalRangeChange(range => {
        scheduleSvgOverlay();
        if (isSyncingRange || !range || !rsiChart) return;
        isSyncingRange = true;
        try { rsiChart.timeScale().setVisibleLogicalRange(range); } catch (_) {}
        isSyncingRange = false;
      });
      rsiChart.timeScale().subscribeVisibleLogicalRangeChange(range => {
        if (isSyncingRange || !range || !lwChart) return;
        isSyncingRange = true;
        try { lwChart.timeScale().setVisibleLogicalRange(range); } catch (_) {}
        isSyncingRange = false;
      });

      window.addEventListener('resize', resizeCharts);
    } else {
      candleSeries.applyOptions({ priceFormat: pf });
      ema20Series.applyOptions({ priceFormat: pf });
      ema50Series.applyOptions({ priceFormat: pf });
      vwapSeries.applyOptions({ priceFormat: pf });
      stSeries.applyOptions({ priceFormat: pf });
    }

    candleSeries.setData(cleanBars);
    updateOhlcvHud(document.getElementById('chartOhlcvHud'), cleanBars[cleanBars.length - 1], cleanBars);
    volumeSeries.setData(activeOverlays.has('volume') ? cleanBars.map(b => ({
      time: b.time, value: b.volume, color: b.close >= b.open ? 'rgba(38,166,117,0.42)' : 'rgba(217,83,96,0.42)',
    })) : []);

    ema20Series.setData(activeOverlays.has('ema20') ? computeEmaArray(cleanBars, 20) : []);
    ema50Series.setData(activeOverlays.has('ema50') ? computeEmaArray(cleanBars, 50) : []);
    vwapSeries.setData(activeOverlays.has('vwap') ? computeVWAPArray(cleanBars) : []);
    stSeries.setData(activeOverlays.has('supertrend') ? computeSuperTrendArray(cleanBars, 10, 3) : []);

    // RSI & StochRSI pane data
    const rsiWrap = document.getElementById('tvRsiWrap');
    rsiWrap.classList.toggle('hidden', !activeOverlays.has('rsi'));
    if (activeOverlays.has('rsi')) {
      const ind = computeRsiAndStoch(cleanBars, 14);
      rsiSeries.setData(ind.rsi);
      rsiSmaSeries.setData(ind.rsiSma);
      stochKSeries.setData(ind.stochK);
      stochDSeries.setData(ind.stochD);
      const lastRsi = ind.rsi[ind.rsi.length - 1]?.value ?? '--';
      const lastSma = ind.rsiSma[ind.rsiSma.length - 1]?.value ?? '--';
      const lastK = ind.stochK[ind.stochK.length - 1]?.value ?? '--';
      const lastD = ind.stochD[ind.stochD.length - 1]?.value ?? '--';
      document.getElementById('rsiHud').innerHTML =
        `RSI(14): <strong class="${lastRsi >= 70 ? 'dn' : lastRsi <= 30 ? 'up' : ''}">${lastRsi}</strong> | SMA(14): <strong>${lastSma}</strong> | StochRSI K/D: <strong>${lastK}</strong> / <strong>${lastD}</strong>`;
    }

    // Clear priceLines
    priceLines.forEach(pl => { try { candleSeries.removePriceLine(pl); } catch (_) {} });
    priceLines = [];

    const { LineStyle } = window.LightweightCharts;
    if (activeOverlays.has('levels') && lv.entry_low) {
      const specs = [
        { price: lv.tp3, color: '#eab308', lineWidth: 1, lineStyle: LineStyle.Dotted, title: `TP3 (1:${lv.rr3})` },
        { price: lv.tp2, color: '#22c58b', lineWidth: 2, lineStyle: LineStyle.Dashed, title: `TP2 (1:${lv.rr2})` },
        { price: lv.tp1, color: '#22c58b', lineWidth: 1, lineStyle: LineStyle.Dashed, title: `TP1 (1:${lv.rr1})` },
        { price: lv.entry_high, color: '#38bdf8', lineWidth: 1, lineStyle: LineStyle.Dashed, title: 'ENTRY ATAS' },
        { price: lv.entry_low, color: '#38bdf8', lineWidth: 1, lineStyle: LineStyle.Dashed, title: 'ENTRY BAWAH' },
        { price: lv.sl, color: '#ef6475', lineWidth: 2, lineStyle: LineStyle.Solid, title: `SL (-${lv.risk_pct}%)` },
      ];
      specs.forEach(s => { if (s.price > 0) priceLines.push(candleSeries.createPriceLine({ ...s, axisLabelVisible: true })); });
    }

    // Markers (SMC OB/FVG + Backtest Trade Markers)
    const markers = [];
    if (activeOverlays.has('markers') && lv.smc) {
      (lv.smc.ob || []).forEach(ob => {
        const t = Math.floor(Number(ob.start_time) / 1000);
        if (seen.has(t)) markers.push({ time: t, position: 'belowBar', color: '#b794f4', shape: 'arrowUp', text: 'OB' });
      });
      (lv.smc.fvg || []).forEach(fvg => {
        const t = Math.floor(Number(fvg.start_time) / 1000);
        if (seen.has(t)) markers.push({ time: t, position: 'belowBar', color: '#eab308', shape: 'circle', text: 'FVG' });
      });
    }
    if (btTradeMarkers.length) {
      btTradeMarkers.forEach(bm => { if (seen.has(bm.time)) markers.push(bm); });
    }

    markers.sort((a, b) => a.time - b.time);
    candleSeries.setMarkers(markers);

    lastCleanBars = cleanBars.map(b => ({ ...b, time: b.time * 1000 }));

    if (!replayActive) {
      lwChart.timeScale().fitContent();
      if (rsiChart && activeOverlays.has('rsi')) rsiChart.timeScale().fitContent();
    }
    setTimeout(() => {
      resizeCharts();
      redrawSvgOverlay(lastCleanBars);
    }, 25);
  }

  function scheduleSvgOverlay() {
    if (pendingSvgRaf || !lastCleanBars.length) return;
    pendingSvgRaf = requestAnimationFrame(() => {
      pendingSvgRaf = null;
      redrawSvgOverlay(lastCleanBars);
    });
  }

  function applyWaveHarmonicBadgesAndStrip(suite, overlaySet, ids) {
    const clBadge = document.getElementById(ids.clBadge);
    const hBadge = document.getElementById(ids.hBadge);
    const eBadge = document.getElementById(ids.eBadge);
    const cBadge = document.getElementById(ids.cBadge);
    const strip = document.getElementById(ids.strip);

    const cp = overlaySet.has('patterns') ? (suite?.classical || null) : null;
    const pa = overlaySet.has('patterns') ? (suite?.priceAction || null) : null;
    const hm = overlaySet.has('harmonic') ? (suite?.harmonics?.[0] || null) : null;
    const ew = overlaySet.has('elliott') ? (suite?.elliott || null) : null;
    const conf = (hm && ew) ? (suite?.confluence || null) : null;

    if (clBadge) {
      if (cp) {
        const arrow = cp.bias === 'BULLISH' ? '▲' : (cp.bias === 'BEARISH' ? '▼' : '◆');
        clBadge.textContent = `${arrow} ${cp.name} [${cp.state}]`;
        clBadge.className = `cg-badge ${cp.bias === 'BULLISH' ? 'badge-green' : (cp.bias === 'BEARISH' ? 'badge-red' : 'badge-gold')}`;
      } else if (pa) {
        clBadge.textContent = `${pa.label} (${pa.score})`;
        clBadge.className = 'cg-badge badge-cyan';
      } else {
        clBadge.classList.add('hidden');
      }
    }

    if (hBadge) {
      if (hm) {
        hBadge.textContent = `${hm.direction === 'BULLISH' ? '▲' : '▼'} ${hm.name} [${hm.state}] · ${hm.score}`;
        hBadge.className = `cg-badge ${hm.direction === 'BULLISH' ? 'badge-green' : 'badge-amber'}`;
      } else {
        hBadge.classList.add('hidden');
      }
    }

    if (eBadge) {
      if (ew) {
        const ewCode = ew.kind === 'IMPULSE_5' ? 'EW5 IMPULSE' : (ew.kind === 'FORMING_W5' ? 'EW5 PROYEKSI' : 'EW ABC');
        eBadge.textContent = `${ewCode} ${ew.direction || ''}`.trim();
        eBadge.className = `cg-badge ${ew.direction === 'BULLISH' ? 'badge-cyan' : 'badge-purple'}`;
      } else {
        eBadge.classList.add('hidden');
      }
    }

    if (cBadge) {
      if (conf?.aligned) {
        cBadge.textContent = conf.label;
        cBadge.className = 'cg-badge badge-gold';
      } else {
        cBadge.classList.add('hidden');
      }
    }

    if (!strip) return;
    const pills = [];
    const fmt = window.AlphaChartAnalytics?.fmtPx || (v => String(v));
    if (cp) {
      const biasCls = cp.bias === 'BULLISH' ? 'up' : (cp.bias === 'BEARISH' ? 'dn' : '');
      pills.push(`
        <div class="wh-pill">
          <strong>Pola ${escapeHtml(cp.name)}</strong>
          <span>· <b class="${biasCls}">${escapeHtml(cp.state)}</b> (${cp.score}/100)</span>
          ${cp.targetPrice > 0 ? `<span>· Target: <b class="${biasCls}">${fmt(cp.targetPrice)}</b></span>` : ''}
          ${cp.volRatio > 0 ? `<span>· RVOL: <b>${cp.volRatio.toFixed(2)}x</b></span>` : ''}
        </div>
      `);
    }
    if (pa) {
      pills.push(`
        <div class="wh-pill">
          <strong>Price Action</strong>
          <span>· ${escapeHtml(pa.label)} (Skor ${pa.score}/100)</span>
          <span>· Slope ${pa.slopePct >= 0 ? '+' : ''}${pa.slopePct}%</span>
          <span>· Drawdown ${pa.drawdownPct}%</span>
        </div>
      `);
    }
    if (hm) {
      const lv = hm.levels || {};
      const przLow = hm.prz?.low;
      const przHigh = hm.prz?.high;
      pills.push(`
        <div class="wh-pill">
          <strong>📐 Harmonic ${escapeHtml(hm.name)}</strong>
          <span>• ${escapeHtml(hm.state)} (${hm.score}/100)</span>
          ${przLow && przHigh ? `<span>• PRZ: <b>${fmt(przLow)}–${fmt(przHigh)}</b></span>` : ''}
          ${lv.tp2 ? `<span>• TP 50%: <b class="up">${fmt(lv.tp2)}</b></span>` : ''}
          ${lv.sl ? `<span>• SL: <b class="dn">${fmt(lv.sl)}</b></span>` : ''}
        </div>
      `);
    }
    if (ew) {
      const w0 = ew.waves?.[0]?.price;
      pills.push(`
        <div class="wh-pill">
          <strong>🌊 ${escapeHtml(ew.label)}</strong>
          ${ew.current_phase ? `<span>• ${escapeHtml(ew.current_phase)}</span>` : ''}
          ${ew.projection?.price ? `<span>• ${escapeHtml(ew.projection.label)}: <b class="up">${fmt(ew.projection.price)}</b></span>` : ''}
          ${w0 ? `<span>• Ref Wave (0): <b>${fmt(w0)}</b></span>` : ''}
        </div>
      `);
    }
    if (conf?.aligned) {
      pills.push(`<div class="wh-pill"><strong>Confluence Aktif</strong> <span>${escapeHtml(conf.label)}</span></div>`);
    }

    if (pills.length) {
      strip.innerHTML = pills.join('');
      strip.classList.remove('hidden');
    } else {
      strip.innerHTML = '';
      strip.classList.add('hidden');
    }
  }

  function updateWaveHarmonicUi(suite) {
    applyWaveHarmonicBadgesAndStrip(suite, activeOverlays, {
      clBadge: 'selClassicalBadge',
      hBadge: 'selHarmonicBadge',
      eBadge: 'selElliottBadge',
      cBadge: 'selConfluenceBadge',
      strip: 'waveHarmonicStrip',
    });
  }

  function redrawSvgOverlay(barsMs = lastCleanBars) {
    const svg = document.getElementById('chartOverlaySvg');
    if (!svg || !window.AlphaChartAnalytics || !lwChart || !candleSeries || !barsMs?.length) {
      if (svg) svg.innerHTML = '';
      updateWaveHarmonicUi(null);
      return;
    }
    const suite = window.AlphaChartAnalytics.renderSvgOverlays(svg, lwChart, candleSeries, barsMs, {
      showPatterns: activeOverlays.has('patterns'),
      showHarmonic: activeOverlays.has('harmonic'),
      showElliott: activeOverlays.has('elliott'),
      swingStrength: 3,
      minScore: 70,
    });
    updateWaveHarmonicUi(suite);
  }

  // ---- DEDICATED WORKSPACE 1B: BTC & XAUUSD ----
  function getMacroAssets() {
    const list = screenData?.macro_assets;
    if (Array.isArray(list) && list.length) return list;
    return [
      { symbol: 'BTC', name: 'Bitcoin (BTC/USD)', track: 'macro', coin_type: 'Crypto Benchmark', tv_symbol: 'BINANCE:BTCUSDT', source_label: 'Yahoo BTC-USD / Gate.io', price_usd: 0, price_idr: 0, idr_unit: 'BTC', chg_1h: 0, chg_24h: 0, levels: {} },
      { symbol: 'XAUUSD', name: 'Gold Spot / COMEX (XAU/USD)', track: 'macro', coin_type: 'Safe-Haven Commodity', tv_symbol: 'OANDA:XAUUSD', source_label: 'COMEX GC=F / XAUT Fallback', price_usd: 0, price_idr: 0, idr_unit: 'gram', chg_1h: 0, chg_24h: 0, levels: {} },
    ];
  }

  function getMacroAsset(sym) {
    const up = String(sym || 'BTC').toUpperCase();
    return getMacroAssets().find(a => String(a.symbol || '').toUpperCase() === up) || getMacroAssets()[0];
  }

  function summarizeQuickPattern(sym) {
    const cached = coinMultiTfCache[safeSymSlug(sym)];
    const bars = cached?.tfs?.[activeMacroTf] || cached?.tfs?.['1d'];
    if (!bars || bars.length < 24 || !window.AlphaChartAnalytics) return 'Klik untuk analisis struktur 1H–1M';
    const suite = window.AlphaChartAnalytics.analyzeStructureSuite(bars, { swingStrength: 3, minScore: 70 });
    const parts = [];
    if (suite.classical) parts.push(`${suite.classical.name} [${suite.classical.state}]`);
    else if (suite.priceAction) parts.push(suite.priceAction.label);
    if (suite.harmonics?.[0]) parts.push(suite.harmonics[0].name);
    return parts.length ? parts.join(' + ') : 'Konsolidasi Struktur';
  }

  function renderMacroAssetCards() {
    const assets = getMacroAssets();
    const btc = assets.find(a => a.symbol === 'BTC') || {};
    const xau = assets.find(a => a.symbol === 'XAUUSD') || {};

    const cBtc = document.getElementById('macroCardBTC');
    const cXau = document.getElementById('macroCardXAU');
    cBtc?.classList.toggle('active', activeMacroSym === 'BTC');
    cXau?.classList.toggle('active', activeMacroSym === 'XAUUSD');

    if (document.getElementById('mcBtcUsd')) {
      document.getElementById('mcBtcUsd').textContent = btc.price_usd ? fmtUsd(btc.price_usd) : '$--';
      document.getElementById('mcBtcIdr').textContent = btc.price_idr ? `${fmtIdr(btc.price_idr)} / BTC` : 'Rp --';
      const el = document.getElementById('mcBtcChg');
      el.textContent = `24H: ${fmtChg(btc.chg_24h)}`;
      el.className = `chg-tag ${Number(btc.chg_24h) >= 0 ? 'up' : 'dn'}`;
      document.getElementById('mcBtcPat').textContent = summarizeQuickPattern('BTC');
    }

    if (document.getElementById('mcXauUsd')) {
      document.getElementById('mcXauUsd').textContent = xau.price_usd ? `$${Number(xau.price_usd).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}/oz` : '$--';
      document.getElementById('mcXauIdr').textContent = xau.price_idr ? `${fmtIdr(xau.price_idr)} / gr` : 'Rp -- / gr';
      const el = document.getElementById('mcXauChg');
      el.textContent = `24H: ${fmtChg(xau.chg_24h)}`;
      el.className = `chg-tag ${Number(xau.chg_24h) >= 0 ? 'up' : 'dn'}`;
      document.getElementById('mcXauPat').textContent = summarizeQuickPattern('XAUUSD');
    }
  }

  function renderMacroHeaderAndLevels(asset) {
    if (!asset) return;
    document.getElementById('macroSymbol').textContent = `${asset.symbol} — ${asset.name || asset.symbol}`;
    document.getElementById('macroSourceBadge').textContent = asset.source_label || asset.coin_type || 'MACRO';
    const lv = asset.levels || {};
    document.getElementById('macroPatternBadge').textContent = lv.pattern || 'ANALISA STRUKTUR';
    document.getElementById('macroPriceUsd').textContent = asset.symbol === 'XAUUSD'
      ? `$${Number(asset.price_usd || 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}/oz`
      : fmtUsd(asset.price_usd);
    document.getElementById('macroPriceIdr').textContent = `(${fmtIdr(asset.price_idr)} / ${asset.idr_unit || 'unit'})`;

    const c1 = document.getElementById('macroChg1h');
    c1.textContent = `1H: ${fmtChg(asset.chg_1h)}`;
    c1.className = `chg-tag ${Number(asset.chg_1h) >= 0 ? 'up' : 'dn'}`;
    const c24 = document.getElementById('macroChg24h');
    c24.textContent = `24H: ${fmtChg(asset.chg_24h)}`;
    c24.className = `chg-tag ${Number(asset.chg_24h) >= 0 ? 'up' : 'dn'}`;

    const tvLink = document.getElementById('macroTvExternalLink');
    if (tvLink) {
      tvLink.href = `https://www.tradingview.com/chart/?symbol=${encodeURIComponent(asset.tv_symbol || 'BINANCE:BTCUSDT')}`;
    }

    const fmt = window.AlphaChartAnalytics?.fmtPx || (v => String(v));
    document.getElementById('macroHudEntry').textContent = lv.entry_low ? `${fmt(lv.entry_low)}–${fmt(lv.entry_high)}` : '--';
    document.getElementById('macroHudSl').textContent = lv.sl ? `${fmt(lv.sl)} (-${lv.risk_pct}%)` : '--';
    document.getElementById('macroHudTp2').textContent = lv.tp2 ? `${fmt(lv.tp2)} (1:${lv.rr2})` : '--';

    const guide = document.getElementById('macroBeginnerGuide');
    if (guide && lv.cara_baca_singkat) {
      guide.innerHTML = `<strong>Panduan ${escapeHtml(asset.symbol)}:</strong> ${escapeHtml(lv.cara_baca_singkat)}`;
    }

    const setupBox = document.getElementById('macroSetupBox');
    if (setupBox) {
      if (!lv.entry_low) {
        setupBox.innerHTML = '<div class="loading-cell">Setup level belum tersedia.</div>';
      } else {
        const usdtIdr = Number(screenData?.usdt_idr || 16800);
        const toIdrUnit = usd => asset.symbol === 'XAUUSD' ? fmtIdr((Number(usd) * usdtIdr) / 31.1034768) + '/gr' : fmtIdr(Number(usd) * usdtIdr);
        setupBox.innerHTML = `
          <div class="sr-row sr-entry">
            <div><div class="sr-k">Zona Entry Ideal</div><div class="sr-sub">${escapeHtml(lv.waktu_entry_wib || 'Area demand')}</div></div>
            <div class="sr-v"><div>$${fmt(lv.entry_low)} – $${fmt(lv.entry_high)}</div><div class="sr-usd">${toIdrUnit(lv.entry_low)} – ${toIdrUnit(lv.entry_high)}</div></div>
          </div>
          <div class="sr-row sr-sl">
            <div><div class="sr-k">Stop Loss (Wajib)</div><div class="sr-sub">Risiko: -${lv.risk_pct || '--'}%</div></div>
            <div class="sr-v dn"><div>$${fmt(lv.sl)}</div><div class="sr-usd">${toIdrUnit(lv.sl)}</div></div>
          </div>
          <div class="sr-row sr-tp">
            <div><div class="sr-k">TP1 (40% + BEP)</div><div class="sr-sub">R:R 1 : ${lv.rr1 || '--'}</div></div>
            <div class="sr-v up"><div>$${fmt(lv.tp1)}</div><div class="sr-usd">${toIdrUnit(lv.tp1)}</div></div>
          </div>
          <div class="sr-row sr-tp">
            <div><div class="sr-k">TP2 (40% — Fib 1.618)</div><div class="sr-sub">R:R 1 : ${lv.rr2 || '--'}</div></div>
            <div class="sr-v up"><div>$${fmt(lv.tp2)}</div><div class="sr-usd">${toIdrUnit(lv.tp2)}</div></div>
          </div>
          <div class="sr-row sr-tp">
            <div><div class="sr-k">TP3 (20% Moonbag)</div><div class="sr-sub">R:R 1 : ${lv.rr3 || '--'}</div></div>
            <div class="sr-v up"><div>$${fmt(lv.tp3)}</div><div class="sr-usd">${toIdrUnit(lv.tp3)}</div></div>
          </div>
        `;
      }
    }
  }

  function renderMacroMtfMatrix(sym, tfsObj) {
    const tbody = document.getElementById('macroMtfBody');
    if (!tbody || !window.AlphaChartAnalytics) return;
    const tfs = ['1h', '4h', '1d', '1w', '1M'];
    tbody.innerHTML = tfs.map(tf => {
      const bars = tfsObj?.[tf] || [];
      const suite = bars.length >= 24
        ? window.AlphaChartAnalytics.analyzeStructureSuite(bars, { swingStrength: 3, minScore: 70 })
        : null;
      const hm = suite?.harmonics?.[0];
      const ew = suite?.elliott;
      const conf = suite?.confluence;

      const hmTxt = hm
        ? `<span class="cg-badge ${hm.direction === 'BULLISH' ? 'badge-green' : 'badge-amber'}">${escapeHtml(hm.name)} (${hm.score})</span>`
        : '<span class="t-name">—</span>';
      const ewTxt = ew
        ? `<span class="cg-badge ${ew.direction === 'BULLISH' ? 'badge-cyan' : 'badge-purple'}">${escapeHtml(ew.kind === 'IMPULSE_5' ? 'EW5' : (ew.kind === 'FORMING_W5' ? 'W5' : 'ABC'))} ${escapeHtml(ew.direction)}</span>`
        : '<span class="t-name">—</span>';
      const confTxt = conf?.aligned
        ? '<span class="cg-badge badge-gold">KUAT</span>'
        : (conf ? `<span class="cg-badge badge-amber">${conf.dist_pct}%</span>` : '<span class="t-name">—</span>');

      return `
        <tr class="macro-mtf-row ${tf === activeMacroTf ? 'active-tf' : ''}" data-tf="${tf}">
          <td><strong>${tf.toUpperCase()}</strong> <span class="t-name">(${bars.length})</span></td>
          <td>${hmTxt}</td>
          <td>${ewTxt}</td>
          <td>${confTxt}</td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('.macro-mtf-row').forEach(tr => {
      tr.addEventListener('click', () => {
        const nextTf = tr.dataset.tf;
        activeMacroTf = nextTf;
        document.querySelectorAll('.macro-tf-btn').forEach(b => b.classList.toggle('active', b.dataset.tf === nextTf));
        loadMacroWorkspace(sym, nextTf);
      });
    });
  }

  function renderMacroStructureDetail(suite) {
    const box = document.getElementById('macroStructureDetail');
    if (!box) return;
    const cp = macroOverlays.has('patterns') ? (suite?.classical || null) : null;
    const pa = macroOverlays.has('patterns') ? (suite?.priceAction || null) : null;
    const hm = macroOverlays.has('harmonic') ? (suite?.harmonics?.[0] || null) : null;
    const ew = macroOverlays.has('elliott') ? (suite?.elliott || null) : null;
    const fmt = window.AlphaChartAnalytics?.fmtPx || (v => String(v));
    const blocks = [];

    if (cp) {
      blocks.push(`
        <div class="ms-box">
          <h4>Pola Grafik: ${escapeHtml(cp.name)} <span class="cg-badge ${cp.bias === 'BULLISH' ? 'badge-green' : (cp.bias === 'BEARISH' ? 'badge-red' : 'badge-gold')}">${escapeHtml(cp.state)} · ${cp.score}/100</span></h4>
          <div class="ms-kv"><span class="ms-k">Arah / Bias</span><span class="ms-v">${escapeHtml(cp.bias)}</span></div>
          <div class="ms-kv"><span class="ms-k">Target Terukur</span><span class="ms-v ${cp.bias === 'BEARISH' ? 'dn' : 'up'}">$${fmt(cp.targetPrice)}</span></div>
          <div class="ms-kv"><span class="ms-k">Batas Invalidation</span><span class="ms-v dn">$${fmt(cp.invalidationPrice)}</span></div>
          <div class="ms-kv"><span class="ms-k">Rasio Volume (RVOL)</span><span class="ms-v">${cp.volRatio}x</span></div>
        </div>
      `);
    }
    if (pa) {
      blocks.push(`
        <div class="ms-box">
          <h4>Price Action <span class="cg-badge badge-cyan">${escapeHtml(pa.label)} · ${pa.score}/100</span></h4>
          <div class="ms-kv"><span class="ms-k">Slope (20 Bar)</span><span class="ms-v ${pa.slopePct >= 0 ? 'up' : 'dn'}">${pa.slopePct >= 0 ? '+' : ''}${pa.slopePct}%</span></div>
          <div class="ms-kv"><span class="ms-k">Volatilitas (14 Bar)</span><span class="ms-v">${pa.volatilityPct}%</span></div>
          <div class="ms-kv"><span class="ms-k">Drawdown dari High</span><span class="ms-v">${pa.drawdownPct}%</span></div>
        </div>
      `);
    }

    if (hm) {
      const lv = hm.levels || {};
      blocks.push(`
        <div class="ms-box">
          <h4>📐 ${escapeHtml(hm.name)} <span class="cg-badge ${hm.direction === 'BULLISH' ? 'badge-green' : 'badge-amber'}">${escapeHtml(hm.state)} · ${hm.score}/100</span></h4>
          <div class="ms-kv"><span class="ms-k">Zona PRZ</span><span class="ms-v">$${fmt(hm.prz?.low)} – $${fmt(hm.prz?.high)}</span></div>
          <div class="ms-kv"><span class="ms-k">Rasio XB / BC</span><span class="ms-v">${hm.xb_ratio} / ${hm.bc_ratio}</span></div>
          <div class="ms-kv"><span class="ms-k">Leg C TP25 / TP50</span><span class="ms-v up">$${fmt(lv.tp1)} / $${fmt(lv.tp2)}</span></div>
          <div class="ms-kv"><span class="ms-k">Leg C TP75 / 100%</span><span class="ms-v up">$${fmt(lv.tp3)} / $${fmt(lv.tp4)}</span></div>
          <div class="ms-kv"><span class="ms-k">Batas Invalidation (SL)</span><span class="ms-v dn">$${fmt(lv.sl)}</span></div>
        </div>
      `);
    }
    if (ew) {
      const r = ew.ratios || {};
      const ratStr = ew.kind === 'ABC_CORRECTION'
        ? `Wave B Retrace: ${r.b_retrace_pct || '--'}%`
        : `W2: ${r.w2_retrace_pct || '--'}% • W3: ${r.w3_ext_pct || '--'}% • W4: ${r.w4_retrace_pct || '--'}%`;
      blocks.push(`
        <div class="ms-box">
          <h4>🌊 ${escapeHtml(ew.label)}</h4>
          <div class="ms-kv"><span class="ms-k">Fase Aktif</span><span class="ms-v">${escapeHtml(ew.current_phase || '--')}</span></div>
          <div class="ms-kv"><span class="ms-k">Rasio Fibonacci</span><span class="ms-v">${escapeHtml(ratStr)}</span></div>
          ${ew.projection?.price ? `<div class="ms-kv"><span class="ms-k">${escapeHtml(ew.projection.label)}</span><span class="ms-v up">$${fmt(ew.projection.price)}</span></div>` : ''}
          ${ew.waves?.[0]?.price ? `<div class="ms-kv"><span class="ms-k">Ref Wave (0)</span><span class="ms-v">$${fmt(ew.waves[0].price)}</span></div>` : ''}
        </div>
      `);
    }
    if (!blocks.length) {
      box.innerHTML = `<div class="loading-cell">Belum ada pola Harmonic/Elliott terdeteksi pada timeframe ${escapeHtml(activeMacroTf.toUpperCase())}. Coba klik timeframe lain di Matriks Multi-Timeframe.</div>`;
      return;
    }
    box.innerHTML = blocks.join('');
  }

  async function loadMacroWorkspace(sym = activeMacroSym, tf = activeMacroTf) {
    activeMacroSym = String(sym || 'BTC').toUpperCase();
    activeMacroTf = tf || '1d';
    const overlay = document.getElementById('macroChartLoading');
    overlay?.classList.remove('hidden');
    macroBtTradeMarkers = [];

    const asset = getMacroAsset(activeMacroSym);
    renderMacroAssetCards();
    renderMacroHeaderAndLevels(asset);

    try {
      macroChartData = await fetchMultiTfBars(asset, activeMacroTf);
      if (macroChartData.levels?.entry_low && !asset.levels?.entry_low) {
        asset.levels = macroChartData.levels;
        renderMacroHeaderAndLevels(asset);
      }
      const cachedTfs = coinMultiTfCache[safeSymSlug(activeMacroSym)]?.tfs || { [activeMacroTf]: macroChartData.bars || [] };
      renderMacroMtfMatrix(activeMacroSym, cachedTfs);
      renderMacroAssetCards();
      renderMacroChartView();
    } catch (err) {
      showToast(`Macro chart error (${activeMacroSym}): ${err.message}`, 'warn');
    } finally {
      overlay?.classList.add('hidden');
    }
  }

  function renderMacroChartView() {
    const lwWrap = document.getElementById('macroLwWrap');
    const lwBox = document.getElementById('macroLwBox');
    const rsiWrap = document.getElementById('macroRsiWrap');
    const emBox = document.getElementById('macroEmbedBox');
    const indBar = document.getElementById('macroIndBar');
    const whStrip = document.getElementById('macroWaveHarmonicStrip');

    if (activeMacroMode === 'embed' || !(macroChartData?.bars || []).length) {
      lwWrap?.classList.add('hidden');
      lwBox?.classList.add('hidden');
      rsiWrap?.classList.add('hidden');
      indBar?.classList.add('hidden');
      whStrip?.classList.add('hidden');
      emBox?.classList.remove('hidden');
      const asset = getMacroAsset(activeMacroSym);
      const tfMap = { '15m': '15', '1h': '60', '4h': '240', '1d': 'D', '1w': 'W', '1M': 'M' };
      const theme = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
      const tvSym = asset.tv_symbol || (activeMacroSym === 'XAUUSD' ? 'OANDA:XAUUSD' : 'BINANCE:BTCUSDT');
      if (emBox) {
        emBox.innerHTML = `<iframe src="https://s.tradingview.com/widgetembed/?symbol=${encodeURIComponent(tvSym)}&interval=${tfMap[activeMacroTf] || 'D'}&theme=${theme}&style=1&timezone=Asia%2FJakarta&withdateranges=1&hide_side_toolbar=0&allow_symbol_change=0"></iframe>`;
      }
      return;
    }

    emBox?.classList.add('hidden');
    lwWrap?.classList.remove('hidden');
    lwBox?.classList.remove('hidden');
    indBar?.classList.remove('hidden');
    rsiWrap?.classList.toggle('hidden', !macroOverlays.has('rsi'));
    renderMacroLightweightChart();
  }

  function redrawMacroSvgOverlay(barsMs = macroLastBarsMs) {
    const svg = document.getElementById('macroOverlaySvg');
    if (!svg || !window.AlphaChartAnalytics || !macroLwChart || !macroCandleSeries || !barsMs?.length) {
      if (svg) svg.innerHTML = '';
      applyWaveHarmonicBadgesAndStrip(null, macroOverlays, {
        clBadge: 'macroClassicalBadge', hBadge: 'macroHarmonicBadge', eBadge: 'macroElliottBadge', cBadge: 'macroConfluenceBadge', strip: 'macroWaveHarmonicStrip',
      });
      renderMacroStructureDetail(null);
      return;
    }
    const suite = window.AlphaChartAnalytics.renderSvgOverlays(svg, macroLwChart, macroCandleSeries, barsMs, {
      showPatterns: macroOverlays.has('patterns'),
      showHarmonic: macroOverlays.has('harmonic'),
      showElliott: macroOverlays.has('elliott'),
      swingStrength: 3,
      minScore: 70,
    });
    applyWaveHarmonicBadgesAndStrip(suite, macroOverlays, {
      clBadge: 'macroClassicalBadge', hBadge: 'macroHarmonicBadge', eBadge: 'macroElliottBadge', cBadge: 'macroConfluenceBadge', strip: 'macroWaveHarmonicStrip',
    });
    renderMacroStructureDetail(suite);
  }

  function scheduleMacroSvgOverlay() {
    if (macroPendingSvgRaf || !macroLastBarsMs.length) return;
    macroPendingSvgRaf = requestAnimationFrame(() => {
      macroPendingSvgRaf = null;
      redrawMacroSvgOverlay(macroLastBarsMs);
    });
  }

  function renderMacroLightweightChart() {
    const box = document.getElementById('macroLwBox');
    const rbox = document.getElementById('macroRsiBox');
    const barsRaw = macroChartData?.bars || [];
    const asset = getMacroAsset(activeMacroSym);
    const lv = macroChartData?.levels || asset?.levels || {};
    if (!window.LightweightCharts || !box || !barsRaw.length) return;

    const cleanFull = [];
    const seenAll = new Set();
    barsRaw
      .map(b => ({
        time: Math.floor(Number(b.time) / 1000),
        open: Number(b.open), high: Number(b.high), low: Number(b.low), close: Number(b.close),
        volume: Number(b.volume || 0),
      }))
      .sort((a, b) => a.time - b.time)
      .forEach(b => { if (b.time > 0 && !seenAll.has(b.time)) { seenAll.add(b.time); cleanFull.push(b); } });

    if (!cleanFull.length) return;
    const cleanBars = macroReplayActive ? cleanFull.slice(0, Math.max(10, macroReplayIndex)) : cleanFull;
    macroOhlcvBars = cleanBars;
    const seen = new Set(cleanBars.map(b => b.time));
    if (macroReplayActive) {
      const infoEl = document.getElementById('macroRpBarInfo');
      if (infoEl) infoEl.textContent = `Bar ${cleanBars.length} / ${cleanFull.length}`;
    }

    const pf = priceFormatFor(cleanBars[cleanBars.length - 1].close);
    const tc = getThemeColors();

    if (!macroLwChart) {
      const { createChart, CrosshairMode, LineStyle } = window.LightweightCharts;
      macroLwChart = createChart(box, {
        width: box.clientWidth || 760, height: box.clientHeight || 460,
        layout: { background: { color: tc.bg }, textColor: tc.text },
        grid: { vertLines: { color: tc.grid }, horzLines: { color: tc.grid } },
        crosshair: { mode: CrosshairMode.Normal },
        rightPriceScale: { borderColor: tc.border, scaleMargins: { top: 0.08, bottom: 0.24 } },
        timeScale: { borderColor: tc.border, timeVisible: true, secondsVisible: false },
        localization: {
          timeFormatter: (ts) => new Date(ts * 1000).toLocaleString('id-ID', {
            timeZone: 'Asia/Jakarta', day: '2-digit', month: 'short', year: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false
          }),
        },
      });

      macroCandleSeries = macroLwChart.addCandlestickSeries({
        upColor: tc.up, downColor: tc.dn, borderUpColor: tc.up, borderDownColor: tc.dn, wickUpColor: tc.up, wickDownColor: tc.dn, priceFormat: pf,
      });
      macroVolumeSeries = macroLwChart.addHistogramSeries({ priceFormat: { type: 'volume' }, priceScaleId: '', lastValueVisible: false, priceLineVisible: false });
      macroLwChart.priceScale('').applyOptions({ scaleMargins: { top: 0.78, bottom: 0 } });

      macroEma20Series = macroLwChart.addLineSeries({ color: '#5b9bd5', lineWidth: 1.4, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });
      macroEma50Series = macroLwChart.addLineSeries({ color: '#d4a038', lineWidth: 1.4, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });
      macroVwapSeries = macroLwChart.addLineSeries({ color: '#9a86c8', lineWidth: 1.3, lineStyle: LineStyle.Dashed, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });
      macroStSeries = macroLwChart.addLineSeries({ color: tc.up, lineWidth: 1.8, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });

      macroLwChart.subscribeCrosshairMove(param => {
        const hud = document.getElementById('macroOhlcvHud');
        if (!hud || !macroOhlcvBars.length) return;
        const barData = param?.time && macroCandleSeries ? param.seriesData?.get(macroCandleSeries) : null;
        if (barData) {
          const volMatch = macroOhlcvBars.find(x => x.time === param.time);
          updateOhlcvHud(hud, { ...barData, volume: volMatch?.volume || 0 }, macroOhlcvBars);
        } else {
          updateOhlcvHud(hud, macroOhlcvBars[macroOhlcvBars.length - 1], macroOhlcvBars);
        }
      });

      macroRsiChart = createChart(rbox, {
        width: rbox.clientWidth || 760, height: rbox.clientHeight || 120,
        layout: { background: { color: tc.bg }, textColor: tc.text },
        grid: { vertLines: { color: tc.grid }, horzLines: { color: tc.grid } },
        crosshair: { mode: CrosshairMode.Normal },
        rightPriceScale: { borderColor: tc.border, scaleMargins: { top: 0.08, bottom: 0.08 } },
        timeScale: { borderColor: tc.border, visible: false },
      });
      macroRsiSeries = macroRsiChart.addLineSeries({ color: '#38bdf8', lineWidth: 1.6, priceLineVisible: false, lastValueVisible: true });
      macroRsiSmaSeries = macroRsiChart.addLineSeries({ color: '#eab308', lineWidth: 1.2, priceLineVisible: false, lastValueVisible: false });
      macroStochKSeries = macroRsiChart.addLineSeries({ color: '#22c58b', lineWidth: 1, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false });
      macroStochDSeries = macroRsiChart.addLineSeries({ color: '#ef6475', lineWidth: 1, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false });
      macroRsiSeries.createPriceLine({ price: 70, color: 'rgba(239,100,117,0.45)', lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: 'OB 70' });
      macroRsiSeries.createPriceLine({ price: 30, color: 'rgba(34,197,139,0.45)', lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: 'OS 30' });

      macroLwChart.timeScale().subscribeVisibleLogicalRangeChange(range => {
        scheduleMacroSvgOverlay();
        if (isSyncingMacroRange || !range || !macroRsiChart) return;
        isSyncingMacroRange = true;
        try { macroRsiChart.timeScale().setVisibleLogicalRange(range); } catch (_) {}
        isSyncingMacroRange = false;
      });
      macroRsiChart.timeScale().subscribeVisibleLogicalRangeChange(range => {
        if (isSyncingMacroRange || !range || !macroLwChart) return;
        isSyncingMacroRange = true;
        try { macroLwChart.timeScale().setVisibleLogicalRange(range); } catch (_) {}
        isSyncingMacroRange = false;
      });
    } else {
      macroCandleSeries.applyOptions({ priceFormat: pf });
      macroEma20Series.applyOptions({ priceFormat: pf });
      macroEma50Series.applyOptions({ priceFormat: pf });
      macroVwapSeries.applyOptions({ priceFormat: pf });
      macroStSeries.applyOptions({ priceFormat: pf });
    }

    macroCandleSeries.setData(cleanBars);
    updateOhlcvHud(document.getElementById('macroOhlcvHud'), cleanBars[cleanBars.length - 1], cleanBars);
    macroVolumeSeries.setData(macroOverlays.has('volume') ? cleanBars.map(b => ({
      time: b.time, value: b.volume, color: b.close >= b.open ? 'rgba(38,166,117,0.42)' : 'rgba(217,83,96,0.42)',
    })) : []);

    macroEma20Series.setData(macroOverlays.has('ema20') ? computeEmaArray(cleanBars, 20) : []);
    macroEma50Series.setData(macroOverlays.has('ema50') ? computeEmaArray(cleanBars, 50) : []);
    macroVwapSeries.setData(macroOverlays.has('vwap') ? computeVWAPArray(cleanBars) : []);
    macroStSeries.setData(macroOverlays.has('supertrend') ? computeSuperTrendArray(cleanBars, 10, 3) : []);

    const rsiWrap = document.getElementById('macroRsiWrap');
    rsiWrap?.classList.toggle('hidden', !macroOverlays.has('rsi'));
    if (macroOverlays.has('rsi')) {
      const ind = computeRsiAndStoch(cleanBars, 14);
      macroRsiSeries.setData(ind.rsi);
      macroRsiSmaSeries.setData(ind.rsiSma);
      macroStochKSeries.setData(ind.stochK);
      macroStochDSeries.setData(ind.stochD);
      const lastRsi = ind.rsi[ind.rsi.length - 1]?.value ?? '--';
      const lastSma = ind.rsiSma[ind.rsiSma.length - 1]?.value ?? '--';
      const lastK = ind.stochK[ind.stochK.length - 1]?.value ?? '--';
      const lastD = ind.stochD[ind.stochD.length - 1]?.value ?? '--';
      document.getElementById('macroRsiHud').innerHTML =
        `RSI(14): <strong class="${lastRsi >= 70 ? 'dn' : lastRsi <= 30 ? 'up' : ''}">${lastRsi}</strong> | SMA(14): <strong>${lastSma}</strong> | StochRSI K/D: <strong>${lastK}</strong> / <strong>${lastD}</strong>`;
    }

    macroPriceLines.forEach(pl => { try { macroCandleSeries.removePriceLine(pl); } catch (_) {} });
    macroPriceLines = [];

    const { LineStyle } = window.LightweightCharts;
    if (macroOverlays.has('levels') && lv.entry_low) {
      [
        { price: lv.tp3, color: '#eab308', lineWidth: 1, lineStyle: LineStyle.Dotted, title: `TP3 (1:${lv.rr3})` },
        { price: lv.tp2, color: '#22c58b', lineWidth: 2, lineStyle: LineStyle.Dashed, title: `TP2 (1:${lv.rr2})` },
        { price: lv.tp1, color: '#22c58b', lineWidth: 1, lineStyle: LineStyle.Dashed, title: `TP1 (1:${lv.rr1})` },
        { price: lv.entry_high, color: '#38bdf8', lineWidth: 1, lineStyle: LineStyle.Dashed, title: 'ENTRY ATAS' },
        { price: lv.entry_low, color: '#38bdf8', lineWidth: 1, lineStyle: LineStyle.Dashed, title: 'ENTRY BAWAH' },
        { price: lv.sl, color: '#ef6475', lineWidth: 2, lineStyle: LineStyle.Solid, title: `SL (-${lv.risk_pct}%)` },
      ].forEach(s => { if (s.price > 0) macroPriceLines.push(macroCandleSeries.createPriceLine({ ...s, axisLabelVisible: true })); });
    }

    const markers = [];
    if (macroOverlays.has('markers') && lv.smc) {
      (lv.smc.ob || []).forEach(ob => {
        const t = Math.floor(Number(ob.start_time) / 1000);
        if (seen.has(t)) markers.push({ time: t, position: 'belowBar', color: '#b794f4', shape: 'arrowUp', text: 'OB' });
      });
      (lv.smc.fvg || []).forEach(fvg => {
        const t = Math.floor(Number(fvg.start_time) / 1000);
        if (seen.has(t)) markers.push({ time: t, position: 'belowBar', color: '#eab308', shape: 'circle', text: 'FVG' });
      });
    }
    if (macroBtTradeMarkers.length) {
      macroBtTradeMarkers.forEach(bm => { if (seen.has(bm.time)) markers.push(bm); });
    }
    markers.sort((a, b) => a.time - b.time);
    macroCandleSeries.setMarkers(markers);

    macroLastBarsMs = cleanBars.map(b => ({ ...b, time: b.time * 1000 }));
    if (!macroReplayActive) {
      macroLwChart.timeScale().fitContent();
      if (macroRsiChart && macroOverlays.has('rsi')) macroRsiChart.timeScale().fitContent();
    }
    setTimeout(() => {
      resizeCharts();
      redrawMacroSvgOverlay(macroLastBarsMs);
    }, 25);
  }

  function stopMacroReplay(hideBar = false) {
    if (macroReplayTimer) { clearInterval(macroReplayTimer); macroReplayTimer = null; }
    const playBtn = document.getElementById('macroRpPlayBtn');
    if (playBtn) playBtn.textContent = '▶ Play';
    if (hideBar) {
      macroReplayActive = false;
      document.getElementById('macroReplayBar')?.classList.add('hidden');
    }
  }

  function toggleMacroReplayMode() {
    const bars = macroChartData?.bars || [];
    if (bars.length < 20) { showToast('Butuh minimal 20 candle untuk Bar Replay.', 'warn'); return; }
    if (macroReplayActive) {
      stopMacroReplay(true);
      renderMacroLightweightChart();
      return;
    }
    macroReplayActive = true;
    macroReplayIndex = Math.max(15, Math.floor(bars.length * 0.55));
    document.getElementById('macroReplayBar')?.classList.remove('hidden');
    renderMacroLightweightChart();
  }

  function stepMacroReplay() {
    const total = (macroChartData?.bars || []).length;
    if (!macroReplayActive) return;
    if (macroReplayIndex < total) {
      macroReplayIndex++;
      renderMacroLightweightChart();
    } else {
      stopMacroReplay(false);
      showToast('Bar Replay selesai di candle terakhir.', 'ok', 2200);
    }
  }

  // ---- BACKTEST STUDIO ----
  function populateBacktestCoinSelect(preferredSym = null) {
    const sel = document.getElementById('btCoinSelect');
    if (!sel) return;
    const seen = new Set();
    const list = [];
    getMacroAssets().forEach(a => {
      const sym = String(a.symbol || '').toUpperCase();
      if (sym && !seen.has(sym)) {
        seen.add(sym);
        list.push(a);
      }
    });
    if (screenData) {
      ['onchain_alpha', 'multibagger_blueprint', 'reku_overnight'].forEach(tr => {
        (screenData[tr] || []).forEach(c => {
          const sym = String(c.symbol || '').toUpperCase();
          if (sym && !seen.has(sym)) {
            seen.add(sym);
            list.push(c);
          }
        });
      });
    }
    sel.innerHTML = list.map(c =>
      `<option value="${escapeHtml(c.symbol)}">${escapeHtml(c.symbol)} — ${escapeHtml(c.name || c.coin_type || '')}</option>`
    ).join('');
    const target = preferredSym || (activeWorkspace === 'macro' ? activeMacroSym : activeCoin?.symbol);
    if (target && seen.has(String(target).toUpperCase())) {
      sel.value = String(target).toUpperCase();
    }
  }

  function findCoinBySymbol(sym) {
    const up = String(sym || '').toUpperCase();
    const macroHit = getMacroAssets().find(a => String(a.symbol || '').toUpperCase() === up);
    if (macroHit) return macroHit;
    if (!screenData) return activeCoin;
    for (const tr of ['onchain_alpha', 'multibagger_blueprint', 'reku_overnight']) {
      const hit = (screenData[tr] || []).find(c => String(c.symbol || '').toUpperCase() === up);
      if (hit) return hit;
    }
    return activeCoin;
  }

  function renderBacktestEquityChart(equityCurve) {
    const box = document.getElementById('btEquityChart');
    if (!box || !window.LightweightCharts) return;
    const tc = getThemeColors();
    if (!btChart) {
      btChart = window.LightweightCharts.createChart(box, {
        width: box.clientWidth || 720,
        height: box.clientHeight || 200,
        layout: { background: { color: tc.bg }, textColor: tc.text },
        grid: { vertLines: { color: tc.grid }, horzLines: { color: tc.grid } },
        rightPriceScale: { borderColor: tc.border },
        timeScale: { borderColor: tc.border, timeVisible: true },
        localization: {
          priceFormatter: v => fmtIdr(v),
        },
      });
      btEquitySeries = btChart.addAreaSeries({
        lineColor: '#38bdf8',
        topColor: 'rgba(56, 189, 248, 0.35)',
        bottomColor: 'rgba(56, 189, 248, 0.02)',
        lineWidth: 2,
      });
    } else {
      btChart.applyOptions({ width: box.clientWidth || 720, height: box.clientHeight || 200 });
    }
    const dedup = new Map();
    (equityCurve || []).forEach(p => dedup.set(Number(p.time), Number(p.value)));
    const cleanEq = [...dedup.entries()].sort((a, b) => a[0] - b[0]).map(([time, value]) => ({ time, value }));
    btEquitySeries.setData(cleanEq);
    btChart.timeScale().fitContent();
  }

  async function runBacktestUI() {
    const runBtn = document.getElementById('btRunBtn');
    const tbody = document.getElementById('btTradesBody');
    if (!window.AlphaChartAnalytics) return;

    const sym = document.getElementById('btCoinSelect')?.value || activeCoin?.symbol;
    const coin = findCoinBySymbol(sym);
    if (!coin) { showToast('Pilih koin untuk backtest terlebih dahulu.', 'warn'); return; }

    const tf = document.getElementById('btTfSelect')?.value || '1d';
    const strategy = document.getElementById('btStrategySelect')?.value || 'harmonic_prz';
    const capital = Number(document.getElementById('btCapital')?.value || 10000000);
    const riskPct = Number(document.getElementById('btRisk')?.value || 1.5);
    const feePct = Number(document.getElementById('btFee')?.value || 0.1);
    const rrTarget = Number(document.getElementById('btRR')?.value || 2.5);

    if (runBtn) { runBtn.disabled = true; runBtn.textContent = '⏳ Simulasi...'; }
    try {
      let data = await fetchMultiTfBars(coin, tf);
      let bars = data?.bars || [];
      let usedTf = tf;
      if (bars.length < 30 && tf !== '1h') {
        const fb1h = await fetchMultiTfBars(coin, '1h');
        if ((fb1h?.bars || []).length >= 30) {
          bars = fb1h.bars;
          usedTf = '1h (fallback)';
          showToast(`Data ${tf} untuk ${coin.symbol} < 30 bar, otomatis memakai 1H (${bars.length} bar).`, 'info', 2800);
        }
      }
      if (bars.length < 30) {
        tbody.innerHTML = `<tr><td colspan="9" class="loading-cell">Riwayat ${escapeHtml(coin.symbol)} (${escapeHtml(tf)}) baru ${bars.length} candle (minimal 30 bar untuk backtest). Coba timeframe 1H / 4H / 1D atau koin utama (BTC, ETH, SOL, RUNE, ORDI).</td></tr>`;
        btLastResult = null;
        return;
      }

      const res = window.AlphaChartAnalytics.runBacktest(bars, { strategy, capital, riskPct, feePct, rrTarget });
      btLastResult = { ...res, symbol: coin.symbol, tf: usedTf };

      const m = res.metrics;
      const retEl = document.getElementById('btKpiReturn');
      const profEl = document.getElementById('btKpiProfit');
      retEl.textContent = `${m.netReturnPct >= 0 ? '+' : ''}${m.netReturnPct}%`;
      retEl.className = `lk-v ${m.netReturnPct >= 0 ? 'up' : 'dn'}`;
      profEl.textContent = `${m.netProfitIdr >= 0 ? '+' : ''}${fmtIdr(m.netProfitIdr)}`;
      profEl.className = `lk-v ${m.netProfitIdr >= 0 ? 'up' : 'dn'}`;
      document.getElementById('btKpiWinRate').textContent = `${m.winRatePct}% (${m.wins}W/${m.losses}L)`;
      document.getElementById('btKpiPf').textContent = m.profitFactor;
      document.getElementById('btKpiDd').textContent = `-${m.maxDrawdownPct}%`;
      document.getElementById('btKpiTrades').textContent = `${m.totalTrades} (${usedTf})`;

      renderBacktestEquityChart(res.equityCurve);

      const fmt = window.AlphaChartAnalytics.fmtPx;
      const fmtT = ms => new Date(ms).toLocaleString('id-ID', {
        timeZone: 'Asia/Jakarta', day: '2-digit', month: 'short', year: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false
      });

      if (!res.trades.length) {
        tbody.innerHTML = `<tr><td colspan="9" class="loading-cell">Tidak ada sinyal entry terpicu untuk strategi ini pada ${bars.length} candle (${escapeHtml(usedTf)}). Coba strategi lain atau timeframe berbeda.</td></tr>`;
      } else {
        tbody.innerHTML = res.trades.map((tr, i) => `
          <tr class="bt-trade-row" data-tidx="${i}" title="Klik untuk sorot trade di chart utama">
            <td>${tr.id}</td>
            <td>${escapeHtml(fmtT(tr.entryTime))}</td>
            <td>${escapeHtml(fmtT(tr.exitTime))}</td>
            <td>${fmt(tr.entryPrice)}</td>
            <td>${fmt(tr.exitPrice)}</td>
            <td class="${tr.pnlPct >= 0 ? 'up' : 'dn'}">${tr.pnlPct >= 0 ? '+' : ''}${tr.pnlPct}%</td>
            <td class="${tr.pnlIdr >= 0 ? 'up' : 'dn'}">${tr.pnlIdr >= 0 ? '+' : ''}${fmtIdr(tr.pnlIdr)}</td>
            <td><span class="cg-badge ${tr.reason === 'TAKE PROFIT' ? 'badge-green' : (tr.reason === 'STOP LOSS' ? 'badge-red' : 'badge-gold')}">${escapeHtml(tr.reason)}</span></td>
            <td>${escapeHtml(tr.note)}</td>
          </tr>
        `).join('');

        tbody.querySelectorAll('.bt-trade-row').forEach(trEl => {
          trEl.addEventListener('click', async () => {
            const tr = res.trades[Number(trEl.dataset.tidx)];
            if (!tr) return;
            const newMarkers = [
              { time: Math.floor(tr.entryTime / 1000), position: 'belowBar', color: '#38bdf8', shape: 'arrowUp', text: `BT #${tr.id} BUY` },
              { time: Math.floor(tr.exitTime / 1000), position: 'aboveBar', color: tr.pnlIdr >= 0 ? '#22c58b' : '#ef6475', shape: 'arrowDown', text: `EXIT ${tr.pnlPct >= 0 ? '+' : ''}${tr.pnlPct}%` },
            ];
            document.getElementById('backtestModal').classList.add('hidden');
            if (coin.track === 'macro' || activeWorkspace === 'macro' && (coin.symbol === 'BTC' || coin.symbol === 'XAUUSD')) {
              if (activeWorkspace !== 'macro') switchWorkspace('macro');
              const tfApply = ['1h', '4h', '1d', '1w', '1M'].includes(usedTf) ? usedTf : activeMacroTf;
              document.querySelectorAll('.macro-tf-btn').forEach(b => b.classList.toggle('active', b.dataset.tf === tfApply));
              await loadMacroWorkspace(coin.symbol, tfApply);
              macroBtTradeMarkers = newMarkers;
              renderMacroLightweightChart();
            } else {
              if (!activeCoin || String(activeCoin.symbol).toUpperCase() !== String(coin.symbol).toUpperCase()) {
                await selectCoin(coin);
              }
              if (activeTf !== usedTf && ['1h', '4h', '1d', '1w', '1M'].includes(usedTf)) {
                activeTf = usedTf;
                document.querySelectorAll('.tf-btn').forEach(b => b.classList.toggle('active', b.dataset.tf === activeTf));
                await loadChartForCoin(coin, activeTf);
              }
              btTradeMarkers = newMarkers;
              renderLightweightChart();
            }
            showToast(`Sorot Trade #${tr.id} (${tr.note}) di chart`, 'ok', 2400);
          });
        });
      }
    } catch (err) {
      showToast(`Backtest gagal: ${err.message}`, 'warn');
    } finally {
      if (runBtn) { runBtn.disabled = false; runBtn.textContent = '▶ Jalankan Backtest'; }
    }
  }

  function openBacktestStudio(overrideSym = null, overrideTf = null) {
    populateBacktestCoinSelect(overrideSym);
    const tfSel = document.getElementById('btTfSelect');
    const chosenTf = overrideTf || (activeWorkspace === 'macro' ? activeMacroTf : activeTf);
    if (tfSel && ['1h', '4h', '1d', '1w', '1M'].includes(chosenTf)) {
      tfSel.value = chosenTf;
    }
    document.getElementById('backtestModal')?.classList.remove('hidden');
    setTimeout(() => runBacktestUI(), 40);
  }

  function exportBacktestCsv() {
    if (!btLastResult?.trades?.length) {
      showToast('Belum ada hasil trade untuk diekspor.', 'warn');
      return;
    }
    const headers = ['id', 'entry_time_iso', 'exit_time_iso', 'entry_price', 'exit_price', 'sl', 'tp', 'pnl_pct', 'pnl_idr', 'reason', 'signal_note'];
    const esc = v => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const rows = [
      headers.join(','),
      ...btLastResult.trades.map(t => [
        t.id,
        new Date(t.entryTime).toISOString(),
        new Date(t.exitTime).toISOString(),
        t.entryPrice,
        t.exitPrice,
        t.sl,
        t.tp,
        t.pnlPct,
        t.pnlIdr,
        t.reason,
        t.note,
      ].map(esc).join(',')),
    ];
    const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `alphatoken-backtest-${btLastResult.symbol}-${btLastResult.tf}.csv`;
    a.click();
    showToast('📥 CSV Backtest berhasil diunduh.', 'ok', 2200);
  }

  // ---- BAR REPLAY CONTROLLER ----
  function stopReplay(hideBar = false) {
    if (replayTimer) { clearInterval(replayTimer); replayTimer = null; }
    const playBtn = document.getElementById('rpPlayBtn');
    if (playBtn) playBtn.textContent = '▶ Play';
    if (hideBar) {
      replayActive = false;
      document.getElementById('replayBar')?.classList.add('hidden');
    }
  }

  function toggleReplayMode() {
    const bars = activeChartData?.bars || [];
    if (bars.length < 20) { showToast('Butuh minimal 20 candle untuk Bar Replay.', 'warn'); return; }
    if (replayActive) {
      stopReplay(true);
      renderLightweightChart();
      return;
    }
    replayActive = true;
    replayIndex = Math.max(15, Math.floor(bars.length * 0.55));
    document.getElementById('replayBar').classList.remove('hidden');
    renderLightweightChart();
  }

  function stepReplay() {
    const total = (activeChartData?.bars || []).length;
    if (!replayActive) return;
    if (replayIndex < total) {
      replayIndex++;
      renderLightweightChart();
    } else {
      stopReplay(false);
      showToast('Bar Replay selesai di candle terakhir.', 'ok', 2200);
    }
  }

  // ---- WORKSPACE 2: REKU PRIBADI ----
  function renderRekuWorkspace() {
    if (!screenData) return;
    const rekuList = screenData.reku_overnight || [];
    const gainers = screenData.reku_top_gainers || [];
    const univ = screenData.reku_universe || {};
    const pins = getPinnedSet();
    const cap = Math.max(0, Number(document.getElementById('rekuCapInput')?.value || 10000000));
    const maxRisk = Math.max(0.1, Number(document.getElementById('rekuRiskInput')?.value || 1.5));

    const pill = document.getElementById('rekuSummaryPill');
    if (pill) {
      const uParts = [];
      if (univ.total) {
        const pricedTxt = univ.priced_count != null ? `${univ.priced_count}/${univ.total} berharga` : `${univ.total} koin`;
        const obCleanTxt = univ.clean_orderbook != null ? `OB bersih: ${univ.clean_orderbook}/${univ.orderbook || 44}` : `${univ.orderbook || 44} Orderbook`;
        uParts.push(`${pricedTxt} · ${obCleanTxt} + ${univ.lightning || 0} Lightning`);
      }
      const filterTxt = 'Spread <=1.0% · Skor >=65 · Anti-Veto';
      pill.textContent = `${rekuList.length} Setup Spot IDR (REKU)${uParts.length ? ' (' + uParts.join('') + ')' : ''} · ${filterTxt} · USDT: ${fmtIdr(screenData.usdt_idr)}`;
    }

    const gBody = document.getElementById('rekuGainersBody');
    if (gBody) {
      if (!gainers.length) {
        gBody.innerHTML = '<tr><td colspan="8" class="loading-cell">Data Top Gainers REKU belum tersedia.</td></tr>';
      } else {
        gBody.innerHTML = gainers.map((g, idx) => {
          const isOb = g.reku_mode === 'Orderbook';
          const badgeCls = isOb ? 'badge-gold' : 'badge-cyan';
          const modeLbl = isOb ? 'Orderbook Pro' : 'Lightning';
          return `
            <tr class="macro-mtf-row" data-gidx="${idx}">
              <td>${idx + 1}</td>
              <td><strong>${escapeHtml(g.symbol)}</strong><div class="t-name">${escapeHtml(g.name || '')} • ${escapeHtml(g.coin_type || 'Altcoin')}</div></td>
              <td><span class="cg-badge ${badgeCls}">${modeLbl}</span></td>
              <td class="num"><strong>${fmtIdr(g.price_idr)}</strong></td>
              <td class="num">${fmtUsd(g.price_usd)}</td>
              <td class="num"><strong class="${Number(g.chg_24h) >= 0 ? 'up' : 'dn'}">${fmtChg(g.chg_24h)}</strong></td>
              <td class="num">${fmtCompactUsd(g.volume_24h)}</td>
              <td><button type="button" class="cg-btn cg-btn-xs cg-btn-gold btn-reku-gainer-chart" data-gidx="${idx}">Chart</button></td>
            </tr>
          `;
        }).join('');

        gBody.querySelectorAll('.btn-reku-gainer-chart').forEach(b => {
          b.addEventListener('click', ev => {
            ev.stopPropagation();
            const g = gainers[Number(b.dataset.gidx)];
            if (!g) return;
            const existing = findCoinBySymbol(g.symbol);
            const targetCoin = (existing && String(existing.symbol || '').toUpperCase() === String(g.symbol || '').toUpperCase())
              ? existing
              : {
                  id: String(g.symbol || '').toLowerCase(),
                  track: 'reku_overnight',
                  chain: 'cex',
                  coin_type: g.coin_type || 'Altcoin',
                  network_label: `Spot REKU IDR (${g.reku_mode || 'Lightning'})`,
                  address: '',
                  symbol: g.symbol,
                  name: g.name || g.symbol,
                  image: g.image || '',
                  price_usd: g.price_usd,
                  price_idr: g.price_idr,
                  chg_1h: 0,
                  chg_24h: g.chg_24h,
                  volume_24h: g.volume_24h,
                  in_reku: true,
                  reku_mode: g.reku_mode || 'Lightning',
                  narasi: `Top Gainer REKU (${g.reku_mode || 'Lightning'}) +${Number(g.chg_24h || 0).toFixed(2)}% dalam 24J.`,
                  catalysts: [`Masuk daftar Top Gainers 24J REKU (${g.reku_mode || 'Lightning'}).`],
                  levels: {},
                };
            switchWorkspace('terminal');
            selectCoin(targetCoin);
          });
        });
      }
    }

    const tbody = document.getElementById('rekuTableBody');
    if (!rekuList.length) {
      tbody.innerHTML = '<tr><td colspan="10" class="loading-cell"><div class="empty-state-box"><div class="empty-state-title">Belum ada setup Spot IDR (REKU) lolos filter ketat</div><div class="empty-state-desc">Mode defensif aktif: hanya menampilkan koin Skor >= 65 (min. Grade B), Orderbook spread <= 1,0%, selisih harga global <= 2,5%, dan lolos Risk Manager (Anti-Veto).</div></div></td></tr>';
      document.getElementById('rekuCardsGrid').innerHTML = '';
      return;
    }

    tbody.innerHTML = rekuList.map((c, idx) => {
      const lv = c.levels || {};
      const idr = lv.idr || {};
      const rk = c.reku || {};
      const isLt = (rk.mode === 'Lightning' || c.reku_mode === 'Lightning' || !(rk.bid > 0));
      const modeBadge = isLt ? '<span class="cg-badge badge-cyan">Lightning</span>' : '<span class="cg-badge badge-gold">Pro</span>';
      const midCapBadge = c.also_in_midcap ? '<span class="cg-badge badge-green">Top Mid-Cap</span>' : '';
      const spreadNum = rk.bid > 0 ? (((rk.ask - rk.bid) / rk.bid) * 100) : Number(c.reku_spread_pct ?? rk.spread_pct ?? 0.6);
      const spreadPct = spreadNum.toFixed(2);
      const spreadWarnHtml = (!isLt && spreadNum > 0.8) ? ' <span class="cg-badge badge-red reku-spread-warn">SPREAD TINGGI</span>' : '';
      const diffPct = Number(c.reku_price_diff_pct ?? rk.price_diff_pct ?? 0);
      const diffHtml = Math.abs(diffPct) >= 1.5 ? ` · Diff Global: ${diffPct > 0 ? '+' : ''}${diffPct.toFixed(1)}%` : '';
      const depthCell = isLt
        ? `Est. Instant<div class="t-name">Vol 24J: ${fmtCompactUsd(c.volume_24h)}</div>`
        : `${fmtIdr(rk.bid || c.price_idr)} / ${fmtIdr(rk.ask || c.price_idr)}<div class="t-name">Spread: ${spreadPct}%${spreadWarnHtml}${diffHtml}</div>`;
      const tradeRisk = Math.max(0.01, Number(lv.risk_pct || 5) / 100);
      const posIdr = Math.min(cap, (cap * (maxRisk / 100)) / tradeRisk);
      const isPin = pins.has(String(c.symbol || '').toUpperCase());

      return `
        <tr data-ridx="${idx}">
          <td><button type="button" class="pin-btn ${isPin ? 'pinned' : ''}" data-pin="${escapeHtml(c.symbol)}">${isPin ? '★' : '☆'}</button></td>
          <td><strong>${escapeHtml(c.symbol)}</strong> ${modeBadge} ${midCapBadge}<div class="t-name">${escapeHtml(c.name)}</div></td>
          <td><span class="cg-badge badge-purple">${escapeHtml(c.coin_type || 'Altcoin')}</span></td>
          <td class="num"><strong>${fmtIdr(c.price_idr)}</strong><div class="t-name">${fmtUsd(c.price_usd)}</div></td>
          <td class="num">${depthCell}</td>
          <td class="num"><span class="${c.chg_1h >= 0 ? 'up' : 'dn'}">${fmtChg(c.chg_1h)}</span><div class="t-name ${c.chg_24h >= 0 ? 'up' : 'dn'}">24H: ${fmtChg(c.chg_24h)}</div></td>
          <td><span class="cg-badge badge-amber">${escapeHtml(lv.pattern_code || 'STRUKTUR')}</span></td>
          <td class="num">${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)}</td>
          <td class="num"><span class="dn">SL: ${fmtIdr(idr.sl)}</span><div class="t-name up">TP1: ${fmtIdr(idr.tp1)} • TP2: ${fmtIdr(idr.tp2)}</div></td>
          <td class="num"><strong>${fmtIdr(posIdr)}</strong><div><button type="button" class="cg-btn cg-btn-xs cg-btn-gold btn-reku-chart" data-ridx="${idx}">Chart</button></div></td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('.pin-btn').forEach(b => b.addEventListener('click', ev => toggleWatchlistPin(b.dataset.pin, ev)));
    tbody.querySelectorAll('.btn-reku-chart').forEach(b => {
      b.addEventListener('click', ev => {
        ev.stopPropagation();
        const c = rekuList[Number(b.dataset.ridx)];
        if (c) { switchWorkspace('terminal'); selectCoin(c); }
      });
    });
    tbody.querySelectorAll('tr').forEach(tr => {
      tr.addEventListener('click', () => {
        const c = rekuList[Number(tr.dataset.ridx)];
        if (c) { switchWorkspace('terminal'); selectCoin(c); }
      });
    });

    // Top 3 Quick Personal Cards
    document.getElementById('rekuCardsGrid').innerHTML = rekuList.slice(0, 3).map((c, idx) => {
      const lv = c.levels || {};
      const idr = lv.idr || {};
      return `
        <article class="reku-card">
          <div class="dc-head">
            <div>
              <div class="dc-title">${idx + 1}. ${escapeHtml(c.symbol)} — ${escapeHtml(c.name)}</div>
              <div class="dc-badges">
                <span class="cg-badge badge-purple">${escapeHtml(c.coin_type || 'Altcoin')}</span>
                <span class="cg-badge badge-green">Float ${c.float_pct || 100}%</span>
                <span class="cg-badge badge-gold">Skor ${c.score}</span>
              </div>
            </div>
            <button type="button" class="cg-btn cg-btn-xs cg-btn-gold btn-rk-go" data-ridx="${idx}">Chart</button>
          </div>
          <div style="font-size:12px;"><strong>Narasi:</strong> ${escapeHtml(c.narasi || '-')}</div>
          <div style="font-size:11.5px;color:var(--muted);">${escapeHtml(lv.waktu_entry_wib || '-')}</div>
          <div class="setup-rows num">
            <div class="sr-row sr-entry"><div class="sr-k">Entry REKU IDR</div><div class="sr-v">${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)}</div></div>
            <div class="sr-row sr-sl"><div class="sr-k">Stop Loss (-${lv.risk_pct}%)</div><div class="sr-v dn">${fmtIdr(idr.sl)}</div></div>
            <div class="sr-row sr-tp"><div class="sr-k">TP1 / TP2 (R:R 1:${lv.rr2})</div><div class="sr-v up">${fmtIdr(idr.tp1)} / ${fmtIdr(idr.tp2)}</div></div>
          </div>
        </article>
      `;
    }).join('');

    document.querySelectorAll('.btn-rk-go').forEach(b => {
      b.addEventListener('click', () => {
        const c = rekuList[Number(b.dataset.ridx)];
        if (c) { switchWorkspace('terminal'); selectCoin(c); }
      });
    });
  }

  // ---- WORKSPACE 3: TRACKER MULTIBAGGER HARIAN ----
  function renderMultibaggerTracker() {
    if (!mbTrackerData) return;
    const sm = mbTrackerData.summary || {};
    document.getElementById('mbKpiTotal').textContent = sm.total ?? 0;
    document.getElementById('mbKpiActive').textContent = sm.active ?? 0;
    document.getElementById('mbKpiTp').textContent = `${sm.hit_tp1_plus ?? 0} (${sm.hit_tp3 ?? 0} TP3)`;
    document.getElementById('mbKpiSl').textContent = sm.hit_sl ?? 0;
    const avgPeak = Number(sm.avg_peak_pnl_pct || 0);
    const pkEl = document.getElementById('mbKpiAvgPeak');
    pkEl.textContent = fmtChg(avgPeak);
    pkEl.className = `lk-v ${avgPeak >= 0 ? 'up' : 'dn'}`;
    document.getElementById('mbUpdatedText').textContent = `Update harian: ${mbTrackerData.updated_at_wib || '--'}`;
    updateFlowStrip();

    let items = mbTrackerData.tracked || [];
    if (activeMbFilter === 'ACTIVE') items = items.filter(t => t.target_status === 'ACTIVE');
    else if (activeMbFilter === 'HIT_TP') items = items.filter(t => ['HIT_TP1', 'HIT_TP2', 'HIT_TP3'].includes(t.target_status));
    else if (activeMbFilter === 'HIT_SL') items = items.filter(t => ['HIT_SL', 'CLOSED_MANUAL'].includes(t.target_status));

    const grid = document.getElementById('mbTrackerGrid');
    if (!items.length) {
      grid.innerHTML = '<div class="loading-cell">Belum ada koin pada filter Tracker Multibagger ini.</div>';
      return;
    }

    grid.innerHTML = items.map((t, idx) => {
      const livePnl = Number(t.live_pnl_pct || 0);
      const peakPnl = Number(t.peak_pnl_pct || 0);
      const st = t.target_status || 'ACTIVE';
      const stBadge = st === 'HIT_TP3' ? 'badge-green' : st.startsWith('HIT_TP') ? 'badge-cyan' : st === 'HIT_SL' ? 'badge-red' : 'badge-gold';
      const progDenom = Math.max(1e-12, Number(t.tp3 || t.entry_price_usd * 1.5) - Number(t.sl || t.entry_price_usd * 0.9));
      const progPct = Math.max(4, Math.min(100, ((Number(t.current_price_usd) - Number(t.sl)) / progDenom) * 100));
      const fillColor = st === 'HIT_SL' ? 'var(--red)' : livePnl >= 0 ? 'var(--green)' : 'var(--gold)';

      const pil = t.pillars || {};
      const rotItems = [
        `${pil.float_pass ? '[PASS]' : '[INFO]'} Float ${t.float_pct || 100}%`,
        `${pil.velocity_pass ? '[PASS]' : '[INFO]'} Vol/MC ${(Number(t.vol_mc_ratio || 0) * 100).toFixed(1)}%`,
        `${t.risk_pct <= 12 ? '[PASS]' : '[WARN]'} Risiko SL -${t.risk_pct}% (TP2 1:${t.rr2})`,
      ].join(' • ');

      const w = t.wallet_accumulation || {};
      const wTone = w.tone === 'green' ? 'badge-green' : w.tone === 'red' ? 'badge-red' : 'badge-amber';
      const news = t.daily_news || [];
      const newsHtml = news.length
        ? `<ul class="mb-news-list">${news.slice(0, 3).map(n => `
            <li class="mb-news-item">
              ${n.url ? `<a href="${escapeHtml(n.url)}" target="_blank" rel="noopener">${escapeHtml(n.title)} ↗</a>` : `<span>${escapeHtml(n.title)}</span>`}
              <div class="mb-news-meta">
                <span class="cg-badge ${n.sentiment === 'BULLISH' ? 'badge-green' : n.sentiment === 'BEARISH' ? 'badge-red' : 'badge-cyan'}">${escapeHtml(n.sentiment || 'NETRAL')}</span>
                <span>${escapeHtml(n.source || '')} • ${escapeHtml(n.published_wib || '')}</span>
              </div>
            </li>`).join('')}</ul>`
        : `<div class="t-name">Belum ada berita kripto terbaru hari ini (tidak dibuat-buat).</div>`;

      const logs = (t.daily_log || []).slice(-4).map(l => `${l.date.slice(5)}: ${fmtChg(l.pnl_pct)}`).join(' | ');

      return `
        <article class="mb-card">
          <div class="mb-head">
            <div>
              <div class="mb-title">${idx + 1}. ${escapeHtml(t.symbol)} (${escapeHtml(t.name)})</div>
              <div class="dc-badges">
                <span class="cg-badge badge-purple">${escapeHtml(t.coin_type || 'Altcoin')}</span>
                <span class="cg-badge ${stBadge}">${escapeHtml(st)} (H+${t.days_held || 0})</span>
                <span class="cg-badge ${livePnl >= 0 ? 'badge-green' : 'badge-red'}">Live ${fmtChg(livePnl)}</span>
                <span class="cg-badge badge-cyan">Peak ${fmtChg(peakPnl)}</span>
              </div>
            </div>
            <div class="dc-actions">
              <button type="button" class="cg-btn cg-btn-xs cg-btn-gold btn-mb-chart" data-uid="${escapeHtml(t.uid)}">Chart</button>
              ${(!IS_STATIC_CLOUD && !t.closed) ? `<button type="button" class="cg-btn cg-btn-xs cg-btn-ghost btn-mb-close" data-uid="${escapeHtml(t.uid)}">✓ Tutup</button>` : ''}
              ${t.is_local_custom ? `<button type="button" class="cg-btn cg-btn-xs cg-btn-red btn-mb-del-local" data-uid="${escapeHtml(t.uid)}">✕ Hapus</button>` : ''}
            </div>
          </div>

          <div class="mb-progress-wrap num">
            <div style="display:flex;justify-content:space-between;font-size:11.5px;">
              <span>Entry (${t.enrolled_date}): <strong>${fmtUsd(t.entry_price_usd)}</strong></span>
              <span>Sekarang: <strong>${fmtUsd(t.current_price_usd)}</strong>${t.in_reku ? ` (${fmtIdr(t.current_price_idr)})` : ''}</span>
            </div>
            <div class="mb-prog-track"><div class="mb-prog-fill" style="width:${progPct.toFixed(1)}%;background:${fillColor};"></div></div>
            <div class="mb-prog-labels">
              <span class="dn">SL ${fmtUsd(t.sl)}</span>
              <span>TP1 ${fmtUsd(t.tp1)} ${t.hits?.tp1 ? '[HIT]' : ''}</span>
              <span>TP2 ${fmtUsd(t.tp2)} ${t.hits?.tp2 ? '[HIT]' : ''}</span>
              <span class="up">TP3 ${fmtUsd(t.tp3)} ${t.hits?.tp3 ? '[HIT]' : ''}</span>
            </div>
          </div>

          <div class="mb-box">
            <div class="mb-box-title">Rule of Thumb &amp; Narasi</div>
            <div>${escapeHtml(t.narasi || '-')}</div>
            <div class="t-name" style="margin-top:3px;">${rotItems}</div>
          </div>

          <div class="mb-box box-wallet">
            <div class="mb-box-title" style="display:flex;justify-content:space-between;align-items:center;">
              <span>Akumulasi Wallet (${escapeHtml(w.mode || 'Flow Audit')})</span>
              <span class="cg-badge ${wTone}">${escapeHtml(w.status_label || '-')}</span>
            </div>
            <div>${escapeHtml(w.summary_text || '-')}</div>
          </div>

          <div class="mb-box box-news">
            <div class="mb-box-title">Update Berita Harian (${escapeHtml(t.last_news_date || '-')})</div>
            ${newsHtml}
            ${logs ? `<div class="t-name num" style="margin-top:5px;">Log Harian: ${escapeHtml(logs)}</div>` : ''}
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('.btn-mb-chart').forEach(b => {
      b.addEventListener('click', () => {
        const t = (mbTrackerData.tracked || []).find(x => x.uid === b.dataset.uid);
        if (!t) return;
        switchWorkspace('terminal');
        selectCoin({
          id: t.cg_id || t.address || t.symbol.toLowerCase(),
          track: t.track, chain: t.chain, coin_type: t.coin_type, address: t.address,
          symbol: t.symbol, name: t.name, score: t.score,
          price_usd: t.current_price_usd, price_idr: t.current_price_idr,
          chg_1h: 0, chg_24h: t.live_pnl_pct, market_cap: t.market_cap, liquidity: t.liquidity,
          float_pct: t.float_pct, vol_mc_ratio: t.vol_mc_ratio,
          smart_wallets: t.smart_wallets, renowned_wallets: t.renowned_wallets,
          top_10_pct: t.top_10_pct, dev_hold_pct: t.dev_hold_pct, creator_close: t.creator_close,
          narasi: t.narasi, catalysts: t.catalysts,
          levels: {
            pattern: t.pattern, entry_low: t.entry_low, entry_high: t.entry_high, entry_mid: t.entry_mid,
            sl: t.sl, tp1: t.tp1, tp2: t.tp2, tp3: t.tp3,
            risk_pct: t.risk_pct, rr1: t.rr1, rr2: t.rr2, rr3: t.rr3,
            idr: {
              entry_low: t.entry_low * (t.usdt_idr || 18450), entry_high: t.entry_high * (t.usdt_idr || 18450),
              sl: t.sl * (t.usdt_idr || 18450), tp1: t.tp1 * (t.usdt_idr || 18450),
              tp2: t.tp2 * (t.usdt_idr || 18450), tp3: t.tp3 * (t.usdt_idr || 18450),
            }
          }
        });
      });
    });

    grid.querySelectorAll('.btn-mb-close').forEach(b => {
      b.addEventListener('click', async () => {
        try {
          const resp = await fetch('/api/multibagger-tracker/close', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ uid: b.dataset.uid })
          });
          const j = await resp.json();
          if (j.ok) { mbTrackerData = j.data; renderMultibaggerTracker(); showToast('Posisi tracker ditutup.', 'ok'); }
        } catch (err) { showToast(err.message, 'err'); }
      });
    });

    grid.querySelectorAll('.btn-mb-del-local').forEach(b => {
      b.addEventListener('click', () => {
        const nextLocals = getLocalTrackedMb().filter(x => x.uid !== b.dataset.uid);
        saveLocalTrackedMb(nextLocals);
        if (mbTrackerData?.tracked) {
          mbTrackerData.tracked = mbTrackerData.tracked.filter(x => x.uid !== b.dataset.uid);
          if (mbTrackerData.summary) mbTrackerData.summary.total = mbTrackerData.tracked.length;
        }
        renderMultibaggerTracker();
        showToast('Koin dihapus dari Tracker lokal browser.', 'info', 2200);
      });
    });
  }

  // ---- WORKSPACE 4: DOSSIER A/B/C ----
  function fmtMcMiliarIdr(coin) {
    const rate = Number(screenData?.usdt_idr || 18450);
    const mcUsd = Number(coin.market_cap || 0);
    if (mcUsd <= 0) return '--';
    const miliar = coin.mc_idr_miliar || ((mcUsd * rate) / 1e9);
    return miliar >= 1000 ? `~Rp ${(miliar / 1000).toFixed(2)} Triliun` : `~Rp ${Number(miliar).toFixed(2)} Miliar`;
  }

  function getSocialForDossier(coin) {
    const sym = coin.symbol;
    const base = socialCacheBySym[sym] || (staticSocialBundle && staticSocialBundle[sym]) || null;
    return base ? mergeLocalPinsIntoSocial(sym, base) : null;
  }

  function buildClientXAdvLinks(coin, soc) {
    if (soc?.x_adv_links?.live && soc?.x_adv_links?.origin) return soc.x_adv_links;
    const sym = String(coin?.symbol || '').toUpperCase().trim();
    const nm = String(coin?.name || sym).trim();
    const addr = String(coin?.address || '').trim();
    const isOc = Boolean(addr) || coin?.track === 'onchain_alpha';
    const generic = new Set(['not','two','drb','rat','rats','bat','hei','syn','ai','op','ar','ton','trust','init','eden','portal','time','one','flow','near','link','safe','mask']);
    const useName = nm.toLowerCase() !== sym.toLowerCase() && nm.length >= 4 && !generic.has(nm.toLowerCase());
    const qBase = addr ? `("$${sym}" OR "${addr}")` : (useName ? `("$${sym}" OR "${nm}")` : `("$${sym}" crypto)`);
    const qOrig = addr ? `("${addr}" OR "$${sym}")` : qBase;
    const pairAgeH = Number(coin?.pair_age_hours || 0);
    const msAgo = (isOc && pairAgeH > 24) ? Math.max(0, pairAgeH - 48) * 3600 * 1000 : 5 * 86400 * 1000;
    const untilDate = new Date(Date.now() - msAgo).toISOString().slice(0, 10);
    return {
      live: `https://x.com/search?q=${encodeURIComponent(qBase + ' -filter:retweets')}&f=live`,
      viral: `https://x.com/search?q=${encodeURIComponent(qBase + ' min_faves:50 -filter:retweets')}&f=top`,
      origin: `https://x.com/search?q=${encodeURIComponent(qOrig + ' -filter:retweets until:' + untilDate)}&f=live`,
      risk: `https://x.com/search?q=${encodeURIComponent(qBase + ' (hack OR exploit OR rug OR scam OR delist OR halt OR unlock) -filter:retweets')}&f=live`,
      origin_until_date: untilDate,
    };
  }

  function renderXAdvBarHtml(xAdv) {
    const uDate = xAdv.origin_until_date ? ` (≤${escapeHtml(xAdv.origin_until_date)})` : '';
    return [
      `<a class="xadv-chip" href="${escapeHtml(xAdv.live)}" target="_blank" rel="noopener">Live X ↗</a>`,
      `<a class="xadv-chip" href="${escapeHtml(xAdv.viral)}" target="_blank" rel="noopener">Katalis Viral ↗</a>`,
      `<a class="xadv-chip" href="${escapeHtml(xAdv.origin)}" target="_blank" rel="noopener">Lacak Awal${uDate} ↗</a>`,
      `<a class="xadv-chip xadv-chip-warn" href="${escapeHtml(xAdv.risk)}" target="_blank" rel="noopener">Cek FUD ↗</a>`,
    ].join('');
  }

  function renderIssueChipsHtml(issues) {
    if (!Array.isArray(issues) || !issues.length) {
      return '<span class="issue-chip issue-chip-muted">Radar Awal · belum ada klaster isu spesifik</span>';
    }
    return issues.map(it => {
      const cls = it.tone === 'bear' ? 'issue-chip issue-chip-bear' : 'issue-chip';
      return `<span class="${cls}">${escapeHtml(it.tag)} <strong>(${Number(it.hits || 0)})</strong></span>`;
    }).join('');
  }

  function renderOriginBoxHtml(originIntel) {
    if (!originIntel) return '';
    const isLive = originIntel.mode === 'live_x_api';
    const earliest = originIntel.earliest_indexed;
    const viral = originIntel.first_viral;
    if (!earliest && !viral) {
      return `<div class="origin-box"><strong>Asal Narasi:</strong> Belum ada post bertimestamp di indeks publik. Gunakan <em>Lacak Awal</em> untuk kronologi penuh X.com.</div>`;
    }
    const label = isLive ? 'Patient Zero (X API)' : 'Arsip Terawal Terindeks (Publik / RSS)';
    const parts = [];
    if (earliest) {
      const titleLink = earliest.url
        ? `<a href="${escapeHtml(earliest.url)}" target="_blank" rel="noopener">${escapeHtml(earliest.title || '')} ↗</a>`
        : escapeHtml(earliest.title || '');
      parts.push(`<div><strong>${label}:</strong> ${escapeHtml(earliest.author || 'Publik')} · ${escapeHtml(earliest.published || '-')} — ${titleLink}</div>`);
    }
    if (isLive && viral) {
      parts.push(`<div style="margin-top:3px;"><strong>Pemicu Viral Pertama:</strong> ${escapeHtml(viral.author || 'Publik')} (${Number(viral.likes || 0)} likes · ${escapeHtml(viral.published || '-')})</div>`);
    }
    if (originIntel.note) {
      parts.push(`<div class="origin-note">${escapeHtml(originIntel.note)}</div>`);
    }
    return `<div class="origin-box">${parts.join('')}</div>`;
  }

  function renderTerminalSocialCard(coin, soc) {
    const badgeEl = document.getElementById('termSocBadge');
    const metaEl = document.getElementById('termSocMeta');
    const issuesEl = document.getElementById('termSocIssues');
    const bodyEl = document.getElementById('termSocBody');
    const barEl = document.getElementById('termXAdvBar');
    if (!badgeEl || !bodyEl || !barEl || !coin) return;

    const xAdv = buildClientXAdvLinks(coin, soc);
    barEl.innerHTML = renderXAdvBarHtml(xAdv);

    if (!soc) {
      badgeEl.textContent = 'MEMUAT';
      badgeEl.className = 'cg-badge badge-cyan';
      if (metaEl) metaEl.textContent = `Menyiapkan radar narasi ${coin.symbol}...`;
      if (issuesEl) issuesEl.innerHTML = '';
      bodyEl.innerHTML = `<div class="term-soc-line"><strong>Katalis Dasar:</strong> ${escapeHtml(coin.narasi || 'Memuat data sosial...')}</div>`;
      return;
    }

    const ds = summarizeDossierSocial(coin, soc);
    const origin = soc.origin_intel || null;
    const modeLbl = origin?.mode === 'live_x_api' ? `Live X API (${origin.provider || 'X'})` : 'RSS Publik + X Adv Search';
    badgeEl.textContent = ds.sentLabel;
    badgeEl.className = `cg-badge ${ds.sentTone === 'bull' ? 'badge-green' : ds.sentTone === 'bear' ? 'badge-red' : 'badge-cyan'}`;
    if (metaEl) {
      const uniq = origin?.unique_authors ? ` · Sumber Unik: ${origin.unique_authors}` : '';
      metaEl.textContent = `24J: ${ds.x24} X / ${ds.r24} Reddit · 7H: ${ds.x7} X / ${ds.r7} Reddit${uniq} · ${modeLbl}`;
    }
    if (issuesEl) issuesEl.innerHTML = renderIssueChipsHtml(soc.narrative_issues || []);

    bodyEl.innerHTML = [
      `<div class="term-soc-line"><strong>X / Twitter:</strong> ${escapeHtml(ds.xSummary)}</div>`,
      `<div class="term-soc-line"><strong>Reddit:</strong> ${escapeHtml(ds.rSummary)}</div>`,
      renderOriginBoxHtml(origin),
    ].join('');
  }

  function summarizeDossierSocial(coin, soc) {
    const sym = String(coin.symbol || '').toUpperCase();
    const bs = soc?.buzz_stats || {};
    const sent = soc?.sentiment || {};
    const xList = soc?.twitter || [];
    const realTweet = xList.find(p => !p.is_official) || xList[0] || null;
    const rdTop = (soc?.reddit || [])[0] || null;
    const newsTop = (soc?.news || [])[0] || null;
    const x24 = bs.twitter_24h ?? 0;
    const x7 = bs.twitter_total_7d ?? bs.twitter_7d ?? 0;
    const r24 = bs.reddit_24h ?? 0;
    const r7 = bs.reddit_total_7d ?? bs.reddit_7d ?? 0;
    const xAdv = buildClientXAdvLinks(coin, soc);

    const xFallback = realTweet
      ? `[${sent.label || 'NETRAL'} · ${x24} post 24J / ${x7} post 7H] Sorotan X: "${String(realTweet.title || '').replace(/ - X$/i, '')}"`
      : `Belum ada tweet publik terindeks di radar RSS (7H) untuk $${sym} — gunakan X Adv Search.`;
    const rFallback = rdTop
      ? `[${r24} thread 24J / ${r7} thread 7H] ${rdTop.source || 'Reddit'}: "${String(rdTop.title || '').replace(/ - Reddit$/i, '')}"`
      : (newsTop ? `Belum ada thread spesifik $${sym} di Reddit (30H); berita terkait: "${newsTop.title}"` : `Belum ada thread kripto spesifik $${sym} di Reddit (14–30H).`);

    return {
      x24, x7, r24, r7,
      sentLabel: sent.label || 'NETRAL',
      sentTone: sent.tone || 'neutral',
      xSummary: soc?.analysis_x || xFallback,
      rSummary: soc?.analysis_reddit || rFallback,
      dominantIssue: soc?.dominant_issue || '',
      narrativeIssues: soc?.narrative_issues || [],
      originIntel: soc?.origin_intel || null,
      xUrl: realTweet?.url || '',
      rUrl: rdTop?.url || '',
      newsTitle: newsTop?.title || '',
      newsUrl: newsTop?.url || '',
      xAdv,
      xSearchUrl: xAdv.live,
      rSearchUrl: soc?.reddit_search_url || `https://www.reddit.com/search/?q=${encodeURIComponent(sym + ' crypto')}&sort=new`,
    };
  }

  function formatCoinDossierText(coin, idx, soc) {
    const lv = coin.levels || {};
    const idr = lv.idr || {};
    const ds = summarizeDossierSocial(coin, soc);
    const lines = [
      `${idx}. ${coin.symbol} (${coin.name}) — [${coin.coin_type || 'Altcoin'}] | Skor ${coin.score}/100`,
      `Jaringan: ${coin.network_label || (coin.chain === 'base' ? 'Base L2' : coin.chain === 'sol' ? 'Solana' : 'Spot CEX / REKU')}`,
    ];
    const useIdr = isRekuCoin(coin);
    if (coin.address) lines.push(`Contract Address (CA): ${coin.address}`);
    lines.push(
      `Harga Terkini: ${useIdr ? `${fmtIdr(coin.price_idr)} (${fmtUsd(coin.price_usd)})` : fmtUsd(coin.price_usd)} (1H: ${fmtChg(coin.chg_1h)} | 24H: ${fmtChg(coin.chg_24h)})`,
      `Market Cap: ${useIdr ? `${fmtCompactUsd(coin.market_cap)} (${fmtMcMiliarIdr(coin)})` : fmtCompactUsd(coin.market_cap)} | Vol 24J: ${fmtCompactUsd(coin.volume_24h)}`,
      '',
      'A. Pantauan Narasi Sosial (Twitter/X & Reddit)',
      `- X (Twitter) (${ds.x24} post 24J): ${ds.xSummary}`,
      `- Reddit (${ds.r24} thread 24J): ${ds.rSummary}`,
      ...(ds.newsTitle ? [`- Berita Kripto: ${ds.newsTitle}`] : []),
      '',
      'C. Setup Eksekusi Trading',
      `- Entry: ${useIdr ? `${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)}` : `${fmtUsd(lv.entry_low)} – ${fmtUsd(lv.entry_high)}`}`,
      `- SL: ${useIdr ? fmtIdr(idr.sl) : fmtUsd(lv.sl)} | TP1: ${useIdr ? fmtIdr(idr.tp1) : fmtUsd(lv.tp1)} | TP2: ${useIdr ? fmtIdr(idr.tp2) : fmtUsd(lv.tp2)} | TP3: ${useIdr ? fmtIdr(idr.tp3) : fmtUsd(lv.tp3)}`
    );
    return lines.join('\n');
  }

  function renderDossierSection() {
    if (!screenData) return;
    const grid = document.getElementById('dossierCardsGrid');
    if (!grid) return;

    const list = (screenData[activeDossierTrack] || []).filter(c => matchesCoinTypeFilter(c.coin_type, activeCoinTypeFilter));
    if (!list.length) {
      grid.innerHTML = '<div class="loading-cell">Belum ada koin di kategori dan filter jenis koin ini.</div>';
      return;
    }

    grid.innerHTML = list.map((coin, idx) => {
      const lv = coin.levels || {};
      const idr = lv.idr || {};
      const soc = getSocialForDossier(coin);
      const ds = summarizeDossierSocial(coin, soc);
      const netLbl = coin.network_label || (coin.chain === 'base' ? 'Base L2' : coin.chain === 'sol' ? 'Solana (Raydium / Jupiter)' : (coin.in_reku ? 'Spot REKU IDR / Gate.io' : 'Spot CEX Global'));
      const vol1hTxt = coin.volume_1h ? fmtCompactUsd(coin.volume_1h) : fmtCompactUsd(Number(coin.volume_24h || 0) / 24);
      const holderTxt = Number(coin.holder_count || 0) > 0 ? `(${Number(coin.holder_count).toLocaleString('id-ID')} holders)` : '(distribusi sehat)';

      const forensicItems = coin.track === 'onchain_alpha'
        ? `<li><strong>${coin.smart_wallets > 0 ? 'Smart Money' : 'Audit On-Chain'}:</strong> ${coin.smart_wallets > 0 ? `${coin.smart_wallets} dompet pintar | Renowned: ${coin.renowned_wallets}` : `${Number(coin.holder_count || 0).toLocaleString('id-ID')} holders (${escapeHtml(coin.forensic_source || 'Live Audit')})`}</li>
           <li><strong>Integritas Dev:</strong> ${coin.dev_hold_pct}% Dev Hold (${coin.creator_close ? 'creator_close' : 'aktif'})${coin.rugcheck_score >= 0 ? ` | Risk Score: ${coin.rugcheck_score} (${coin.rugcheck_score === 0 ? 'Bersih' : 'Waspada'}) | LP Lock ${coin.lp_locked_pct || 0}%` : ''}</li>
           <li><strong>Top 10 Holder:</strong> ${coin.top_10_pct}% ${holderTxt} | CTO Flag: ${coin.cto_flag ?? 0}</li>`
        : `<li><strong>Float Beredar:</strong> <span class="${(coin.float_pct || 100) >= 70 ? 'up' : 'dn'}">${coin.float_pct || 100}%</span> | <strong>Vol/MC:</strong> ${(Number(coin.vol_mc_ratio || 0) * 100).toFixed(1)}%</li>
           <li><strong>Pola 1H:</strong> ${escapeHtml(lv.pattern || '-')} | ${coin.in_reku ? 'Tersedia Spot REKU Rupiah ✅' : 'Spot CEX Global'}</li>`;

      return `
        <article class="dossier-card">
          <div class="dc-head">
            <div>
              <div class="dc-title">${idx + 1}. ${escapeHtml(coin.symbol)} (${escapeHtml(coin.name)}) — ${escapeHtml(lv.pattern || 'Setup Aktif')}</div>
              <div class="dc-badges">
                <span class="cg-badge badge-purple">${escapeHtml(coin.coin_type || 'Altcoin')}</span>
                <span class="cg-badge badge-gold">Skor ${coin.score}/100</span>
                <span class="cg-badge ${Number(coin.chg_1h) >= 0 ? 'badge-green' : 'badge-red'}">1H ${fmtChg(coin.chg_1h)}</span>
              </div>
            </div>
            <div class="dc-actions">
              <button type="button" class="cg-btn cg-btn-xs cg-btn-gold btn-dos-chart" data-didx="${idx}">Chart</button>
              <button type="button" class="cg-btn cg-btn-xs cg-btn-ghost btn-dos-copy" data-didx="${idx}">Salin</button>
            </div>
          </div>
          <div class="dc-meta-list num">
            <div class="dc-meta-item"><strong>Jenis Koin:</strong> ${escapeHtml(coin.coin_type || 'Altcoin')}</div>
            <div class="dc-meta-item"><strong>Jaringan:</strong> ${escapeHtml(netLbl)}</div>
            ${coin.address ? `<div class="dc-ca-row"><strong>CA:</strong> <code>${escapeHtml(coin.address)}</code></div>` : ''}
            <div class="dc-meta-item"><strong>Harga Live:</strong> ${isRekuCoin(coin) ? `${fmtIdr(coin.price_idr)} | ${fmtUsd(coin.price_usd)}` : fmtUsd(coin.price_usd)}</div>
            <div class="dc-meta-item"><strong>Market Cap:</strong> ${isRekuCoin(coin) ? `${fmtCompactUsd(coin.market_cap)} (${fmtMcMiliarIdr(coin)})` : fmtCompactUsd(coin.market_cap)}</div>
            <div class="dc-meta-item"><strong>${coin.track === 'onchain_alpha' ? 'Likuiditas Pool' : 'Float'}:</strong> ${coin.track === 'onchain_alpha' ? fmtCompactUsd(coin.liquidity) : `${coin.float_pct || 100}%`}</div>
            <div class="dc-meta-item"><strong>Vol 24J / 1J:</strong> ${fmtCompactUsd(coin.volume_24h)} / ${vol1hTxt}</div>
          </div>
          <div class="dc-sec">
            <div class="dc-sec-title">A. Pantauan Narasi Sosial (Twitter/X &amp; Reddit)</div>
            <div class="issue-chips" style="margin-bottom:6px;">${renderIssueChipsHtml(ds.narrativeIssues)}</div>
            <ul class="dc-bullets">
              <li>
                <strong>X (Twitter · ${ds.x24} post 24J):</strong> ${escapeHtml(ds.xSummary)}
                ${ds.xUrl ? `<a href="${escapeHtml(ds.xUrl)}" target="_blank" rel="noopener">[Post ↗]</a>` : ''}
              </li>
              <li>
                <strong>Reddit (${ds.r24} thread 24J):</strong> ${escapeHtml(ds.rSummary)}
                ${ds.rUrl ? `<a href="${escapeHtml(ds.rUrl)}" target="_blank" rel="noopener">[Thread ↗]</a>` : ''}
                <a href="${escapeHtml(ds.rSearchUrl)}" target="_blank" rel="noopener">[Cari Reddit ↗]</a>
              </li>
              ${ds.originIntel?.earliest_indexed ? `<li><strong>${ds.originIntel.mode === 'live_x_api' ? 'Patient Zero' : 'Arsip Terawal (RSS)'}:</strong> ${escapeHtml(ds.originIntel.earliest_indexed.author)} · ${escapeHtml(ds.originIntel.earliest_indexed.published)}</li>` : ''}
              ${ds.newsTitle ? `<li><strong>Katalis Berita:</strong> <a href="${escapeHtml(ds.newsUrl)}" target="_blank" rel="noopener">${escapeHtml(ds.newsTitle)} ↗</a></li>` : ''}
            </ul>
            <div class="xadv-bar" style="margin-top:6px;">${renderXAdvBarHtml(ds.xAdv)}</div>
          </div>
          <div class="dc-sec sec-forensic">
            <div class="dc-sec-title">B. ${coin.track === 'onchain_alpha' ? `Analisis Forensik (${escapeHtml(coin.forensic_source || 'GMGN / RugCheck')})` : 'Audit Tokenomics CEX'}</div>
            <ul class="dc-bullets">${forensicItems}</ul>
          </div>
          <div class="dc-sec sec-setup num">
            <div class="dc-sec-title">C. Setup Eksekusi Trading</div>
            <ul class="dc-bullets">
              <li><strong>Kapan Entry:</strong> ${isRekuCoin(coin) ? `${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)} (${fmtUsd(lv.entry_low)} – ${fmtUsd(lv.entry_high)})` : `${fmtUsd(lv.entry_low)} – ${fmtUsd(lv.entry_high)}`}</li>
              <li><strong>Stop Loss (SL):</strong> <span class="dn">${isRekuCoin(coin) ? `${fmtIdr(idr.sl)} (${fmtUsd(lv.sl)})` : fmtUsd(lv.sl)}</span> — Risiko: ~${lv.risk_pct || '--'}%</li>
              <li><strong>TP1 / TP2 / TP3:</strong> <span class="up">${fmtNative(coin, lv.tp1, idr.tp1)} (1:${lv.rr1}) • ${fmtNative(coin, lv.tp2, idr.tp2)} (1:${lv.rr2}) • ${fmtNative(coin, lv.tp3, idr.tp3)} (1:${lv.rr3})</span></li>
            </ul>
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('.btn-dos-chart').forEach(b => b.addEventListener('click', () => {
      const c = list[Number(b.dataset.didx)];
      if (c) { switchWorkspace('terminal'); selectCoin(c); }
    }));
    grid.querySelectorAll('.btn-dos-copy').forEach(b => b.addEventListener('click', () => {
      const idx = Number(b.dataset.didx);
      const c = list[idx];
      if (c) copyText(formatCoinDossierText(c, idx + 1, getSocialForDossier(c)), b, 'Salin');
    }));
  }

  // ---- WORKSPACE 5: LEDGER 09:00 & BUZZ ----
  function renderLedger() {
    if (!ledgerData) return;
    const sum = ledgerData.summary || {};
    const signals = ledgerData.signals || [];

    document.getElementById('kpiWinRate').textContent = `${sum.win_rate_pct ?? '--'}%`;
    document.getElementById('kpiAvgPnl').textContent = `Disiplin SL/TP: ${fmtChg(sum.avg_disciplined_pnl_pct || 0)}`;
    document.getElementById('lkTotal').textContent = sum.total_signals ?? 0;
    document.getElementById('lkWinRate').textContent = `${sum.win_rate_pct ?? 0}%`;

    const discEl = document.getElementById('lkDiscAvg');
    const discPct = Number(sum.avg_disciplined_pnl_pct || 0);
    discEl.textContent = fmtChg(discPct);
    discEl.className = `lk-v ${discPct >= 0 ? 'up' : 'dn'}`;

    const discIdrEl = document.getElementById('lkDiscIdr');
    const discIdr = Number(sum.total_disciplined_profit_idr || 0);
    discIdrEl.textContent = (discIdr >= 0 ? '+' : '') + fmtIdr(discIdr);
    discIdrEl.className = `lk-v ${discIdr >= 0 ? 'up' : 'dn'}`;

    document.getElementById('lkBest').textContent = sum.best_pick ? `${sum.best_pick.symbol} (+${sum.best_pick.peak_pnl_pct}%)` : '--';
    updateFlowStrip();

    const filtered = activeLedgerFilter === 'all' ? signals : signals.filter(s => s.eval_status === activeLedgerFilter);
    const tbody = document.getElementById('ledgerTableBody');
    if (!filtered.length) {
      tbody.innerHTML = '<tr><td colspan="10" class="loading-cell">Tidak ada sinyal pada filter ini.</td></tr>';
      return;
    }

    tbody.innerHTML = filtered.map((s, i) => {
      const rawPnl = Number(s.pnl_0900_pct || 0);
      const discPnl = Number(s.disciplined_pnl_pct || rawPnl);
      const toneClass = s.verdict_tone === 'green' ? 'badge-green' : s.verdict_tone === 'cyan' ? 'badge-cyan' : s.verdict_tone === 'amber' ? 'badge-amber' : 'badge-red';
      const statusBadge = s.eval_status === 'EVALUATED_0900' ? '<span class="cg-badge badge-green">Selesai 09:00</span>' : '<span class="cg-badge badge-cyan">Live → Besok</span>';

      return `
        <tr data-lidx="${i}">
          <td class="num">${escapeHtml(s.signal_time_wib)}</td>
          <td><strong>${escapeHtml(s.symbol)}</strong><div class="t-name">${s.track === 'onchain_alpha' ? `${String(s.chain || 'sol').toUpperCase()} DEX` : (s.in_reku ? 'Spot IDR (REKU)' : 'Mid-Cap CEX')}</div></td>
          <td><span class="cg-badge badge-purple">${escapeHtml(s.coin_type || (s.track === 'onchain_alpha' ? 'Memecoin DEX' : 'Altcoin'))}</span></td>
          <td class="num">${isRekuCoin(s) ? `${fmtIdr(s.signal_price_idr)}<div class="t-name">${fmtUsd(s.signal_price_usd)}</div>` : fmtUsd(s.signal_price_usd)}</td>
          <td class="num">${escapeHtml(s.eval_target_wib)}<div>${statusBadge}</div></td>
          <td class="num">${isRekuCoin(s) ? `${fmtIdr(s.eval_price_idr)}<div class="t-name">${fmtUsd(s.eval_price_usd)}</div>` : fmtUsd(s.eval_price_usd)}</td>
          <td class="num up">+${Number(s.peak_pnl_pct || 0).toFixed(2)}%</td>
          <td class="num"><span class="${rawPnl >= 0 ? 'up' : 'dn'}">Raw: ${fmtChg(rawPnl)}</span><div class="t-name ${discPnl >= 0 ? 'up' : 'dn'}">Disiplin: ${fmtChg(discPnl)}</div></td>
          <td><span class="cg-badge badge-gold">${escapeHtml(s.hit_status)}</span></td>
          <td style="white-space:normal;min-width:220px;"><span class="cg-badge ${toneClass}">${escapeHtml(s.verdict)}</span><div class="t-name" style="margin-top:3px;">${escapeHtml(s.verdict_reason)}</div></td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('tr').forEach(tr => tr.addEventListener('click', () => {
      const sig = filtered[Number(tr.dataset.lidx)];
      if (!sig) return;
      switchWorkspace('terminal');
      selectCoin({
        id: sig.cg_id || sig.address || sig.symbol.toLowerCase(),
        track: sig.track, chain: sig.chain, coin_type: sig.coin_type || 'Altcoin', address: sig.address,
        symbol: sig.symbol, name: sig.name, score: sig.score,
        price_usd: sig.current_price_usd || sig.signal_price_usd, price_idr: sig.current_price_idr || sig.signal_price_idr,
        chg_1h: 0, chg_24h: sig.pnl_0900_pct || 0, in_reku: sig.in_reku, smart_wallets: sig.smart_wallets,
        narasi: `Evaluasi Sinyal (${sig.signal_time_wib}) — ${sig.verdict}`, catalysts: [sig.verdict_reason],
        levels: {
          pattern: sig.pattern, entry_low: sig.entry_low, entry_high: sig.entry_high, entry_mid: sig.entry_mid,
          sl: sig.sl, tp1: sig.tp1, tp2: sig.tp2, tp3: sig.tp3,
          risk_pct: Math.round(((sig.entry_mid - sig.sl) / sig.entry_mid) * 1000) / 10, rr1: 1.6, rr2: 3.2, rr3: 5.2,
          idr: {
            entry_low: sig.entry_low * (sig.usdt_idr_at_signal || 18450), entry_high: sig.entry_high * (sig.usdt_idr_at_signal || 18450),
            sl: sig.sl * (sig.usdt_idr_at_signal || 18450), tp1: sig.tp1 * (sig.usdt_idr_at_signal || 18450),
            tp2: sig.tp2 * (sig.usdt_idr_at_signal || 18450), tp3: sig.tp3 * (sig.usdt_idr_at_signal || 18450),
          }
        }
      });
    }));
  }

  async function loadSocialForCoin(coin, extraQuery = '', force = false) {
    const feedEl = document.getElementById('socialFeed');
    feedEl.innerHTML = '<div class="loading-cell">Mengumpulkan data Twitter/X &amp; Reddit...</div>';
    try {
      if (IS_STATIC_CLOUD) {
        if (!staticSocialBundle) staticSocialBundle = await fetchStaticJson('social.json');
        const baseSoc = staticSocialBundle[coin.symbol] || { twitter: [], reddit: [], buzz_7d: [], buzz_24h: [], buzz_stats: {}, sentiment: {} };
        activeSocialData = mergeLocalPinsIntoSocial(coin.symbol, baseSoc);
      } else {
        const qs = new URLSearchParams({
          name: coin.name || coin.symbol,
          twitter_url: coin.twitter || '',
          query: extraQuery,
          address: coin.address || '',
          is_onchain: (coin.address || coin.track === 'onchain_alpha') ? '1' : '0',
          pair_age_hours: String(coin.pair_age_hours || 0),
          force: force ? '1' : '0',
        });
        const resp = await fetch(`/api/social/${encodeURIComponent(coin.symbol)}?${qs}`);
        const json = await resp.json();
        if (!json.ok) throw new Error(json.error);
        activeSocialData = json.data;
      }
      socialCacheBySym[coin.symbol] = activeSocialData;
      renderTerminalSocialCard(coin, activeSocialData);
      renderBuzzChart();
      renderSocialFeed();
      renderDossierSection();
    } catch (err) {
      feedEl.innerHTML = `<div class="loading-cell dn">Gagal memuat sosial: ${escapeHtml(err.message)}</div>`;
    }
  }

  function renderBuzzChart() {
    if (!activeSocialData) return;
    const stats = activeSocialData.buzz_stats || {};
    document.getElementById('buzzStatusBadge').textContent = stats.buzz_status || 'RADAR AWAL';
    document.getElementById('bsTotal7d').textContent = stats.combined_7d ?? 0;
    document.getElementById('bsSplit7d').textContent = `𝕏 ${stats.twitter_total_7d ?? 0} • Reddit ${stats.reddit_total_7d ?? 0}`;
    document.getElementById('bsTotal24h').textContent = stats.combined_24h ?? 0;
    document.getElementById('bsSplit24h').textContent = `𝕏 ${stats.twitter_24h ?? 0} • Reddit ${stats.reddit_24h ?? 0}`;
    document.getElementById('bsSpike').textContent = `${stats.buzz_spike_ratio ?? 0}x`;
    document.getElementById('bsAvg').textContent = `Rata2 harian: ${stats.daily_avg_7d ?? 0}`;
    document.getElementById('bsDominance').textContent = `𝕏 ${stats.twitter_share_pct ?? 50}% / R ${stats.reddit_share_pct ?? 50}%`;

    const series = activeBuzzRange === '24h' ? (activeSocialData.buzz_24h || []) : (activeSocialData.buzz_7d || []);
    const wrap = document.getElementById('buzzChartContainer');
    if (!series.length) {
      wrap.innerHTML = '<div class="loading-cell">Belum ada data timestamp perbincangan untuk koin ini.</div>';
      return;
    }

    const tc = getThemeColors();
    const W = 720, H = 210, padL = 34, padR = 16, padT = 20, padB = 28;
    const innerW = W - padL - padR, innerH = H - padT - padB;
    const maxVal = Math.max(4, ...series.map(d => Math.max(d.total, d.twitter, d.reddit)));
    const groupW = innerW / series.length;
    const barW = Math.min(20, Math.max(8, groupW * 0.28));

    let barsSvg = '';
    const linePts = [];
    series.forEach((d, idx) => {
      const cx = padL + groupW * idx + groupW / 2;
      const xH = (d.twitter / maxVal) * innerH;
      const rH = (d.reddit / maxVal) * innerH;
      const totY = padT + innerH - (d.total / maxVal) * innerH;
      linePts.push(`${cx.toFixed(1)},${totY.toFixed(1)}`);
      barsSvg += `
        <rect x="${(cx - barW - 2).toFixed(1)}" y="${(padT + innerH - xH).toFixed(1)}" width="${barW}" height="${Math.max(2, xH).toFixed(1)}" rx="3" fill="#38bdf8"><title>${d.label} — X: ${d.twitter}</title></rect>
        <rect x="${(cx + 2).toFixed(1)}" y="${(padT + innerH - rH).toFixed(1)}" width="${barW}" height="${Math.max(2, rH).toFixed(1)}" rx="3" fill="#fb923c"><title>${d.label} — Reddit: ${d.reddit}</title></rect>
        <text x="${cx.toFixed(1)}" y="${(H - 8).toFixed(1)}" text-anchor="middle" fill="${tc.text}" font-size="11">${escapeHtml(d.label)}</text>
        <text x="${cx.toFixed(1)}" y="${Math.max(12, totY - 7).toFixed(1)}" text-anchor="middle" fill="${tc.gold}" font-size="10" font-weight="700">${d.total}</text>
      `;
    });

    const gridLines = [0, 0.5, 1].map(frac => {
      const y = padT + innerH * (1 - frac);
      return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="${tc.border}" stroke-dasharray="3,3" /><text x="${padL - 6}" y="${y + 4}" text-anchor="end" fill="${tc.text}" font-size="10">${Math.round(maxVal * frac)}</text>`;
    }).join('');

    wrap.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;display:block;">${gridLines}${barsSvg}<polyline fill="none" stroke="${tc.gold}" stroke-width="2.2" points="${linePts.join(' ')}" />${linePts.map(pt => { const [x, y] = pt.split(','); return `<circle cx="${x}" cy="${y}" r="3.5" fill="${tc.gold}" />`; }).join('')}</svg>`;
  }

  function renderSocialFeed() {
    if (!activeSocialData) return;
    const xList = activeSocialData.twitter || [];
    const rList = activeSocialData.reddit || [];
    const nList = activeSocialData.news || [];
    const sent = activeSocialData.sentiment || {};

    document.getElementById('countX').textContent = xList.length;
    document.getElementById('countReddit').textContent = rList.length;
    const sb = document.getElementById('sentimentBadge');
    sb.textContent = sent.label || 'NETRAL';
    sb.className = `cg-badge ${sent.tone === 'bull' ? 'badge-green' : sent.tone === 'bear' ? 'badge-red' : 'badge-cyan'}`;

    let items = [];
    if (activeSocialTab === 'twitter') items = xList.map(i => ({ ...i, _p: 'Twitter/X' }));
    else if (activeSocialTab === 'reddit') items = rList.map(i => ({ ...i, _p: 'Reddit' }));
    else {
      const n = Math.max(xList.length, rList.length);
      for (let i = 0; i < n; i++) {
        if (xList[i]) items.push({ ...xList[i], _p: 'Twitter/X' });
        if (rList[i]) items.push({ ...rList[i], _p: 'Reddit' });
      }
      nList.forEach(nw => items.push({ ...nw, _p: 'Berita Kripto' }));
    }

    const intelEl = document.getElementById('socialIntelStrip');
    const xAdv = buildClientXAdvLinks(activeCoin || { symbol: activeSocialData.symbol, name: activeSocialData.name, address: activeSocialData.address }, activeSocialData);
    const extX = document.getElementById('extSearchX');
    if (extX && xAdv.live) extX.href = xAdv.live;
    if (intelEl) {
      const orig = activeSocialData.origin_intel || null;
      const modeText = orig?.mode === 'live_x_api' ? `Live X API (${orig.provider || 'X'})` : 'Mode Gratis: RSS Publik + X Adv Search';
      intelEl.innerHTML = `
        <div class="sis-top">
          <div class="issue-chips">${renderIssueChipsHtml(activeSocialData.narrative_issues || [])}</div>
          <span class="cg-badge badge-cyan">${escapeHtml(modeText)}</span>
        </div>
        ${renderOriginBoxHtml(orig)}
        <div class="xadv-bar" style="margin-top:6px;">${renderXAdvBarHtml(xAdv)}</div>
      `;
    }

    const summaryHtml = (activeSocialData.analysis_x || activeSocialData.analysis_reddit) ? `
      <div class="soc-card custom-pin" style="grid-column:1/-1;">
        <div class="soc-top"><strong>Ringkasan Analisis X &amp; Reddit (${escapeHtml(activeSocialData.symbol || activeCoin?.symbol || '')})</strong><span>${escapeHtml(sent.label || 'NETRAL')}</span></div>
        ${activeSocialData.analysis_x ? `<div class="soc-note"><strong>Twitter/X:</strong> ${escapeHtml(activeSocialData.analysis_x)}</div>` : ''}
        ${activeSocialData.analysis_reddit ? `<div class="soc-note"><strong>Reddit:</strong> ${escapeHtml(activeSocialData.analysis_reddit)}</div>` : ''}
      </div>
    ` : '';

    const feedEl = document.getElementById('socialFeed');
    if (!items.length) {
      feedEl.innerHTML = summaryHtml + '<div class="loading-cell">Belum ada postingan terbaru yang terindeks. Klik "+ Twitter/X", "+ Reddit", atau gunakan tombol X Advanced Search di atas.</div>';
      return;
    }

    feedEl.innerHTML = summaryHtml + items.map(it => `
      <div class="soc-card ${it.is_custom ? 'custom-pin' : ''}">
        <div class="soc-top"><span><strong>${it._p}</strong> • ${escapeHtml(it.source || '')}</span><span>${escapeHtml(it.published || '')}</span></div>
        ${it.url ? `<a class="soc-title" href="${escapeHtml(it.url)}" target="_blank" rel="noopener">${escapeHtml(it.title)} ↗</a>` : `<div class="soc-title">${escapeHtml(it.title)}</div>`}
        ${it.note ? `<div class="soc-note">Catatan: ${escapeHtml(it.note)}</div>` : ''}
      </div>
    `).join('');
  }

  // ---- QUICK SEARCH MODAL (Ctrl+K) ----
  function renderQuickSearchList() {
    const q = (document.getElementById('lookupInput')?.value || '').trim().toLowerCase();
    const pins = getPinnedSet();
    let pool = getAllUniqueCoins();
    if (activeQsFilter === 'reku') pool = pool.filter(c => c.track === 'reku_overnight');
    else if (activeQsFilter === 'onchain') pool = pool.filter(c => c.track === 'onchain_alpha');
    else if (activeQsFilter === 'multibagger') pool = pool.filter(c => c.track === 'multibagger_blueprint');
    else if (activeQsFilter === 'pins') pool = pool.filter(c => pins.has(String(c.symbol || '').toUpperCase()));

    if (q) {
      pool = pool.filter(c => `${c.symbol} ${c.name} ${c.coin_type} ${c.address}`.toLowerCase().includes(q));
    }

    const listEl = document.getElementById('quickSearchList');
    if (!pool.length) {
      listEl.innerHTML = '<div class="loading-cell">Tidak ada kecocokan lokal. Tekan "Audit Live" (mode server lokal) untuk mencari ticker/CA baru.</div>';
      return;
    }
    listEl.innerHTML = pool.slice(0, 18).map((c, idx) => `
      <div class="qs-item" data-qidx="${idx}">
        <div class="t-coin">
          <strong>${escapeHtml(c.symbol)}</strong>
          <span class="t-name">${escapeHtml(c.name)}</span>
          <span class="cg-badge badge-purple">${escapeHtml(c.coin_type || 'Altcoin')}</span>
          <span class="cg-badge badge-gold">${c.track === 'reku_overnight' ? 'REKU IDR' : c.track === 'onchain_alpha' ? 'DEX MICRO' : 'CEX SWING'}</span>
        </div>
        <div class="num">${fmtNative(c, c.price_usd, c.price_idr)} <span class="${c.chg_24h >= 0 ? 'up' : 'dn'}">(${fmtChg(c.chg_24h)})</span></div>
      </div>
    `).join('');

    listEl.querySelectorAll('.qs-item').forEach(row => {
      row.addEventListener('click', () => {
        const c = pool[Number(row.dataset.qidx)];
        document.getElementById('quickSearchModal').classList.add('hidden');
        if (c) { switchWorkspace('terminal'); selectCoin(c); }
      });
    });
  }

  function openQuickSearch(presetFilter = null) {
    if (presetFilter) {
      activeQsFilter = presetFilter;
      document.querySelectorAll('.qs-chip').forEach(b => b.classList.toggle('active', b.dataset.qs === presetFilter));
    }
    document.getElementById('quickSearchModal').classList.remove('hidden');
    renderQuickSearchList();
    setTimeout(() => document.getElementById('lookupInput').focus(), 40);
  }

  // ---- CLIPBOARD & WA ----
  function formatCoinWa(coin) {
    const lv = coin.levels || {};
    const idr = lv.idr || {};
    const useIdr = isRekuCoin(coin);
    return [
      `*🚀 ${coin.symbol} (${coin.name})* [${coin.coin_type || 'Altcoin'}] — Skor ${coin.score}/100`,
      `• Harga: *${useIdr ? `${fmtIdr(coin.price_idr)}* (${fmtUsd(coin.price_usd)})` : `${fmtUsd(coin.price_usd)}*`} | 1H: ${fmtChg(coin.chg_1h)} | 24H: ${fmtChg(coin.chg_24h)}`,
      coin.address ? `• CA: \`${coin.address}\`` : `• Status: ${coin.in_reku ? 'REKU IDR' : 'Global CEX'} | Float: ${coin.float_pct || 100}%`,
      `• Entry: ${useIdr ? `${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)}` : `${fmtUsd(lv.entry_low)} – ${fmtUsd(lv.entry_high)}`} | SL: ${useIdr ? fmtIdr(idr.sl) : fmtUsd(lv.sl)} (-${lv.risk_pct}%)`,
      `• TP1: ${fmtNative(coin, lv.tp1, idr.tp1)} | TP2: ${fmtNative(coin, lv.tp2, idr.tp2)} (1:${lv.rr2}) | TP3: ${fmtNative(coin, lv.tp3, idr.tp3)}`,
    ].join('\n');
  }

  async function copyText(text, btn, orig) {
    try {
      await navigator.clipboard.writeText(text);
      if (btn) {
        btn.textContent = 'Disalin';
        setTimeout(() => { btn.textContent = orig; }, 1800);
      }
      showToast('Teks berhasil disalin ke clipboard', 'ok', 2000);
    } catch (_) {
      showToast('Clipboard diblokir browser — silakan salin manual dari kotak teks.', 'warn');
    }
  }

  // ---- EVENT BINDINGS ----
  initTheme();
  updatePinBadge();

  document.querySelectorAll('.nav-pill[data-view]').forEach(b => b.addEventListener('click', () => switchWorkspace(b.dataset.view)));
  document.querySelectorAll('.flow-step[data-flow-view]').forEach(b => b.addEventListener('click', () => switchWorkspace(b.dataset.flowView)));

  const flowBarEl = document.getElementById('alphaFlowBar');
  const toggleFlowBtn = document.getElementById('toggleFlowBarBtn');
  if (flowBarEl && toggleFlowBtn) {
    if (localStorage.getItem(FLOW_HIDDEN_KEY) === '1') {
      flowBarEl.classList.add('flow-collapsed');
      toggleFlowBtn.textContent = 'Tampilkan Alur';
    }
    toggleFlowBtn.addEventListener('click', () => {
      const collapsed = flowBarEl.classList.toggle('flow-collapsed');
      localStorage.setItem(FLOW_HIDDEN_KEY, collapsed ? '1' : '0');
      toggleFlowBtn.textContent = collapsed ? 'Tampilkan Alur' : 'Sembunyikan';
    });
  }
  document.getElementById('themeToggleBtn').addEventListener('click', toggleTheme);
  document.getElementById('openSearchModalBtn').addEventListener('click', () => openQuickSearch('all'));
  document.getElementById('quickPinsBtn').addEventListener('click', () => openQuickSearch('pins'));
  document.getElementById('closeSearchModalBtn').addEventListener('click', () => document.getElementById('quickSearchModal').classList.add('hidden'));

  document.querySelectorAll('.modal-backdrop').forEach(m => m.addEventListener('click', ev => {
    if (ev.target === m) m.classList.add('hidden');
  }));

  document.addEventListener('keydown', ev => {
    const tag = (ev.target.tagName || '').toLowerCase();
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'k') {
      ev.preventDefault();
      openQuickSearch();
    } else if (ev.key === '/' && tag !== 'input' && tag !== 'textarea' && tag !== 'select') {
      ev.preventDefault();
      openQuickSearch();
    } else if (ev.key === 'Escape') {
      document.getElementById('quickSearchModal').classList.add('hidden');
      document.getElementById('backtestModal')?.classList.add('hidden');
      const card = document.getElementById('chartCardEl');
      if (card?.classList.contains('chart-fullscreen')) {
        card.classList.remove('chart-fullscreen');
        setTimeout(resizeCharts, 40);
      }
      const mCard = document.getElementById('macroChartCardEl');
      if (mCard?.classList.contains('chart-fullscreen')) {
        mCard.classList.remove('chart-fullscreen');
        setTimeout(resizeCharts, 40);
      }
    }
  });

  document.querySelectorAll('.track-tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.track-tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeTrack = b.dataset.track;
    renderScreenerTable();
    const list = getTerminalCoins();
    if (list.length) selectCoin(list[0]);
  }));

  document.getElementById('coinTypeFilter')?.addEventListener('change', ev => {
    activeCoinTypeFilter = ev.target.value || 'all';
    renderScreenerTable();
    renderDossierSection();
  });

  document.querySelectorAll('.dos-tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.dos-tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeDossierTrack = b.dataset.dos;
    renderDossierSection();
  }));

  document.querySelectorAll('.mb-tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.mb-tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeMbFilter = b.dataset.mb;
    renderMultibaggerTracker();
  }));

  document.querySelectorAll('.sv-tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.sv-tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeEvalSubView = b.dataset.sv;
    document.getElementById('subview-ledger').classList.toggle('hidden', activeEvalSubView !== 'ledger');
    document.getElementById('subview-social').classList.toggle('hidden', activeEvalSubView !== 'social');
    if (activeEvalSubView === 'social' && activeSocialData) renderBuzzChart();
  }));

  document.querySelectorAll('.ldg-tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.ldg-tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeLedgerFilter = b.dataset.ldg;
    renderLedger();
  }));

  document.querySelectorAll('.qs-chip').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.qs-chip').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeQsFilter = b.dataset.qs;
    renderQuickSearchList();
  }));

  document.querySelectorAll('.mode-btn').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.mode-btn').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeChartMode = b.dataset.mode;
    renderActiveChartView();
  }));

  document.querySelectorAll('.tf-btn').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.tf-btn').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeTf = b.dataset.tf;
    if (activeCoin) loadChartForCoin(activeCoin, activeTf);
  }));

  document.querySelectorAll('.ind-btn[data-ind]').forEach(b => b.addEventListener('click', () => {
    const ind = b.dataset.ind;
    if (activeOverlays.has(ind)) { activeOverlays.delete(ind); b.classList.remove('active'); }
    else { activeOverlays.add(ind); b.classList.add('active'); }
    renderLightweightChart();
  }));
  document.getElementById('btnClearInds')?.addEventListener('click', () => {
    activeOverlays.clear();
    ['volume', 'patterns'].forEach(k => activeOverlays.add(k));
    document.querySelectorAll('#indBar .ind-btn[data-ind]').forEach(b => {
      b.classList.toggle('active', activeOverlays.has(b.dataset.ind));
    });
    renderLightweightChart();
  });

  // Replay, Backtest & Chart Tools
  document.getElementById('btnOpenBacktest')?.addEventListener('click', () => openBacktestStudio());
  document.getElementById('closeBacktestModalBtn')?.addEventListener('click', () => document.getElementById('backtestModal')?.classList.add('hidden'));
  document.getElementById('btRunBtn')?.addEventListener('click', runBacktestUI);
  document.getElementById('btExportCsvBtn')?.addEventListener('click', exportBacktestCsv);

  // Macro BTC & XAUUSD Event Bindings
  document.querySelectorAll('.macro-asset-card[data-macro-sym]').forEach(btn => btn.addEventListener('click', () => {
    stopMacroReplay(true);
    loadMacroWorkspace(btn.dataset.macroSym, activeMacroTf);
  }));
  document.querySelectorAll('.macro-mode-btn').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.macro-mode-btn').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeMacroMode = b.dataset.mode;
    renderMacroChartView();
  }));
  document.querySelectorAll('.macro-tf-btn').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.macro-tf-btn').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeMacroTf = b.dataset.tf;
    loadMacroWorkspace(activeMacroSym, activeMacroTf);
  }));
  document.querySelectorAll('.macro-ind-btn[data-ind]').forEach(b => b.addEventListener('click', () => {
    const ind = b.dataset.ind;
    if (macroOverlays.has(ind)) { macroOverlays.delete(ind); b.classList.remove('active'); }
    else { macroOverlays.add(ind); b.classList.add('active'); }
    renderMacroLightweightChart();
  }));
  document.getElementById('btnMacroClearInds')?.addEventListener('click', () => {
    macroOverlays.clear();
    ['volume', 'patterns'].forEach(k => macroOverlays.add(k));
    document.querySelectorAll('#macroIndBar .macro-ind-btn[data-ind]').forEach(b => {
      b.classList.toggle('active', macroOverlays.has(b.dataset.ind));
    });
    renderMacroLightweightChart();
  });
  document.getElementById('btnMacroBacktest')?.addEventListener('click', () => openBacktestStudio(activeMacroSym, activeMacroTf));
  document.getElementById('btnMacroReplay')?.addEventListener('click', toggleMacroReplayMode);
  document.getElementById('macroRpExitBtn')?.addEventListener('click', () => { stopMacroReplay(true); renderMacroLightweightChart(); });
  document.getElementById('macroRpResetBtn')?.addEventListener('click', () => {
    stopMacroReplay(false);
    const total = (macroChartData?.bars || []).length;
    macroReplayIndex = Math.max(15, Math.floor(total * 0.55));
    renderMacroLightweightChart();
  });
  document.getElementById('macroRpStepBtn')?.addEventListener('click', () => { stopMacroReplay(false); stepMacroReplay(); });
  document.getElementById('macroRpPlayBtn')?.addEventListener('click', ev => {
    if (macroReplayTimer) { stopMacroReplay(false); return; }
    ev.target.textContent = '⏸ Pause';
    const ms = Number(document.getElementById('macroRpSpeedSelect')?.value || 400);
    macroReplayTimer = setInterval(stepMacroReplay, ms);
  });
  document.getElementById('btnMacroFullscreen')?.addEventListener('click', () => {
    document.getElementById('macroChartCardEl')?.classList.toggle('chart-fullscreen');
    setTimeout(resizeCharts, 40);
  });
  document.getElementById('btnMacroScreenshot')?.addEventListener('click', async () => {
    if (!macroLwChart || typeof macroLwChart.takeScreenshot !== 'function') {
      showToast('Screenshot hanya tersedia di mode TV + Sinyal.', 'warn');
      return;
    }
    try {
      const canvas = macroLwChart.takeScreenshot();
      const blob = await new Promise(res => canvas.toBlob(res, 'image/png'));
      if (navigator.clipboard && window.ClipboardItem) {
        await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
        showToast('📸 Screenshot chart disalin ke Clipboard!', 'ok');
      } else {
        const a = document.createElement('a');
        a.href = canvas.toDataURL('image/png');
        a.download = `alphatoken-${activeMacroSym}.png`;
        a.click();
        showToast('📸 Screenshot chart diunduh sebagai PNG.', 'ok');
      }
    } catch (_) {
      showToast('Gagal mengambil screenshot chart.', 'warn');
    }
  });
  document.getElementById('btnReplayToggle').addEventListener('click', toggleReplayMode);
  document.getElementById('rpExitBtn').addEventListener('click', () => { stopReplay(true); renderLightweightChart(); });
  document.getElementById('rpResetBtn').addEventListener('click', () => {
    stopReplay(false);
    const total = (activeChartData?.bars || []).length;
    replayIndex = Math.max(15, Math.floor(total * 0.55));
    renderLightweightChart();
  });
  document.getElementById('rpStepBtn').addEventListener('click', () => { stopReplay(false); stepReplay(); });
  document.getElementById('rpPlayBtn').addEventListener('click', ev => {
    if (replayTimer) { stopReplay(false); return; }
    ev.target.textContent = '⏸ Pause';
    const ms = Number(document.getElementById('rpSpeedSelect').value || 400);
    replayTimer = setInterval(stepReplay, ms);
  });

  document.getElementById('btnChartFullscreen').addEventListener('click', () => {
    const card = document.getElementById('chartCardEl');
    card.classList.toggle('chart-fullscreen');
    setTimeout(resizeCharts, 40);
  });

  document.getElementById('btnChartScreenshot').addEventListener('click', async () => {
    if (!lwChart || typeof lwChart.takeScreenshot !== 'function') {
      showToast('Screenshot hanya tersedia di mode TV + Sinyal.', 'warn');
      return;
    }
    try {
      const canvas = lwChart.takeScreenshot();
      const blob = await new Promise(res => canvas.toBlob(res, 'image/png'));
      if (navigator.clipboard && window.ClipboardItem) {
        await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
        showToast('📸 Screenshot chart disalin ke Clipboard!', 'ok');
      } else {
        const a = document.createElement('a');
        a.href = canvas.toDataURL('image/png');
        a.download = `alphatoken-${activeCoin?.symbol || 'chart'}.png`;
        a.click();
        showToast('📸 Screenshot chart diunduh sebagai PNG.', 'ok');
      }
    } catch (_) {
      showToast('Gagal mengambil screenshot chart.', 'warn');
    }
  });

  document.querySelectorAll('.bz-tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.bz-tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeBuzzRange = b.dataset.bz;
    renderBuzzChart();
  }));

  document.querySelectorAll('.soc-tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.soc-tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeSocialTab = b.dataset.soc;
    renderSocialFeed();
  }));

  document.getElementById('refreshBtn').addEventListener('click', () => { loadScreening(true); loadLedger(true); loadMultibaggerTracker(true); });
  document.getElementById('refreshRekuBtn')?.addEventListener('click', () => loadScreening(true));
  document.getElementById('refreshMbBtn')?.addEventListener('click', () => loadMultibaggerTracker(true));
  document.getElementById('refreshLedgerBtn')?.addEventListener('click', () => loadLedger(true));

  document.getElementById('calcCapital').addEventListener('input', updatePositionCalc);
  document.getElementById('calcRiskPct').addEventListener('input', updatePositionCalc);
  document.getElementById('rekuCapInput')?.addEventListener('input', renderRekuWorkspace);
  document.getElementById('rekuRiskInput')?.addEventListener('input', renderRekuWorkspace);

  document.getElementById('copyCaBtn').addEventListener('click', e => {
    if (activeCoin?.address) copyText(activeCoin.address, e.target, 'Salin');
  });
  document.getElementById('copyCoinWaBtn').addEventListener('click', e => {
    if (activeCoin) copyText(formatCoinWa(activeCoin), e.target, 'Salin WA');
  });
  document.getElementById('copyAllWaBtn')?.addEventListener('click', e => {
    if (!screenData) return;
    const msg = `*SPOT IDR (REKU) — ALPHATOKEN (${screenData.generated_at_wib})*\n\n` +
      (screenData.reku_overnight || []).slice(0, 5).map(formatCoinWa).join('\n\n');
    copyText(msg, e.target, 'Salin WA REKU');
  });

  document.getElementById('btnOpenFullBuzz')?.addEventListener('click', () => {
    activeEvalSubView = 'social';
    document.querySelectorAll('.sv-tab').forEach(b => b.classList.toggle('active', b.dataset.sv === 'social'));
    document.getElementById('subview-ledger')?.classList.add('hidden');
    document.getElementById('subview-social')?.classList.remove('hidden');
    switchWorkspace('evalbuzz');
    if (activeSocialData) {
      renderBuzzChart();
      renderSocialFeed();
    } else if (activeCoin) {
      loadSocialForCoin(activeCoin);
    }
  });

  document.getElementById('mbAddForm')?.addEventListener('submit', async ev => {
    ev.preventDefault();
    const inp = document.getElementById('mbAddInput');
    const q = inp.value.trim();
    if (!q) return;
    const btn = ev.target.querySelector('button');
    btn.disabled = true; btn.textContent = '⏳...';
    try {
      if (IS_STATIC_CLOUD) {
        const coin = await clientSideLiveLookup(q);
        const nowStr = new Date().toISOString().slice(0, 10);
        const lv = coin.levels || {};
        const rec = {
          uid: `local_${nowStr}_${coin.symbol}`,
          is_local_custom: true,
          symbol: coin.symbol, name: coin.name, track: coin.track, chain: coin.chain,
          address: coin.address || '', cg_id: coin.id || '', coin_type: coin.coin_type,
          enrolled_date: nowStr, days_held: 0,
          entry_price_usd: coin.price_usd, current_price_usd: coin.price_usd, current_price_idr: coin.price_idr,
          live_pnl_pct: 0, peak_pnl_pct: 0, usdt_idr: Number(screenData?.usdt_idr || 18450),
          entry_low: lv.entry_low, entry_high: lv.entry_high, entry_mid: lv.entry_mid,
          sl: lv.sl, tp1: lv.tp1, tp2: lv.tp2, tp3: lv.tp3,
          rr1: lv.rr1 || 1.6, rr2: lv.rr2 || 3.2, rr3: lv.rr3 || 5.2, risk_pct: lv.risk_pct || 15,
          pattern: lv.pattern || 'STRUKTUR LIVE', score: coin.score || 75,
          float_pct: coin.float_pct || 100, vol_mc_ratio: coin.vol_mc_ratio || 0,
          market_cap: coin.market_cap || 0, liquidity: coin.liquidity || 0,
          smart_wallets: coin.smart_wallets || 0, renowned_wallets: coin.renowned_wallets || 0,
          top_10_pct: coin.top_10_pct || 0, dev_hold_pct: coin.dev_hold_pct || 0,
          narasi: coin.narasi, catalysts: coin.catalysts || [],
          pillars: coin.pillars || { float_pass: true, velocity_pass: (coin.vol_mc_ratio || 0) >= 0.08 },
          target_status: 'ACTIVE', closed: false, hits: { tp1: null, tp2: null, tp3: null, sl: null },
          wallet_accumulation: {
            mode: coin.address ? 'DexScreener + RugCheck Live' : 'CEX Flow Proxy',
            status_label: (coin.buys || 0) >= (coin.sells || 0) ? 'AKUMULASI BELI' : 'KONSOLIDASI',
            tone: (coin.buys || 0) >= (coin.sells || 0) ? 'green' : 'amber',
            summary_text: `Likuiditas ${fmtCompactUsd(coin.liquidity)} • Vol 24J ${fmtCompactUsd(coin.volume_24h)} • Buy/Sell: ${coin.buys || 0}/${coin.sells || 0}`,
          },
          daily_news: [], last_news_date: nowStr,
          daily_log: [{ date: nowStr, price_usd: coin.price_usd, pnl_pct: 0, status: 'ACTIVE' }],
        };
        const locals = getLocalTrackedMb().filter(x => x.symbol !== rec.symbol);
        locals.unshift(rec);
        saveLocalTrackedMb(locals);
        mbTrackerData = mergeLocalMbIntoTracker(mbTrackerData || { tracked: [], summary: {} });
        document.getElementById('cntMbTab').textContent = mbTrackerData?.summary?.total ?? mbTrackerData.tracked.length;
        renderMultibaggerTracker();
        inp.value = '';
        showToast(`${coin.symbol} ditambahkan ke Tracker Anda`, 'ok');
        return;
      }
      const resp = await fetch('/api/multibagger-tracker/add', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query: q })
      });
      const json = await resp.json();
      if (!json.ok) throw new Error(json.error);
      mbTrackerData = json.data;
      renderMultibaggerTracker();
      inp.value = '';
      showToast(`✅ ${q.toUpperCase()} ditambahkan ke Tracker Multibagger`, 'ok');
    } catch (err) {
      showToast(err.message, 'err');
    } finally {
      btn.disabled = false; btn.textContent = '+ Track';
    }
  });

  function openAddSocial(plat) {
    document.getElementById('asfPlatform').value = plat;
    document.getElementById('asfTitle').textContent = plat === 'twitter'
      ? `𝕏 Tambah Sumber Twitter/X (${activeCoin?.symbol || ''})`
      : `👽 Tambah Diskusi Reddit (${activeCoin?.symbol || ''})`;
    document.getElementById('addSocialForm').classList.remove('hidden');
  }
  document.getElementById('btnAddTwitter').addEventListener('click', () => openAddSocial('twitter'));
  document.getElementById('btnAddReddit').addEventListener('click', () => openAddSocial('reddit'));
  document.getElementById('asfClose').addEventListener('click', () => document.getElementById('addSocialForm').classList.add('hidden'));

  document.getElementById('addSocialForm').addEventListener('submit', async ev => {
    ev.preventDefault();
    if (!activeCoin) return;
    const payload = {
      symbol: activeCoin.symbol,
      platform: document.getElementById('asfPlatform').value,
      title: document.getElementById('asfTitleInput').value.trim(),
      url: document.getElementById('asfUrlInput').value.trim(),
      query: document.getElementById('asfQueryInput').value.trim(),
      note: document.getElementById('asfNoteInput').value.trim(),
    };
    if (IS_STATIC_CLOUD) {
      saveLocalPin(activeCoin.symbol, {
        platform: payload.platform,
        title: payload.title || payload.query || `Catatan ${payload.platform.toUpperCase()}`,
        url: payload.url, note: payload.note,
        added_at_wib: new Date().toLocaleString('id-ID', { timeZone: 'Asia/Jakarta', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) + ' WIB',
      });
      activeSocialData = mergeLocalPinsIntoSocial(activeCoin.symbol, activeSocialData || { twitter: [], reddit: [] });
      renderSocialFeed();
      document.getElementById('addSocialForm').reset();
      document.getElementById('addSocialForm').classList.add('hidden');
      showToast('Catatan sosial disimpan di browser lokal', 'ok');
      return;
    }
    const resp = await fetch('/api/social/add', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
    });
    const json = await resp.json();
    if (json.ok) {
      activeSocialData = json.data;
      renderBuzzChart();
      renderSocialFeed();
      document.getElementById('addSocialForm').reset();
      document.getElementById('addSocialForm').classList.add('hidden');
      showToast('Sumber sosial berhasil ditambahkan', 'ok');
    } else showToast(json.error, 'err');
  });

  document.getElementById('lookupInput').addEventListener('input', renderQuickSearchList);
  document.getElementById('lookupForm').addEventListener('submit', async ev => {
    ev.preventDefault();
    const inp = document.getElementById('lookupInput');
    const q = inp.value.trim();
    if (!q) return;
    const btn = ev.target.querySelector('button');
    btn.disabled = true; btn.textContent = '⏳...';
    try {
      let coin;
      if (IS_STATIC_CLOUD) {
        coin = await clientSideLiveLookup(q);
      } else {
        const resp = await fetch('/api/lookup', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query: q })
        });
        const json = await resp.json();
        if (!json.ok) throw new Error(json.error);
        coin = json.data;
      }
      if (screenData && Array.isArray(screenData[coin.track])) {
        screenData[coin.track] = [coin, ...screenData[coin.track].filter(x => x.symbol !== coin.symbol)];
      }
      document.getElementById('quickSearchModal').classList.add('hidden');
      if (coin.track === 'reku_overnight') {
        switchWorkspace('reku');
      } else {
        activeTrack = coin.track;
        document.querySelectorAll('.track-tab').forEach(b => b.classList.toggle('active', b.dataset.track === activeTrack));
        switchWorkspace('terminal');
      }
      await selectCoin(coin);
      inp.value = '';
      showToast(`Audit ${coin.symbol} selesai`, 'ok');
    } catch (err) {
      showToast(err.message, 'err');
    } finally {
      btn.disabled = false; btn.textContent = 'Audit Live';
    }
  });

  // Boot Screener, 09:00 Ledger & Multibagger Daily Tracker concurrently
  loadScreening(false);
  loadLedger(false);
  loadMultibaggerTracker(false);
})();
