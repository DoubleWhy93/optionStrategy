from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from option_strategy.domain import (
    ClosedTrade,
    OptionQuote,
    PortfolioSnapshot,
    Position,
    SelectionDecision,
)
from option_strategy.portfolio import MissingMark, Portfolio


SelectionLoader = Callable[[date, date], "BacktestSelection"]
QuoteLoader = Callable[[str, date], OptionQuote | None]


@dataclass(frozen=True)
class BacktestSelection:
    decision: SelectionDecision
    selected_quote: OptionQuote | None


@dataclass
class BacktestResult:
    decisions: list[SelectionDecision] = field(default_factory=list)
    rankings: list[dict] = field(default_factory=list)
    trades: list[ClosedTrade] = field(default_factory=list)
    snapshots: list[PortfolioSnapshot] = field(default_factory=list)
    benchmarks: list[dict] = field(default_factory=list)
    skips: list[dict] = field(default_factory=list)
    peak_concurrent_positions: int = 0


def first_trading_days_by_week(sessions: list[date]) -> list[date]:
    first_by_week: dict[tuple[int, int], date] = {}
    for session in sorted(sessions):
        iso = session.isocalendar()
        first_by_week.setdefault((iso.year, iso.week), session)
    return list(first_by_week.values())


class BacktestRunner:
    def __init__(
        self,
        spy: pd.DataFrame,
        selection_loader: SelectionLoader,
        quote_loader: QuoteLoader,
        starting_cash: float = 100_000,
        risk_fraction: float = 0.02,
        holding_days: int = 21,
    ) -> None:
        ordered = spy[["session", "close"]].sort_values("session").reset_index(drop=True)
        self.spy = ordered
        self.selection_loader = selection_loader
        self.quote_loader = quote_loader
        self.starting_cash = starting_cash
        self.risk_fraction = risk_fraction
        self.holding_days = holding_days

    def run(self, start: date, end: date) -> BacktestResult:
        result = BacktestResult()
        portfolio = Portfolio(self.starting_cash, self.risk_fraction)
        sessions = self.spy["session"].tolist()
        close_by_session = dict(zip(self.spy["session"], self.spy["close"], strict=True))
        index_by_session = {session: index for index, session in enumerate(sessions)}
        selection_dates = set(
            first_trading_days_by_week(
                [session for session in sessions if start <= session <= end]
            )
        )
        exit_by_entry: dict[date, date] = {}
        for entry in selection_dates:
            exit_index = index_by_session[entry] + self.holding_days
            if exit_index >= len(sessions):
                result.skips.append(
                    {"session": entry, "reason": "missing_exit_session"}
                )
            else:
                exit_by_entry[entry] = sessions[exit_index]
        process_end = max(exit_by_entry.values(), default=end)

        for session in (value for value in sessions if start <= value <= process_end):
            self._process_exits(
                session, portfolio, result, close_by_session
            )
            if session in selection_dates and session in exit_by_entry:
                self._process_entry(
                    session,
                    exit_by_entry[session],
                    portfolio,
                    result,
                    close_by_session,
                )
            result.peak_concurrent_positions = max(
                result.peak_concurrent_positions, len(portfolio.open_positions)
            )
            marks: dict[str, float] = {}
            for position in portfolio.open_positions:
                quote = self.quote_loader(position.option_symbol, session)
                if quote is not None:
                    marks[position.option_symbol] = quote.bid
            try:
                result.snapshots.append(portfolio.snapshot(session, marks))
            except MissingMark as error:
                result.skips.append(
                    {"session": session, "reason": "missing_mark", "detail": str(error)}
                )
        result.trades = list(portfolio.closed_trades)
        return result

    def _process_exits(
        self,
        session: date,
        portfolio: Portfolio,
        result: BacktestResult,
        close_by_session: dict[date, float],
    ) -> None:
        for position in list(portfolio.open_positions):
            if position.exit_date != session:
                continue
            quote = self.quote_loader(position.option_symbol, session)
            if quote is None:
                result.skips.append(
                    {
                        "session": session,
                        "option_symbol": position.option_symbol,
                        "reason": "missing_exit_quote",
                    }
                )
                continue
            action = portfolio.close_position(position, quote.bid, session)
            if action.closed_trade is not None:
                entry_spy = close_by_session[position.entry_date]
                exit_spy = close_by_session[session]
                result.benchmarks.append(
                    {
                        "entry_date": position.entry_date,
                        "exit_date": session,
                        "return_fraction": exit_spy / entry_spy - 1,
                    }
                )

    def _process_entry(
        self,
        session: date,
        exit_session: date,
        portfolio: Portfolio,
        result: BacktestResult,
        close_by_session: dict[date, float],
    ) -> None:
        selection = self.selection_loader(session, exit_session)
        result.decisions.append(selection.decision)
        if selection.decision.selected_option_symbol is None:
            return
        quote = selection.selected_quote
        if quote is None:
            result.skips.append(
                {"session": session, "reason": "missing_selected_quote"}
            )
            return
        contracts = portfolio.size_contracts(quote.ask)
        position = Position(
            option_symbol=quote.option_symbol,
            entry_date=session,
            exit_date=exit_session,
            contracts=contracts,
            entry_ask=quote.ask,
        )
        action = portfolio.open_position(position)
        if not action.succeeded:
            result.skips.append(
                {
                    "session": session,
                    "option_symbol": quote.option_symbol,
                    "reason": action.reason,
                }
            )
