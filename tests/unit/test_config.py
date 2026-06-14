from option_strategy.config import Settings


def test_approved_baseline_defaults() -> None:
    settings = Settings(marketdata_token="test")

    assert settings.holding_trading_days == 21
    assert settings.min_dte == 45
    assert settings.max_dte == 90
    assert settings.min_delta == 0.20
    assert settings.max_delta == 0.80
    assert settings.min_open_interest == 100
    assert settings.max_relative_spread == 0.10
    assert settings.forecast_lookback_years == 5
    assert settings.cache_history_years == 10
    assert settings.downside_floor == 0.01
    assert settings.starting_cash == 100_000
    assert settings.risk_fraction == 0.02
