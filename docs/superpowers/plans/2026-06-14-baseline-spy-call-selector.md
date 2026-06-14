# Baseline SPY Call Selector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a leakage-safe Python CLI that ranks current SPY calls with historical paired resampling and validates the same rules in a conservative two-year portfolio backtest.

**Architecture:** Provider adapters normalize external data into typed domain models and a Parquet cache. A cohesive pure-logic selection engine owns market context, Black-Scholes support, historical outcome construction, scoring, and the final selection decision; orchestration modules compose it with portfolio accounting for current selection and backtesting.

**Tech Stack:** Python 3.12, pandas, NumPy, SciPy, PyArrow, HTTPX, Beautiful Soup, openpyxl, Typer, Pydantic Settings, pytest, respx

---

## File Structure

Create the following focused modules:

```text
pyproject.toml
src/option_strategy/
    __init__.py
    config.py              # Environment and approved baseline defaults
    domain.py              # Typed immutable records shared across modules
    cache.py               # Parquet datasets and retrieval metadata
    portfolio.py           # Cash-only position sizing and accounting
    backtest.py            # Weekly event loop and historical execution
    reporting.py           # CSV, JSON, and console reports
    cli.py                 # refresh, select, smoke-test, and backtest commands
    selection_engine/
        __init__.py
        option_math.py     # Mechanical Black-Scholes, delta, and IV support
        market_context.py  # Leakage-safe rate and dividend-yield construction
        forecast.py        # Historical 21-trading-day SPY/VIX pairs
        selector.py        # Eligibility, simulation, scoring, and no-trade rule
    providers/
        __init__.py
        marketdata.py      # SPY candles, expirations, chains, and option quotes
        cboe.py            # Official VIX history
        fred.py            # Official DGS3MO history
        state_street.py    # Official SPY historical distributions
tests/
    unit/
        test_cache.py
        test_portfolio.py
        test_backtest.py
        test_reporting.py
        selection_engine/
            test_option_math.py
            test_market_context.py
            test_forecast.py
            test_selector.py
    integration/
        test_providers_smoke.py
```

Runtime data and generated reports live under ignored directories:

```text
data/cache/
reports/
```

## Task 1: Scaffold The Package And Approved Configuration

**Files:**
- Create: `pyproject.toml`
- Create: `src/option_strategy/__init__.py`
- Create: `src/option_strategy/config.py`
- Create: `src/option_strategy/domain.py`
- Modify: `.gitignore`
- Modify: `.env.example`
- Test: `tests/unit/test_config.py`

- [ ] **Step 1: Write the failing configuration test**

```python
# tests/unit/test_config.py
from option_strategy.config import Settings


def test_approved_baseline_defaults() -> None:
    settings = Settings(marketdata_token="test")

    assert settings.holding_trading_days == 21
    assert settings.min_dte == 45
    assert settings.max_dte == 90
    assert settings.min_delta == 0.20
    assert settings.max_delta == 0.80
    assert settings.min_open_interest == 100
    assert settings.max_relative_spread == 0.10
    assert settings.forecast_lookback_years == 5
    assert settings.cache_history_years == 10
    assert settings.downside_floor == 0.01
    assert settings.starting_cash == 100_000
    assert settings.risk_fraction == 0.02
```

- [ ] **Step 2: Create package metadata and dependencies**

```toml
# pyproject.toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "option-strategy"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
  "beautifulsoup4>=4.12",
  "httpx>=0.28",
  "numpy>=2.0",
  "openpyxl>=3.1",
  "pandas>=2.2",
  "pyarrow>=17",
  "pydantic-settings>=2.7",
  "scipy>=1.14",
  "typer>=0.15",
]

[project.optional-dependencies]
dev = ["pytest>=8.3", "pytest-cov>=6", "respx>=0.22"]

[project.scripts]
option-strategy = "option_strategy.cli:app"

[tool.hatch.build.targets.wheel]
packages = ["src/option_strategy"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q"
markers = ["integration: makes bounded external provider requests"]
```

- [ ] **Step 3: Implement settings with only approved defaults**

```python
# src/option_strategy/config.py
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    marketdata_token: str = Field(alias="MARKETDATA_TOKEN")
    cache_dir: Path = Path("data/cache")
    reports_dir: Path = Path("reports")
    holding_trading_days: int = 21
    min_dte: int = 45
    max_dte: int = 90
    min_delta: float = 0.20
    max_delta: float = 0.80
    min_open_interest: int = 100
    max_relative_spread: float = 0.10
    forecast_lookback_years: int = 5
    cache_history_years: int = 10
    downside_floor: float = 0.01
    starting_cash: float = 100_000.0
    risk_fraction: float = 0.02
```

- [ ] **Step 4: Define typed domain records**

Create frozen dataclasses for `DailyBar`, `Distribution`, `OptionQuote`,
`HistoricalOutcome`, `CandidateMetrics`, `SelectionDecision`, `Position`,
`ClosedTrade`, and `PortfolioSnapshot`. Require timezone-aware timestamps for
provider quotes and `date` values for market sessions.

- [ ] **Step 5: Ignore runtime artifacts and document the token**

```gitignore
.env
.pytest_cache/
.venv/
__pycache__/
*.pyc
data/cache/
reports/
```

```env
MARKETDATA_TOKEN=
```

- [ ] **Step 6: Install and verify the scaffold**

Run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest tests/unit/test_config.py
```

Expected: `test_approved_baseline_defaults` passes.

- [ ] **Step 7: Commit**

```powershell
git add pyproject.toml .gitignore .env.example src tests/unit/test_config.py
git commit -m "chore: scaffold option strategy package"
```

## Task 2: Implement And Verify Option Mathematics

**Files:**
- Create: `src/option_strategy/selection_engine/__init__.py`
- Create: `src/option_strategy/selection_engine/option_math.py`
- Create: `tests/unit/selection_engine/test_option_math.py`

- [ ] **Step 1: Write failing known-value tests**

```python
from option_strategy.selection_engine.option_math import black_scholes_call, call_delta, implied_volatility_call


def test_black_scholes_known_call_value() -> None:
    price = black_scholes_call(100, 100, 1.0, 0.05, 0.0, 0.20)
    assert price == pytest.approx(10.4506, abs=1e-4)


def test_call_delta_known_value() -> None:
    delta = call_delta(100, 100, 1.0, 0.05, 0.0, 0.20)
    assert delta == pytest.approx(0.6368, abs=1e-4)


def test_implied_volatility_round_trip() -> None:
    market_price = black_scholes_call(100, 105, 0.5, 0.04, 0.01, 0.30)
    solved = implied_volatility_call(market_price, 100, 105, 0.5, 0.04, 0.01)
    assert solved == pytest.approx(0.30, abs=1e-6)


def test_implied_volatility_rejects_price_below_intrinsic() -> None:
    assert implied_volatility_call(1.0, 120, 100, 0.5, 0.04, 0.01) is None
```

- [ ] **Step 2: Run tests and confirm failure**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/selection_engine/test_option_math.py -v
```

Expected: FAIL because `option_math` does not exist.

- [ ] **Step 3: Implement Black-Scholes and bounded IV solving**

```python
# src/option_strategy/selection_engine/option_math.py
from math import exp, log, sqrt
from scipy.optimize import brentq
from scipy.stats import norm


def _d1(spot: float, strike: float, years: float, rate: float, dividend_yield: float, volatility: float) -> float:
    return (log(spot / strike) + (rate - dividend_yield + 0.5 * volatility**2) * years) / (
        volatility * sqrt(years)
    )


def black_scholes_call(spot: float, strike: float, years: float, rate: float, dividend_yield: float, volatility: float) -> float:
    if min(spot, strike, years, volatility) <= 0:
        raise ValueError("spot, strike, years, and volatility must be positive")
    d1 = _d1(spot, strike, years, rate, dividend_yield, volatility)
    d2 = d1 - volatility * sqrt(years)
    return spot * exp(-dividend_yield * years) * norm.cdf(d1) - strike * exp(-rate * years) * norm.cdf(d2)


def call_delta(spot: float, strike: float, years: float, rate: float, dividend_yield: float, volatility: float) -> float:
    return exp(-dividend_yield * years) * norm.cdf(_d1(spot, strike, years, rate, dividend_yield, volatility))


def implied_volatility_call(price: float, spot: float, strike: float, years: float, rate: float, dividend_yield: float) -> float | None:
    intrinsic_floor = max(0.0, spot * exp(-dividend_yield * years) - strike * exp(-rate * years))
    upper_bound = spot * exp(-dividend_yield * years)
    if years <= 0 or price <= intrinsic_floor or price >= upper_bound:
        return None
    objective = lambda vol: black_scholes_call(spot, strike, years, rate, dividend_yield, vol) - price
    try:
        return float(brentq(objective, 1e-6, 5.0, maxiter=200))
    except ValueError:
        return None
```

- [ ] **Step 4: Run option-math tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/selection_engine/test_option_math.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add src/option_strategy/selection_engine tests/unit/selection_engine/test_option_math.py
git commit -m "feat: add option pricing mathematics"
```

## Task 3: Build The Parquet Cache

**Files:**
- Create: `src/option_strategy/cache.py`
- Create: `tests/unit/test_cache.py`

- [ ] **Step 1: Write failing cache tests**

Test that the cache:

```python
def test_write_then_read_round_trip(tmp_path):
    cache = ParquetCache(tmp_path)
    frame = pd.DataFrame({"session": [date(2026, 6, 12)], "close": [741.75]})
    cache.write("daily/spy", frame, {"source": "marketdata", "retrieved_at": "2026-06-14T00:00:00Z"})
    result, metadata = cache.read("daily/spy")
    pd.testing.assert_frame_equal(result, frame)
    assert metadata["source"] == "marketdata"


def test_merge_by_key_replaces_existing_rows(tmp_path):
    cache = ParquetCache(tmp_path)
    original = pd.DataFrame({"session": [date(2026, 6, 12)], "close": [741.75]})
    newer = pd.DataFrame({"session": [date(2026, 6, 12)], "close": [742.0]})
    cache.write("daily/spy", original, {"source": "marketdata"})
    cache.merge("daily/spy", newer, keys=["session"])
    assert cache.read("daily/spy")[0].to_dict("records") == [{"session": date(2026, 6, 12), "close": 742.0}]
```

- [ ] **Step 2: Implement atomic Parquet and JSON metadata writes**

`ParquetCache` must expose:

```python
read(dataset: str) -> tuple[pd.DataFrame, dict]
write(dataset: str, frame: pd.DataFrame, metadata: dict) -> None
merge(dataset: str, frame: pd.DataFrame, keys: list[str], metadata: dict) -> None
exists(dataset: str) -> bool
```

Write to sibling temporary files, then replace the target files only after
both serializations succeed. Sort by merge keys and reject duplicate keys after
merge.

- [ ] **Step 3: Run cache tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_cache.py -v
```

Expected: PASS.

- [ ] **Step 4: Commit**

```powershell
git add src/option_strategy/cache.py tests/unit/test_cache.py
git commit -m "feat: add parquet market data cache"
```

## Task 4: Implement Provider Adapters And Normalization

**Files:**
- Create: `src/option_strategy/providers/__init__.py`
- Create: `src/option_strategy/providers/marketdata.py`
- Create: `src/option_strategy/providers/cboe.py`
- Create: `src/option_strategy/providers/fred.py`
- Create: `src/option_strategy/providers/state_street.py`
- Create: `tests/unit/test_providers.py`

- [ ] **Step 1: Write fixture-based failing provider tests**

Use `respx` and small inline responses to verify:

- MarketData arrays are expanded row-wise and timestamps are UTC-aware.
- MarketData status other than `ok` raises `ProviderError`.
- Cboe `VIX_History.csv` normalizes `DATE` and `CLOSE`.
- FRED `DGS3MO` normalizes percentages to decimal annual rates and drops `"."`.
- The State Street loader finds the official historical-distributions XLSX
  link, downloads it, and returns only SPY distribution rows with ex-dates and
  amounts.

- [ ] **Step 2: Implement the MarketData adapter**

Implement `MarketDataClient.daily_spy(start, end)` returning normalized daily
bars, `expirations(as_of)` returning sorted expiration dates,
`call_chain(expiration, as_of)` returning normalized call rows, and
`option_quote(option_symbol, as_of)` returning an `OptionQuote` or `None` when
the provider explicitly reports no quote.

Use bearer authentication and these endpoint shapes:

```text
/v1/stocks/candles/D/SPY/?from={start}&to={end}
/v1/options/expirations/SPY/?date={as_of}
/v1/options/chain/SPY/?expiration={expiration}&side=call&date={as_of}
/v1/options/quotes/{option_symbol}/?date={as_of}
```

Omit `date` for current requests. Keep raw provider timestamps in normalized
rows.

- [ ] **Step 3: Implement official public-data adapters**

Use:

```text
Cboe VIX: https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv
FRED DGS3MO: https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO
State Street distributions page:
https://www.ssga.com/us/en/intermediary/resources/documents/etf-dividend-distributions
```

The State Street loader must discover the current XLSX URL from the official
page link text rather than hard-coding a transient asset URL.

- [ ] **Step 4: Run provider unit tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_providers.py -v
```

Expected: PASS without external network access.

- [ ] **Step 5: Commit**

```powershell
git add src/option_strategy/providers tests/unit/test_providers.py
git commit -m "feat: add normalized market data providers"
```

## Task 5: Construct Leakage-Safe Market Context

**Files:**
- Create: `src/option_strategy/selection_engine/market_context.py`
- Create: `tests/unit/selection_engine/test_market_context.py`

- [ ] **Step 1: Write failing historical-input tests**

```python
def test_rate_uses_latest_observation_on_or_before_evaluation_date():
    rates = frame(("2026-06-11", 0.0378), ("2026-06-15", 0.0380))
    assert risk_free_rate_on(date(2026, 6, 14), rates) == 0.0378


def test_dividend_yield_uses_only_prior_365_days():
    distributions = frame(("2025-06-13", 2.0), ("2025-06-15", 2.0), ("2026-03-20", 2.0), ("2026-06-15", 2.0))
    assert trailing_dividend_yield(date(2026, 6, 14), 100.0, distributions) == pytest.approx(0.04)


def test_market_context_rejects_missing_historical_input():
    with pytest.raises(MissingMarketContext):
        build_market_context(
            date(2026, 6, 14),
            pd.DataFrame(columns=["session", "close"]),
            pd.DataFrame(columns=["session", "rate"]),
            pd.DataFrame(columns=["ex_date", "amount"]),
        )
```

- [ ] **Step 2: Implement market context**

Define frozen `MarketContext` fields `evaluation_date`, `spot`,
`risk_free_rate`, and `dividend_yield`. Implement `risk_free_rate_on`,
`trailing_dividend_yield`, and `build_market_context` with the exact
evaluation-date behavior asserted above.

Do not forward-fill from any future date. Require an evaluation-date SPY close.

- [ ] **Step 3: Run tests and commit**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/selection_engine/test_market_context.py -v
git add src/option_strategy/selection_engine/market_context.py tests/unit/selection_engine/test_market_context.py
git commit -m "feat: construct historical market context"
```

## Task 6: Build Historical Paired Outcomes

**Files:**
- Create: `src/option_strategy/selection_engine/forecast.py`
- Create: `tests/unit/selection_engine/test_forecast.py`

- [ ] **Step 1: Write failing pair-construction and leakage tests**

```python
def test_builds_21_trading_day_spy_vix_pairs():
    outcomes = build_historical_outcomes(spy, vix, evaluation_date, lookback_years=5, holding_days=21)
    assert outcomes[0].spy_return == pytest.approx(spy_close_21 / spy_close_0 - 1)
    assert outcomes[0].vix_change == pytest.approx(vix_close_21 / vix_close_0 - 1)


def test_never_uses_pair_ending_after_evaluation_date():
    outcomes = build_historical_outcomes(spy, vix, date(2026, 1, 30), 5, 21)
    assert max(outcome.end_date for outcome in outcomes) <= date(2026, 1, 30)
```

- [ ] **Step 2: Implement aligned pair construction**

Inner-join SPY and VIX by market session. For each start row, pair it with the
row exactly 21 joined trading sessions later. Keep pairs whose start is within
the lookback and whose end is on or before the evaluation date. Raise
`InsufficientHistory` when no valid pairs exist.

- [ ] **Step 3: Run tests and commit**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/selection_engine/test_forecast.py -v
git add src/option_strategy/selection_engine/forecast.py tests/unit/selection_engine/test_forecast.py
git commit -m "feat: build leakage-safe historical outcomes"
```

## Task 7: Implement Candidate Preparation, Simulation, And Selection

**Files:**
- Create: `src/option_strategy/selection_engine/selector.py`
- Create: `tests/unit/selection_engine/test_selector.py`

- [ ] **Step 1: Write failing eligibility tests**

Cover exact boundaries and rejection reasons. Assert that DTE values `45` and
`90`, delta values `0.20` and `0.80`, open interest `100`, and a relative spread
of `0.10` pass. Assert values immediately outside each boundary fail with the
specific reason. Assert historical midpoint IV and delta derivation matches
`option_math`, and an unsolvable midpoint produces `unsolvable_iv`.

- [ ] **Step 2: Write failing simulation and ranking tests**

Using small deterministic scenarios, assert that simulated returns use ask as
entry cost, expected downside averages losses over all outcomes, the configured
`0.01` floor applies, zero observed downside is flagged and rankable, all
non-positive expected returns produce no trade, and score ties select higher
expected return before narrower spread.

- [ ] **Step 3: Implement candidate preparation**

For current chains, require provider IV and delta. For historical chains,
derive IV from midpoint and derive delta using `selection_engine.option_math`. Return structured
rejection records instead of silently dropping contracts.

- [ ] **Step 4: Implement scenario repricing and metrics**

For each outcome:

```python
simulated_spot = context.spot * (1 + outcome.spy_return)
simulated_iv = candidate.iv * (1 + outcome.vix_change)
remaining_years = (candidate.expiration - exit_session).days / 365.0
exit_value = black_scholes_call(
    simulated_spot,
    candidate.strike,
    remaining_years,
    context.risk_free_rate,
    context.dividend_yield,
    simulated_iv,
)
simulated_return = (exit_value - candidate.ask) / candidate.ask
```

Calculate remaining time from the actual evaluation and exit trading-session
dates, not by assuming 21 calendar days. Reject a scenario if remaining time or
simulated IV is non-positive.

Calculate the approved metrics and:

```python
adjusted_downside = max(expected_downside, settings.downside_floor)
score = expected_return / adjusted_downside
```

- [ ] **Step 5: Implement selection**

Sort positive-expected-return candidates by descending score, then descending
expected return, then ascending relative spread, then option symbol for a
deterministic final tie-break. The approved first tie-break is higher expected
return. Return no trade when the positive set is empty. The remaining
tie-breakers do not change the approved primary score; they only make otherwise
equal results reproducible.

- [ ] **Step 6: Run selector tests and commit**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/selection_engine/test_selector.py -v
git add src/option_strategy/selection_engine/selector.py tests/unit/selection_engine/test_selector.py
git commit -m "feat: rank SPY call candidates"
```

## Task 8: Implement Cash-Only Portfolio Accounting

**Files:**
- Create: `src/option_strategy/portfolio.py`
- Create: `tests/unit/test_portfolio.py`

- [ ] **Step 1: Write failing sizing and accounting tests**

Using a `$100,000` synthetic portfolio, assert that a `$10` ask sizes to two
contracts, an ask above `$20` produces a risk-budget skip, insufficient cash
produces a cash skip, opening reduces cash by `ask * 100 * contracts`, closing
adds `bid * 100 * contracts`, overlapping symbols remain independently open,
unrealized gains do not increase the entry risk budget, and drawdown uses daily
marked portfolio snapshots.

- [ ] **Step 2: Implement portfolio rules**

`Portfolio` must expose `portfolio_value(marks)`, `size_contracts(entry_ask,
marks)`, `open_position(position)`, `close_position(option_symbol, exit_bid,
exit_date)`, and `snapshot(session, marks)`. Opening and closing return
structured success or skip records rather than booleans.

Use:

```python
risk_budget = portfolio_value * risk_fraction
contract_cost = entry_ask * 100
contracts = floor(risk_budget / contract_cost)
```

Require both `contracts >= 1` and sufficient available cash.

- [ ] **Step 3: Run tests and commit**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_portfolio.py -v
git add src/option_strategy/portfolio.py tests/unit/test_portfolio.py
git commit -m "feat: add cash-only option portfolio"
```

## Task 9: Implement The Weekly Backtest Event Loop

**Files:**
- Create: `src/option_strategy/backtest.py`
- Create: `tests/unit/test_backtest.py`

- [ ] **Step 1: Write failing schedule and execution tests**

Test that:

- the first available SPY trading session of each ISO week is selected;
- a selection date sees only market data dated on or before that date;
- positions close on the 21st following SPY trading session;
- entries use historical ask and exits use historical bid;
- no-trade decisions do not create positions;
- missing executable exit quotes produce a recorded skip/failure rather than a
  fabricated value;
- weekly positions can overlap;
- SPY benchmark return uses matching entry and exit sessions.

- [ ] **Step 2: Implement a provider-independent backtest runner**

Inject interfaces for chain loading and option quote loading so unit tests use
in-memory fixtures. The runner must:

1. process scheduled exits before new weekly entries;
2. construct historical context and outcomes as of the selection date;
3. prepare and rank eligible historical calls;
4. size and open the selected call when possible;
5. mark open positions using available historical bid quotes for daily
   portfolio snapshots;
6. record decisions, skips, closed trades, benchmarks, and snapshots.

- [ ] **Step 3: Run tests and commit**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_backtest.py -v
git add src/option_strategy/backtest.py tests/unit/test_backtest.py
git commit -m "feat: add weekly SPY call backtest"
```

## Task 10: Add Refresh, Reporting, And CLI Workflows

**Files:**
- Create: `src/option_strategy/reporting.py`
- Create: `src/option_strategy/cli.py`
- Create: `tests/unit/test_reporting.py`
- Create: `tests/unit/test_cli.py`

- [ ] **Step 1: Write failing report tests**

Verify a synthetic result writes:

```text
summary.json
decisions.csv
rankings.csv
trades.csv
portfolio.csv
skips.csv
```

Assert `summary.json` contains final value, compounded return, maximum
drawdown, trade/no-trade counts, win rate, peak positions, peak exposure,
predicted-versus-actual metrics, SPY comparison, and yearly results.

- [ ] **Step 2: Implement deterministic report generation**

Write reports under:

```text
reports/select/YYYY-MM-DD/
reports/backtest/{start}_{end}/
```

Include effective configuration and source-cache metadata in `summary.json`.

- [ ] **Step 3: Write failing CLI tests and implement commands**

Expose:

```text
option-strategy refresh
option-strategy select [--as-of YYYY-MM-DD]
option-strategy smoke-test [--as-of YYYY-MM-DD]
option-strategy backtest --start YYYY-MM-DD --end YYYY-MM-DD
option-strategy backtest --years 2
```

`refresh` downloads missing daily datasets and does not preload option chains.
`select` refreshes required daily data, downloads/caches eligible current
chains, and writes rankings. `smoke-test` performs one bounded historical
selection and exit lookup. `backtest` caches each required chain and quote once.
When `--years 2` is used, the end date is the latest weekly selection date with
a complete 21-trading-day exit available, and the start date is two calendar
years earlier.

- [ ] **Step 4: Run report and CLI tests**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_reporting.py tests/unit/test_cli.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add src/option_strategy/reporting.py src/option_strategy/cli.py tests/unit/test_reporting.py tests/unit/test_cli.py
git commit -m "feat: add research CLI and reports"
```

## Task 11: Add Bounded Live Provider Smoke Tests

**Files:**
- Create: `tests/integration/test_providers_smoke.py`
- Modify: `README.md`

- [ ] **Step 1: Write opt-in bounded integration tests**

Mark tests with `@pytest.mark.integration` and skip unless
`RUN_PROVIDER_TESTS=1`. Test:

- MarketData authentication and SPY daily candles;
- one current eligible expiration and call chain;
- one historical chain and one historical option quote;
- Cboe VIX history;
- FRED `DGS3MO`;
- State Street SPY distributions.

Never print the MarketData token or full provider payloads.

- [ ] **Step 2: Document setup and exact commands**

Create `README.md` containing PowerShell setup, `.env` usage, commands, cache
layout, report layout, conservative execution assumptions, and the statement
that this is a research tool rather than investment advice.

- [ ] **Step 3: Run all offline tests**

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not integration"
```

Expected: all offline tests pass.

- [ ] **Step 4: Run bounded provider smoke tests**

```powershell
$env:RUN_PROVIDER_TESTS="1"
.\.venv\Scripts\python.exe -m pytest tests/integration/test_providers_smoke.py -v
```

Expected: all accessible provider tests pass; any provider-plan limitation is
reported explicitly.

- [ ] **Step 5: Commit**

```powershell
git add tests/integration/test_providers_smoke.py README.md
git commit -m "test: add bounded provider smoke coverage"
```

## Task 12: Validate A Bounded Backtest Before The Full Run

**Files:**
- Modify only if defects are found in implementation files or tests
- Generate ignored runtime artifacts under `data/cache/` and `reports/`

- [ ] **Step 1: Refresh the 10-year daily cache**

```powershell
.\.venv\Scripts\option-strategy.exe refresh
```

Expected: SPY, VIX, DGS3MO, and SPY distributions are cached with metadata;
repeating the command requests only missing dates where supported.

- [ ] **Step 2: Run one bounded historical smoke test**

```powershell
.\.venv\Scripts\option-strategy.exe smoke-test --as-of 2026-05-04
```

Expected: one historical selection, ranking, option exit lookup, and explicit
decision/skip output without future-dated inputs.

- [ ] **Step 3: Run a four-week bounded backtest**

```powershell
.\.venv\Scripts\option-strategy.exe backtest --start 2026-04-01 --end 2026-04-30
```

Expected: reproducible report artifacts with weekly decisions, conservative
ask-to-bid execution, portfolio snapshots, and SPY comparisons.

- [ ] **Step 4: Re-run the bounded backtest cache-only**

Run the same command again while recording provider request counts.

Expected: identical report content and no repeated requests for already cached
historical chains or quotes.

- [ ] **Step 5: Run the complete offline test suite**

```powershell
.\.venv\Scripts\python.exe -m pytest -m "not integration"
```

Expected: PASS.

- [ ] **Step 6: Run the approved initial two-year backtest**

```powershell
.\.venv\Scripts\option-strategy.exe backtest --years 2
```

Expected: a complete report or explicit machine-readable skips for every
unavailable date/contract. Do not change strategy rules in response to results.

- [ ] **Step 7: Write a factual results note**

Create:

```text
reports/backtest/{start}_{end}/analysis.md
```

State whether the baseline produced positive aggregate performance, how it
compared with SPY, major limitations, and observed data-quality issues. Do not
change thresholds or logic without a new user decision.

- [ ] **Step 8: Commit any implementation fixes and final documentation**

```powershell
git status --short
git add src tests README.md pyproject.toml .gitignore .env.example docs/superpowers
git commit -m "fix: validate baseline backtest workflow"
```

Do not commit `.env`, cached provider data, or generated reports.

## Plan Self-Review

- Every approved design requirement maps to a task.
- External data is normalized and cached before modelling.
- Historical rates and distributions use only information dated on or before
  each evaluation date.
- Current and historical selectors share the same filters and scoring rules.
- The full two-year run is gated behind offline tests, provider smoke tests,
  and a bounded backtest.
- No task changes user-owned strategy rules or introduces unapproved thresholds.
