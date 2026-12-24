# Crypto utility vs. token value capture

_Last updated: 2026-12-24_

## Purpose

This framework tests whether useful economic activity occurs and how much of its value accrues to the asset we can own. Chain activity, adoption headlines, transaction counts, TVL, stablecoin supply and developer activity are evidence inputs, not conclusions.

This is research, not a trading signal. It does not change the existing BTC/ETH/SOL accumulation plan, allocation targets, staged-cash rules or buy/sell thresholds. It must not create orders or accelerate DCA automatically.

## The three tests

1. **Utility:** Does the network or asset solve a real problem for a user who has a reason to use it?
2. **Economic demand:** Is the user willing to pay, hold inventory/collateral or repeatedly use the service? Does demand persist beyond incentives and speculative cycles?
3. **Token value capture:** Does activity create durable demand for the native token or improve the economics of holding it, after issuance, dilution, costs and competing value claims?

A project can pass test 1 and fail test 3. Adoption of an application or stablecoin does not automatically accrue to the chain's token.

## Evidence hierarchy and review rules

Prefer protocol-level primary data, transparent fee/issuance/burn schedules, audited financial statements and official issuer disclosures; then independent providers with disclosed definitions; then exchange, analytics and research dashboards as corroboration. Influencer claims and social metrics are leads only, never sole evidence.

For every observation record metric definition, source, retrieval timestamp, observation/as-of date, coverage, units, adjustments and limitations. Separate current data from historical data. If a source is unavailable, stale, inconsistent or not comparable, report **unknown / not verified**, never zero.

Distinguish gross transfers from adjusted economic settlement; bot, arbitrage, exchange-internal and self-transfer activity from end-user demand where methods permit; organic fee demand from incentives, MEV, wash activity and subsidized usage; native-token demand from stablecoin-denominated activity; network revenue from application revenue, validator/sequencer income and token-holder cash flows; and market price performance from fundamental progress.

Do not combine metrics into a composite score until definitions, data quality and normalization have been validated. Initially use evidence tables and a qualitative conclusion: improving / stable / deteriorating / unknown.

## Asset scorecards

### Bitcoin (BTC)

**Core thesis:** scarce, decentralized monetary asset and censorship-resistant settlement network. Its value proposition does not require BTC to become a retail payments currency or general-purpose application platform.

Monitor:
- Monetary integrity: issuance schedule, realized issuance versus schedule, supply concentration and long-term holder behaviour (on-chain labels are estimates).
- Security budget: hash rate, mining difficulty, miner revenue split between subsidy and fees, fee-market resilience across market regimes.
- Settlement demand: adjusted on-chain transfers, transaction fees, settlement value and Lightning usage where reliable data exists.
- Market access and demand: spot ETF net flows (settled sessions, correct market/date), custody and institutional access; distinguish holdings/flows from actual network usage.
- Monetary competition: BTC relative strength versus ETH/SOL, gold and broad risk assets; real yields, dollar liquidity and liquidity regime are context, not proof of intrinsic value.

**Value-capture question:** BTC is the asset itself, so there is no separate application-token accrual mechanism. Test whether monetary demand, security and credible scarcity justify holding it, and whether fee-market/security economics remain robust.

Caveats: ETF inflows can be secondary-market portfolio allocation rather than on-chain settlement; custodial balances obscure beneficial ownership; hash rate alone does not establish healthy miner economics; Lightning and off-chain activity are incompletely visible on-chain.

### Ethereum (ETH)

**Core thesis:** neutral settlement and execution ecosystem for smart contracts, stablecoins, DeFi and tokenized assets, with ETH serving as gas, staking collateral/security asset and monetary collateral.

Monitor:
- Organic network demand: paid execution fees, fee-payer mix, active users adjusted for bots/sybil behaviour, recurring users and economically meaningful transactions.
- ETH monetary economics: issuance, burns, net supply change, staking participation, validator rewards and costs; track periods separately.
- Ethereum mainnet value: mainnet fees and settlement demand versus activity migrating to L2s; L2 data-availability/settlement fees paid to Ethereum, blobs and fee-market changes.
- L2 economics: user/application retention, sequencer revenue and costs, data availability costs, decentralization and security assumptions. L2 adoption is not automatically ETH value capture.
- Financial use: stablecoin supply and adjusted settlement, tokenized real-world assets, DeFi borrowing/lending and collateral demand; distinguish assets issued on Ethereum from fees/value accruing to ETH.
- Security and concentration: staking concentration, liquid-staking/restaking dependencies, validator client diversity, censorship/extractable value and governance risks.
- Relative performance: ETH/BTC 7D/30D/90D ratio returns already tracked by the liquidity dashboard; interpret alongside fundamentals.

**Value-capture question:** Do users' willingness to pay for blockspace, ETH used as gas/collateral, staking demand and net monetary economics translate into durable ETH demand? Are L2s expanding Ethereum's settlement role while paying enough to the base layer?

Caveats: raw transaction count, TVL and stablecoin supply can be inflated by repeated activity, incentives or price effects; L2 growth may benefit applications/users more than ETH; fee burns vary with demand and protocol changes; staking yield is not a free external cash flow.

### Solana (SOL)

**Core thesis:** high-throughput, low-friction public network for consumer applications, trading, stablecoins, payments and other on-chain activity, with SOL needed for fees, staking/security and ecosystem collateral.

Monitor:
- Organic demand and retention: fee-paying users, returning users, application cohort retention and non-incentivized activity.
- Fee economics: base and priority fees, total fees, fee-payer concentration, application-level fees and split between protocol/validator economics and token-holder benefits.
- Activity quality: stablecoin adjusted settlement, payments, DeFi and non-speculative application use versus bots, arbitrage, memecoin churn and MEV-driven volume.
- Token economics: issuance/inflation schedule, staking participation and concentration, validator economics, unlocks/large supply changes and fee-sharing/burn mechanisms actually in force.
- Reliability and decentralization: outages/degraded performance, client diversity, validator distribution, hardware barriers and network upgrade risks.
- Ecosystem durability: developer retention, application revenue, users returning after incentives fade, stablecoin and institutional integrations.
- Relative performance: SOL/BTC 7D/30D/90D ratio returns already tracked by the liquidity dashboard; compare with fee quality and token economics.

**Value-capture question:** Does useful activity require SOL or create sustained demand for SOL beyond short-lived transaction fees and speculative collateral? Does network growth benefit token holders after issuance, validator rewards, MEV and application-level value capture?

Caveats: high throughput and low fees can produce large activity counts but modest economic value; bots and speculative churn can dominate; application revenue is not automatically SOL revenue; fee and staking economics must be measured net of issuance and concentration.

## Cross-asset monitoring inputs

| Dimension | Preferred observation | Interpretation / guardrail |
|---|---|---|
| Stablecoin adoption | Circulating supply by chain and issuer; adjusted transfer/settlement volume | Supply growth can reflect exchange inventory or treasury issuance; adjust transfers for self-transfers. |
| Real payment/settlement use | Adjusted stablecoin settlement, payment processor and remittance evidence | Separate payments from exchange, arbitrage, internal and DeFi routing. |
| Tokenized assets | Outstanding value by asset and chain; secondary activity; settlement fees | Issuance/AUM is not equivalent to native-token demand. |
| Fee demand | Fees paid, fee-payer mix, recurring fee-paying users | Compare with incentives, MEV, spam and application revenue. |
| Value capture | Burn, issuance, net supply change, staking demand, fees accruing to base layer | Document protocol rules and effective dates; gross fees do not necessarily go to holders. |
| Security | BTC miner revenue/hash rate; ETH/SOL validator economics and concentration | Security is multi-factor; avoid single-metric conclusions. |
| Organic retention | Repeat users/cohorts and activity after incentives | Address attribution, sybil and bot limitations. |
| Capital competition | BTC/ETH/SOL relative strength; gold/equities/rates/liquidity; exchange product mix | Context for flows, not a direct utility measure. |

## Candidate sources and data quality

Potential sources, subject to availability and timestamp/definition checks:
- DefiLlama: stablecoin supply, chain-level and DeFi context.
- Artemis, Token Terminal, Dune and comparable analytics: fees, users, stablecoin activity and application economics; inspect each metric's definition and coverage.
- Protocol explorers and official documentation: supply, issuance, burns, staking, validator and fee mechanics.
- Issuer/protocol disclosures and audited reports: tokenized assets, stablecoin reserves, custody and revenue.
- SoSoValue: settled ETF flow series, with market and T+1 timing explicitly identified.
- Existing monitor providers: Binance USDT spot/perpetual proxies, CoinPaprika BTC dominance and DefiLlama stablecoin supply.

The existing dashboard's Binance taker imbalance is exchange-specific, not whole-market flow. ETF flows are not on-chain usage. BTC dominance and ETH/SOL relative strength are market-breadth indicators, not utility metrics.

## Review cadence and decision discipline

- Daily dashboard: keep existing market/liquidity observations; do not force utility data into a daily signal if providers update slowly.
- Weekly review: note material changes in stablecoin supply/settlement, fees, relative strength and major ecosystem events, with source dates.
- Monthly thesis review: complete BTC, ETH and SOL scorecards; assess utility, recurring demand, token value capture, dilution/security and data quality.
- Event-driven review: protocol upgrades, major outages, regulatory changes, ETF/product launches, stablecoin incidents, tokenomics changes or material institutional integrations.

Each review must conclude separately: (1) what changed in verified facts; (2) what is interpretation rather than fact; (3) whether the long-term thesis strengthens, weakens or remains unchanged; (4) whether the existing investment plan changes (if not, explicitly record **no strategy change**); and (5) what evidence/threshold would change the conclusion.

Do not create a buy/sell signal from this scorecard. Any future integration into /crypto should initially be informational and separate from the existing 0–100 liquidity regime score. Preserve the existing 60% minimum coverage rule for that liquidity score; utility/value-capture evidence requires its own data-quality gate.

## Current baseline from the Hosp video review

- BTC: monetary-asset thesis; do not judge it by everyday consumer payment frequency.
- ETH: strongest smart-contract utility case in the video discussion, but test whether L2, stablecoin and tokenized-asset growth accrues to ETH.
- SOL: test whether throughput and consumer/trading activity becomes persistent fee-paying demand and SOL value capture.
- Cross-asset: distinguish adoption of stablecoins/apps from demand for BTC/ETH/SOL.
- Status: framework established; fresh metric values and source coverage have not yet been populated by this documentation change.
