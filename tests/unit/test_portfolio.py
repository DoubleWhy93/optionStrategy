from datetime import date

import pytest

from option_strategy.domain import Position
from option_strategy.portfolio import MissingMark, Portfolio, maximum_drawdown


def _position(symbol: str = "A", contracts: int = 2, ask: float = 10.0) -> Position:
    return Position(
        option_symbol=symbol,
        entry_date=date(2026, 1, 5),
        exit_date=date(2026, 2, 4),
        contracts=contracts,
        entry_ask=ask,
    )


def test_contracts_fit_two_percent_of_current_realized_portfolio_value() -> None:
    portfolio = Portfolio(starting_cash=100_000, risk_fraction=0.02)
    assert portfolio.size_contracts(10.0) == 2


def test_skips_when_one_contract_exceeds_risk_budget() -> None:
    portfolio = Portfolio(starting_cash=100_000, risk_fraction=0.02)
    assert portfolio.size_contracts(20.01) == 0


def test_skips_when_available_cash_is_insufficient() -> None:
    portfolio = Portfolio(starting_cash=3_000, risk_fraction=1.0)
    portfolio.open_position(_position("A", contracts=2, ask=10.0))
    result = portfolio.open_position(_position("B", contracts=2, ask=10.0))
    assert not result.succeeded
    assert result.reason == "insufficient_cash"


def test_open_reduces_cash_and_close_returns_bid_proceeds() -> None:
    portfolio = Portfolio(starting_cash=100_000, risk_fraction=0.02)
    position = _position()
    assert portfolio.open_position(position).succeeded
    assert portfolio.cash == 98_000

    result = portfolio.close_position(position, exit_bid=12.0, exit_date=date(2026, 2, 4))
    assert result.succeeded
    assert portfolio.cash == 100_400
    assert result.closed_trade is not None
    assert result.closed_trade.profit == 400


def test_overlapping_positions_are_supported() -> None:
    portfolio = Portfolio(starting_cash=100_000, risk_fraction=0.02)
    first = _position("A", contracts=1)
    second = _position("B", contracts=1)
    portfolio.open_position(first)
    portfolio.open_position(second)
    assert portfolio.open_positions == [first, second]


def test_unrealized_gains_do_not_increase_entry_risk_budget() -> None:
    portfolio = Portfolio(starting_cash=100_000, risk_fraction=0.02)
    portfolio.open_position(_position(contracts=1, ask=10.0))
    assert portfolio.portfolio_value({"A": 100.0}) == 109_000
    assert portfolio.size_contracts(10.0) == 2


def test_missing_mark_is_not_silently_substituted() -> None:
    portfolio = Portfolio(starting_cash=100_000, risk_fraction=0.02)
    portfolio.open_position(_position())
    with pytest.raises(MissingMark):
        portfolio.snapshot(date(2026, 1, 6), {})


def test_drawdown_uses_daily_marked_portfolio_values() -> None:
    assert maximum_drawdown([100_000, 110_000, 99_000, 105_000]) == pytest.approx(0.10)
