# Baseline SPY Call Selector

Research CLI for ranking SPY calls with historical SPY/VIX paired outcomes and
validating the same selection rules in a conservative portfolio backtest.

This is a research tool, not investment advice.

## Baseline Rules

- Buy SPY calls with 45-90 DTE and delta from 0.20-0.80.
- Require open interest of at least 100 and relative bid-ask spread at most 10%.
- Model a 21-trading-day holding period.
- Rank by expected return divided by expected downside loss, with a configurable
  downside floor defaulting to 1%.
- Select no trade when all eligible calls have non-positive expected return.
- Backtest entry at ask and exit at bid.
- Risk at most 2% of current realized portfolio value per new trade.

The approved strategy rules are documented in
`docs/superpowers/specs/2026-06-14-baseline-spy-call-selector-design.md`.

## PowerShell Setup

Python 3.12 or newer is required.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Put the MarketData token in `.env`:

```env
MARKETDATA_TOKEN=your-token
```

`.env`, cached provider data, and generated reports are ignored by Git.

## Data Sources

### Current Option Chains

Current SPY option chains come from MarketData.app. The trial plan was verified
for current chains, quotes, IV, Greeks, volume, open interest, and recent SPY
daily candles. The trial plan does not provide enough historical depth for the
approved two-year backtest with five-year forecast lookbacks.

### Historical Option Chains

Historical SPY options use this Kaggle dataset:

```text
shankerabhigyan/s-and-p500-options-spy-implied-volatility-2019-24
S&P500 Options (SPY) Implied Volatility (2019-24)
License: CC0-1.0
```

Local files are stored under:

```text
data/external/kaggle-spy-options/
```

Downloaded JSON files are converted into call-only Parquet partitions:

```text
calls_2023.parquet
calls_2024.parquet
```

Validation performed so far:

- 2023 imported `971,973` call rows.
- 2024 imported `1,146,399` call rows.
- 2024 contains `252` trading dates.
- Required fields exist: observation date, contract symbol, expiration, strike,
  bid, ask, IV, delta, volume, and open interest.
- 2024 has `27,874` call rows passing the approved DTE, delta, open-interest,
  and spread filters.

The dataset does not provide SPY underlying daily prices. It only solves the
historical option-chain requirement.

### SPY Daily Prices

SPY daily price history is a separate required input. Yahoo Finance's chart
endpoint was validated for this purpose on June 15, 2026:

```text
https://query1.finance.yahoo.com/v8/finance/chart/SPY
```

A read-only request for 2018-01-02 through 2024-06-28 returned `1,633` daily
bars and included adjusted close. This is enough for the initial two-year
historical option backtest with five-year forecast lookbacks.

Yahoo's chart endpoint is not a stable official API contract, so downloaded
prices should be cached locally and treated as replaceable provider input.

Acceptable SPY price source requirements:

- At least 2018-2024 daily SPY history for the initial backtest.
- Adjusted close preferred for return estimation.
- Raw close also needed when matching option-chain spot assumptions.
- Deterministic local cache after initial download.

## Commands

```powershell
option-strategy refresh
option-strategy select
option-strategy select --as-of 2026-05-04
option-strategy smoke-test --as-of 2026-05-04
option-strategy backtest --start 2026-04-01 --end 2026-04-30
option-strategy backtest --years 2
```

`refresh` stores approximately ten years of normalized SPY, VIX, Treasury-rate,
and SPY-distribution data under `data/cache/`. Option chains and historical
quotes are cached when requested.

The initial bounded FRED download can respond slowly and uses a 1,000-second
timeout. Subsequent runs use the local cache.

Selection reports are written under `reports/select/YYYY-MM-DD/`. Backtest
reports are written under `reports/backtest/START_END/`.

## Tests

Offline tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not integration"
```

Bounded live provider smoke tests:

```powershell
$env:RUN_PROVIDER_TESTS="1"
.\.venv\Scripts\python.exe -m pytest tests/integration/test_providers_smoke.py -v
```

Provider tests never print the MarketData token or full provider responses.
