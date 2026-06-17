from datetime import date

import exchange_calendars as xcals
import pandas as pd

from option_strategy.research import eligible_expirations, future_exit_session
from option_strategy.research import ResearchService, run_smoke_test
from option_strategy.config import Settings
from option_strategy.domain import CandidateMetrics, HistoricalOutcome
from option_strategy.selection_engine.market_context import MarketContext


def test_eligible_expirations_use_approved_45_to_90_day_window() -> None:
    evaluation = date(2026, 6, 14)
    expirations = [
        date(2026, 7, 28),
        date(2026, 7, 29),
        date(2026, 9, 12),
        date(2026, 9, 13),
    ]
    assert eligible_expirations(evaluation, expirations) == [
        date(2026, 7, 29),
        date(2026, 9, 12),
    ]


def test_future_exit_is_exactly_21_nyse_sessions_later() -> None:
    evaluation = date(2026, 4, 1)
    exit_session = future_exit_session(evaluation, 21)
    calendar = xcals.get_calendar("XNYS")
    sessions = calendar.sessions_in_range(
        pd.Timestamp(evaluation), pd.Timestamp(exit_session)
    )
    assert len(sessions) == 22


class _NoMarketData:
    def option_quote(self, option_symbol, as_of):  # pragma: no cover
        raise AssertionError("historical quotes must not call MarketData")

    def expirations(self, as_of=None):  # pragma: no cover - should not be called
        raise AssertionError("historical selection must not call MarketData expirations")

    def call_chain(self, expiration, as_of=None):  # pragma: no cover
        raise AssertionError("historical selection must not call MarketData chains")


class _KaggleStub:
    def call_chain(self, as_of):
        return pd.DataFrame(
            {
                "option_symbol": ["A", "B"],
                "quote_date": [as_of, as_of],
                "expiration": [date(2024, 3, 15), date(2024, 4, 19)],
                "dte": [73, 108],
                "strike": [500.0, 500.0],
                "bid": [10.0, 10.0],
                "ask": [10.2, 10.2],
                "midpoint": [10.1, 10.1],
                "volume": [50, 50],
                "open_interest": [200, 200],
                "implied_volatility": [0.2, 0.2],
                "delta": [0.5, 0.5],
            }
        )

    def option_quote(self, option_symbol, as_of):
        return None


def test_historical_chain_uses_kaggle_store_not_marketdata(tmp_path) -> None:
    service = ResearchService(
        settings=Settings(marketdata_token="test", cache_dir=tmp_path),
        marketdata=_NoMarketData(),
        kaggle_options=_KaggleStub(),
    )

    expirations = service._expirations(date(2024, 1, 2), date(2024, 1, 2))
    chain = service._chain(date(2024, 3, 15), date(2024, 1, 2), date(2024, 1, 2))

    assert expirations == [date(2024, 3, 15), date(2024, 4, 19)]
    assert chain["option_symbol"].tolist() == ["A"]


def test_missing_historical_kaggle_quote_does_not_fall_back_to_marketdata(
    tmp_path,
) -> None:
    service = ResearchService(
        settings=Settings(marketdata_token="test", cache_dir=tmp_path),
        marketdata=_NoMarketData(),
        kaggle_options=_KaggleStub(),
    )

    assert service.option_quote("MISSING", date(2024, 1, 2)) is None


def test_historical_smoke_test_refreshes_standard_cache(monkeypatch) -> None:
    refresh_calls = []

    class _Cache:
        def read(self, key):
            return pd.DataFrame({"session": [date(2024, 1, 2)]}), {}

    class _Service:
        cache = _Cache()

        def refresh(self, through=None):
            refresh_calls.append(through)

    monkeypatch.setattr("option_strategy.research.ResearchService", _Service)
    monkeypatch.setattr(
        "option_strategy.research._run_backtest",
        lambda service, start, end: (start, end),
    )

    result = run_smoke_test(date(2024, 1, 2))

    assert refresh_calls == [None]
    assert result == (date(2024, 1, 2), date(2024, 1, 2))


def test_historical_selection_loads_kaggle_chain_once_per_date(
    monkeypatch, tmp_path
) -> None:
    class _Cache:
        def read(self, key):
            return pd.DataFrame(), {}

    class _CountingKaggle:
        calls = 0

        def call_chain(self, as_of):
            self.calls += 1
            return pd.DataFrame(
                {
                    "option_symbol": ["A", "B"],
                    "quote_date": [as_of, as_of],
                    "expiration": [date(2024, 2, 16), date(2024, 3, 15)],
                    "dte": [45, 73],
                    "strike": [491.0, 500.0],
                    "bid": [1.95, 10.0],
                    "ask": [1.96, 10.2],
                    "midpoint": [1.955, 10.1],
                    "volume": [792, 50],
                    "open_interest": [3883, 200],
                    "implied_volatility": [0.10565, 0.2],
                    "delta": [0.20297, 0.5],
                }
            )

        def option_quote(self, option_symbol, as_of):
            return None

    monkeypatch.setattr(
        "option_strategy.research.build_market_context",
        lambda *args: MarketContext(date(2024, 1, 2), 472.65, 0.05, 0.015),
    )
    monkeypatch.setattr(
        "option_strategy.research.build_historical_outcomes",
        lambda *args: [HistoricalOutcome(date(2023, 1, 3), date(2023, 2, 2), 0.01, 0.1)],
    )
    monkeypatch.setattr(
        "option_strategy.research.simulate_candidate",
        lambda candidate, *args: CandidateMetrics(
            candidate.option_symbol,
            expected_return=0.1,
            expected_downside=0.05,
            adjusted_downside=0.05,
            probability_of_profit=1.0,
            average_loss_when_losing=0.0,
            risk_adjusted_score=2.0,
            return_percentiles={"50": 0.1},
            zero_observed_downside=False,
        ),
    )

    kaggle = _CountingKaggle()
    service = ResearchService(
        settings=Settings(marketdata_token="test", cache_dir=tmp_path),
        marketdata=_NoMarketData(),
        kaggle_options=kaggle,
    )
    service.cache = _Cache()

    service.selection_for_date(date(2024, 1, 2))

    assert kaggle.calls == 1
