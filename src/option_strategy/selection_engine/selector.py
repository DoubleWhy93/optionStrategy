from dataclasses import dataclass, replace
from datetime import date

import numpy as np

from option_strategy.config import Settings
from option_strategy.domain import (
    CandidateMetrics,
    HistoricalOutcome,
    OptionQuote,
    SelectionDecision,
)
from option_strategy.selection_engine.market_context import MarketContext
from option_strategy.selection_engine.option_math import (
    black_scholes_call,
    call_delta,
    implied_volatility_call,
)


@dataclass(frozen=True)
class CandidatePreparation:
    candidate: OptionQuote | None
    reason: str | None = None


def prepare_candidate(
    quote: OptionQuote,
    settings: Settings,
    context: MarketContext | None,
) -> CandidatePreparation:
    if quote.ask <= 0:
        return CandidatePreparation(None, "ask")
    if not settings.min_dte <= quote.dte <= settings.max_dte:
        return CandidatePreparation(None, "dte")
    if quote.open_interest is None or quote.open_interest < settings.min_open_interest:
        return CandidatePreparation(None, "open_interest")
    if quote.midpoint <= 0:
        return CandidatePreparation(None, "midpoint")
    relative_spread = (quote.ask - quote.bid) / quote.midpoint
    if relative_spread > settings.max_relative_spread:
        return CandidatePreparation(None, "relative_spread")

    candidate = quote
    if candidate.implied_volatility is None or candidate.delta is None:
        if context is None:
            return CandidatePreparation(None, "missing_greeks")
        years = candidate.dte / 365.0
        implied_volatility = implied_volatility_call(
            candidate.midpoint,
            context.spot,
            candidate.strike,
            years,
            context.risk_free_rate,
            context.dividend_yield,
        )
        if implied_volatility is None:
            return CandidatePreparation(None, "unsolvable_iv")
        delta = call_delta(
            context.spot,
            candidate.strike,
            years,
            context.risk_free_rate,
            context.dividend_yield,
            implied_volatility,
        )
        candidate = replace(
            candidate, implied_volatility=implied_volatility, delta=delta
        )

    assert candidate.delta is not None
    if not settings.min_delta <= candidate.delta <= settings.max_delta:
        return CandidatePreparation(None, "delta")
    return CandidatePreparation(candidate)


def calculate_metrics(
    option_symbol: str, simulated_returns: list[float], downside_floor: float
) -> CandidateMetrics:
    if not simulated_returns:
        raise ValueError("at least one simulated return is required")
    values = np.asarray(simulated_returns, dtype=float)
    losses = np.maximum(-values, 0.0)
    losing_values = values[values < 0]
    expected_return = float(values.mean())
    expected_downside = float(losses.mean())
    adjusted_downside = max(expected_downside, downside_floor)
    percentiles = {
        str(percentile): float(np.percentile(values, percentile))
        for percentile in (1, 5, 10, 50, 90)
    }
    return CandidateMetrics(
        option_symbol=option_symbol,
        expected_return=expected_return,
        expected_downside=expected_downside,
        adjusted_downside=adjusted_downside,
        probability_of_profit=float((values > 0).mean()),
        average_loss_when_losing=(
            float(-losing_values.mean()) if losing_values.size else 0.0
        ),
        risk_adjusted_score=expected_return / adjusted_downside,
        return_percentiles=percentiles,
        zero_observed_downside=expected_downside == 0.0,
    )


def simulate_candidate(
    candidate: OptionQuote,
    context: MarketContext,
    outcomes: list[HistoricalOutcome],
    exit_session: date,
    downside_floor: float,
) -> CandidateMetrics:
    if candidate.implied_volatility is None:
        raise ValueError("candidate implied volatility is required")
    remaining_years = (candidate.expiration - exit_session).days / 365.0
    if remaining_years <= 0:
        raise ValueError("candidate expires on or before the exit session")

    simulated_returns: list[float] = []
    for outcome in outcomes:
        simulated_spot = context.spot * (1 + outcome.spy_return)
        simulated_iv = candidate.implied_volatility * (1 + outcome.vix_change)
        if simulated_spot <= 0 or simulated_iv <= 0:
            continue
        exit_value = black_scholes_call(
            simulated_spot,
            candidate.strike,
            remaining_years,
            context.risk_free_rate,
            context.dividend_yield,
            simulated_iv,
        )
        simulated_returns.append((exit_value - candidate.ask) / candidate.ask)
    return calculate_metrics(
        candidate.option_symbol, simulated_returns, downside_floor
    )


def select_candidate(
    evaluation_date: date,
    ranked_inputs: list[tuple[CandidateMetrics, float]],
) -> SelectionDecision:
    positive = [
        (metrics, relative_spread)
        for metrics, relative_spread in ranked_inputs
        if metrics.expected_return > 0
    ]
    if not positive:
        return SelectionDecision(
            evaluation_date=evaluation_date,
            selected_option_symbol=None,
            reason="no_positive_expected_return",
        )
    metrics, _ = sorted(
        positive,
        key=lambda item: (
            -item[0].risk_adjusted_score,
            -item[0].expected_return,
            item[1],
            item[0].option_symbol,
        ),
    )[0]
    return SelectionDecision(
        evaluation_date=evaluation_date,
        selected_option_symbol=metrics.option_symbol,
        reason="selected",
        metrics=metrics,
    )
