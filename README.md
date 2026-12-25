# Investment Monitor

Personal investment monitoring and alerting system.

## Components

- `src/` — Python application
- `config/` — watchlists and configuration
- `data/` — local runtime data
- `.env` — private credentials (never commit this file)

## Setup

Install dependencies:

```bash
pip install -r requirements.txt
```

Create `.env` from `.env.example` and add your Telegram credentials. The optional `SOSO_API_KEY` enables spot crypto ETF flow data; the rest of the crypto dashboard uses public endpoints.

Run the Telegram bot:

```bash
python -m src.bot
```

Existing Telegram commands remain available:

- `/start` — bot status
- `/ping` — connectivity check
- `/crypto` — fetch the BTC/ETH/SOL liquidity and relative-strength dashboard

## Crypto liquidity dashboard

The on-demand `/crypto` command reports:

- Binance spot quotes and completed daily-candle returns (7D, 30D, 90D) for BTC, ETH and SOL.
- BTC-relative strength for ETH and SOL as the return of each asset/BTC price ratio over 7D, 30D and 90D.
- Binance spot and USD-M perpetual taker-buy imbalance (1D and 7D). This is an exchange-specific order-flow proxy, not a whole-market flow measure.
- Global USD-pegged stablecoin circulating supply and 7D/30D/90D percentage changes plus 30D/90D absolute supply changes from DefiLlama.
- Current BTC market-cap dominance from CoinPaprika, with a historical trend once daily snapshots have accumulated.
- A 0–100 liquidity regime score: stablecoin supply (25%), US BTC/ETH ETF flows (25%), inverse BTC-dominance trend (20%), and ETH/SOL BTC-relative strength (30%). Regimes: contraction (≤30), neutral/mixed, expansion (≥70); withheld below 60% data coverage. SOL HK ETF flows are excluded.
- Settled spot ETF net flows from SoSoValue: latest daily flow plus rolling 5-session, 4-week (20 settled sessions) and 12-week (60 settled sessions) totals. BTC and ETH use US-market coverage; SOL uses Hong Kong-market coverage. SoSoValue flows settle T+1; unsettled/null rows are excluded.

The score is a directional heuristic, not a predictive model or trading signal. It provides a conservative DCA posture and does not create orders. Missing observations are never treated as zero.

Prices, candle dates, stablecoin as-of dates and ETF trading dates are kept distinct. Missing, stale or failed source observations are shown as `n/a` or as a warning; they are never converted to zero. The dashboard does not execute trades or create orders.

### Enable ETF flows

Create a SoSoValue API key and add it to `.env`:

```bash
SOSO_API_KEY=your_key_here
```

The SoSoValue free API plan is documented as including 10,000 calls per month and 100 calls per minute, with no payment card required. The dashboard makes at most three ETF-summary requests per invocation. Without the key, ETF flow rows are explicitly marked as not configured.

### Enable BTC-dominance history

The existing RSS database is reused; no second application database is created. The snapshot table is an additive, repeatable migration, but it is deliberately not run automatically.

1. Back up `data/articles.db` in the deployment environment.
2. From the repository root, run:

   ```bash
   python -m src.crypto_dashboard --migrate
   ```

3. Run `/crypto` in Telegram, or fetch a standalone snapshot:

   ```bash
   python -m src.crypto_dashboard --once
   ```

The dashboard stores at most one snapshot per UTC calendar day. The 7D and 30D BTC-dominance changes become available after enough daily history has accumulated. Before the migration, the live dashboard still works, but historical dominance trend is labelled as building/not saved.

### Data-source limitations

- Binance spot and USD-M perpetual metrics represent Binance USDT markets only. They are directional proxies, not aggregate market-wide spot/perpetual flow.
- CoinPaprika provides the global BTC-dominance observation; the monitor builds its own historical comparison from daily snapshots.
- Stablecoin supply and ETF flows have their own provider update/settlement schedules and timestamps.
- Provider adapters and calculations are separated so the source implementation can be replaced without changing dashboard calculations.

## Video research note — Giannis Vrouzos Bitcoin drawdown — 2026-12-25

- [Critical review and strategy implications](docs/VIDEO_NOTES/2026-12-25-giannis-vrouzos-bitcoin-drawdown.md): validates the Fed / ECB tightening and ETF-flow context, corrects the -65% drawdown arithmetic, separates AI cryptanalysis from quantum risk, and records the no-change DCA decision.
- No code, liquidity-score weights, coverage threshold, alerts or execution functionality changed.

## Research framework: utility vs token value capture

The video-driven research layer is documented separately from the live liquidity score:

- [Crypto utility vs token value capture](docs/CRYPTO_UTILITY_VALUE_CAPTURE.md) — distinct BTC, ETH and SOL scorecards, evidence rules, monitoring candidates and review cadence.
- [Julian Hosp video note (2026-12-24)](docs/VIDEO_NOTES/2026-12-24-julian-hosp-robinhood-coinbase.md) — main claims, fact/opinion separation, critical assessment, all investment takeaways and decision log.

This is an informational research framework only. It does not change the existing accumulation strategy, liquidity-score weights or coverage gate, and it does not create trading signals. Missing or unverified data must remain explicitly unknown.

## Tests

Run the standard-library unit tests:

```bash
python -m unittest discover -s tests -v
```
