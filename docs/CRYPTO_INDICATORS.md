# Crypto liquidity and relative-strength indicators

Status: calculation layer added; collectors, persistence, Telegram presentation, and scheduling remain pending.

## Scope

- US spot ETF daily net flows for BTC and ETH; SOL only when consistently defined data is available.
- Total stablecoin supply in USD, plus 7-day and 30-day changes.
- BTC, ETH and SOL daily-close returns over 7 and 30 days; report ETH/BTC and SOL/BTC excess returns in percentage points.
- HYPE Assistance Fund executed token purchases and AAVE executed buybacks.

## Data-source shortlist

| Indicator | Candidate source | Implementation note |
|---|---|---|
| BTC/ETH ETF flows | CoinGlass ETF Flow History API (authenticated); Farside Investors published tables as attributed fallback | CoinGlass documents daily net USD flows and fund-level breakdowns. Farside's tables are automatically generated and disclaim possible errors. |
| SOL ETF flows | CoinGlass or fund issuer data after verifying coverage | Do not assume BTC/ETH endpoint coverage extends to SOL. Mark unavailable rather than substitute futures or non-US products. |
| Stablecoin supply | DefiLlama Stablecoins API: https://stablecoins.llama.fi/stablecoincharts/all | Historical aggregate market cap; preserve daily timestamps and API semantics. |
| Daily spot prices | Existing selected market-data provider after M1 provider evaluation | Use the same provider and daily-close convention for BTC, ETH and SOL. |
| HYPE executed purchases | Hyperliquid Assistance Fund on-chain wallet/transactions | SEC filing describes the 99% fee allocation and continuous market purchases. Allocation is not itself an executed-buyback observation. |
| AAVE executed purchases | Aave DAO buyback transaction records and official treasury reporting | Record executed swaps only. A programme budget or weekly target is not an executed purchase. |

## Calculation semantics

- ETF flows: rolling 7- and 30-calendar-day sums of daily net USD flows. Distinguish no report from a reported zero.
- Stablecoin supply: compare latest complete daily observation with the latest observation on or before the 7-/30-day baseline. Report absolute USD and percentage changes.
- Relative strength: calculate each asset's return over matched 7-/30-day daily-close windows, then subtract BTC's return. Positive means outperformance versus BTC, not necessarily positive absolute return.
- Buybacks: retain executed USD value and token quantity separately. Report 7-/30-day totals, latest transaction time, and coverage versus circulating supply/emissions when a reliable denominator exists.
- Freshness: persist source and retrieval timestamps. Missing, stale, delayed or malformed data is unknown/stale, never zero.
- Timestamps are UTC. Preserve source, provider instrument/fund identity, currency, unit and delay metadata.

## Initial warning thresholds

These are review prompts, not trade instructions:

- BTC/ETH ETF net outflow exceeds $500m over 7 days.
- Stablecoin supply declines by more than 1% over 7 days.
- ETH or SOL underperforms BTC by more than 5 percentage points over 7 days.
- HYPE/AAVE buybacks are activity metrics, not bullish signals by themselves.

A composite liquidity score is deferred until enough history exists to test weights and avoid double-counting correlated signals.

## Integration sequence

1. Confirm provider access, terms, exact ETF coverage, stablecoin API semantics, and chain addresses/transaction labels for HYPE and AAVE.
2. Inspect the live Cloud Shell data/articles.db and working tree before any migration.
3. Add repeatable migrations to the existing SQLite database only; do not create a second database. Use a uniqueness key on metric, asset, source and observation timestamp.
4. Add independent scheduled collectors and persist each observation before Telegram delivery. Preserve RSS checks, /start and /ping.
5. Add a /crypto Telegram summary with current values, 7d/30d changes, data age and source. Alert only on confirmed thresholds with cooldowns and deduplication.
6. Test backfills, duplicate ingestion, missing days, API failures, stale data and source changes.
7. Keep enabled false until credentials and source access are configured and migration has been tested against a copy of the live database.

## References

- CoinGlass ETF flow history: https://docs.coinglass.com/reference/etf-flows-history
- Farside BTC ETF flows: https://farside.co.uk/bitcoin-etf-flow-all-data/
- DefiLlama API documentation: https://github.com/DefiLlama/api-docs/blob/main/llms-free.txt
- DefiLlama stablecoin chart endpoint: https://stablecoins.llama.fi/stablecoincharts/all
- Hyperliquid Assistance Fund SEC filing: https://www.sec.gov/Archives/edgar/data/2078856/000119312526399511/d168095d424b3.htm
- DefiLlama fee/revenue definitions: https://docs.llama.fi/analysts/data-definitions
- Aave governance: https://governance.aave.com/
