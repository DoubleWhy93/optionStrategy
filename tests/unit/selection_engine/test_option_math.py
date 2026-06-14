import pytest

from option_strategy.selection_engine.option_math import (
    black_scholes_call,
    call_delta,
    implied_volatility_call,
)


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


@pytest.mark.parametrize(
    ("spot", "strike", "years", "volatility"),
    [(0, 100, 1.0, 0.2), (100, 0, 1.0, 0.2), (100, 100, 0, 0.2), (100, 100, 1.0, 0)],
)
def test_black_scholes_rejects_non_positive_core_inputs(
    spot: float, strike: float, years: float, volatility: float
) -> None:
    with pytest.raises(ValueError):
        black_scholes_call(spot, strike, years, 0.05, 0.0, volatility)
