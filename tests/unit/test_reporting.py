import json
from datetime import date
from pathlib import Path

import pytest

from option_strategy.backtest import BacktestResult
from option_strategy.domain import (
    ClosedTrade,
    PortfolioSnapshot,
    Position,
    SelectionDecision,
)
from option_strategy.reporting import write_backtest_report


def test_backtest_report_writes_required_artifacts(tmp_path) -> None:
    position = Position("A", date(2026, 1, 5), date(2026, 2, 4), 2, 10.0)
    result = BacktestResult(
        decisions=[SelectionDecision(date(2026, 1, 5), "A", "selected")],
        trades=[ClosedTrade(position, 12.0, 2400.0, 400.0, 0.20)],
        snapshots=[
            PortfolioSnapshot(date(2026, 1, 5), 98_000, 2_000, 100_000),
            PortfolioSnapshot(date(2026, 2, 4), 100_400, 0, 100_400),
        ],
        benchmarks=[
            {
                "entry_date": date(2026, 1, 5),
                "exit_date": date(2026, 2, 4),
                "return_fraction": 0.05,
            }
        ],
        skips=[],
        peak_concurrent_positions=1,
    )

    write_backtest_report(
        result,
        tmp_path,
        {"risk_fraction": 0.02, "starting_cash": 100_000},
        {"spy": "cached"},
    )

    assert {path.name for path in tmp_path.iterdir()} == {
        "summary.json",
        "decisions.csv",
        "rankings.csv",
        "trades.csv",
        "portfolio.csv",
        "skips.csv",
    }
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["final_portfolio_value"] == 100_400
    assert summary["compounded_return"] == pytest.approx(0.004)
    assert summary["trade_count"] == 1
    assert summary["win_rate"] == 1.0
    assert summary["outperformed_spy_fraction"] == 1.0


def test_backtest_report_serializes_path_config_values(tmp_path) -> None:
    result = BacktestResult(
        decisions=[],
        trades=[],
        snapshots=[],
        benchmarks=[],
        skips=[],
        peak_concurrent_positions=0,
    )

    write_backtest_report(
        result,
        tmp_path,
        {"cache_dir": Path("data/cache"), "starting_cash": 100_000},
        {},
    )

    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["effective_config"]["cache_dir"] == "data\\cache"
