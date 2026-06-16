import json
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from option_strategy.backtest import BacktestResult
from option_strategy.portfolio import maximum_drawdown


def _json_value(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if is_dataclass(value):
        return {key: _json_value(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _records(values: list[Any]) -> list[dict]:
    return [_json_value(value) for value in values]


def write_backtest_report(
    result: BacktestResult,
    output_dir: Path | str,
    effective_config: dict,
    cache_metadata: dict,
) -> dict:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    decisions = _records(result.decisions)
    rankings = _records(result.rankings)
    trades = _records(result.trades)
    portfolio = _records(result.snapshots)
    skips = _records(result.skips)
    pd.DataFrame(decisions).to_csv(output / "decisions.csv", index=False)
    pd.DataFrame(rankings).to_csv(output / "rankings.csv", index=False)
    pd.DataFrame(trades).to_csv(output / "trades.csv", index=False)
    pd.DataFrame(portfolio).to_csv(output / "portfolio.csv", index=False)
    pd.DataFrame(skips).to_csv(output / "skips.csv", index=False)

    snapshot_values = [snapshot.portfolio_value for snapshot in result.snapshots]
    starting_value = float(
        effective_config.get(
            "starting_cash", snapshot_values[0] if snapshot_values else 0.0
        )
    )
    final_value = snapshot_values[-1] if snapshot_values else 0.0
    trade_returns = [trade.return_fraction for trade in result.trades]
    benchmark_by_entry = {
        benchmark["entry_date"]: benchmark["return_fraction"]
        for benchmark in result.benchmarks
    }
    comparisons = [
        trade.return_fraction > benchmark_by_entry[trade.position.entry_date]
        for trade in result.trades
        if trade.position.entry_date in benchmark_by_entry
    ]
    yearly: dict[str, dict[str, float | int]] = {}
    for trade in result.trades:
        year = str(trade.position.entry_date.year)
        entry = yearly.setdefault(year, {"trades": 0, "average_return": 0.0})
        entry["trades"] = int(entry["trades"]) + 1
        entry["average_return"] = float(entry["average_return"]) + trade.return_fraction
    for values in yearly.values():
        values["average_return"] = float(values["average_return"]) / int(values["trades"])

    summary = {
        "selection_count": len(result.decisions),
        "trade_count": len(result.trades),
        "no_trade_count": sum(
            decision.selected_option_symbol is None for decision in result.decisions
        ),
        "skip_count": len(result.skips),
        "final_portfolio_value": final_value,
        "compounded_return": (
            final_value / starting_value - 1 if starting_value else 0.0
        ),
        "maximum_drawdown": maximum_drawdown(snapshot_values),
        "peak_concurrent_positions": result.peak_concurrent_positions,
        "peak_capital_exposure": max(
            (snapshot.open_position_value for snapshot in result.snapshots),
            default=0.0,
        ),
        "average_trade_return": (
            sum(trade_returns) / len(trade_returns) if trade_returns else 0.0
        ),
        "median_trade_return": (
            float(pd.Series(trade_returns).median()) if trade_returns else 0.0
        ),
        "win_rate": (
            sum(value > 0 for value in trade_returns) / len(trade_returns)
            if trade_returns
            else 0.0
        ),
        "outperformed_spy_fraction": (
            sum(comparisons) / len(comparisons) if comparisons else 0.0
        ),
        "yearly": yearly,
        "effective_config": _json_value(effective_config),
        "cache_metadata": _json_value(cache_metadata),
    }
    (output / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )
    return summary
