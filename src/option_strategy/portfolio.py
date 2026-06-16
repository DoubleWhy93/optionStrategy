from dataclasses import dataclass
from datetime import date
from math import floor

from option_strategy.domain import ClosedTrade, PortfolioSnapshot, Position


class MissingMark(ValueError):
    """Raised when an open position has no executable valuation mark."""


@dataclass(frozen=True)
class PortfolioAction:
    succeeded: bool
    reason: str
    closed_trade: ClosedTrade | None = None


class Portfolio:
    def __init__(self, starting_cash: float, risk_fraction: float) -> None:
        if starting_cash <= 0 or not 0 < risk_fraction <= 1:
            raise ValueError("starting cash and risk fraction must be positive")
        self.cash = float(starting_cash)
        self.risk_fraction = risk_fraction
        self.open_positions: list[Position] = []
        self.closed_trades: list[ClosedTrade] = []

    @property
    def realized_portfolio_value(self) -> float:
        open_cost_basis = sum(
            position.entry_ask * 100 * position.contracts
            for position in self.open_positions
        )
        return self.cash + open_cost_basis

    def portfolio_value(self, marks: dict[str, float]) -> float:
        return self.cash + sum(
            self._mark(position, marks) * 100 * position.contracts
            for position in self.open_positions
        )

    def size_contracts(self, entry_ask: float) -> int:
        if entry_ask <= 0:
            return 0
        risk_budget = self.realized_portfolio_value * self.risk_fraction
        return floor(risk_budget / (entry_ask * 100))

    def open_position(self, position: Position) -> PortfolioAction:
        cost = position.entry_ask * 100 * position.contracts
        if position.contracts < 1:
            return PortfolioAction(False, "risk_budget")
        if cost > self.realized_portfolio_value * self.risk_fraction:
            return PortfolioAction(False, "risk_budget")
        if cost > self.cash:
            return PortfolioAction(False, "insufficient_cash")
        self.cash -= cost
        self.open_positions.append(position)
        return PortfolioAction(True, "opened")

    def close_position(
        self, position: Position, exit_bid: float, exit_date: date
    ) -> PortfolioAction:
        if position not in self.open_positions:
            return PortfolioAction(False, "position_not_open")
        if exit_bid < 0:
            return PortfolioAction(False, "invalid_exit_bid")
        proceeds = exit_bid * 100 * position.contracts
        cost = position.entry_ask * 100 * position.contracts
        closed = ClosedTrade(
            position=position,
            exit_bid=exit_bid,
            proceeds=proceeds,
            profit=proceeds - cost,
            return_fraction=(proceeds - cost) / cost,
        )
        self.open_positions.remove(position)
        self.closed_trades.append(closed)
        self.cash += proceeds
        return PortfolioAction(True, f"closed:{exit_date.isoformat()}", closed)

    def snapshot(
        self, session: date, marks: dict[str, float]
    ) -> PortfolioSnapshot:
        open_value = sum(
            self._mark(position, marks) * 100 * position.contracts
            for position in self.open_positions
        )
        return PortfolioSnapshot(
            session=session,
            cash=self.cash,
            open_position_value=open_value,
            portfolio_value=self.cash + open_value,
        )

    @staticmethod
    def _mark(position: Position, marks: dict[str, float]) -> float:
        if position.option_symbol not in marks:
            raise MissingMark(f"missing mark for {position.option_symbol}")
        return marks[position.option_symbol]


def maximum_drawdown(values: list[float]) -> float:
    if not values:
        return 0.0
    peak = values[0]
    maximum = 0.0
    for value in values:
        peak = max(peak, value)
        if peak > 0:
            maximum = max(maximum, (peak - value) / peak)
    return maximum
