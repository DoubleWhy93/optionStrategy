import os
from datetime import date

import pytest

from option_strategy.config import Settings
from option_strategy.providers.cboe import CboeVixClient
from option_strategy.providers.fred import FredRateClient
from option_strategy.providers.marketdata import MarketDataClient
from option_strategy.providers.state_street import StateStreetDistributionClient

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_PROVIDER_TESTS") != "1",
        reason="set RUN_PROVIDER_TESTS=1 to make bounded live requests",
    ),
]


def test_marketdata_spy_candles_and_current_chain() -> None:
    client = MarketDataClient(Settings().marketdata_token)
    candles = client.daily_spy(date(2026, 6, 1), date(2026, 6, 12))
    expirations = client.expirations()
    chain = client.call_chain(expirations[0])
    assert not candles.empty
    assert not chain.empty
    assert {"bid", "ask", "implied_volatility", "delta"}.issubset(chain.columns)


def test_marketdata_historical_chain_and_quote() -> None:
    client = MarketDataClient(Settings().marketdata_token)
    chain = client.call_chain(date(2026, 6, 30), date(2026, 5, 1))
    assert not chain.empty
    quote = client.option_quote(str(chain.iloc[0]["option_symbol"]), date(2026, 5, 1))
    assert quote is not None
    assert quote.bid >= 0


def test_cboe_vix_history() -> None:
    assert not CboeVixClient().history().empty


def test_fred_dgs3mo_history() -> None:
    assert not FredRateClient().history(date(2016, 1, 1)).empty


def test_state_street_spy_distributions() -> None:
    assert not StateStreetDistributionClient().history().empty
