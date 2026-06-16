from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    marketdata_token: str = Field(alias="MARKETDATA_TOKEN")
    cache_dir: Path = Path("data/cache")
    kaggle_options_dir: Path = Path("data/external/kaggle-spy-options")
    reports_dir: Path = Path("reports")
    holding_trading_days: int = 21
    min_dte: int = 45
    max_dte: int = 90
    min_delta: float = 0.20
    max_delta: float = 0.80
    min_open_interest: int = 100
    max_relative_spread: float = 0.10
    forecast_lookback_years: int = 5
    cache_history_years: int = 10
    downside_floor: float = 0.01
    starting_cash: float = 100_000.0
    risk_fraction: float = 0.02
