/* AlphaToken Chart Analytics Engine — Harmonic Dual-PRZ + Elliott Wave + Safe Backtest Studio
 * Pure modular vanilla JS (zero eval / zero new Function / zero monkey-patching).
 * Combines GOZI Terminal SVG Anti-Collision Overlay + `fibonacci-harmonic-wave` Mathematical Models.
 */
(() => {
  'use strict';

  function fmtPx(p) {
    const n = Number(p || 0);
    if (n <= 0) return '0';
    if (n >= 1000) return n.toLocaleString('en-US', { maximumFractionDigits: 2 });
    if (n >= 1) return n.toFixed(3).replace(/\.?0+$/, '');
    if (n >= 0.01) return n.toFixed(4);
    if (n >= 0.0001) return n.toFixed(6);
    return n.toFixed(8);
  }

  function computeATR(bars, period = 14) {
    const atr = new Array(bars.length).fill(0);
    if (!bars.length) return atr;
    let sum = 0;
    for (let i = 0; i < bars.length; i++) {
      const h = Number(bars[i].high);
      const l = Number(bars[i].low);
      const prevC = i > 0 ? Number(bars[i - 1].close) : Number(bars[i].open);
      const tr = Math.max(h - l, Math.abs(h - prevC), Math.abs(l - prevC));
      if (i < period) {
        sum += tr;
        atr[i] = sum / (i + 1);
      } else {
        atr[i] = (atr[i - 1] * (period - 1) + tr) / period;
      }
    }
    return atr;
  }

  function computeEMA(bars, period) {
    if (!bars.length) return [];
    const k = 2 / (period + 1);
    let ema = Number(bars[0].close);
    return bars.map((b, i) => {
      const c = Number(b.close);
      ema = i === 0 ? c : c * k + ema * (1 - k);
      return ema;
    });
  }

  function computeRSI(bars, period = 14) {
    const out = new Array(bars.length).fill(50);
    if (bars.length <= period) return out;
    let avgG = 0, avgL = 0;
    for (let i = 1; i <= period; i++) {
      const d = Number(bars[i].close) - Number(bars[i - 1].close);
      avgG += Math.max(0, d);
      avgL += Math.max(0, -d);
    }
    avgG /= period;
    avgL /= period;
    out[period] = avgL === 0 ? 100 : 100 - 100 / (1 + avgG / avgL);
    for (let i = period + 1; i < bars.length; i++) {
      const d = Number(bars[i].close) - Number(bars[i - 1].close);
      avgG = (avgG * (period - 1) + Math.max(0, d)) / period;
      avgL = (avgL * (period - 1) + Math.max(0, -d)) / period;
      out[i] = avgL === 0 ? 100 : 100 - 100 / (1 + avgG / avgL);
    }
    return out;
  }

  function computeStochRSI(bars, rsiLen = 14, stochLen = 10) {
    const rsi = computeRSI(bars, rsiLen);
    const kArr = new Array(bars.length).fill(50);
    const dArr = new Array(bars.length).fill(50);
    const rawK = new Array(bars.length).fill(50);
    for (let i = rsiLen; i < bars.length; i++) {
      let mn = Infinity, mx = -Infinity;
      for (let j = Math.max(rsiLen, i - stochLen + 1); j <= i; j++) {
        if (rsi[j] < mn) mn = rsi[j];
        if (rsi[j] > mx) mx = rsi[j];
      }
      rawK[i] = mx - mn > 0.01 ? ((rsi[i] - mn) / (mx - mn)) * 100 : 50;
    }
    for (let i = rsiLen; i < bars.length; i++) {
      let s = 0, cnt = 0;
      for (let j = Math.max(rsiLen, i - 2); j <= i; j++) { s += rawK[j]; cnt++; }
      kArr[i] = s / Math.max(1, cnt);
    }
    for (let i = rsiLen; i < bars.length; i++) {
      let s = 0, cnt = 0;
      for (let j = Math.max(rsiLen, i - 2); j <= i; j++) { s += kArr[j]; cnt++; }
      dArr[i] = s / Math.max(1, cnt);
    }
    return { rsi, stochK: kArr, stochD: dArr };
  }

  // ---- STRUCTURAL ATR ZIG-ZAG PIVOTS ----
  function extractStructuralPivots(bars, strength = 3) {
    const n = bars.length;
    if (n < strength * 2 + 4) return [];
    const effStrength = n < 36 ? Math.max(2, strength - 1) : strength;
    const atr = computeATR(bars, Math.min(14, Math.max(4, Math.floor(n / 3))));
    const raw = [];

    for (let i = effStrength; i < n - effStrength; i++) {
      const h = Number(bars[i].high);
      const l = Number(bars[i].low);
      let isHigh = true, isLow = true;
      for (let k = 1; k <= effStrength; k++) {
        if (Number(bars[i - k].high) > h || Number(bars[i + k].high) >= h) isHigh = false;
        if (Number(bars[i - k].low) < l || Number(bars[i + k].low) <= l) isLow = false;
      }
      if (isHigh) raw.push({ kind: 'H', idx: i, time: bars[i].time, price: h });
      if (isLow) raw.push({ kind: 'L', idx: i, time: bars[i].time, price: l });
    }

    const pivots = [];
    for (const p of raw) {
      if (!pivots.length) { pivots.push(p); continue; }
      const last = pivots[pivots.length - 1];
      if (p.kind === last.kind) {
        if ((p.kind === 'H' && p.price > last.price) || (p.kind === 'L' && p.price < last.price)) {
          pivots[pivots.length - 1] = p;
        }
      } else {
        const move = Math.abs(p.price - last.price);
        const minMove = (atr[p.idx] || 0) * 0.75;
        if (move >= minMove || p.idx - last.idx >= effStrength + 1) {
          pivots.push(p);
        }
      }
    }
    return pivots;
  }

  // ---- HARMONIC PATTERNS (Gartley, Butterfly, Bat/Crab, Deep Crab, Cypher, Shark, ABCD) ----
  function calcHarmonicScore(pairs) {
    let penalty = 0;
    for (const [actual, ideal, tol] of pairs) {
      const err = Math.abs(actual - ideal) / Math.max(tol, 0.01);
      penalty += Math.min(1, err) * (26 / pairs.length);
    }
    return Math.max(68, Math.min(99, Math.round(100 - penalty)));
  }

  function detectHarmonicPatterns(bars, opts = {}) {
    if (!Array.isArray(bars) || bars.length < 24) return [];
    const sub = bars.slice(-260);
    const n = sub.length;
    const minScore = Number(opts.minScore || 70);
    const strength = Math.max(2, Math.min(4, Number(opts.swingStrength || 3)));
    const pivots = extractStructuralPivots(sub, strength);
    if (pivots.length < 4) return [];

    const lastBar = sub[n - 1];
    const lastClose = Number(lastBar.close);
    const out = [];

    for (let i = Math.max(0, pivots.length - 14); i < pivots.length - 3; i++) {
      const [X, A, B, C] = pivots.slice(i, i + 4);
      if (n - 1 - C.idx > 48 || C.idx - X.idx < 5) continue;

      const isBull = X.kind === 'L' && A.kind === 'H' && B.kind === 'L' && C.kind === 'H';
      const isBear = X.kind === 'H' && A.kind === 'L' && B.kind === 'H' && C.kind === 'L';
      if (!isBull && !isBear) continue;

      const xa = Math.abs(A.price - X.price);
      const ab = Math.abs(B.price - A.price);
      const bc = Math.abs(C.price - B.price);
      const xc = Math.abs(C.price - X.price);
      if (Math.min(xa, ab, bc) <= 0) continue;

      const ab_xa = ab / xa;
      const bc_ab = bc / ab;
      const xc_xa = xc / xa;
      const sign = isBull ? 1 : -1;

      const fibo_guides = [{ ratio: '0.618 XA', price: A.price - sign * 0.618 * xa, style: 'thin' }];
      let type = null, name = null, score = 74;
      const prz_list = [];

      if (ab_xa >= 1.1 && ab_xa <= 1.65 && xc_xa >= 0.85 && xc_xa <= 1.18) {
        type = 'SHARK'; name = 'Shark';
        score = calcHarmonicScore([[ab_xa, 1.35, 0.3], [xc_xa, 1.0, 0.16]]);
        const d1 = A.price - sign * 0.886 * xa;
        const d2 = A.price - sign * 1.13 * xa;
        prz_list.push({ label: 'PRZ SHARK (0.886–1.13)', low: Math.min(d1, d2), high: Math.max(d1, d2), center: (d1 + d2) / 2 });
      } else if (ab_xa >= 0.36 && ab_xa <= 0.65 && ((isBull && C.price > A.price) || (!isBull && C.price < A.price)) && xc_xa >= 1.1 && xc_xa <= 1.48) {
        type = 'CYPHER'; name = 'Cypher';
        score = calcHarmonicScore([[ab_xa, 0.5, 0.15], [xc_xa, 1.272, 0.18]]);
        const d = C.price - sign * 0.786 * xc;
        prz_list.push({ label: 'PRZ CYPHER (0.786 XC)', low: d * 0.99, high: d * 1.01, center: d });
      } else {
        const bOk = isBull ? B.price > X.price : B.price < X.price;
        const cOk = isBull ? C.price < A.price : C.price > A.price;
        if (!bOk || !cOk || bc_ab < 0.35 || bc_ab > 0.92) {
          // Check pure ABCD extension if XABCD constraints didn't fit
          if (bc_ab >= 0.55 && bc_ab <= 0.82) {
            type = 'ABCD'; name = 'ABCD';
            score = calcHarmonicScore([[bc_ab, 0.618, 0.18]]);
            const dAbcd = C.price - sign * 1.272 * bc;
            prz_list.push({ label: 'PRZ ABCD (1.272 BC)', low: dAbcd * 0.99, high: dAbcd * 1.01, center: dAbcd });
          } else {
            continue;
          }
        } else if (ab_xa >= 0.36 && ab_xa < 0.59) {
          type = 'BAT_CRAB'; name = 'Bat / Crab';
          score = calcHarmonicScore([[ab_xa, 0.5, 0.14], [bc_ab, 0.618, 0.27]]);
          const dBat = A.price - sign * 0.886 * xa;
          const dCrab = A.price - sign * 1.618 * xa;
          fibo_guides.push({ ratio: '1.272 XA', price: A.price - sign * 1.272 * xa, style: 'thin_crab' });
          prz_list.push({ label: 'PRZ 1: BAT (0.886)', low: dBat * 0.99, high: dBat * 1.01, center: dBat });
          prz_list.push({ label: 'PRZ 2: CRAB (1.618)', low: dCrab * 0.99, high: dCrab * 1.01, center: dCrab });
        } else if (ab_xa >= 0.59 && ab_xa < 0.69) {
          type = 'GARTLEY'; name = 'Gartley';
          score = calcHarmonicScore([[ab_xa, 0.618, 0.08], [bc_ab, 0.618, 0.27]]);
          const d = A.price - sign * 0.786 * xa;
          prz_list.push({ label: 'PRZ GARTLEY (0.786)', low: d * 0.99, high: d * 1.01, center: d });
        } else if (ab_xa >= 0.69 && ab_xa < 0.84) {
          type = 'BUTTERFLY'; name = 'Butterfly';
          score = calcHarmonicScore([[ab_xa, 0.786, 0.09], [bc_ab, 0.618, 0.27]]);
          const d1 = A.price - sign * 1.272 * xa;
          const d2 = A.price - sign * 1.618 * xa;
          fibo_guides.push({ ratio: '1.272 XA', price: d1, style: 'thin' });
          prz_list.push({ label: 'PRZ BUTTERFLY (1.272–1.618)', low: Math.min(d1, d2), high: Math.max(d1, d2), center: (d1 + d2) / 2 });
        } else if (ab_xa >= 0.84 && ab_xa <= 0.94) {
          type = 'DEEP_CRAB'; name = 'Deep Crab';
          score = calcHarmonicScore([[ab_xa, 0.886, 0.07], [bc_ab, 0.618, 0.27]]);
          const d = A.price - sign * 1.618 * xa;
          fibo_guides.push({ ratio: '1.272 XA', price: A.price - sign * 1.272 * xa, style: 'thin_crab' });
          prz_list.push({ label: 'PRZ DEEP CRAB (1.618)', low: d * 0.99, high: d * 1.01, center: d });
        } else {
          continue;
        }
      }

      if (score < minScore || !prz_list.length) continue;
      const primaryPrz = prz_list[0].center;
      const deepestPrz = prz_list[prz_list.length - 1].center;
      if (primaryPrz <= 0 || deepestPrz <= 0) continue;

      const slLimit = Math.max(deepestPrz * 0.5, deepestPrz - sign * 0.22 * xa);
      const afterC = sub.slice(C.idx + 1);
      const invalidated = isBull
        ? afterC.some(b => Number(b.close) < slLimit)
        : afterC.some(b => Number(b.close) > slLimit);
      if (invalidated) continue;

      const cBroken = isBull
        ? afterC.some(b => Number(b.close) > C.price)
        : afterC.some(b => Number(b.close) < C.price);
      if (cBroken) continue;

      const bBroken = isBull
        ? afterC.some(b => Number(b.low) < B.price)
        : afterC.some(b => Number(b.high) > B.price);
      const touchedPrz = isBull
        ? afterC.some(b => Number(b.low) <= primaryPrz * 1.01)
        : afterC.some(b => Number(b.high) >= primaryPrz * 0.99);

      const legCd = Math.abs(C.price - primaryPrz);
      const tp1 = primaryPrz + sign * 0.25 * legCd;
      const tp2 = primaryPrz + sign * 0.50 * legCd;
      const tp3 = primaryPrz + sign * 0.75 * legCd;
      const tp4 = C.price;

      let state = 'FORMING';
      if (touchedPrz) {
        const hitTp2 = isBull ? lastClose >= tp2 : lastClose <= tp2;
        state = hitTp2 ? 'TP_HIT' : 'IN_PRZ';
      } else if (bBroken) {
        state = 'B_BROKEN';
      }

      out.push({
        type,
        name: `${isBull ? 'Bullish' : 'Bearish'} ${name}`,
        direction: isBull ? 'BULLISH' : 'BEARISH',
        state,
        score,
        xb_ratio: Number(ab_xa.toFixed(3)),
        bc_ratio: Number(bc_ab.toFixed(3)),
        b_broken: bBroken,
        touched_prz: touchedPrz,
        fibo_guides,
        prz: prz_list[0],
        prz_list,
        pivot_seq: [
          { label: 'X', idx: X.idx, time: X.time, price: X.price, is_projected: false },
          { label: 'A', idx: A.idx, time: A.time, price: A.price, is_projected: false },
          { label: 'B', idx: B.idx, time: B.time, price: B.price, is_projected: false },
          { label: 'C', idx: C.idx, time: C.time, price: C.price, is_projected: false },
          { label: 'D (PRZ)', idx: n - 1 + 5, time: lastBar.time, price: primaryPrz, is_projected: true },
        ],
        levels: { entry: primaryPrz, sl: slLimit, tp1, tp2, tp3, tp4 },
      });
    }

    return out.slice(-1);
  }

  // ---- ELLIOTT WAVE ENGINE (5-Wave Impulse + ABC Correction + 3 Cardinal Rules) ----
  function detectElliottWave(bars, opts = {}) {
    if (!Array.isArray(bars) || bars.length < 24) return null;
    const sub = bars.slice(-260);
    const strength = Math.max(2, Math.min(4, Number(opts.swingStrength || 3)));
    const pivots = extractStructuralPivots(sub, strength);
    if (pivots.length < 4) return null;

    // 1. Check most recent 5-Wave Completed Impulse (6 pivots: 0,1,2,3,4,5)
    for (let s = pivots.length - 6; s >= Math.max(0, pivots.length - 10); s--) {
      if (s < 0) continue;
      const pts = pivots.slice(s, s + 6);
      const bullImp = pts[0].kind === 'L' && pts[1].kind === 'H' && pts[2].kind === 'L' && pts[3].kind === 'H' && pts[4].kind === 'L' && pts[5].kind === 'H';
      const bearImp = pts[0].kind === 'H' && pts[1].kind === 'L' && pts[2].kind === 'H' && pts[3].kind === 'L' && pts[4].kind === 'H' && pts[5].kind === 'L';
      if (!bullImp && !bearImp) continue;

      const w1 = Math.abs(pts[1].price - pts[0].price);
      const w2 = Math.abs(pts[2].price - pts[1].price);
      const w3 = Math.abs(pts[3].price - pts[2].price);
      const w4 = Math.abs(pts[4].price - pts[3].price);
      const w5 = Math.abs(pts[5].price - pts[4].price);
      if (Math.min(w1, w3, w5) <= 0) continue;

      // 3 Cardinal Rules
      const r1 = bullImp ? pts[2].price > pts[0].price : pts[2].price < pts[0].price; // W2 < 100% W1
      const r2 = w3 >= Math.min(w1, w5) && (bullImp ? pts[3].price > pts[1].price : pts[3].price < pts[1].price); // W3 not shortest
      const r3 = bullImp ? pts[4].price > pts[1].price : pts[4].price < pts[1].price; // W4 no overlap with W1
      if (!(r1 && r2 && r3)) continue;

      const sign = bullImp ? 1 : -1;
      const totMove = Math.abs(pts[5].price - pts[0].price);
      const projA = pts[5].price - sign * 0.382 * totMove;
      const projC = pts[5].price - sign * 0.618 * totMove;
      return {
        kind: 'IMPULSE_5',
        direction: bullImp ? 'BULLISH' : 'BEARISH',
        label: `${bullImp ? 'Bullish' : 'Bearish'} Elliott 5-Wave Impulse`,
        current_phase: 'Selesai Wave (5) → Potensi Koreksi ABC',
        ratios: {
          w2_retrace_pct: Math.round((w2 / w1) * 100),
          w3_ext_pct: Math.round((w3 / w1) * 100),
          w4_retrace_pct: Math.round((w4 / w3) * 100),
        },
        waves: [
          { label: '(0)', ...pts[0] },
          { label: '(1)', ...pts[1] },
          { label: '(2)', ...pts[2], fib: `${Math.round((w2 / w1) * 100)}%` },
          { label: '(3)', ...pts[3], fib: `${Math.round((w3 / w1) * 100)}%` },
          { label: '(4)', ...pts[4], fib: `${Math.round((w4 / w3) * 100)}%` },
          { label: '(5)', ...pts[5] },
        ],
        projection: { label: 'Target Koreksi (A)-(C)', price: projC, mid: projA, offsetBars: 6 },
      };
    }

    // 2. Check forming Wave 4 -> projecting Wave 5 (5 pivots: 0,1,2,3,4)
    if (pivots.length >= 5) {
      const pts = pivots.slice(-5);
      const bullF = pts[0].kind === 'L' && pts[1].kind === 'H' && pts[2].kind === 'L' && pts[3].kind === 'H' && pts[4].kind === 'L';
      const bearF = pts[0].kind === 'H' && pts[1].kind === 'L' && pts[2].kind === 'H' && pts[3].kind === 'L' && pts[4].kind === 'H';
      if (bullF || bearF) {
        const w1 = Math.abs(pts[1].price - pts[0].price);
        const w2 = Math.abs(pts[2].price - pts[1].price);
        const w3 = Math.abs(pts[3].price - pts[2].price);
        const w4 = Math.abs(pts[4].price - pts[3].price);
        const r1 = bullF ? pts[2].price > pts[0].price : pts[2].price < pts[0].price;
        const r2 = bullF ? pts[3].price > pts[1].price : pts[3].price < pts[1].price;
        const r3 = bullF ? pts[4].price > pts[1].price : pts[4].price < pts[1].price;
        if (w1 > 0 && w3 > 0 && r1 && r2 && r3) {
          const sign = bullF ? 1 : -1;
          const proj5 = pts[4].price + sign * Math.max(w1, 0.618 * w3);
          return {
            kind: 'FORMING_W5',
            direction: bullF ? 'BULLISH' : 'BEARISH',
            label: `${bullF ? 'Bullish' : 'Bearish'} Elliott Impulse (Menuju Wave 5)`,
            current_phase: 'Selesai Wave (4) → Proyeksi Dorongan Wave (5)',
            ratios: {
              w2_retrace_pct: Math.round((w2 / w1) * 100),
              w3_ext_pct: Math.round((w3 / w1) * 100),
              w4_retrace_pct: Math.round((w4 / w3) * 100),
            },
            waves: [
              { label: '(0)', ...pts[0] },
              { label: '(1)', ...pts[1] },
              { label: '(2)', ...pts[2], fib: `${Math.round((w2 / w1) * 100)}%` },
              { label: '(3)', ...pts[3], fib: `${Math.round((w3 / w1) * 100)}%` },
              { label: '(4)', ...pts[4], fib: `${Math.round((w4 / w3) * 100)}%` },
            ],
            projection: { label: 'Proyeksi Wave (5)', price: proj5, mid: proj5, offsetBars: 6 },
          };
        }
      }
    }

    // 3. Fallback: 3-Wave ABC Structure from latest 4 pivots (0 -> A -> B -> C)
    const pts = pivots.slice(-4);
    const isBullCor = pts[0].kind === 'H' && pts[1].kind === 'L' && pts[2].kind === 'H' && pts[3].kind === 'L';
    const isBearCor = pts[0].kind === 'L' && pts[1].kind === 'H' && pts[2].kind === 'L' && pts[3].kind === 'H';
    if (isBullCor || isBearCor) {
      const wa = Math.abs(pts[1].price - pts[0].price);
      const wb = Math.abs(pts[2].price - pts[1].price);
      const sign = isBullCor ? 1 : -1; // Bullish continuation after ABC downside correction
      const projW1 = pts[3].price + sign * 0.618 * wa;
      return {
        kind: 'ABC_CORRECTION',
        direction: isBullCor ? 'BULLISH' : 'BEARISH',
        label: `Elliott Koreksi (A)-(B)-(C) ${isBullCor ? 'Bullish Reversal' : 'Bearish Reversal'}`,
        current_phase: `Selesai Wave (C) → Potensi Awal Wave (1)`,
        ratios: {
          b_retrace_pct: wa > 0 ? Math.round((wb / wa) * 100) : 50,
        },
        waves: [
          { label: '(0)', ...pts[0] },
          { label: '(A)', ...pts[1] },
          { label: '(B)', ...pts[2], fib: `${wa > 0 ? Math.round((wb / wa) * 100) : 50}%` },
          { label: '(C)', ...pts[3] },
        ],
        projection: { label: 'Proyeksi Wave (1)', price: projW1, mid: projW1, offsetBars: 6 },
      };
    }
    return null;
  }

  // ---- CONFLUENCE EVALUATOR ----
  function analyzeStructureSuite(bars, opts = {}) {
    const harmonics = detectHarmonicPatterns(bars, opts);
    const elliott = detectElliottWave(bars, opts);
    const lastClose = bars.length ? Number(bars[bars.length - 1].close) : 0;

    let confluence = null;
    if (harmonics.length && elliott) {
      const hm = harmonics[0];
      const prz = hm.prz?.center || 0;
      const ewTarget = elliott.projection?.price || 0;
      const distPct = prz > 0 && ewTarget > 0 ? (Math.abs(ewTarget - prz) / prz) * 100 : 99;
      const sameBias = hm.direction === elliott.direction;
      if (sameBias || distPct <= 4.5) {
        confluence = {
          aligned: sameBias,
          dist_pct: Number(distPct.toFixed(2)),
          label: sameBias
            ? `CONFLUENCE KUAT: ${hm.name} + ${elliott.label}`
            : `ZONA KONFLUENSI ${distPct.toFixed(1)}% (Harmonic PRZ ↔ Elliott Target)`,
        };
      }
    }
    return { harmonics, elliott, confluence, lastClose };
  }

  // ---- NATIVE SVG OVERLAY RENDERER (ANTI-COLLISION PILLS + SHADED WINGS + ELLIOTT) ----
  function svgEl(tag, attrs = {}) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
    return el;
  }

  function pillLabel(x, y, text, color, borderColor = 'rgba(255,255,255,0.16)', maxRight = 0) {
    const g = svgEl('g');
    const w = Math.max(24, text.length * 6.05 + 10);
    const px = maxRight > 0 ? Math.max(6, Math.min(x, maxRight - w)) : Math.max(6, x);
    g.appendChild(svgEl('rect', {
      x: px, y: y - 11, width: w, height: 15, rx: 3,
      fill: 'rgba(13, 18, 27, 0.92)', stroke: borderColor, 'stroke-width': 0.8,
    }));
    const t = svgEl('text', {
      x: px + 5, y: y, fill: color, 'font-family': 'monospace', 'font-size': 10, 'font-weight': 'bold',
    });
    t.textContent = text;
    g.appendChild(t);
    return g;
  }

  function coordX(lwChart, tsMs, fallbackBarsFromEnd = 0, barsLen = 0) {
    const ts = lwChart.timeScale();
    const tSec = Math.floor(Number(tsMs) / 1000);
    let x = ts.timeToCoordinate(tSec);
    if ((x === null || x === undefined || Number.isNaN(x)) && fallbackBarsFromEnd > 0 && barsLen > 0) {
      x = ts.logicalToCoordinate(barsLen - 1 + fallbackBarsFromEnd);
    }
    return x;
  }

  function renderSvgOverlays(svg, lwChart, candleSeries, bars, opts = {}) {
    if (!svg) return null;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    if (!lwChart || !candleSeries || !Array.isArray(bars) || bars.length < 24) return null;

    const suite = analyzeStructureSuite(bars, opts);
    const W = svg.clientWidth || 760;
    const H = svg.clientHeight || 420;
    const plotRight = Math.max(220, W - 84);
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);

    const n = bars.length;

    // 1. Draw Harmonic Pattern Wings + Fibo Guides + Dual PRZ + Right TP Ladder
    if (opts.showHarmonic !== false && suite.harmonics.length) {
      const hm = suite.harmonics[0];
      const isBull = hm.direction === 'BULLISH';
      const mainCol = isBull ? '#22c58b' : '#ef6475';
      const fillWing = isBull ? 'rgba(34, 197, 139, 0.10)' : 'rgba(239, 100, 117, 0.10)';
      const przCol = '#fb923c';

      const pts = hm.pivot_seq.map(p => {
        const x = p.is_projected
          ? coordX(lwChart, bars[n - 1].time, 5, n)
          : coordX(lwChart, p.time);
        const y = candleSeries.priceToCoordinate(p.price);
        return { ...p, x, y };
      }).filter(p => p.x !== null && p.y !== null && !Number.isNaN(p.x) && !Number.isNaN(p.y));

      if (pts.length >= 4) {
        const grp = svgEl('g', { class: 'alpha-harmonic-svg' });

        // Shaded X-A-B & B-C-D wings
        if (pts.length >= 3) {
          grp.appendChild(svgEl('polygon', {
            points: `${pts[0].x},${pts[0].y} ${pts[1].x},${pts[1].y} ${pts[2].x},${pts[2].y}`,
            fill: fillWing,
          }));
        }
        if (pts.length >= 5) {
          grp.appendChild(svgEl('polygon', {
            points: `${pts[2].x},${pts[2].y} ${pts[3].x},${pts[3].y} ${pts[4].x},${pts[4].y}`,
            fill: fillWing,
          }));
        }

        // Zig-zag legs
        for (let i = 0; i < pts.length - 1; i++) {
          const p1 = pts[i], p2 = pts[i + 1];
          grp.appendChild(svgEl('line', {
            x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y,
            stroke: mainCol, 'stroke-width': 1.7,
            'stroke-dasharray': p2.is_projected ? '4 4' : 'none',
          }));
        }

        // Vertex labels X, A, B, C, D
        pts.forEach(p => {
          grp.appendChild(svgEl('circle', { cx: p.x, cy: p.y, r: 3.5, fill: mainCol, stroke: '#11161f', 'stroke-width': 1 }));
          const dy = isBull
            ? (p.label === 'A' || p.label === 'C' ? -10 : 16)
            : (p.label === 'A' || p.label === 'C' ? 16 : -10);
          grp.appendChild(pillLabel(p.x - 10, p.y + dy, p.label, mainCol, mainCol, plotRight));
        });

        const xStart = Math.min(plotRight - 40, pts[0].x);
        const xC = Math.min(plotRight - 40, pts[Math.max(0, pts.length - 2)].x);
        const xLast = Math.min(plotRight - 10, pts[pts.length - 1].x);

        // Fibo horizontal guide lines (left-aligned labels)
        (hm.fibo_guides || []).forEach(fg => {
          const yF = candleSeries.priceToCoordinate(fg.price);
          if (yF === null || Number.isNaN(yF)) return;
          const col = fg.style === 'thin_crab' ? '#eab308' : '#94a3b8';
          grp.appendChild(svgEl('line', {
            x1: xStart, y1: yF, x2: Math.min(plotRight, xLast + 12), y2: yF,
            stroke: col, 'stroke-width': 1, 'stroke-dasharray': '3 4', opacity: 0.72,
          }));
          grp.appendChild(pillLabel(xStart, yF - 3, `${fg.ratio}: ${fmtPx(fg.price)}`, col, 'transparent', plotRight));
        });

        // Dual PRZ Zones
        (hm.prz_list || []).forEach((z, idx) => {
          const yTop = candleSeries.priceToCoordinate(z.high);
          const yBot = candleSeries.priceToCoordinate(z.low);
          if (yTop === null || yBot === null || Number.isNaN(yTop) || Number.isNaN(yBot)) return;
          const topY = Math.min(yTop, yBot) - (Math.abs(yBot - yTop) < 10 ? 5 : 0);
          const boxH = Math.max(10, Math.abs(yBot - yTop));
          const boxW = Math.max(46, xLast + 18 - xC);
          grp.appendChild(svgEl('rect', {
            x: xC, y: topY, width: boxW, height: boxH, rx: 3,
            fill: idx === 0 ? 'rgba(251, 146, 60, 0.16)' : 'rgba(234, 179, 8, 0.11)',
            stroke: przCol, 'stroke-width': 1.1, 'stroke-dasharray': hm.b_broken ? 'none' : '4 3',
          }));
          grp.appendChild(pillLabel(xC + 4, topY - 3, `${z.label}: ${fmtPx(z.center)} [${hm.state}]`, przCol, 'rgba(251,146,60,0.45)', plotRight));
        });

        // Leg C TP Ladder (25%, 50%, 75%, 100%)
        if (hm.levels) {
          const xEnd = Math.min(plotRight - 118, xLast + 32);
          [['tp1', '25%'], ['tp2', '50%'], ['tp3', '75%'], ['tp4', '100%(C)']].forEach(([k, pct]) => {
            const val = hm.levels[k];
            if (!val) return;
            const yT = candleSeries.priceToCoordinate(val);
            if (yT === null || Number.isNaN(yT)) return;
            grp.appendChild(svgEl('line', {
              x1: xLast, y1: yT, x2: xEnd, y2: yT,
              stroke: mainCol, 'stroke-width': 1, 'stroke-dasharray': '2 3', opacity: 0.85,
            }));
            grp.appendChild(pillLabel(xEnd + 4, yT + 4, `TP ${pct}: ${fmtPx(val)}`, mainCol, 'rgba(255,255,255,0.12)', plotRight));
          });
        }
        svg.appendChild(grp);
      }
    }

    // 2. Draw Elliott Wave Zig-Zag & Wave Pills + Projected Next Wave Target
    if (opts.showElliott !== false && suite.elliott) {
      const ew = suite.elliott;
      const ewCol = ew.direction === 'BULLISH' ? '#38bdf8' : '#b794f4';
      const wPts = ew.waves.map(w => ({
        ...w,
        x: coordX(lwChart, w.time),
        y: candleSeries.priceToCoordinate(w.price),
      })).filter(w => w.x !== null && w.y !== null && !Number.isNaN(w.x) && !Number.isNaN(w.y));

      if (wPts.length >= 3) {
        const grp = svgEl('g', { class: 'alpha-elliott-svg' });
        for (let i = 0; i < wPts.length - 1; i++) {
          grp.appendChild(svgEl('line', {
            x1: wPts[i].x, y1: wPts[i].y, x2: wPts[i + 1].x, y2: wPts[i + 1].y,
            stroke: ewCol, 'stroke-width': 1.9, opacity: 0.9,
          }));
        }

        wPts.forEach(w => {
          grp.appendChild(svgEl('circle', { cx: w.x, cy: w.y, r: 4, fill: ewCol, stroke: '#11161f', 'stroke-width': 1.1 }));
          const lbl = w.fib ? `${w.label} ${w.fib}` : w.label;
          const dy = w.kind === 'H' ? -13 : 19;
          grp.appendChild(pillLabel(w.x - 14, w.y + dy, lbl, ewCol, ewCol, plotRight));
        });

        if (ew.projection) {
          const pxRaw = coordX(lwChart, bars[n - 1].time, ew.projection.offsetBars || 6, n);
          const py = candleSeries.priceToCoordinate(ew.projection.price);
          const lastW = wPts[wPts.length - 1];
          if (pxRaw !== null && py !== null && !Number.isNaN(pxRaw) && !Number.isNaN(py)) {
            const px = Math.min(pxRaw, plotRight - 6);
            grp.appendChild(svgEl('line', {
              x1: lastW.x, y1: lastW.y, x2: px, y2: py,
              stroke: '#eab308', 'stroke-width': 1.6, 'stroke-dasharray': '5 4',
            }));
            grp.appendChild(svgEl('circle', { cx: px, cy: py, r: 4, fill: '#eab308' }));
            grp.appendChild(pillLabel(px - 70, py - 10, `${ew.projection.label}: ${fmtPx(ew.projection.price)}`, '#eab308', '#eab308', plotRight));
          }
        }
        svg.appendChild(grp);
      }
    }

    return suite;
  }

  // ---- SAFE DETERMINISTIC BACKTEST ENGINE (ZERO EVAL) ----
  function runBacktest(barsRaw, cfg = {}) {
    if (!Array.isArray(barsRaw) || barsRaw.length < 30) {
      throw new Error('Data candle kurang dari 30 bar pada timeframe ini. Pilih timeframe lain (mis. 1H / 4H / 1D).');
    }

    const bars = barsRaw.map(b => ({
      time: Number(b.time),
      open: Number(b.open), high: Number(b.high), low: Number(b.low), close: Number(b.close),
      volume: Number(b.volume || 0),
    })).sort((a, b) => a.time - b.time);

    const strategy = cfg.strategy || 'harmonic_prz';
    const initCapital = Math.max(100_000, Number(cfg.capital || 10_000_000));
    const riskFrac = Math.max(0.002, Math.min(0.10, (Number(cfg.riskPct) || 1.5) / 100));
    const feeRate = Math.max(0, Math.min(0.02, (Number(cfg.feePct) || 0.10) / 100));
    const rrTarget = Math.max(1.2, Math.min(6.0, Number(cfg.rrTarget) || 2.5));

    const ema9 = computeEMA(bars, 9);
    const ema20 = computeEMA(bars, 20);
    const ema21 = computeEMA(bars, 21);
    const ema50 = computeEMA(bars, 50);
    const atr14 = computeATR(bars, 14);
    const { rsi, stochK, stochD } = computeStochRSI(bars, 14, 10);

    let equity = initCapital;
    let peakEquity = initCapital;
    let maxDdPct = 0;
    let pos = null;
    const trades = [];
    const equityCurve = [{ time: Math.floor(bars[0].time / 1000), value: Math.round(equity) }];

    const startIdx = Math.min(bars.length - 5, 22);
    for (let i = startIdx; i < bars.length; i++) {
      const b = bars[i];
      const tSec = Math.floor(b.time / 1000);

      // 1. Check active position exit (SL / TP)
      if (pos) {
        let exitPrice = null, reason = null;
        if (b.low <= pos.sl) {
          exitPrice = pos.sl;
          reason = 'STOP LOSS';
        } else if (b.high >= pos.tp) {
          exitPrice = pos.tp;
          reason = 'TAKE PROFIT';
        } else if (i === bars.length - 1) {
          exitPrice = b.close;
          reason = 'OPEN_END';
        }

        if (exitPrice !== null) {
          const grossRatio = (exitPrice - pos.entryPrice) / pos.entryPrice;
          const netPnlIdr = pos.sizeIdr * grossRatio - pos.sizeIdr * feeRate * 2;
          const netPnlPct = ((netPnlIdr / pos.sizeIdr) * 100);
          equity += netPnlIdr;
          if (equity > peakEquity) peakEquity = equity;
          const dd = peakEquity > 0 ? ((peakEquity - equity) / peakEquity) * 100 : 0;
          if (dd > maxDdPct) maxDdPct = dd;

          trades.push({
            id: trades.length + 1,
            entryTime: pos.entryTime,
            exitTime: b.time,
            entryPrice: pos.entryPrice,
            exitPrice,
            sl: pos.sl,
            tp: pos.tp,
            pnlPct: Number(netPnlPct.toFixed(2)),
            pnlIdr: Math.round(netPnlIdr),
            reason,
            note: pos.note,
          });
          pos = null;
          equityCurve.push({ time: tSec, value: Math.round(equity) });
          continue;
        }
      }

      equityCurve.push({ time: tSec, value: Math.round(equity) });
      if (pos || i >= bars.length - 2) continue;

      // 2. Evaluate entry signal on bar i
      const c = b.close;
      const atr = Math.max(c * 0.008, atr14[i] || c * 0.02);
      const prev20High = Math.max(...bars.slice(Math.max(0, i - 20), i).map(x => x.high));
      const prev14High = Math.max(...bars.slice(Math.max(0, i - 14), i + 1).map(x => x.high));
      const prev14Low = Math.min(...bars.slice(Math.max(0, i - 14), i + 1).map(x => x.low));
      const avgVol = bars.slice(Math.max(0, i - 20), i).reduce((s, x) => s + x.volume, 0) / 20;
      const rvol = avgVol > 0 ? b.volume / avgVol : 1;

      let signalNote = null;
      let slPrice = c - 1.8 * atr;

      if (strategy === 'harmonic_prz') {
        const sub = bars.slice(Math.max(0, i - 70), i + 1);
        const hms = detectHarmonicPatterns(sub, { swingStrength: 2, minScore: 70 });
        if (hms.length && hms[0].direction === 'BULLISH' && (hms[0].state === 'IN_PRZ' || Math.abs(c - hms[0].levels.entry) / c <= 0.03)) {
          signalNote = `${hms[0].name} (Skor ${hms[0].score})`;
          slPrice = Math.min(c * 0.96, hms[0].levels.sl);
        } else if (c <= prev14Low + 0.35 * (prev14High - prev14Low) && rsi[i] < 42 && b.close > b.open) {
          signalNote = 'Fib 0.65–0.786 Reversal Support';
          slPrice = prev14Low - 0.8 * atr;
        }
      } else if (strategy === 'elliott_wave') {
        const rng = prev14High - prev14Low;
        const fibPos = rng > 0 ? (prev14High - c) / rng : 0.5;
        if (c > ema50[i] * 0.97 && fibPos >= 0.35 && fibPos <= 0.68 && rsi[i] < 58 && b.close > b.open) {
          signalNote = `Elliott W2/W4 Pullback (${Math.round(fibPos * 100)}%)`;
          slPrice = Math.min(c - 1.6 * atr, prev14Low - 0.5 * atr);
        }
      } else if (strategy === 'ema_stoch') {
        const crossUp = stochK[i - 1] <= stochD[i - 1] && stochK[i] > stochD[i] && stochK[i] < 38;
        if (ema9[i] >= ema21[i] * 0.995 && crossUp) {
          signalNote = `EMA9/21 + StochRSI Cross (${stochK[i].toFixed(0)})`;
          slPrice = Math.min(prev14Low, c - 1.8 * atr);
        }
      } else if (strategy === 'golden_pocket') {
        const rng = prev14High - prev14Low;
        const retr = rng > 0 ? (prev14High - c) / rng : 0;
        if (retr >= 0.50 && retr <= 0.72 && c >= ema20[i] * 0.96 && b.close > b.open) {
          signalNote = `Golden Pocket (${Math.round(retr * 100)}% Fib)`;
          slPrice = Math.min(prev14Low * 0.985, c - 1.6 * atr);
        }
      } else if (strategy === 'breakout_rvol') {
        if (c > prev20High && rvol >= 1.45 && c > ema20[i]) {
          signalNote = `Breakout 20-Bar (RVOL ${rvol.toFixed(1)}x)`;
          slPrice = Math.min(ema20[i], c - 1.8 * atr);
        }
      }

      if (signalNote && slPrice < c * 0.992) {
        const stopDistFrac = Math.max(0.015, (c - slPrice) / c);
        const riskIdr = equity * riskFrac;
        const posSize = Math.min(equity, riskIdr / stopDistFrac);
        const tpPrice = c + (c - slPrice) * rrTarget;
        pos = {
          entryTime: b.time,
          entryPrice: c,
          sl: slPrice,
          tp: tpPrice,
          sizeIdr: posSize,
          note: signalNote,
        };
      }
    }

    const total = trades.length;
    const wins = trades.filter(t => t.pnlIdr > 0).length;
    const losses = total - wins;
    const grossWin = trades.filter(t => t.pnlIdr > 0).reduce((s, t) => s + t.pnlIdr, 0);
    const grossLoss = Math.abs(trades.filter(t => t.pnlIdr < 0).reduce((s, t) => s + t.pnlIdr, 0));
    const profitFactor = grossLoss > 0 ? Number((grossWin / grossLoss).toFixed(2)) : (grossWin > 0 ? 9.99 : 0);
    const netProfitIdr = Math.round(equity - initCapital);
    const netReturnPct = Number(((netProfitIdr / initCapital) * 100).toFixed(2));
    const winRatePct = total ? Number(((wins / total) * 100).toFixed(1)) : 0;

    return {
      strategy,
      metrics: {
        netReturnPct,
        netProfitIdr,
        finalEquityIdr: Math.round(equity),
        winRatePct,
        profitFactor,
        maxDrawdownPct: Number(maxDdPct.toFixed(2)),
        totalTrades: total,
        wins,
        losses,
      },
      equityCurve,
      trades,
    };
  }

  window.AlphaChartAnalytics = {
    extractStructuralPivots,
    detectHarmonicPatterns,
    detectElliottWave,
    analyzeStructureSuite,
    renderSvgOverlays,
    runBacktest,
    fmtPx,
  };
})();
