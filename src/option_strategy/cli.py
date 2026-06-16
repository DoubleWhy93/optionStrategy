from datetime import date

import typer

app = typer.Typer(no_args_is_help=True)


def _optional_date(value: str | None) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise typer.BadParameter("dates must use YYYY-MM-DD") from error


@app.command()
def refresh() -> None:
    """Refresh locally cached daily research datasets."""
    from option_strategy.research import refresh_data

    refresh_data()


@app.command()
def select(as_of: str | None = typer.Option(None)) -> None:
    """Rank eligible SPY calls for one evaluation date."""
    from option_strategy.research import run_current_selection

    run_current_selection(_optional_date(as_of))


@app.command("smoke-test")
def smoke_test(as_of: str | None = typer.Option(None)) -> None:
    """Run one bounded historical selection and exit lookup."""
    from option_strategy.research import run_smoke_test

    run_smoke_test(_optional_date(as_of))


@app.command()
def backtest(
    start: str | None = typer.Option(None),
    end: str | None = typer.Option(None),
    years: int | None = typer.Option(None, min=1),
) -> None:
    """Run a weekly historical portfolio backtest."""
    if years is None and (start is None or end is None):
        raise typer.BadParameter("provide --years or both --start and --end")
    if years is not None and (start is not None or end is not None):
        raise typer.BadParameter("--years cannot be combined with --start or --end")
    from option_strategy.research import run_backtest

    run_backtest(start=_optional_date(start), end=_optional_date(end), years=years)
