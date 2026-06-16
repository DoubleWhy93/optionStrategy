from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd


class MissingMarketContext(ValueError):
    """Raised when an evaluation date lacks required historical inputs."""


@dataclass(frozen=True)
class MarketContext:
    evaluation_date: date
    spot: float
    risk_free_rate: float
    dividend_yield: float


def risk_free_rate_on(evaluation_date: date, rates: pd.DataFrame) -> float:
    eligible = rates[rates["session"] <= evaluation_date]
    if eligible.empty:
        raise MissingMarketContext(f"risk-free rate missing on or before {evaluation_date}")
    latest = eligible.sort_values("session").iloc[-1]
    return float(latest["rate"])


def trailing_dividend_yield(
    evaluation_date: date, spot: float, distributions: pd.DataFrame
) -> float:
    if spot <= 0:
        raise MissingMarketContext("SPY close must be positive")
    start = evaluation_date - timedelta(days=365)
    eligible = distributions[
        (distributions["ex_date"] >= start)
        & (distributions["ex_date"] <= evaluation_date)
    ]
    if eligible.empty:
        raise MissingMarketContext(
            f"SPY distributions missing for trailing year ending {evaluation_date}"
        )
    return float(eligible["amount"].sum()) / spot


def build_market_context(
    evaluation_date: date,
    spy: pd.DataFrame,
    rates: pd.DataFrame,
    distributions: pd.DataFrame,
) -> MarketContext:
    matching_spy = spy[spy["session"] == evaluation_date]
    if matching_spy.empty:
        raise MissingMarketContext(f"SPY close missing for {evaluation_date}")
    spot = float(matching_spy.iloc[-1]["close"])
    return MarketContext(
        evaluation_date=evaluation_date,
        spot=spot,
        risk_free_rate=risk_free_rate_on(evaluation_date, rates),
        dividend_yield=trailing_dividend_yield(
            evaluation_date, spot, distributions
        ),
    )
