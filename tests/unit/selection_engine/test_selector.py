from datetime import date, datetime, timezone

import pytest

from option_strategy.config import Settings
from option_strategy.domain import CandidateMetrics, HistoricalOutcome, OptionQuote
from option_strategy.selection_engine.market_context import MarketContext
from option_strategy.selection_engine.option_math import black_scholes_call
from option_strategy.selection_engine.selector import (
    calculate_metrics,
    prepare_candidate,
    select_candidate,
    simulate_candidate,
)


def _quote(**overrides) -> OptionQuote:
    values = {
        "option_symbol": "SPY260731C00700000",
        "quote_date": date(2026, 6, 14),
        "updated_at": datetime(2026, 6, 12, 20, tzinfo=timezone.utc),
        "underlying_price": 100.0,
        "strike": 100.0,
        "expiration": date(2026, 8, 13),
        "dte": 60,
        "bid": 9.5,
        "ask": 10.0,
        "midpoint": 9.75,
        "open_interest": 100,
        "volume": 1,
        "implied_volatility": 0.25,
        "delta": 0.50,
    }
    values.update(overrides)
    return OptionQuote(**values)


def _settings(**overrides) -> Settings:
    return Settings(marketdata_token="test", **overrides)


def test_approved_filter_boundaries_pass() -> None:
    settings = _settings()
    for quote in (
        _quote(dte=45, delta=0.20),
        _quote(dte=90, delta=0.80),
        _quote(open_interest=100),
        _quote(bid=9.0, ask=10.0, midpoint=10.0),
    ):
        result = prepare_candidate(quote, settings, None)
        assert result.candidate is not None


@pytest.mark.parametrize(
    ("quote", "reason"),
    [
        (_quote(dte=44), "dte"),
        (_quote(dte=91), "dte"),
        (_quote(delta=0.19), "delta"),
        (_quote(delta=0.81), "delta"),
        (_quote(open_interest=99), "open_interest"),
        (_quote(bid=8.9, ask=10.0, midpoint=10.0), "relative_spread"),
        (_quote(ask=0.0), "ask"),
    ],
)
def test_rejects_contracts_outside_approved_filters(
    quote: OptionQuote, reason: str
) -> None:
    assert prepare_candidate(quote, _settings(), None).reason == reason


def test_historical_candidate_derives_iv_and_delta() -> None:
    context = MarketContext(date(2026, 6, 14), 100.0, 0.04, 0.01)
    midpoint = black_scholes_call(100, 100, 60 / 365, 0.04, 0.01, 0.30)
    result = prepare_candidate(
        _quote(
            bid=midpoint - 0.01,
            ask=midpoint + 0.01,
            midpoint=midpoint,
            implied_volatility=None,
            delta=None,
        ),
        _settings(),
        context,
    )
    assert result.candidate is not None
    assert result.candidate.implied_volatility == pytest.approx(0.30, abs=1e-6)
    assert 0.20 <= result.candidate.delta <= 0.80


def test_historical_candidate_rejects_unsolvable_iv() -> None:
    context = MarketContext(date(2026, 6, 14), 100.0, 0.04, 0.01)
    result = prepare_candidate(
        _quote(
            strike=50.0,
            bid=0.0145,
            ask=0.0155,
            midpoint=0.015,
            implied_volatility=None,
            delta=None,
        ),
        _settings(),
        context,
    )
    assert result.reason == "unsolvable_iv"


def test_metrics_use_ask_and_average_downside_over_all_outcomes() -> None:
    metrics = calculate_metrics("A", [0.20, -0.10, -0.30], downside_floor=0.01)
    assert metrics.expected_return == pytest.approx(-0.20 / 3)
    assert metrics.expected_downside == pytest.approx(0.40 / 3)
    assert metrics.average_loss_when_losing == pytest.approx(0.20)


def test_metrics_accept_numpy_arrays_from_vectorized_simulation() -> None:
    import numpy as np

    metrics = calculate_metrics("A", np.asarray([0.20, -0.10]), downside_floor=0.01)

    assert metrics.expected_return == pytest.approx(0.05)


def test_score_uses_floor_and_flags_zero_observed_downside() -> None:
    metrics = calculate_metrics("A", [0.05, 0.10], downside_floor=0.01)
    assert metrics.adjusted_downside == 0.01
    assert metrics.risk_adjusted_score == pytest.approx(7.5)
    assert metrics.zero_observed_downside


def test_simulation_uses_ask_as_entry_cost() -> None:
    quote = _quote(ask=10.0, implied_volatility=0.25)
    context = MarketContext(date(2026, 6, 14), 100.0, 0.04, 0.01)
    outcome = HistoricalOutcome(date(2025, 1, 1), date(2025, 2, 1), 0.0, 0.0)
    result = simulate_candidate(
        quote, context, [outcome], exit_session=date(2026, 7, 13), downside_floor=0.01
    )
    expected_exit = black_scholes_call(
        100.0, 100.0, 31 / 365, 0.04, 0.01, 0.25
    )
    assert result.expected_return == pytest.approx((expected_exit - 10.0) / 10.0)


def test_simulation_uses_vectorized_pricing_path(monkeypatch) -> None:
    def scalar_call_should_not_run(*args, **kwargs):
        raise AssertionError("simulate_candidate should not price outcomes one-by-one")

    monkeypatch.setattr(
        "option_strategy.selection_engine.selector.black_scholes_call",
        scalar_call_should_not_run,
    )
    quote = _quote(ask=10.0, implied_volatility=0.25)
    context = MarketContext(date(2026, 6, 14), 100.0, 0.04, 0.01)

    result = simulate_candidate(
        quote,
        context,
        [HistoricalOutcome(date(2025, 1, 1), date(2025, 2, 1), 0.0, 0.0)],
        exit_session=date(2026, 7, 13),
        downside_floor=0.01,
    )

    assert result.option_symbol == quote.option_symbol


def _metrics(symbol: str, expected: float, score: float, spread: float) -> tuple:
    return (
        CandidateMetrics(
            symbol,
            expected,
            0.1,
            0.1,
            0.5,
            0.2,
            score,
        ),
        spread,
    )


def test_no_trade_when_all_expected_returns_are_non_positive() -> None:
    decision = select_candidate(date(2026, 6, 14), [_metrics("A", -0.01, -0.1, 0.02)])
    assert decision.selected_option_symbol is None
    assert decision.reason == "no_positive_expected_return"


def test_score_tie_selects_higher_expected_return_before_narrower_spread() -> None:
    decision = select_candidate(
        date(2026, 6, 14),
        [
            _metrics("A", 0.10, 1.0, 0.01),
            _metrics("B", 0.20, 1.0, 0.05),
        ],
    )
    assert decision.selected_option_symbol == "B"
