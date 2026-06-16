from datetime import date, timedelta

import pandas as pd
import pytest

from option_strategy.selection_engine.forecast import (
    InsufficientHistory,
    build_historical_outcomes,
)


def _series(start: date, count: int, multiplier: float) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "session": [start + timedelta(days=index) for index in range(count)],
            "close": [multiplier * (index + 1) for index in range(count)],
        }
    )


def test_builds_exact_21_trading_session_spy_vix_pairs() -> None:
    spy = _series(date(2026, 1, 1), 23, 10.0)
    vix = _series(date(2026, 1, 1), 23, 2.0)

    outcomes = build_historical_outcomes(
        spy,
        vix,
        evaluation_date=date(2026, 1, 23),
        lookback_years=5,
        holding_days=21,
    )

    assert outcomes[0].start_date == date(2026, 1, 1)
    assert outcomes[0].end_date == date(2026, 1, 22)
    assert outcomes[0].spy_return == pytest.approx(22 / 1 - 1)
    assert outcomes[0].vix_change == pytest.approx(22 / 1 - 1)


def test_never_uses_pair_ending_after_evaluation_date() -> None:
    spy = _series(date(2026, 1, 1), 30, 10.0)
    vix = _series(date(2026, 1, 1), 30, 2.0)

    outcomes = build_historical_outcomes(
        spy,
        vix,
        evaluation_date=date(2026, 1, 25),
        lookback_years=5,
        holding_days=21,
    )

    assert max(outcome.end_date for outcome in outcomes) <= date(2026, 1, 25)


def test_inner_joins_spy_and_vix_sessions() -> None:
    spy = _series(date(2026, 1, 1), 23, 10.0)
    vix = _series(date(2026, 1, 1), 23, 2.0).drop(index=[5]).reset_index(drop=True)

    outcomes = build_historical_outcomes(
        spy,
        vix,
        evaluation_date=date(2026, 1, 23),
        lookback_years=5,
        holding_days=21,
    )

    assert outcomes[0].end_date == date(2026, 1, 23)


def test_raises_when_no_complete_pair_exists() -> None:
    spy = _series(date(2026, 1, 1), 10, 10.0)
    vix = _series(date(2026, 1, 1), 10, 2.0)

    with pytest.raises(InsufficientHistory):
        build_historical_outcomes(
            spy,
            vix,
            evaluation_date=date(2026, 1, 10),
            lookback_years=5,
            holding_days=21,
        )
