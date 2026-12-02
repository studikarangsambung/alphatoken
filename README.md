# α AlphaToken — Autonomous Crypto Multibagger Screener & 09:00 WIB PnL Evaluator

**Live Dashboard (24/7 Cloud via GitHub Pages):** https://studikarangsambung.github.io/alphatoken/

## Fitur Utama
- **3-Track Screening Otomatis**:
  1. **REKU Rupiah (`reku_overnight`)** — Koin terdaftar resmi di REKU (harga Bid/Ask IDR live & kurs `USDT/IDR`).
  2. **Multibagger 10x–30x (`multibagger_blueprint`)** — Filter *float* tinggi ($\ge 68\%$) anti-VC-dump + *volume velocity* tinggi.
  3. **On-Chain Forensik (`onchain_alpha`)** — Solana & Base via DexScreener + GeckoTerminal (cloud) / GMGN CLI (lokal).
- **Evaluasi Pagi Pukul 09:00 WIB (`performance_tracker.py`)**:
  Mencatat sinyal sore/malam ke `data/signal_ledger.json`, lalu menghitung profit/loss, puncak semalam, status hit TP/SL, simulasi disiplin SL/TP, dan rekomendasi **Hold / Take Profit / Cut Loss** setiap pukul `09:00 WIB`.
- **Chart Ringan TradingView (`lightweight-charts@4.2.1`)**:
  Menampilkan candlestick, EMA 20/50, SuperTrend, Volume, garis **Entry / SL / TP1–TP3** di sumbu kanan, marker SMC (OB/FVG), serta tombol toggle ke **TradingView Full Widget / DexScreener**.
- **Grafik Volume Perbincangan Twitter/X vs Reddit (`social_engine.py`)**:
  Grafik *time-series* 7 hari & 24 jam + rasio lonjakan (*buzz spike*) + fitur `+ Tambah Twitter/X` & `+ Tambah Reddit`.

## Jadwal Otomatis Cloud (GitHub Actions)
Workflow `.github/workflows/alphatoken_autonomous.yml` berjalan mandiri di cloud Ubuntu pada:
- **09:00 WIB** (`02:00 UTC`) — Evaluasi PnL & keputusan Hold pagi
- **15:00 WIB** (`08:00 UTC`) — Screening Pra-Sesi
- **19:30 WIB** (`12:30 UTC`) — Screening Sesi Malam & pencatatan kohort baru

## Menjalankan Lokal (Mode Full Flask Server)
```bash
pip install -r requirements.txt
python app.py
# Buka http://127.0.0.1:5055
```
Atau klik ganda `start_web.bat` di Windows.

## Opsional: Sinkronisasi Database Supabase
Jika ingin menyimpan riwayat sinyal dan pin sosial di PostgreSQL Supabase, jalankan `supabase_schema.sql` di Supabase SQL Editor lalu isi Secrets `SUPABASE_URL` dan `SUPABASE_KEY` di GitHub repository settings.
