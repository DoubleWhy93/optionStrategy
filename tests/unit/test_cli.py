from typer.testing import CliRunner

from option_strategy.cli import app


def test_cli_exposes_research_commands() -> None:
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in ("refresh", "select", "smoke-test", "backtest"):
        assert command in result.stdout


def test_backtest_accepts_years_option() -> None:
    result = CliRunner().invoke(app, ["backtest", "--help"])
    assert result.exit_code == 0
    assert "--years" in result.stdout
