from datetime import date

import pandas as pd
import pytest

from option_strategy.selection_engine.market_context import (
    MissingMarketContext,
    build_market_context,
    risk_free_rate_on,
    trailing_dividend_yield,
)


def test_rate_uses_latest_observation_on_or_before_evaluation_date() -> None:
    rates = pd.DataFrame(
        {
            "session": [date(2026, 6, 11), date(2026, 6, 15)],
            "rate": [0.0378, 0.0380],
        }
    )

    assert risk_free_rate_on(date(2026, 6, 14), rates) == 0.0378


def test_dividend_yield_uses_only_prior_365_days() -> None:
    distributions = pd.DataFrame(
        {
            "ex_date": [
                date(2025, 6, 13),
                date(2025, 6, 15),
                date(2026, 3, 20),
                date(2026, 6, 15),
            ],
            "amount": [2.0, 2.0, 2.0, 2.0],
        }
    )

    assert trailing_dividend_yield(
        date(2026, 6, 14), 100.0, distributions
    ) == pytest.approx(0.04)


def test_market_context_requires_evaluation_date_spy_close() -> None:
    spy = pd.DataFrame(
        {"session": [date(2026, 6, 13)], "close": [100.0]}
    )
    rates = pd.DataFrame(
        {"session": [date(2026, 6, 11)], "rate": [0.0378]}
    )
    distributions = pd.DataFrame(
        {"ex_date": [date(2026, 3, 20)], "amount": [2.0]}
    )

    with pytest.raises(MissingMarketContext, match="SPY close"):
        build_market_context(date(2026, 6, 14), spy, rates, distributions)


def test_market_context_rejects_missing_rate() -> None:
    spy = pd.DataFrame(
        {"session": [date(2026, 6, 14)], "close": [100.0]}
    )
    rates = pd.DataFrame(columns=["session", "rate"])
    distributions = pd.DataFrame(
        {"ex_date": [date(2026, 3, 20)], "amount": [2.0]}
    )

    with pytest.raises(MissingMarketContext, match="risk-free rate"):
        build_market_context(date(2026, 6, 14), spy, rates, distributions)
