from datetime import date

import pandas as pd

from option_strategy.domain import HistoricalOutcome


class InsufficientHistory(ValueError):
    """Raised when no complete historical holding-period outcomes exist."""


def build_historical_outcomes(
    spy: pd.DataFrame,
    vix: pd.DataFrame,
    evaluation_date: date,
    lookback_years: int,
    holding_days: int,
) -> list[HistoricalOutcome]:
    aligned = spy[["session", "close"]].merge(
        vix[["session", "close"]],
        on="session",
        how="inner",
        suffixes=("_spy", "_vix"),
    )
    aligned = aligned.sort_values("session").reset_index(drop=True)
    earliest = evaluation_date.replace(year=evaluation_date.year - lookback_years)
    outcomes: list[HistoricalOutcome] = []
    for start_index in range(0, max(0, len(aligned) - holding_days)):
        end_index = start_index + holding_days
        start = aligned.iloc[start_index]
        end = aligned.iloc[end_index]
        if start["session"] < earliest or end["session"] > evaluation_date:
            continue
        outcomes.append(
            HistoricalOutcome(
                start_date=start["session"],
                end_date=end["session"],
                spy_return=float(end["close_spy"] / start["close_spy"] - 1),
                vix_change=float(end["close_vix"] / start["close_vix"] - 1),
            )
        )
    if not outcomes:
        raise InsufficientHistory(
            f"no complete {holding_days}-session outcomes before {evaluation_date}"
        )
    return outcomes
