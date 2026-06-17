# Baseline SPY Call Selector Design

## Purpose

Build a Python command-line research tool that ranks SPY call options using a
historical probabilistic forecast, recommends no trade when no eligible call
has a positive expected return, and backtests the same selection process
without future-data leakage.

The first version is deliberately a baseline. It prioritizes explainability,
reproducibility, conservative execution assumptions, and measurable historical
validation over model complexity.

## Approved Baseline Decisions

### Trade Definition

- Underlying: SPY
- Position: buy call options
- Holding period: 21 trading days
- Candidate expiration at entry: 45 to 90 calendar days
- Candidate delta at entry: 0.20 to 0.80
- Candidate open interest: at least 100
- Candidate bid-ask spread: at most 10% of midpoint
- Volume: reported but not used as a rejection rule
- Contracts are ranked independently by percentage-return metrics

### Forecast

- Store approximately 10 years of daily SPY and VIX history locally.
- Use a configurable forecast lookback with a five-year default.
- Build all available 21-trading-day historical outcome pairs within the
  lookback:
  - SPY percentage return
  - VIX percentage change
- Treat each historical pair as one equally weighted possible future outcome.
- Do not shift or reweight the distribution based on a user-supplied bullish
  forecast.

### Option Simulation And Ranking

- Use each contract's current implied volatility as its starting volatility.
- Apply the sampled VIX percentage change to the starting implied volatility.
- Apply the sampled SPY return to the starting SPY price.
- Reprice the option at the end of the 21-trading-day holding period with
  Black-Scholes and its remaining time to expiration.
- Use the current ask price as the simulated entry cost.
- Calculate:
  - expected percentage return
  - expected downside loss
  - probability of profit
  - average loss conditional on losing
  - return percentiles and tail-loss statistics
- Define expected downside loss as:

```text
average(max(-simulated_return, 0)) across all simulated outcomes
```

- Define the primary ranking score as:

```text
adjusted_downside_loss =
    max(expected_downside_loss, configured_downside_floor)

risk_adjusted_score =
    expected_percentage_return / adjusted_downside_loss
```

- Make the expected-downside floor configurable with a 1% default.
- Rank only contracts with positive expected return.
- Recommend the highest-scoring eligible contract.
- Break exact score ties by higher expected return, then narrower relative
  bid-ask spread, then option symbol for deterministic reproducibility.
- Recommend no trade when no eligible contract has positive expected return.
- Flag contracts with zero observed expected downside loss for diagnostic
  review. Keep them rankable using the configured downside floor so the same
  deterministic rule works in current selection and backtesting.
- Among contracts whose expected downside loss is below the same configured
  floor, the score ranks higher expected return above lower expected return.

The score definition, thresholds, and weighting are approved baseline strategy
rules. Any future changes to their meaning are user-owned decisions.

## Data Sources And Storage

### Providers

- MarketData.app:
  - current SPY option chains
- Kaggle:
  - historical SPY option chains from
    `shankerabhigyan/s-and-p500-options-spy-implied-volatility-2019-24`
  - local streaming import from annual JSON files into call-only Parquet
    partitions
- SPY daily price provider:
  - Yahoo Finance chart endpoint for historical SPY daily prices
  - validated on June 15, 2026 for 2018-01-02 through 2024-06-28 with adjusted
    close present
  - treated as a replaceable unofficial provider and cached locally
- Cboe:
  - official daily VIX history
- FRED:
  - daily 3-month Treasury constant-maturity rate (`DGS3MO`)
- State Street:
  - official SPY historical distributions

The MarketData trial was validated on June 14, 2026:

- Authentication succeeded.
- Current SPY expirations and option chains were accessible.
- Current chains included bid, ask, midpoint, implied volatility, delta, DTE,
  open interest, volume, underlying price, and timestamps.
- Historical option chains and bid-ask quotes were accessible.
- Historical chains did not include implied volatility or delta.
- SPY historical daily candles were accessible.
- The trial later proved limited to one year of historical candles and one year
  of historical option chains, so it is not sufficient for the approved
  historical backtest.

The Kaggle historical-options dataset was validated locally:

- 2019 imported 841,437 SPY call rows.
- 2020 imported 1,177,699 SPY call rows.
- 2021 imported 1,277,900 SPY call rows.
- 2022 imported 1,126,410 SPY call rows.
- 2023 imported 971,973 SPY call rows.
- 2024 imported 1,146,399 SPY call rows.
- Imported option data covers 2019-01-02 through 2024-12-31.
- Required historical option fields were present: quote date, contract symbol,
  expiration, strike, bid, ask, IV, delta, volume, and open interest.
- 2024 contained 27,874 call rows passing the approved DTE, delta,
  open-interest, and spread filters.
- The dataset does not contain SPY daily price history.

### Local Cache

- Store normalized tabular data as Parquet files.
- Initially preload approximately 10 years of SPY, VIX, 3-month Treasury, and
  SPY distribution data.
- Update daily history incrementally by requesting only missing dates.
- Cache each downloaded current or historical option chain and historical exit
  quote so repeated research runs do not repeat API calls.
- Preserve source timestamps and retrieval metadata.
- Do not silently replace, interpolate, or invent missing required market data.

The local storage horizon and forecast lookback are separate:

- local storage horizon: approximately 10 years
- forecast lookback: configurable, default five years
- initial backtest period: most recent two years

## Historical IV And Delta

Historical MarketData option chains provide bid and ask but not implied
volatility or delta. For historical selections:

1. Calculate the historical midpoint from bid and ask.
2. Solve for implied volatility from that midpoint using Black-Scholes.
3. Derive delta using the solved implied volatility.
4. Reject the contract when a valid implied volatility cannot be solved.

This is mechanical support logic used to apply the approved historical delta
filter. It does not introduce a new ranking rule.

## Black-Scholes Inputs

Black-Scholes repricing uses:

- simulated SPY price
- strike
- remaining time to expiration after 21 trading days
- simulated implied volatility
- risk-free interest rate
- SPY dividend yield

For each current or historical evaluation date:

- Use the latest published `DGS3MO` observation available on or before that
  date as the annualized risk-free rate.
- Calculate SPY trailing dividend yield as the sum of SPY distributions with
  ex-dates in the preceding 365 calendar days divided by SPY's evaluation-date
  close.
- Never use a rate observation or distribution with a date after the
  evaluation date.
- Reject the evaluation when either input cannot be constructed from available
  historical data.

The baseline does not define a predictive interest-rate or dividend model.

## Current Selector Workflow

For a current evaluation:

1. Refresh locally cached SPY and VIX daily history.
2. Load the latest SPY option chain from MarketData.
3. Verify source timestamps and reject stale or mismatched data.
4. Filter calls using the approved DTE, delta, open-interest, and spread rules.
5. Build historical SPY-return/VIX-change pairs from the preceding five years.
6. Simulate and score every eligible contract.
7. Return either:
   - the highest-scoring positive-expected-return call, or
   - a no-trade decision.
8. Report the complete eligible ranking and supporting metrics.

## Backtest Design

### Period And Selection Schedule

- Backtest the most recent two years.
- Use the first trading day of each week as a selection date.
- Hold selected calls for 21 trading days.
- Use only information available on or before each selection date.
- Each date's forecast uses up to five years of preceding SPY/VIX history.

### Historical Trade Execution

- Entry fill: historical ask
- Exit fill: historical bid after 21 trading days
- Actual option return:

```text
(exit_bid - entry_ask) / entry_ask
```

- Skip trades without valid executable entry or exit quotes.
- Record every skip and its reason.

### Portfolio Rules

- Starting cash: $100,000
- Maximum premium risk per new trade: 2% of current portfolio value
- Long-call premium paid is treated as the trade's maximum loss.
- Contract multiplier: 100
- Contracts purchased:

```text
floor((portfolio_value * 0.02) / (entry_ask * 100))
```

- Skip the trade when one contract exceeds the risk budget.
- Skip the trade when available cash cannot fund the position.
- Weekly positions may overlap.
- Opening positions reduces available cash.
- Closing positions returns exit proceeds to cash.
- No borrowing, leverage, or reinvestment of unrealized gains.

Position sizing, starting cash, and cash constraints are approved baseline
portfolio rules. Future changes are user-owned decisions.

## Evaluation

The primary question is whether the baseline produces useful aggregate trading
performance under conservative historical execution assumptions.

Report:

- selection dates
- trade and no-trade counts
- skip counts and reasons
- final portfolio value
- compounded portfolio return
- maximum drawdown
- peak concurrent positions
- peak capital exposure
- average and median trade return
- win rate
- worst trade and return percentiles
- predicted versus actual returns
- SPY 21-trading-day benchmark returns for matching entry dates
- percentage of trades outperforming SPY
- results by calendar year

The initial backtest is evidence about the baseline, not proof that the strategy
will work in the future.

## Architecture

Use focused components with explicit boundaries:

- `MarketData client`: authentication and MarketData API requests
- `Cboe VIX loader`: official VIX download and normalization
- `FRED rate loader`: official `DGS3MO` download and normalization
- `State Street distribution loader`: official SPY distribution download and
  normalization
- `Local cache`: Parquet persistence, metadata, and incremental refresh
- `Selection engine`: a cohesive pure-logic package containing:
  - leakage-free historical 21-day SPY/VIX outcome construction
  - leakage-safe market-context construction
  - Black-Scholes pricing, implied-volatility solving, and Greeks
  - candidate filtering, simulation metrics, ranking, tie-breaking, and the
    no-trade decision
- `Backtester`: weekly event loop, position sizing, cash, entries, and exits
- `Reports`: human-readable tables plus CSV and JSON research artifacts
- `CLI`: explicit commands for data refresh, current selection, bounded smoke
  tests, and backtests

Each component must be testable independently and must exchange structured
typed data rather than loosely shaped dictionaries where practical.

The selection engine owns the complete path from normalized market data to a
selection decision. Forecast and selection policy are user-owned logic.
Black-Scholes calculations and implied-volatility solving are mechanical
support logic within the same package.

## Failure Behavior

- Reject stale or mismatched current quotes.
- Reject contracts with missing or invalid required values.
- Reject non-positive asks, invalid spreads, invalid DTE, and unsolvable
  historical implied volatility.
- Stop an evaluation when required SPY or VIX history is incomplete.
- Never silently substitute missing required market data.
- Record skipped dates, contracts, and trades with machine-readable reasons.
- Surface API failures clearly while preserving already cached valid data.

## Testing Strategy

Unit tests cover:

- Black-Scholes call values and delta against known examples
- implied-volatility solving and unsolvable inputs
- 21-trading-day pair construction
- strict prevention of future-data leakage
- DTE, delta, open-interest, and spread filters
- simulation metrics and score calculation
- configurable downside-floor and zero-observed-downside handling
- positive-expected-return and no-trade decisions
- whole-contract position sizing
- insufficient-risk-budget and insufficient-cash skips
- overlapping position entries and exits
- portfolio value and drawdown calculations
- cache reads, incremental updates, and missing-data failures

Integration tests include bounded provider smoke tests that minimize API use:

- MarketData authentication and a small SPY chain request
- MarketData SPY daily candles
- MarketData historical option-chain and quote access
- Cboe VIX history retrieval and normalization
- FRED `DGS3MO` retrieval and normalization
- State Street SPY historical-distribution retrieval and normalization

Backtest acceptance requires a reproducible bounded run before the full
two-year run.

## Explicitly Deferred

The baseline does not include:

- user-adjusted bullish forecasts
- regime-conditioned sampling
- fitted statistical or machine-learning forecasts
- strike-specific future volatility-skew modelling
- American-option early-exercise modelling
- intraday selection or execution
- commissions beyond the conservative bid-ask execution assumption
- puts, spreads, or multi-leg strategies
- changing the score, filters, or thresholds without a user decision
