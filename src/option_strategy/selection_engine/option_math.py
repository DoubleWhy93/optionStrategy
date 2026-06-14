from math import exp, log, sqrt

from scipy.optimize import brentq
from scipy.stats import norm


def _validate_inputs(spot: float, strike: float, years: float, volatility: float) -> None:
    if min(spot, strike, years, volatility) <= 0:
        raise ValueError("spot, strike, years, and volatility must be positive")


def _d1(
    spot: float,
    strike: float,
    years: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
) -> float:
    _validate_inputs(spot, strike, years, volatility)
    numerator = log(spot / strike) + (
        rate - dividend_yield + 0.5 * volatility**2
    ) * years
    return numerator / (volatility * sqrt(years))


def black_scholes_call(
    spot: float,
    strike: float,
    years: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
) -> float:
    d1 = _d1(spot, strike, years, rate, dividend_yield, volatility)
    d2 = d1 - volatility * sqrt(years)
    return spot * exp(-dividend_yield * years) * norm.cdf(d1) - strike * exp(
        -rate * years
    ) * norm.cdf(d2)


def call_delta(
    spot: float,
    strike: float,
    years: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
) -> float:
    d1 = _d1(spot, strike, years, rate, dividend_yield, volatility)
    return exp(-dividend_yield * years) * norm.cdf(d1)


def implied_volatility_call(
    price: float,
    spot: float,
    strike: float,
    years: float,
    rate: float,
    dividend_yield: float,
) -> float | None:
    if min(price, spot, strike, years) <= 0:
        return None

    discounted_spot = spot * exp(-dividend_yield * years)
    intrinsic_floor = max(
        0.0, discounted_spot - strike * exp(-rate * years)
    )
    if price <= intrinsic_floor or price >= discounted_spot:
        return None

    def objective(volatility: float) -> float:
        return (
            black_scholes_call(
                spot, strike, years, rate, dividend_yield, volatility
            )
            - price
        )

    try:
        return float(brentq(objective, 1e-6, 5.0, maxiter=200))
    except ValueError:
        return None
