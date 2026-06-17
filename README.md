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

## Baseline Performance

Latest historical baseline run:

- Entry window: `2019-01-02` through `2024-11-25`
- Final exit date: `2024-12-26`
- Starting cash: `$100,000`
- Final portfolio value: `$226,861`
- Compounded return: `+126.86%`
- Comparable SPY raw close buy-and-hold return: `+140.36%`
- Maximum drawdown: `31.39%`
- Selection dates: `309`
- Closed trades: `182`
- No-trade decisions: `15`
- Win rate: `46.70%`
- Average trade return: `+29.70%`
- Median trade return: `-11.14%`
- Best trade: `+570.16%`
- Worst trade: `-100.00%`
- Peak concurrent positions: `5`
- Peak capital exposure: `$56,191`
- Trades outperforming matching 21-trading-day SPY return: `45.60%`

Yearly trade summary:

| Year | Trades | Average Trade Return |
| --- | ---: | ---: |
| 2019 | 42 | +36.30% |
| 2020 | 8 | +1.55% |
| 2021 | 35 | +2.15% |
| 2022 | 5 | -81.50% |
| 2023 | 45 | +43.18% |
| 2024 | 47 | +48.05% |

The baseline compounded positively but underperformed raw SPY buy-and-hold over
the comparable window. The result is tail-driven: the median trade was negative
and a small number of large winners carried aggregate returns.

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
calls_2019.parquet
calls_2020.parquet
calls_2021.parquet
calls_2022.parquet
calls_2023.parquet
calls_2024.parquet
```

Validation performed so far:

- 2019 imported `841,437` call rows.
- 2020 imported `1,177,699` call rows.
- 2021 imported `1,277,900` call rows.
- 2022 imported `1,126,410` call rows.
- 2023 imported `971,973` call rows.
- 2024 imported `1,146,399` call rows.
- Imported option data covers `2019-01-02` through `2024-12-31`.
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
