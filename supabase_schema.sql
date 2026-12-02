-- AlphaToken Optional Supabase Schema
-- Jalankan SQL ini di Supabase SQL Editor hanya jika ingin menyimpan riwayat sinyal & pin sosial di Postgres Cloud.

create table if not exists public.screening_signals (
  uid text primary key,
  cohort_date text not null,
  signal_time_wib text not null,
  eval_target_wib text not null,
  track text not null,
  chain text not null,
  address text default '',
  symbol text not null,
  name text not null,
  signal_price_usd double precision not null,
  signal_price_idr double precision not null,
  entry_low double precision,
  entry_high double precision,
  sl double precision,
  tp1 double precision,
  tp2 double precision,
  tp3 double precision,
  eval_status text,
  eval_price_usd double precision,
  pnl_0900_pct double precision,
  disciplined_pnl_pct double precision,
  peak_pnl_pct double precision,
  hit_status text,
  verdict text,
  verdict_reason text,
  updated_at timestamptz default now()
);

create table if not exists public.social_pins (
  id text primary key,
  symbol text not null,
  platform text not null check (platform in ('twitter', 'reddit')),
  title text not null,
  url text default '',
  note text default '',
  query text default '',
  added_at_wib text,
  created_at timestamptz default now()
);

create table if not exists public.buzz_snapshots (
  id bigint generated always as identity primary key,
  symbol text not null,
  captured_at timestamptz default now(),
  twitter_7d integer default 0,
  reddit_7d integer default 0,
  combined_24h integer default 0,
  buzz_spike_ratio double precision default 0,
  buzz_status text
);
