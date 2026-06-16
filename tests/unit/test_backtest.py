from datetime import date, datetime, timedelta, timezone

import pandas as pd

from option_strategy.backtest import (
    BacktestRunner,
    BacktestSelection,
    first_trading_days_by_week,
)
from option_strategy.domain import OptionQuote, SelectionDecision


def _sessions(start: date, count: int) -> pd.DataFrame:
    sessions: list[date] = []
    current = start
    while len(sessions) < count:
        if current.weekday() < 5:
            sessions.append(current)
        current += timedelta(days=1)
    return pd.DataFrame(
        {"session": sessions, "close": [100.0 + index for index in range(count)]}
    )


def _quote(symbol: str, quote_date: date, bid: float, ask: float) -> OptionQuote:
    return OptionQuote(
        option_symbol=symbol,
        quote_date=quote_date,
        updated_at=datetime.combine(
            quote_date, datetime.min.time(), tzinfo=timezone.utc
        ),
        underlying_price=100.0,
        strike=100.0,
        expiration=quote_date + timedelta(days=60),
        dte=60,
        bid=bid,
        ask=ask,
        midpoint=(bid + ask) / 2,
        open_interest=100,
        volume=1,
        implied_volatility=0.2,
        delta=0.5,
    )


def test_first_trading_day_handles_holiday_shortened_week() -> None:
    sessions = [
        date(2026, 1, 2),
        date(2026, 1, 6),
        date(2026, 1, 7),
        date(2026, 1, 12),
    ]
    assert first_trading_days_by_week(sessions) == [
        date(2026, 1, 2),
        date(2026, 1, 6),
        date(2026, 1, 12),
    ]


def test_backtest_enters_at_ask_exits_at_bid_and_tracks_spy_benchmark() -> None:
    spy = _sessions(date(2026, 1, 5), 30)
    entry = spy.iloc[0]["session"]
    exit_session = spy.iloc[21]["session"]

    def selection_loader(session: date, expected_exit: date) -> BacktestSelection:
        assert session == entry
        assert expected_exit == exit_session
        quote = _quote("A", session, bid=9.0, ask=10.0)
        return BacktestSelection(
            SelectionDecision(session, "A", "selected"), quote
        )

    def quote_loader(symbol: str, session: date) -> OptionQuote | None:
        return _quote(symbol, session, bid=12.0, ask=13.0)

    result = BacktestRunner(spy, selection_loader, quote_loader).run(entry, entry)

    assert len(result.trades) == 1
    assert result.trades[0].return_fraction == 0.20
    assert result.benchmarks[0]["return_fraction"] == (
        spy.iloc[21]["close"] / spy.iloc[0]["close"] - 1
    )


def test_no_trade_decision_does_not_open_position() -> None:
    spy = _sessions(date(2026, 1, 5), 30)
    entry = spy.iloc[0]["session"]

    def selection_loader(session: date, expected_exit: date) -> BacktestSelection:
        return BacktestSelection(
            SelectionDecision(session, None, "no_positive_expected_return"), None
        )

    result = BacktestRunner(spy, selection_loader, lambda symbol, session: None).run(
        entry, entry
    )

    assert result.trades == []
    assert result.decisions[0].selected_option_symbol is None


def test_missing_exit_quote_is_recorded_without_fabricated_trade() -> None:
    spy = _sessions(date(2026, 1, 5), 30)
    entry = spy.iloc[0]["session"]

    def selection_loader(session: date, expected_exit: date) -> BacktestSelection:
        quote = _quote("A", session, bid=9.0, ask=10.0)
        return BacktestSelection(SelectionDecision(session, "A", "selected"), quote)

    result = BacktestRunner(spy, selection_loader, lambda symbol, session: None).run(
        entry, entry
    )

    assert result.trades == []
    assert any(skip["reason"] == "missing_exit_quote" for skip in result.skips)


def test_weekly_positions_can_overlap() -> None:
    spy = _sessions(date(2026, 1, 5), 40)
    start = spy.iloc[0]["session"]
    end = spy.iloc[5]["session"]

    def selection_loader(session: date, expected_exit: date) -> BacktestSelection:
        symbol = f"A{session.isoformat()}"
        quote = _quote(symbol, session, bid=9.0, ask=10.0)
        return BacktestSelection(SelectionDecision(session, symbol, "selected"), quote)

    result = BacktestRunner(
        spy,
        selection_loader,
        lambda symbol, session: _quote(symbol, session, bid=10.0, ask=11.0),
    ).run(start, end)

    assert result.peak_concurrent_positions == 2
