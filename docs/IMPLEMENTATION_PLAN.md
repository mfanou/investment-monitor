# Investment Monitor — implementation plan

Last updated: 2026-12-14

## Confirmed product decisions

| Area | Decision |
|---|---|
| Database | Extend the existing SQLite database at data/articles.db |
| Alert engine | Independent Python module |
| Market data | Provider-independent adapter architecture |
| RSI | Mandatory; default period 14 using Wilder smoothing |
| Other indicators | Moving averages and Bollinger Bands optional |
| Charts | Candlesticks; configurable interval and candle count |
| Default chart | 60 daily candles with an RSI panel |
| Notifications and interaction | Telegram commands, buttons, and notifications |
| Initial deployment | Cloud Shell, then migrate to a server |
| ChatGPT alert management | Enabled |
| Alert creation from analysis | Assisted; explicit user approval required before activation |
| Automatic reactions | Configurable reaction level per alert |
| Trading | No autonomous trade execution |

## Target capabilities

### Alert management
- Price threshold and crossing alerts.
- Percentage-move and drawdown-from-high alerts.
- RSI threshold and crossing alerts.
- Optional moving-average and Bollinger Band conditions.
- Combined conditions (AND/OR), cooldowns, re-arming, expiry, pause/resume.
- Alert event and change history.

### ChatGPT control interface
Provide a secured API/MCP-compatible interface, subject to confirming the supported integration route. Initial operations:
- List, inspect, create, update, pause, resume, and delete alerts.
- Retrieve instrument quotes, candles, indicator values, and alert history.
- Create alert proposals in a pending-approval state.
- Activate an assisted alert only after explicit user approval.

ChatGPT must not receive direct database access. The integration must authenticate requests, validate inputs, enforce permissions, and log changes.

### AI reactions
Each alert has a configurable reaction level:
1. Notification only.
2. Contextual technical assessment.
3. Full assessment incorporating relevant technical, news, fundamental, and thesis context.

The alert engine must not wait for an AI response. Persist the event first, deliver the immediate notification, then enqueue any requested analysis. Deduplicate repeated work, retry failures safely, and control model/API costs. External events cannot directly wake this ChatGPT conversation; autonomous analysis requires a separately running model/API worker or equivalent service.

## Implementation roadmap

### M0 — Baseline and safeguards
- Inspect repository, runtime, dependencies, and current database behaviour.
- Document architecture decisions and repository rules.
- Establish tests before modifying shared components.
- Preserve the current RSS monitor, Telegram commands, and SQLite schema.

### M1 — Market-data foundation
- Compare providers against the actual instrument universe: AEM, CAT, DTE, VWCE, PPFD (verify exact instrument/exchange), BTC, and XAG/USD.
- Verify exchange mapping, quote currency, timestamps, delay status, historical OHLCV coverage, supported intervals, API limits, reliability, and costs.
- Implement provider-independent quote and candle interfaces, source metadata, caching, and stale-data safeguards.
- Do not select a provider based on symbol-name matching alone.

### M2 — Alert engine and database migrations
- Add repeatable migrations to the existing SQLite database.
- Implement alert definitions, evaluation, crossing/re-arm state, event history, and notification outbox.
- Add deterministic tests for conditions and state transitions.

### M3 — Telegram management
- Add commands and interactive controls for listing, creating, editing, pausing, resuming, and deleting alerts.
- Preserve existing news notifications and /start and /ping.

### M4 — ChatGPT integration
- Confirm the current supported custom integration/MCP mechanism before implementation.
- Add authenticated, narrowly scoped API operations.
- Support pending proposals and explicit approval before activation.
- Record source analysis, rationale, expiry/review date, creator, and approval.

### M5 — Indicators
- Implement and test RSI(14) with Wilder smoothing.
- Add optional moving averages and Bollinger Bands.
- Define completed-candle versus intraday calculation semantics.

### M6 — Candlestick charts
- Configurable interval and candle count; default 60 daily candles.
- RSI panel mandatory; optional moving-average and Bollinger overlays.
- Handle exchange sessions, timezone boundaries, and incomplete candles explicitly.

### M7 — Automated AI reactions
- Add asynchronous event routing, context assembly, thesis comparison, structured analysis, and Telegram reporting.
- Make reaction level configurable per alert.
- Track event, data snapshot, model result, retries, and costs.

### M8 — Production hardening and migration
- Backups, restore tests, monitoring, secrets management, API security, rate limits, and failure recovery.
- Move from Cloud Shell to the permanent server only after repeatable deployment and recovery tests.

## Initial engineering constraints
- The existing database file is runtime data and is ignored by Git; its live contents must be inspected in the user's Cloud Shell before any migration.
- The repository snapshot alone cannot establish whether Cloud Shell has uncommitted changes or a newer local database.
- Avoid changing shared bot/database code until a baseline test path exists.

## Incremental crypto liquidity dashboard — 2026-12-14

Implemented as an isolated, on-demand Telegram `/crypto` command:

- BTC/ETH/SOL spot quotes and 7D/30D/90D returns from completed daily candles.
- Asset/BTC ratio relative strength (7D).
- Binance spot and USD-M perpetual taker-buy imbalance as exchange-local proxies.
- DefiLlama USD-pegged stablecoin supply and 7D/30D changes.
- CoinPaprika BTC dominance with daily history stored in the existing `data/articles.db` after explicit migration.
- SoSoValue ETF flows (BTC/ETH US; SOL HK), using an optional `SOSO_API_KEY`; T+1 unsettled rows are excluded. The dashboard reports latest daily flow plus rolling 5-session, 20-session (~4 trading weeks) and 60-session (~12 trading weeks) net flows; API history request increased to 90 calendar rows to cover the 60-session window.
- Stablecoin supply includes 7D/30D/90D percentage changes and 30D/90D absolute USD changes; baselines are only reported when a sufficiently recent historical observation exists.
- ETH/SOL relative strength versus BTC is calculated from the asset/BTC price ratio over 7D/30D/90D, rather than subtracting raw returns.

The snapshot migration is additive and idempotent, but must be run manually after backing up the live Cloud Shell database. It creates only `crypto_dashboard_daily`; it does not modify `source_state` or `articles`.

### Data interpretation safeguards

- Binance taker imbalance is a single-exchange proxy, not aggregate spot or derivatives flow.
- Price quotes must have a source timestamp no older than 15 minutes; daily return calculations exclude the still-forming candle.
- Data dates and retrieval timestamps are preserved; missing/stale values remain unavailable rather than becoming zero.
- ETF flow series are labelled by market and settlement date; BTC/ETH use US coverage and SOL uses HK coverage in this release.
- No autonomous trade execution or order routing is added.

### Follow-up crypto work

- Add an audited HYPE and AAVE buyback/fee-distribution activity feed once source semantics, wallet attribution, and update frequency are validated.
- Consider broader exchange coverage for spot/perpetual flow before treating the Binance proxy as a market-wide signal.
- Add a scheduled daily snapshot only after the Cloud Shell deployment cadence and alert-noise policy are confirmed.


## Crypto dashboard horizon extension — 2026-12-23

Extended the existing on-demand `/crypto` dashboard (no duplicate data pipeline):

- Stablecoin supply: 7D/30D/90D percentage change and 30D/90D absolute USD change.
- ETF flows: latest settled daily value plus 5/20/60 settled-session sums. 20 sessions are labelled approximately 4 trading weeks; 60 sessions approximately 12 trading weeks. The SoSoValue history request asks for 90 calendar rows to provide adequate coverage. Null/unsettled rows remain excluded and each market remains separately labelled (BTC/ETH US; SOL HK).
- ETH and SOL BTC-relative performance: 7D/30D/90D return of the asset/BTC ratio. Positive means outperformance versus BTC.

No new credentials, database tables, migrations, scheduled jobs or autonomous actions were introduced. Existing optional `SOSO_API_KEY` requirement remains. The monitor continues to show unavailable values as n/a rather than zero. Unit tests were extended for the 90D stablecoin window and ETF rolling-window outputs. Runtime test execution against the user's deployment environment remains a separate verification step.


### Crypto liquidity regime score — 2026-12-23

Added a transparent on-demand directional composite to /crypto: stablecoin supply 25%; US BTC/ETH settled ETF flows 25% (SOL HK excluded); inverse BTC-dominance trend 20%; ETH/SOL BTC-relative strength 30%. Inputs map to -1/0/+1 using explicit deadbands; available weights are renormalized. Score 0–100: <=30 contraction, >=70 expansion, otherwise neutral/mixed. Regime withheld below 60% weighted data coverage. Output includes component details, coverage and a conservative DCA posture. This is a heuristic filter, not a predictive model, order trigger or authorization to change allocation. No new provider, credentials, database schema, migration, schedule or autonomous action. Tests added for both extremes, market-scope exclusion and insufficient coverage.
