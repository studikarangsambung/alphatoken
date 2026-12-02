/* AlphaToken Frontend Controller — CoinGlass UI + TradingView Lightweight Charts + 09:00 WIB Ledger + Buzz Analytics */
(() => {
  'use strict';

  const TRACK_DESC = {
    reku_overnight: 'Koin terdaftar di REKU (harga IDR live), lolos likuiditas & momentum 1H untuk sesi malam. Alokasi ideal: 60–70% modal.',
    multibagger_blueprint: 'Mid-Cap Cetak Biru "Next HYPE": Float ≥ 68% (anti VC-dump) + Volume Velocity tinggi untuk target 10x–30x.',
    onchain_alpha: 'Token On-Chain Solana & Base lolos 5 Gate Forensik GMGN (Smart Money ≥ 5, Honeypot 0, Top10 ≤ 25–28%, Dev Hold ≤ 2.5%, Anti-Post-Pump).'
  };

  const IS_STATIC_CLOUD = window.location.protocol === 'file:' || window.location.hostname.endsWith('github.io');

  let screenData = null;
  let ledgerData = null;
  let activeTrack = 'reku_overnight';
  let activeCoinTypeFilter = 'all';
  let activeDossierTrack = 'onchain_alpha';
  let activeLedgerFilter = 'all';
  let activeCoin = null;
  let activeTf = '1h';
  let activeChartMode = 'lw'; // 'lw' | 'embed'
  let activeBuzzRange = '7d'; // '7d' | '24h'
  let activeSocialTab = 'all';
  let activeSocialData = null;
  let activeChartData = null;
  let staticChartsBundle = null;
  let staticSocialBundle = null;
  const socialCacheBySym = {};
  const LOCAL_PINS_KEY = 'alphatoken_custom_pins_v1';

  let lwChart = null;
  let candleSeries = null;
  let volumeSeries = null;
  let ema20Series = null;
  let ema50Series = null;
  let stSeries = null;
  let priceLines = [];
  const activeOverlays = new Set(['ema20', 'ema50', 'supertrend', 'volume', 'levels', 'markers']);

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
    if (n >= 1000) return '$' + n.toLocaleString('en-US', { maximumFractionDigits: 0 });
    if (n >= 1) return '$' + n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 3 });
    if (n >= 0.01) return '$' + n.toFixed(4);
    if (n >= 0.0001) return '$' + n.toFixed(6);
    return '$' + n.toFixed(8);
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
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function priceFormatFor(price) {
    const p = Number(price || 0);
    if (p > 0 && p < 0.0001) return { type: 'price', precision: 8, minMove: 0.00000001 };
    if (p > 0 && p < 0.01) return { type: 'price', precision: 6, minMove: 0.000001 };
    if (p > 0 && p < 1) return { type: 'price', precision: 4, minMove: 0.0001 };
    return { type: 'price', precision: 2, minMove: 0.01 };
  }

  // ---- CLOCK ----
  function updateClock() {
    const now = new Date();
    const wibStr = now.toLocaleTimeString('id-ID', {
      timeZone: 'Asia/Jakarta', hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit'
    });
    document.getElementById('sessionClock').textContent = `${wibStr} WIB`;
  }
  setInterval(updateClock, 1000);
  updateClock();

  if (IS_STATIC_CLOUD) {
    const rb = document.getElementById('runtimeModeBadge');
    rb.textContent = '☁️ CLOUD GITHUB PAGES (AUTO 24/7)';
  }

  function getLocalPins(sym) {
    try {
      const raw = JSON.parse(localStorage.getItem(LOCAL_PINS_KEY) || '{}');
      return Array.isArray(raw[sym]) ? raw[sym] : [];
    } catch (_) {
      return [];
    }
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
        url: p.url || '',
        note: p.note || '',
        published: p.added_at_wib || 'Pin Browser Lokal',
        source: `Pin Lokal (${p.platform.toUpperCase()})`,
        is_custom: true,
      };
      if (p.platform === 'twitter') out.twitter.unshift(item);
      else out.reddit.unshift(item);
    });
    return out;
  }

  // ---- DATA FETCHERS (HYBRID SERVER + STATIC CLOUD FALLBACK) ----
  async function loadScreening(force = false) {
    const btn = document.getElementById('refreshBtn');
    btn.disabled = true;
    btn.textContent = '⏳ Memindai...';
    try {
      if (IS_STATIC_CLOUD && force) {
        staticChartsBundle = null;
        staticSocialBundle = null;
      }
      const url = IS_STATIC_CLOUD ? `./data/screen.json?t=${Date.now()}` : `/api/screen?force=${force ? '1' : '0'}`;
      const resp = await fetch(url);
      const raw = await resp.json();
      screenData = IS_STATIC_CLOUD ? raw : (raw.ok ? raw.data : (() => { throw new Error(raw.error); })());

      if (IS_STATIC_CLOUD && !staticSocialBundle) {
        try {
          const sResp = await fetch(`./data/social.json?t=${Date.now()}`);
          if (sResp.ok) staticSocialBundle = await sResp.json();
        } catch (_) {}
      }

      renderPulse(screenData);
      renderScreenerTable();
      renderDossierSection();

      const list = screenData[activeTrack] || [];
      if (list.length > 0 && (!activeCoin || force)) {
        selectCoin(list[0]);
      } else if (activeCoin) {
        const match = list.find(c => c.symbol === activeCoin.symbol);
        if (match) selectCoin(match);
      }
    } catch (err) {
      document.getElementById('screenerTableBody').innerHTML =
        `<tr><td colspan="13" class="loading-cell dn">Gagal memuat screening: ${escapeHtml(err.message)}</td></tr>`;
    } finally {
      btn.disabled = false;
      btn.textContent = '🔄 Scan Live';
    }
  }

  async function loadLedger(force = false) {
    try {
      const url = IS_STATIC_CLOUD ? `./data/ledger.json?t=${Date.now()}` : `/api/ledger?force=${force ? '1' : '0'}`;
      const resp = await fetch(url);
      const raw = await resp.json();
      ledgerData = IS_STATIC_CLOUD ? raw : (raw.ok ? raw.data : (() => { throw new Error(raw.error); })());
      renderLedger();
    } catch (err) {
      document.getElementById('ledgerTableBody').innerHTML =
        `<tr><td colspan="10" class="loading-cell dn">Gagal memuat evaluasi 09:00 WIB: ${escapeHtml(err.message)}</td></tr>`;
    }
  }

  function renderPulse(data) {
    document.getElementById('lastUpdated').textContent = `Update: ${data.generated_at_wib} • Auto 09:00 / 15:00 / 19:30`;
    document.getElementById('usdtRatePill').textContent = `Kurs REKU USDT: ${fmtIdr(data.usdt_idr)}`;
    const pulse = data.market_pulse || {};
    ['BTC', 'ETH', 'SOL'].forEach(sym => {
      const p = pulse[sym];
      if (!p) return;
      document.getElementById(`pulse${sym}`).textContent = fmtIdr(p.price_idr);
      document.getElementById(`pulse${sym}Sub`).innerHTML =
        `${fmtUsd(p.price_usd)} • 1H <span class="${p.chg_1h >= 0 ? 'up' : 'dn'}">${fmtChg(p.chg_1h)}</span> • 24H <span class="${p.chg_24h >= 0 ? 'up' : 'dn'}">${fmtChg(p.chg_24h)}</span>`;
    });
  }

  function matchesCoinTypeFilter(coinType, filterVal) {
    if (!filterVal || filterVal === 'all') return true;
    const ct = String(coinType || '').toLowerCase();
    const fv = filterVal.toLowerCase();
    return ct.includes(fv);
  }

  function renderScreenerTable() {
    if (!screenData) return;
    document.getElementById('trackDesc').textContent = TRACK_DESC[activeTrack] || '';
    document.getElementById('colTrackMetric').textContent =
      activeTrack === 'onchain_alpha' ? 'Smart / Dev Hold' : 'Float / Vol:MC';

    const rawList = screenData[activeTrack] || [];
    const list = rawList.filter(c => matchesCoinTypeFilter(c.coin_type, activeCoinTypeFilter));
    const tbody = document.getElementById('screenerTableBody');
    if (!list.length) {
      tbody.innerHTML = '<tr><td colspan="13" class="loading-cell">Belum ada koin lolos filter jalur &amp; jenis koin ini.</td></tr>';
      return;
    }

    tbody.innerHTML = list.map((c, idx) => {
      const isAct = activeCoin && activeCoin.symbol === c.symbol && activeCoin.track === c.track;
      const lv = c.levels || {};
      const idr = lv.idr || {};
      const pat = lv.pattern_code === 'BREAKOUT' ? '🚀 BREAKOUT' : lv.pattern_code === 'GOLDEN_POCKET' ? '🎯 GOLDEN POCKET' : '🧱 BASING';
      const mcLiq = c.track === 'onchain_alpha'
        ? `${fmtCompactUsd(c.market_cap)} / ${fmtCompactUsd(c.liquidity)}`
        : `${fmtCompactUsd(c.market_cap)} / ${fmtCompactUsd(c.volume_24h)}`;
      const midCol = c.track === 'onchain_alpha'
        ? `<span class="up">${c.smart_wallets} Smart</span> • Dev ${c.dev_hold_pct}%`
        : `<span class="${c.float_pct >= 70 ? 'up' : 'dn'}">${c.float_pct || 100}%</span> • ${(c.vol_mc_ratio * 100).toFixed(0)}%`;

      return `
        <tr class="${isAct ? 'active-row' : ''}" data-idx="${idx}">
          <td class="num">${idx + 1}</td>
          <td>
            <div class="t-coin">
              ${c.image ? `<img class="t-avatar" src="${escapeHtml(c.image)}" alt="">` : ''}
              <div>
                <div class="t-sym">${escapeHtml(c.symbol)} ${c.in_reku ? '<span class="cg-badge badge-green">REKU</span>' : ''}</div>
                <div class="t-name">${escapeHtml(c.name)}</div>
              </div>
            </div>
          </td>
          <td><span class="cg-badge badge-purple">${escapeHtml(c.coin_type || 'Altcoin')}</span></td>
          <td class="num"><strong>${fmtIdr(c.price_idr)}</strong><div class="t-name">${fmtUsd(c.price_usd)}</div></td>
          <td class="num ${c.chg_1h >= 0 ? 'up' : 'dn'}">${fmtChg(c.chg_1h)}</td>
          <td class="num ${c.chg_24h >= 0 ? 'up' : 'dn'}">${fmtChg(c.chg_24h)}</td>
          <td class="num">${mcLiq}</td>
          <td class="num">${midCol}</td>
          <td><span class="cg-badge badge-amber">${pat}</span></td>
          <td class="num">${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)}</td>
          <td class="num"><span class="dn">-${lv.risk_pct || '--'}%</span> / <span class="up">${fmtIdr(idr.tp2)}</span></td>
          <td class="num"><span class="cg-badge badge-gold">${c.score}</span></td>
          <td><button type="button" class="cg-btn cg-btn-xs cg-btn-gold">Lihat Chart</button></td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('tr').forEach(tr => {
      tr.addEventListener('click', () => selectCoin(list[Number(tr.dataset.idx)]));
    });
  }

  // ---- SELECT COIN ----
  async function selectCoin(coin) {
    if (!coin) return;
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
      ? `ON-CHAIN ${String(coin.chain || 'SOL').toUpperCase()}`
      : (coin.in_reku ? 'LISTED REKU IDR' : 'GLOBAL CEX');
    document.getElementById('selTypeBadge').textContent = coin.coin_type || 'Altcoin / Ekosistem';
    document.getElementById('selPatternBadge').textContent = coin.levels?.pattern || 'ANALISA STRUKTUR';
    document.getElementById('selPriceIdr').textContent = fmtIdr(coin.price_idr);
    document.getElementById('selPriceUsd').textContent = `(${fmtUsd(coin.price_usd)})`;

    const c1 = document.getElementById('selChg1h');
    c1.textContent = `1H: ${fmtChg(coin.chg_1h)}`;
    c1.className = `chg-tag ${Number(coin.chg_1h) >= 0 ? 'up' : 'dn'}`;

    const c24 = document.getElementById('selChg24h');
    c24.textContent = `24H: ${fmtChg(coin.chg_24h)}`;
    c24.className = `chg-tag ${Number(coin.chg_24h) >= 0 ? 'up' : 'dn'}`;

    document.getElementById('narasiHeadline').textContent = coin.narasi || '';
    document.getElementById('catalystList').innerHTML = (coin.catalysts || []).map(x => `<li>${escapeHtml(x)}</li>`).join('');

    // Immediately sync external links
    document.getElementById('tvExternalLink').href = coin.address
      ? `https://dexscreener.com/${coin.chain === 'base' ? 'base' : 'solana'}/${coin.address}`
      : `https://www.tradingview.com/chart/?symbol=BINANCE:${coin.symbol}USDT`;
    const dexA = document.getElementById('dexExternalLink');
    const gmgnA = document.getElementById('gmgnExternalLink');
    if (coin.address) {
      dexA.href = `https://dexscreener.com/${coin.chain === 'base' ? 'base' : 'solana'}/${coin.address}`;
      dexA.classList.remove('hidden');
      gmgnA.href = `https://gmgn.ai/${coin.chain || 'sol'}/token/${coin.address}`;
      gmgnA.classList.remove('hidden');
    } else {
      dexA.classList.add('hidden');
      gmgnA.classList.add('hidden');
    }
    document.getElementById('extSearchX').href = `https://x.com/search?q=${encodeURIComponent('$' + coin.symbol + ' crypto')}&f=live`;
    document.getElementById('extSearchReddit').href = `https://www.reddit.com/search/?q=${encodeURIComponent(coin.symbol + ' crypto')}&sort=new`;
  }

  function renderLevelsAndCalc(coin, lv) {
    if (!lv || !lv.entry_low) return;
    const idr = lv.idr || {};
    document.getElementById('timingBanner').innerHTML = `⏱️ <strong>Kapan Entry:</strong> ${escapeHtml(lv.waktu_entry_wib || '--')}`;
    document.getElementById('beginnerGuide').innerHTML = `💡 <strong>Cara Mudah Membaca Chart (${escapeHtml(coin.symbol)}):</strong> ${escapeHtml(lv.cara_baca_singkat || '--')}`;

    document.getElementById('hudEntry').textContent = `${fmtIdr(idr.entry_low)}–${fmtIdr(idr.entry_high)}`;
    document.getElementById('hudSl').textContent = `${fmtIdr(idr.sl)} (-${lv.risk_pct}%)`;
    document.getElementById('hudTp2').textContent = `${fmtIdr(idr.tp2)} (1:${lv.rr2})`;

    document.getElementById('tblEntryIdr').textContent = `${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)}`;
    document.getElementById('tblEntryUsd').textContent = `${fmtUsd(lv.entry_low)} – ${fmtUsd(lv.entry_high)}`;
    document.getElementById('tblSlIdr').textContent = fmtIdr(idr.sl);
    document.getElementById('tblSlUsd').textContent = fmtUsd(lv.sl);
    document.getElementById('tblRiskSub').textContent = `Jarak Risiko: -${lv.risk_pct}%`;
    document.getElementById('tblTp1Idr').textContent = fmtIdr(idr.tp1);
    document.getElementById('tblTp1Usd').textContent = fmtUsd(lv.tp1);
    document.getElementById('tblRr1').textContent = `R:R 1 : ${lv.rr1}`;
    document.getElementById('tblTp2Idr').textContent = fmtIdr(idr.tp2);
    document.getElementById('tblTp2Usd').textContent = fmtUsd(lv.tp2);
    document.getElementById('tblRr2').textContent = `R:R 1 : ${lv.rr2}`;
    document.getElementById('tblTp3Idr').textContent = fmtIdr(idr.tp3);
    document.getElementById('tblTp3Usd').textContent = fmtUsd(lv.tp3);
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
      title.textContent = '🔬 Audit Forensik On-Chain (5 Gate GMGN)';
      badge.textContent = 'LOLOS 5 GATE';
      badge.className = 'cg-badge badge-green';
      mg.innerHTML = `
        <div class="mm-tile"><div class="mm-k">Market Cap / Likuiditas</div><div class="mm-v">${fmtCompactUsd(coin.market_cap)} / ${fmtCompactUsd(coin.liquidity)}</div></div>
        <div class="mm-tile"><div class="mm-k">Smart &amp; Elit Wallets</div><div class="mm-v up">${coin.smart_wallets} Smart • ${coin.renowned_wallets} Elit</div></div>
        <div class="mm-tile"><div class="mm-k">Top 10 Holder</div><div class="mm-v">${coin.top_10_pct}% (${Number(coin.holder_count || 0).toLocaleString('id-ID')})</div></div>
        <div class="mm-tile"><div class="mm-k">Dev Hold / Bundler</div><div class="mm-v">${coin.dev_hold_pct}% • ${coin.bundler_pct || 0}%</div></div>
      `;
      const gates = [
        ['1. Smart Money ≥ 5 Wallets', coin.smart_wallets >= 5, `${coin.smart_wallets} dompet`],
        ['2. Anti-Honeypot & Rug ≤ 0.20', coin.is_honeypot === 0 && coin.rug_ratio <= 0.2, `HP=${coin.is_honeypot} | Rug=${coin.rug_ratio}`],
        ['3. Top 10 Holder ≤ 25–28%', coin.top_10_pct <= 28, `${coin.top_10_pct}%`],
        ['4. Dev Hold ≤ 2.5% / Closed', coin.dev_hold_pct <= 2.5 || coin.creator_close, coin.creator_close ? 'Creator Close ✅' : `${coin.dev_hold_pct}%`],
        ['5. Anti-Post-Pump & CTO', (coin.ath_drawdown_pct || 0) <= 75, coin.cto_flag ? 'CTO Aktif ✅' : `DD -${coin.ath_drawdown_pct || 0}%`],
      ];
      gl.innerHTML = gates.map(([l, p, v]) => `<div class="gate-row"><span>${p ? '✅' : '⚠️'} ${l}</span><strong>${escapeHtml(v)}</strong></div>`).join('');
    } else {
      title.textContent = '🏛️ Audit Cetak Biru Multibagger';
      const p = coin.pillars || {};
      badge.textContent = p.float_pass ? 'HIGH FLOAT SEHAT' : 'PANTAU UNLOCK';
      badge.className = p.float_pass ? 'cg-badge badge-green' : 'cg-badge badge-amber';
      mg.innerHTML = `
        <div class="mm-tile"><div class="mm-k">Market Cap / FDV</div><div class="mm-v">${fmtCompactUsd(coin.market_cap)} / ${fmtCompactUsd(coin.fdv || coin.market_cap)}</div></div>
        <div class="mm-tile"><div class="mm-k">Float Beredar</div><div class="mm-v ${coin.float_pct >= 70 ? 'up' : 'dn'}">${coin.float_pct || 100}%</div></div>
        <div class="mm-tile"><div class="mm-k">Volume 24J (Vol/MC)</div><div class="mm-v">${fmtCompactUsd(coin.volume_24h)} (${((coin.vol_mc_ratio || 0) * 100).toFixed(1)}%)</div></div>
        <div class="mm-tile"><div class="mm-k">Orderbook REKU</div><div class="mm-v">${coin.reku ? fmtIdr(coin.reku.bid) + ' / ' + fmtIdr(coin.reku.ask) : 'Global CEX'}</div></div>
      `;
      const pillars = [
        ['1. Float ≥ 70% (Minim VC Unlock)', (coin.float_pct || 100) >= 70, `${coin.float_pct || 100}%`],
        ['2. Likuiditas Aktif (Vol/MC ≥ 8%)', (coin.vol_mc_ratio || 0) >= 0.08, `${((coin.vol_mc_ratio || 0) * 100).toFixed(1)}%`],
        ['3. Zona Multibagger ($20M–$850M)', coin.market_cap >= 20e6 && coin.market_cap <= 850e6, fmtCompactUsd(coin.market_cap)],
        ['4. Listing REKU Rupiah', !!coin.in_reku, coin.in_reku ? 'Tersedia ✅' : 'CEX Global'],
      ];
      gl.innerHTML = pillars.map(([l, ok, v]) => `<div class="gate-row"><span>${ok ? '✅' : 'ℹ️'} ${l}</span><strong>${escapeHtml(v)}</strong></div>`).join('');
    }
  }

  // ---- TRADINGVIEW LIGHTWEIGHT CHARTS & EMBED CONTROLLER ----
  function computeEmaArray(bars, period) {
    if (!bars.length) return [];
    const k = 2 / (period + 1);
    let ema = bars[0].close;
    return bars.map((b, i) => {
      ema = i === 0 ? b.close : b.close * k + ema * (1 - k);
      return { time: b.time, value: ema };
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
      if (i === 0) atr.push(tr[0]);
      else atr.push((atr[i - 1] * (period - 1) + tr[i]) / period);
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
      out.push({ time: bars[i].time, value: val, color: dir === 1 ? '#0ecb81' : '#f6465d' });
    }
    return out;
  }

  async function loadChartForCoin(coin, tf) {
    const overlay = document.getElementById('chartLoadingOverlay');
    overlay.classList.remove('hidden');
    try {
      if (IS_STATIC_CLOUD) {
        if (!staticChartsBundle) {
          const resp = await fetch(`./data/charts_1h.json?t=${Date.now()}`);
          staticChartsBundle = await resp.json();
        }
        activeChartData = staticChartsBundle[coin.symbol] || { bars: [], levels: coin.levels || {} };
      } else {
        const qs = new URLSearchParams({
          tf,
          address: coin.address || '',
          chain: coin.chain || 'sol',
          id: coin.id || '',
          reku_mid: coin.reku?.mid ? String(coin.reku.mid) : '',
        });
        const resp = await fetch(`/api/chart/${encodeURIComponent(coin.track)}/${encodeURIComponent(coin.symbol)}?${qs}`);
        const json = await resp.json();
        if (!json.ok) throw new Error(json.error);
        activeChartData = json.data;
      }

      if (activeChartData.levels?.entry_low) {
        coin.levels = activeChartData.levels;
        renderLevelsAndCalc(coin, activeChartData.levels);
      }
      renderActiveChartView();
    } catch (err) {
      console.error('Chart error:', err);
    } finally {
      overlay.classList.add('hidden');
    }
  }

  function renderActiveChartView() {
    const lwBox = document.getElementById('tvLightweightBox');
    const emBox = document.getElementById('tvEmbedBox');
    const indBar = document.getElementById('indBar');

    if (activeChartMode === 'embed') {
      lwBox.classList.add('hidden');
      indBar.classList.add('hidden');
      emBox.classList.remove('hidden');
      renderEmbedWidget();
      return;
    }

    emBox.classList.add('hidden');
    lwBox.classList.remove('hidden');
    indBar.classList.remove('hidden');
    renderLightweightChart();
  }

  function renderEmbedWidget() {
    const emBox = document.getElementById('tvEmbedBox');
    if (!activeCoin) return;
    if (activeCoin.address) {
      const chainSlug = activeCoin.chain === 'base' ? 'base' : 'solana';
      emBox.innerHTML = `<iframe src="https://dexscreener.com/${chainSlug}/${encodeURIComponent(activeCoin.address)}?embed=1&theme=dark&trades=0&info=0" style="width:100%;height:100%;border:0;"></iframe>`;
      return;
    }

    const tfMap = { '15m': '15', '1h': '60', '4h': '240', '1d': 'D' };
    const tvSym = `BINANCE:${activeCoin.symbol}USDT`;
    const tvUrl = `https://s.tradingview.com/widgetembed/?symbol=${encodeURIComponent(tvSym)}&interval=${tfMap[activeTf] || '60'}&theme=dark&style=1&timezone=Asia%2FJakarta&withdateranges=1&hide_side_toolbar=0&allow_symbol_change=1`;
    emBox.innerHTML = `<iframe src="${tvUrl}" style="width:100%;height:100%;border:0;"></iframe>`;
  }

  function renderLightweightChart() {
    const box = document.getElementById('tvLightweightBox');
    const barsRaw = activeChartData?.bars || [];
    const lv = activeChartData?.levels || activeCoin?.levels || {};
    if (!window.LightweightCharts || !barsRaw.length) return;

    // Deduplicate & sort strictly ascending in Unix SECONDS
    const cleanBars = [];
    const seen = new Set();
    barsRaw
      .map(b => ({
        time: Math.floor(Number(b.time) / 1000),
        open: Number(b.open),
        high: Number(b.high),
        low: Number(b.low),
        close: Number(b.close),
        volume: Number(b.volume || 0),
      }))
      .sort((a, b) => a.time - b.time)
      .forEach(b => {
        if (b.time > 0 && !seen.has(b.time)) {
          seen.add(b.time);
          cleanBars.push(b);
        }
      });

    if (!cleanBars.length) return;

    const pf = priceFormatFor(cleanBars[cleanBars.length - 1].close);

    if (!lwChart) {
      const { createChart, CrosshairMode, LineStyle } = window.LightweightCharts;
      lwChart = createChart(box, {
        width: box.clientWidth || 760,
        height: box.clientHeight || 488,
        layout: { background: { color: '#0b0e11' }, textColor: '#848e9c' },
        grid: { vertLines: { color: 'rgba(43,49,57,0.45)' }, horzLines: { color: 'rgba(43,49,57,0.45)' } },
        crosshair: { mode: CrosshairMode.Normal },
        rightPriceScale: { borderColor: '#2b3139', scaleMargins: { top: 0.1, bottom: 0.2 } },
        timeScale: { borderColor: '#2b3139', timeVisible: true, secondsVisible: false },
        localization: {
          timeFormatter: (ts) => new Date(ts * 1000).toLocaleString('id-ID', {
            timeZone: 'Asia/Jakarta', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false
          }) + ' WIB',
        },
      });

      candleSeries = lwChart.addCandlestickSeries({
        upColor: '#0ecb81', downColor: '#f6465d',
        borderUpColor: '#0ecb81', borderDownColor: '#f6465d',
        wickUpColor: '#0ecb81', wickDownColor: '#f6465d',
        priceFormat: pf,
      });

      volumeSeries = lwChart.addHistogramSeries({
        priceFormat: { type: 'volume' },
        priceScaleId: '',
      });
      lwChart.priceScale('').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });

      ema20Series = lwChart.addLineSeries({ color: '#38bdf8', lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });
      ema50Series = lwChart.addLineSeries({ color: '#f0b90b', lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });
      stSeries = lwChart.addLineSeries({ color: '#0ecb81', lineWidth: 2, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false, priceFormat: pf });

      window.addEventListener('resize', () => {
        if (lwChart && box.clientWidth > 0) lwChart.applyOptions({ width: box.clientWidth, height: box.clientHeight });
      });
    } else {
      candleSeries.applyOptions({ priceFormat: pf });
      ema20Series.applyOptions({ priceFormat: pf });
      ema50Series.applyOptions({ priceFormat: pf });
      stSeries.applyOptions({ priceFormat: pf });
    }

    candleSeries.setData(cleanBars);

    // Volume
    if (activeOverlays.has('volume')) {
      volumeSeries.setData(cleanBars.map(b => ({
        time: b.time,
        value: b.volume,
        color: b.close >= b.open ? 'rgba(14,203,129,0.28)' : 'rgba(246,70,93,0.28)',
      })));
    } else {
      volumeSeries.setData([]);
    }

    // EMAs & SuperTrend
    ema20Series.setData(activeOverlays.has('ema20') ? computeEmaArray(cleanBars, 20) : []);
    ema50Series.setData(activeOverlays.has('ema50') ? computeEmaArray(cleanBars, 50) : []);
    stSeries.setData(activeOverlays.has('supertrend') ? computeSuperTrendArray(cleanBars, 10, 3) : []);

    // Clear old priceLines
    priceLines.forEach(pl => { try { candleSeries.removePriceLine(pl); } catch (_) {} });
    priceLines = [];

    if (activeOverlays.has('levels') && lv.entry_low) {
      const { LineStyle } = window.LightweightCharts;
      const linesSpec = [
        { price: lv.tp3, color: '#f0b90b', lineWidth: 1, lineStyle: LineStyle.Dotted, title: `TP3 (1:${lv.rr3})` },
        { price: lv.tp2, color: '#0ecb81', lineWidth: 2, lineStyle: LineStyle.Dashed, title: `TP2 (1:${lv.rr2})` },
        { price: lv.tp1, color: '#0ecb81', lineWidth: 1, lineStyle: LineStyle.Dashed, title: `TP1 (1:${lv.rr1})` },
        { price: lv.entry_high, color: '#38bdf8', lineWidth: 1, lineStyle: LineStyle.Dashed, title: 'ENTRY ATAS' },
        { price: lv.entry_low, color: '#38bdf8', lineWidth: 1, lineStyle: LineStyle.Dashed, title: 'ENTRY BAWAH' },
        { price: lv.sl, color: '#f6465d', lineWidth: 2, lineStyle: LineStyle.Solid, title: `STOP LOSS (-${lv.risk_pct}%)` },
      ];
      linesSpec.forEach(spec => {
        if (spec.price > 0) {
          priceLines.push(candleSeries.createPriceLine({ ...spec, axisLabelVisible: true }));
        }
      });
    }

    // SMC Markers (OB & FVG)
    if (activeOverlays.has('markers') && lv.smc) {
      const markers = [];
      (lv.smc.ob || []).forEach(ob => {
        const t = Math.floor(Number(ob.start_time) / 1000);
        if (seen.has(t)) markers.push({ time: t, position: 'belowBar', color: '#a855f7', shape: 'arrowUp', text: 'OB' });
      });
      (lv.smc.fvg || []).forEach(fvg => {
        const t = Math.floor(Number(fvg.start_time) / 1000);
        if (seen.has(t)) markers.push({ time: t, position: 'belowBar', color: '#f0b90b', shape: 'circle', text: 'FVG' });
      });
      markers.sort((a, b) => a.time - b.time);
      candleSeries.setMarkers(markers);
    } else {
      candleSeries.setMarkers([]);
    }

    lwChart.timeScale().fitContent();
  }

  // ---- SECTION 2: 09:00 WIB PNL & HOLD LEDGER ----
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

    document.getElementById('lkBest').textContent = sum.best_pick
      ? `${sum.best_pick.symbol} (+${sum.best_pick.peak_pnl_pct}%)`
      : '--';

    const filtered = activeLedgerFilter === 'all'
      ? signals
      : signals.filter(s => s.eval_status === activeLedgerFilter);

    const tbody = document.getElementById('ledgerTableBody');
    if (!filtered.length) {
      tbody.innerHTML = '<tr><td colspan="10" class="loading-cell">Tidak ada sinyal pada filter ini.</td></tr>';
      return;
    }

    tbody.innerHTML = filtered.map((s, i) => {
      const rawPnl = Number(s.pnl_0900_pct || 0);
      const discPnl = Number(s.disciplined_pnl_pct || rawPnl);
      const toneClass = s.verdict_tone === 'green' ? 'badge-green'
        : s.verdict_tone === 'cyan' ? 'badge-cyan'
        : s.verdict_tone === 'amber' ? 'badge-amber' : 'badge-red';
      const statusBadge = s.eval_status === 'EVALUATED_0900'
        ? '<span class="cg-badge badge-green">Selesai 09:00</span>'
        : '<span class="cg-badge badge-cyan">Live → Besok 09:00</span>';

      return `
        <tr data-lidx="${i}">
          <td class="num">${escapeHtml(s.signal_time_wib)}</td>
          <td><strong>${escapeHtml(s.symbol)}</strong><div class="t-name">${s.track === 'onchain_alpha' ? 'Solana On-Chain' : (s.in_reku ? 'REKU IDR' : 'Global CEX')}</div></td>
          <td><span class="cg-badge badge-purple">${escapeHtml(s.coin_type || (s.track === 'onchain_alpha' ? 'Memecoin On-Chain' : 'Altcoin'))}</span></td>
          <td class="num">${fmtIdr(s.signal_price_idr)}<div class="t-name">${fmtUsd(s.signal_price_usd)}</div></td>
          <td class="num">${escapeHtml(s.eval_target_wib)}<div>${statusBadge}</div></td>
          <td class="num">${fmtIdr(s.eval_price_idr)}<div class="t-name">${fmtUsd(s.eval_price_usd)}</div></td>
          <td class="num up">+${Number(s.peak_pnl_pct || 0).toFixed(2)}%</td>
          <td class="num">
            <span class="${rawPnl >= 0 ? 'up' : 'dn'}">Raw: ${fmtChg(rawPnl)}</span>
            <div class="t-name ${discPnl >= 0 ? 'up' : 'dn'}">Disiplin SL/TP: ${fmtChg(discPnl)} (${fmtIdr(s.disciplined_idr_1jt)})</div>
          </td>
          <td><span class="cg-badge badge-gold">${escapeHtml(s.hit_status)}</span></td>
          <td style="white-space:normal;min-width:240px;">
            <span class="cg-badge ${toneClass}">${escapeHtml(s.verdict)}</span>
            <div class="t-name" style="margin-top:3px;">${escapeHtml(s.verdict_reason)}</div>
          </td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('tr').forEach(tr => {
      tr.addEventListener('click', () => {
        const sig = filtered[Number(tr.dataset.lidx)];
        if (!sig) return;
        selectCoin({
          id: sig.cg_id || sig.address || sig.symbol.toLowerCase(),
          track: sig.track,
          chain: sig.chain,
          coin_type: sig.coin_type || 'Altcoin',
          address: sig.address,
          symbol: sig.symbol,
          name: sig.name,
          score: sig.score,
          price_usd: sig.current_price_usd || sig.signal_price_usd,
          price_idr: sig.current_price_idr || sig.signal_price_idr,
          chg_1h: 0,
          chg_24h: sig.pnl_0900_pct || 0,
          in_reku: sig.in_reku,
          smart_wallets: sig.smart_wallets,
          narasi: `Evaluasi Sinyal (${sig.signal_time_wib}) — ${sig.verdict}`,
          catalysts: [sig.verdict_reason],
          levels: {
            pattern: sig.pattern,
            entry_low: sig.entry_low,
            entry_high: sig.entry_high,
            entry_mid: sig.entry_mid,
            sl: sig.sl,
            tp1: sig.tp1,
            tp2: sig.tp2,
            tp3: sig.tp3,
            risk_pct: Math.round(((sig.entry_mid - sig.sl) / sig.entry_mid) * 1000) / 10,
            rr1: 1.6, rr2: 3.2, rr3: 5.2,
            idr: {
              entry_low: sig.entry_low * (sig.usdt_idr_at_signal || 18450),
              entry_high: sig.entry_high * (sig.usdt_idr_at_signal || 18450),
              sl: sig.sl * (sig.usdt_idr_at_signal || 18450),
              tp1: sig.tp1 * (sig.usdt_idr_at_signal || 18450),
              tp2: sig.tp2 * (sig.usdt_idr_at_signal || 18450),
              tp3: sig.tp3 * (sig.usdt_idr_at_signal || 18450),
            }
          }
        });
        document.getElementById('screenerSection').scrollIntoView({ behavior: 'smooth' });
      });
    });
  }

  // ---- SECTION 3: SOCIAL BUZZ SVG CHART & FEED ----
  async function loadSocialForCoin(coin, extraQuery = '', force = false) {
    const feedEl = document.getElementById('socialFeed');
    feedEl.innerHTML = '<div class="loading-cell">Mengumpulkan data Twitter/X &amp; Reddit...</div>';
    try {
      if (IS_STATIC_CLOUD) {
        if (!staticSocialBundle) {
          const resp = await fetch(`./data/social.json?t=${Date.now()}`);
          staticSocialBundle = await resp.json();
        }
        const baseSoc = staticSocialBundle[coin.symbol] || { twitter: [], reddit: [], buzz_7d: [], buzz_24h: [], buzz_stats: {}, sentiment: {} };
        activeSocialData = mergeLocalPinsIntoSocial(coin.symbol, baseSoc);
      } else {
        const qs = new URLSearchParams({
          name: coin.name || coin.symbol,
          twitter_url: coin.twitter || '',
          query: extraQuery,
          force: force ? '1' : '0',
        });
        const resp = await fetch(`/api/social/${encodeURIComponent(coin.symbol)}?${qs}`);
        const json = await resp.json();
        if (!json.ok) throw new Error(json.error);
        activeSocialData = json.data;
      }
      socialCacheBySym[coin.symbol] = activeSocialData;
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

    const W = 720, H = 210, padL = 34, padR = 16, padT = 20, padB = 28;
    const innerW = W - padL - padR;
    const innerH = H - padT - padB;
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
        <rect x="${(cx - barW - 2).toFixed(1)}" y="${(padT + innerH - xH).toFixed(1)}" width="${barW}" height="${Math.max(2, xH).toFixed(1)}" rx="3" fill="#38bdf8">
          <title>${d.label} — Twitter/X: ${d.twitter}</title>
        </rect>
        <rect x="${(cx + 2).toFixed(1)}" y="${(padT + innerH - rH).toFixed(1)}" width="${barW}" height="${Math.max(2, rH).toFixed(1)}" rx="3" fill="#fb923c">
          <title>${d.label} — Reddit: ${d.reddit}</title>
        </rect>
        <text x="${cx.toFixed(1)}" y="${(H - 8).toFixed(1)}" text-anchor="middle" fill="#848e9c" font-size="11">${escapeHtml(d.label)}</text>
        <text x="${cx.toFixed(1)}" y="${Math.max(12, totY - 7).toFixed(1)}" text-anchor="middle" fill="#f0b90b" font-size="10" font-weight="700">${d.total}</text>
      `;
    });

    const gridLines = [0, 0.5, 1].map(frac => {
      const y = padT + innerH * (1 - frac);
      const val = Math.round(maxVal * frac);
      return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#2b3139" stroke-dasharray="3,3" />
              <text x="${padL - 6}" y="${y + 4}" text-anchor="end" fill="#848e9c" font-size="10">${val}</text>`;
    }).join('');

    wrap.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:100%;display:block;">
        ${gridLines}
        ${barsSvg}
        <polyline fill="none" stroke="#f0b90b" stroke-width="2.2" points="${linePts.join(' ')}" />
        ${linePts.map(pt => { const [x, y] = pt.split(','); return `<circle cx="${x}" cy="${y}" r="3.5" fill="#f0b90b" />`; }).join('')}
      </svg>
    `;
  }

  function renderSocialFeed() {
    if (!activeSocialData) return;
    const xList = activeSocialData.twitter || [];
    const rList = activeSocialData.reddit || [];
    const sent = activeSocialData.sentiment || {};

    document.getElementById('countX').textContent = xList.length;
    document.getElementById('countReddit').textContent = rList.length;
    const sb = document.getElementById('sentimentBadge');
    sb.textContent = sent.label || 'NETRAL';
    sb.className = `cg-badge ${sent.tone === 'bull' ? 'badge-green' : sent.tone === 'bear' ? 'badge-red' : 'badge-cyan'}`;

    let items = [];
    if (activeSocialTab === 'twitter') items = xList.map(i => ({ ...i, _p: '𝕏 Twitter/X' }));
    else if (activeSocialTab === 'reddit') items = rList.map(i => ({ ...i, _p: '👽 Reddit' }));
    else {
      const n = Math.max(xList.length, rList.length);
      for (let i = 0; i < n; i++) {
        if (xList[i]) items.push({ ...xList[i], _p: '𝕏 Twitter/X' });
        if (rList[i]) items.push({ ...rList[i], _p: '👽 Reddit' });
      }
    }

    const feedEl = document.getElementById('socialFeed');
    if (!items.length) {
      feedEl.innerHTML = '<div class="loading-cell">Belum ada postingan terbaru. Klik "+ Tambah Twitter/X" atau "+ Tambah Reddit" untuk mencari kata kunci spesifik.</div>';
      return;
    }

    feedEl.innerHTML = items.map(it => `
      <div class="soc-card ${it.is_custom ? 'custom-pin' : ''}">
        <div class="soc-top"><span><strong>${it._p}</strong> • ${escapeHtml(it.source || '')}</span><span>${escapeHtml(it.published || '')}</span></div>
        ${it.url ? `<a class="soc-title" href="${escapeHtml(it.url)}" target="_blank" rel="noopener">${escapeHtml(it.title)} ↗</a>` : `<div class="soc-title">${escapeHtml(it.title)}</div>`}
        ${it.note ? `<div class="soc-note">📝 ${escapeHtml(it.note)}</div>` : ''}
      </div>
    `).join('');
  }

  // ---- SECTION 1B: STRUCTURED DOSSIER CARDS (JIMMY A/B/C FORMAT) ----
  function fmtMcMiliarIdr(coin) {
    const rate = Number(screenData?.usdt_idr || 18450);
    const mcUsd = Number(coin.market_cap || 0);
    if (mcUsd <= 0) return '--';
    const miliar = coin.mc_idr_miliar || ((mcUsd * rate) / 1e9);
    return miliar >= 1000 ? `~Rp ${(miliar / 1000).toFixed(2)} Triliun` : `~Rp ${Number(miliar).toFixed(2)} Miliar`;
  }

  function getSocialForDossier(coin) {
    const sym = coin.symbol;
    if (socialCacheBySym[sym]) return socialCacheBySym[sym];
    if (staticSocialBundle && staticSocialBundle[sym]) return staticSocialBundle[sym];
    return null;
  }

  function formatCoinDossierText(coin, idx, soc) {
    const lv = coin.levels || {};
    const idr = lv.idr || {};
    const bs = soc?.buzz_stats || {};
    const rdTop = (soc?.reddit || [])[0];
    const xLine = `${coin.narasi || ''} (Buzz X 24J: ${bs.twitter_24h ?? 0} | ${ (coin.catalysts || []).slice(0, 2).join('; ') })`;
    const rdLine = rdTop
      ? `Sub-forum ${rdTop.source || 'Reddit'}: "${rdTop.title || ''}"`
      : `Struktur ${lv.pattern || 'Akumulasi 1H'} | Rasio Vol/MC ${Number(coin.vol_mc_ratio || 0).toFixed(2)}x.`;

    const lines = [
      `${idx}. ${coin.symbol} (${coin.name}) — [${coin.coin_type || 'Altcoin'}] | Skor ${coin.score}/100`,
      `Jenis Koin: ${coin.coin_type || 'Altcoin'}`,
      `Jaringan: ${coin.network_label || (coin.chain === 'base' ? 'Base L2' : coin.chain === 'sol' ? 'Solana' : 'Spot CEX / REKU')}`,
    ];
    if (coin.address) lines.push(`Contract Address (CA): ${coin.address}`);
    lines.push(
      `Harga Terkini: ${fmtUsd(coin.price_usd)} | ${fmtIdr(coin.price_idr)} (1H: ${fmtChg(coin.chg_1h)} | 24H: ${fmtChg(coin.chg_24h)})`,
      `Market Cap: ${fmtCompactUsd(coin.market_cap)} (${fmtMcMiliarIdr(coin)}) | ${coin.track === 'onchain_alpha' ? 'Likuiditas Pool: ' + fmtCompactUsd(coin.liquidity) : 'Float: ' + (coin.float_pct || 100) + '%'}`,
      `Volume 24 Jam: ${fmtCompactUsd(coin.volume_24h)} | Volume 1 Jam Terakhir: ${fmtCompactUsd(coin.volume_1h || 0)}`,
      '',
      'A. Pantauan Narasi Sosial (Twitter/X & Reddit)',
      `- Pantauan X (Twitter): ${xLine}`,
      `- Pantauan Reddit (${bs.reddit_24h ?? 0} thread): ${rdLine}`,
      '',
      `B. Analisis Forensik (${coin.forensic_source || (coin.track === 'onchain_alpha' ? 'GMGN Live Audit' : 'Audit Tokenomics CEX')})`,
      coin.track === 'onchain_alpha'
        ? `- Smart Money: ${coin.smart_wallets} dompet pintar | Renowned: ${coin.renowned_wallets} | Dev Hold: ${coin.dev_hold_pct}% (${coin.creator_close ? 'creator_close' : 'aktif'}) | Top 10: ${coin.top_10_pct}% (${Number(coin.holder_count || 0).toLocaleString('id-ID')} holders) | Rat: ${coin.rat_trader_pct || 0}% | CTO: ${coin.cto_flag}`
        : `- Float Beredar: ${coin.float_pct || 100}% | Vol/MC: ${(Number(coin.vol_mc_ratio || 0) * 100).toFixed(1)}% | Pola: ${lv.pattern || '-'}`,
      '',
      'C. Setup Eksekusi Trading',
      `- Kapan Entry: ${fmtUsd(lv.entry_low)} – ${fmtUsd(lv.entry_high)} (${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)})`,
      `- Stop Loss (SL): ${fmtUsd(lv.sl)} (${fmtIdr(idr.sl)}) — Risiko: ~${lv.risk_pct || '--'}%`,
      `- TP 1 (40% posisi): ${fmtUsd(lv.tp1)} (${fmtIdr(idr.tp1)}) (R:R = 1 : ${lv.rr1 || 1.6})`,
      `- TP 2 (40% posisi): ${fmtUsd(lv.tp2)} (${fmtIdr(idr.tp2)}) (R:R = 1 : ${lv.rr2 || 3.2})`,
      `- TP 3 (20% posisi): ${fmtUsd(lv.tp3)} (${fmtIdr(idr.tp3)}) (R:R = 1 : ${lv.rr3 || 5.2})`
    );
    return lines.join('\n');
  }

  function renderDossierSection() {
    if (!screenData) return;
    const grid = document.getElementById('dossierCardsGrid');
    if (!grid) return;

    const rawList = screenData[activeDossierTrack] || [];
    const list = rawList.filter(c => matchesCoinTypeFilter(c.coin_type, activeCoinTypeFilter));
    if (!list.length) {
      grid.innerHTML = '<div class="loading-cell">Belum ada koin di kategori dan filter jenis koin ini.</div>';
      return;
    }

    grid.innerHTML = list.map((coin, idx) => {
      const lv = coin.levels || {};
      const idr = lv.idr || {};
      const soc = getSocialForDossier(coin);
      const bs = soc?.buzz_stats || {};
      const rdTop = (soc?.reddit || [])[0];
      const netLbl = coin.network_label || (coin.chain === 'base' ? 'Base L2' : coin.chain === 'sol' ? 'Solana (Raydium / Jupiter)' : (coin.in_reku ? 'Spot REKU IDR / Gate.io' : 'Spot CEX Global'));
      const vol1hTxt = coin.volume_1h ? fmtCompactUsd(coin.volume_1h) : fmtCompactUsd(Number(coin.volume_24h || 0) / 24);
      const catsTxt = (coin.catalysts || []).slice(0, 2).map(x => escapeHtml(x)).join('; ');

      const forensicItems = coin.track === 'onchain_alpha'
        ? `
          <li><strong>Smart Money:</strong> ${coin.smart_wallets} dompet pintar terverifikasi | <strong>Renowned:</strong> ${coin.renowned_wallets} dompet elit.</li>
          <li><strong>Integritas Developer:</strong> ${coin.dev_hold_pct}% Dev Hold (${coin.creator_close ? 'creator_close' : 'aktif'}) | Honeypot: ${coin.is_honeypot ?? 0}${coin.rugcheck_score >= 0 ? ` | RugCheck Score: ${coin.rugcheck_score} (LP Lock ${coin.lp_locked_pct || 0}%)` : ''}.</li>
          <li><strong>Konsentrasi Top 10 Holder:</strong> ${coin.top_10_pct}% (${Number(coin.holder_count || 0).toLocaleString('id-ID')} holders) | Rat Trader: ${coin.rat_trader_pct || 0}% | CTO Flag: ${coin.cto_flag ?? 0}.</li>
        `
        : `
          <li><strong>Float Beredar:</strong> <span class="${(coin.float_pct || 100) >= 70 ? 'up' : 'dn'}">${coin.float_pct || 100}%</span> | <strong>Rasio Vol/MC:</strong> ${(Number(coin.vol_mc_ratio || 0) * 100).toFixed(1)}%.</li>
          <li><strong>Pola 1H &amp; Akses:</strong> ${escapeHtml(lv.pattern || '-')} | ${coin.in_reku ? 'Tersedia Spot REKU Rupiah ✅' : 'Spot CEX Global'}.</li>
        `;

      return `
        <article class="dossier-card" data-didx="${idx}">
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
              <button type="button" class="cg-btn cg-btn-xs cg-btn-gold btn-dos-chart" data-didx="${idx}">📊 Chart</button>
              <button type="button" class="cg-btn cg-btn-xs cg-btn-ghost btn-dos-copy" data-didx="${idx}">📋 Salin</button>
            </div>
          </div>

          <div class="dc-meta-list num">
            <div class="dc-meta-item"><strong>Jenis Koin:</strong> ${escapeHtml(coin.coin_type || 'Altcoin')}</div>
            <div class="dc-meta-item"><strong>Jaringan:</strong> ${escapeHtml(netLbl)}</div>
            ${coin.address ? `<div class="dc-ca-row"><strong>CA:</strong> <code>${escapeHtml(coin.address)}</code></div>` : ''}
            <div class="dc-meta-item"><strong>Harga Live:</strong> ${fmtUsd(coin.price_usd)} | ${fmtIdr(coin.price_idr)}</div>
            <div class="dc-meta-item"><strong>Market Cap:</strong> ${fmtCompactUsd(coin.market_cap)} (${fmtMcMiliarIdr(coin)})</div>
            <div class="dc-meta-item"><strong>${coin.track === 'onchain_alpha' ? 'Likuiditas Pool' : 'Float Beredar'}:</strong> ${coin.track === 'onchain_alpha' ? fmtCompactUsd(coin.liquidity) : `${coin.float_pct || 100}%`}</div>
            <div class="dc-meta-item"><strong>Vol 24J / 1J:</strong> ${fmtCompactUsd(coin.volume_24h)} / ${vol1hTxt}</div>
          </div>

          <div class="dc-sec">
            <div class="dc-sec-title">A. Pantauan Narasi Sosial (Twitter/X &amp; Reddit)</div>
            <ul class="dc-bullets">
              <li><strong>X (Twitter):</strong> ${escapeHtml(coin.narasi || '-')} ${catsTxt ? '— ' + catsTxt : ''} (Buzz X 24J: ${bs.twitter_24h ?? 0}).</li>
              <li><strong>Reddit (${bs.reddit_24h ?? 0} diskusi 24J):</strong> ${rdTop ? `${escapeHtml(rdTop.source || 'Reddit')}: "${escapeHtml(rdTop.title || '')}"` : `Pantauan struktur ${escapeHtml(lv.pattern || '1H')} &amp; rasio Vol/MC ${Number(coin.vol_mc_ratio || 0).toFixed(2)}x.`}</li>
            </ul>
          </div>

          <div class="dc-sec sec-forensic">
            <div class="dc-sec-title">B. ${coin.track === 'onchain_alpha' ? `Analisis Forensik On-Chain (${escapeHtml(coin.forensic_source || 'GMGN / RugCheck Live Audit')})` : 'Audit Fundamental &amp; Tokenomics CEX'}</div>
            <ul class="dc-bullets">${forensicItems}</ul>
          </div>

          <div class="dc-sec sec-setup num">
            <div class="dc-sec-title">C. Setup Eksekusi Trading</div>
            <ul class="dc-bullets">
              <li><strong>Kapan Entry:</strong> ${fmtUsd(lv.entry_low)} – ${fmtUsd(lv.entry_high)} (${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)}) • <em>${escapeHtml(lv.waktu_entry_wib || '19:30–22:00 WIB')}</em></li>
              <li><strong>Stop Loss (SL):</strong> <span class="dn">${fmtUsd(lv.sl)} (${fmtIdr(idr.sl)})</span> — Risiko: ~${lv.risk_pct || '--'}%</li>
              <li><strong>TP 1 (40% posisi):</strong> <span class="up">${fmtUsd(lv.tp1)} (${fmtIdr(idr.tp1)})</span> (R:R = 1 : ${lv.rr1 || 1.6})</li>
              <li><strong>TP 2 (40% posisi):</strong> <span class="up">${fmtUsd(lv.tp2)} (${fmtIdr(idr.tp2)})</span> (R:R = 1 : ${lv.rr2 || 3.2})</li>
              <li><strong>TP 3 (20% moonbag):</strong> <span class="up">${fmtUsd(lv.tp3)} (${fmtIdr(idr.tp3)})</span> (R:R = 1 : ${lv.rr3 || 5.2})</li>
            </ul>
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('.btn-dos-chart').forEach(btn => {
      btn.addEventListener('click', () => {
        const c = list[Number(btn.dataset.didx)];
        if (c) {
          selectCoin(c);
          document.getElementById('screenerSection').scrollIntoView({ behavior: 'smooth' });
        }
      });
    });

    grid.querySelectorAll('.btn-dos-copy').forEach(btn => {
      btn.addEventListener('click', () => {
        const idx = Number(btn.dataset.didx);
        const c = list[idx];
        if (c) copyText(formatCoinDossierText(c, idx + 1, getSocialForDossier(c)), btn, '📋 Salin');
      });
    });
  }

  // ---- WHATSAPP FORMAT ----
  function formatCoinWa(coin) {
    const lv = coin.levels || {};
    const idr = lv.idr || {};
    return [
      `*🚀 ${coin.symbol} (${coin.name})* — Skor ${coin.score}/100`,
      `• Harga: *${fmtIdr(coin.price_idr)}* (${fmtUsd(coin.price_usd)}) | 1H: ${fmtChg(coin.chg_1h)} | 24H: ${fmtChg(coin.chg_24h)}`,
      coin.address ? `• CA: \`${coin.address}\`` : `• Status: ${coin.in_reku ? 'REKU IDR' : 'Global CEX'} | Float: ${coin.float_pct || 100}%`,
      `• Entry: ${fmtIdr(idr.entry_low)} – ${fmtIdr(idr.entry_high)} | SL: ${fmtIdr(idr.sl)} (-${lv.risk_pct}%)`,
      `• TP1: ${fmtIdr(idr.tp1)} | TP2: ${fmtIdr(idr.tp2)} (1:${lv.rr2}) | TP3: ${fmtIdr(idr.tp3)}`,
    ].join('\n');
  }

  async function copyText(text, btn, orig) {
    try {
      await navigator.clipboard.writeText(text);
      btn.textContent = '✅ Tersalin!';
      setTimeout(() => { btn.textContent = orig; }, 2000);
    } catch (_) {
      prompt('Salin teks:', text);
    }
  }

  // ---- EVENTS ----
  document.querySelectorAll('.track-tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.track-tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeTrack = b.dataset.track;
    renderScreenerTable();
    const list = screenData?.[activeTrack] || [];
    if (list.length) selectCoin(list[0]);
  }));

  document.querySelectorAll('.ldg-tab').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.ldg-tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeLedgerFilter = b.dataset.ldg;
    renderLedger();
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

  document.getElementById('refreshBtn').addEventListener('click', () => { loadScreening(true); loadLedger(true); });
  document.getElementById('refreshLedgerBtn').addEventListener('click', () => loadLedger(true));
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
  document.getElementById('sendTelegramBtn')?.addEventListener('click', async ev => {
    const btn = ev.currentTarget;
    if (IS_STATIC_CLOUD) {
      alert('Mode GitHub Pages mengirimkan sinyal otomatis ke Bot Telegram setiap hari pukul 15:00 WIB (Screening) & 09:00 WIB (Evaluasi PnL). Untuk kirim manual instan dari browser, jalankan server lokal app.py atau Actions workflow_dispatch.');
      return;
    }
    const orig = btn.textContent;
    btn.disabled = true;
    btn.textContent = '⏳ Mengirim...';
    try {
      const resp = await fetch('/api/telegram/send', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kind: 'screen' })
      });
      const json = await resp.json();
      if (json.ok) {
        btn.textContent = `✅ Terkirim (${json.sent})`;
        setTimeout(() => { btn.textContent = orig; }, 2500);
      } else {
        alert('Gagal kirim Telegram: ' + (json.error || 'Unknown error'));
        btn.textContent = orig;
      }
    } catch (err) {
      alert('Error Telegram: ' + err.message);
      btn.textContent = orig;
    } finally {
      btn.disabled = false;
    }
  });
  document.getElementById('calcCapital').addEventListener('input', updatePositionCalc);
  document.getElementById('calcRiskPct').addEventListener('input', updatePositionCalc);
  document.getElementById('copyCaBtn').addEventListener('click', e => {
    if (activeCoin?.address) copyText(activeCoin.address, e.target, 'Salin');
  });
  document.getElementById('copyCoinWaBtn').addEventListener('click', e => {
    if (activeCoin) copyText(formatCoinWa(activeCoin), e.target, '📋 Salin WA');
  });
  document.getElementById('copyAllWaBtn').addEventListener('click', e => {
    if (!screenData) return;
    const msg = `*📊 ALPHATOKEN SCREENING (${screenData.generated_at_wib})*\n\n` +
      (screenData.reku_overnight || []).slice(0, 2).map(formatCoinWa).join('\n\n') + '\n\n' +
      (screenData.onchain_alpha || []).slice(0, 2).map(formatCoinWa).join('\n\n');
    copyText(msg, e.target, '📲 Salin WA');
  });

  function openAddSocial(plat) {
    document.getElementById('asfPlatform').value = plat;
    document.getElementById('asfTitle').textContent = plat === 'twitter'
      ? `𝕏 Tambah / Cari Sumber Twitter/X (${activeCoin?.symbol || ''})`
      : `👽 Tambah / Cari Diskusi Reddit (${activeCoin?.symbol || ''})`;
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
        url: payload.url,
        note: payload.note,
        added_at_wib: new Date().toLocaleString('id-ID', { timeZone: 'Asia/Jakarta', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) + ' WIB',
      });
      activeSocialData = mergeLocalPinsIntoSocial(activeCoin.symbol, activeSocialData || { twitter: [], reddit: [] });
      renderSocialFeed();
      document.getElementById('addSocialForm').reset();
      document.getElementById('addSocialForm').classList.add('hidden');
      return;
    }
    const resp = await fetch('/api/social/add', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
    });
    const json = await resp.json();
    if (json.ok) {
      activeSocialData = json.data;
      socialCacheBySym[coin.symbol] = activeSocialData;
      renderBuzzChart();
      renderSocialFeed();
      renderDossierSection();
      document.getElementById('addSocialForm').reset();
      document.getElementById('addSocialForm').classList.add('hidden');
    } else alert(json.error);
  });

  document.getElementById('lookupForm').addEventListener('submit', async ev => {
    ev.preventDefault();
    const inp = document.getElementById('lookupInput');
    const q = inp.value.trim();
    if (!q) return;
    if (IS_STATIC_CLOUD) { alert('Fitur Audit CA Instan membutuhkan server Flask lokal (app.py).'); return; }
    const btn = ev.target.querySelector('button');
    btn.disabled = true; btn.textContent = '⏳...';
    try {
      const resp = await fetch('/api/lookup', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query: q })
      });
      const json = await resp.json();
      if (!json.ok) throw new Error(json.error);
      const coin = json.data;
      if (screenData && Array.isArray(screenData[coin.track])) {
        screenData[coin.track] = [coin, ...screenData[coin.track].filter(x => x.symbol !== coin.symbol)];
        activeTrack = coin.track;
        document.querySelectorAll('.track-tab').forEach(b => b.classList.toggle('active', b.dataset.track === activeTrack));
      }
      await selectCoin(coin);
      inp.value = '';
    } catch (err) {
      alert(err.message);
    } finally {
      btn.disabled = false; btn.textContent = '🔍 Audit';
    }
  });

  // Boot both Screener & 09:00 WIB Ledger concurrently
  loadScreening(false);
  loadLedger(false);
})();
