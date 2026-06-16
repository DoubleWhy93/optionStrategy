from datetime import date, timezone
from io import BytesIO

import httpx
import pandas as pd
import pytest
import respx

from option_strategy.providers import ProviderError
from option_strategy.providers.cboe import CboeVixClient
from option_strategy.providers.fred import FredRateClient
from option_strategy.providers.marketdata import MarketDataClient
from option_strategy.providers.state_street import StateStreetDistributionClient


@respx.mock
def test_marketdata_daily_spy_expands_arrays_and_uses_utc_timestamps() -> None:
    respx.get("https://api.marketdata.app/v1/stocks/candles/D/SPY/").mock(
        return_value=httpx.Response(
            200,
            json={"s": "ok", "t": [1781236800], "c": [741.75]},
        )
    )

    frame = MarketDataClient("token").daily_spy(
        date(2026, 6, 12), date(2026, 6, 12)
    )

    assert frame.to_dict("records")[0]["close"] == 741.75
    assert frame.iloc[0]["updated_at"].tzinfo == timezone.utc


@respx.mock
def test_marketdata_non_ok_status_raises_provider_error() -> None:
    respx.get("https://api.marketdata.app/v1/options/expirations/SPY/").mock(
        return_value=httpx.Response(200, json={"s": "error", "errmsg": "denied"})
    )

    with pytest.raises(ProviderError, match="denied"):
        MarketDataClient("token").expirations()


@respx.mock
def test_marketdata_call_chain_normalizes_rows() -> None:
    respx.get("https://api.marketdata.app/v1/options/chain/SPY/").mock(
        return_value=httpx.Response(
            200,
            json={
                "s": "ok",
                "optionSymbol": ["SPY260731C00700000"],
                "underlyingPrice": [741.75],
                "strike": [700.0],
                "expiration": [1785456000],
                "dte": [47],
                "bid": [45.0],
                "ask": [46.0],
                "mid": [45.5],
                "openInterest": [123],
                "volume": [5],
                "iv": [0.2],
                "delta": [0.7],
                "updated": [1781294400],
            },
        )
    )

    frame = MarketDataClient("token").call_chain(date(2026, 7, 31))

    assert frame.loc[0, "option_symbol"] == "SPY260731C00700000"
    assert frame.loc[0, "expiration"] == date(2026, 7, 31)
    assert frame.loc[0, "updated_at"].tzinfo == timezone.utc


@respx.mock
def test_cboe_vix_normalizes_date_and_close() -> None:
    respx.get(CboeVixClient.URL).mock(
        return_value=httpx.Response(200, text="DATE,OPEN,HIGH,LOW,CLOSE\n06/12/2026,15,16,14,15.5\n")
    )

    frame = CboeVixClient().history()

    assert frame.to_dict("records") == [{"session": date(2026, 6, 12), "close": 15.5}]


@respx.mock
def test_fred_rate_normalizes_percent_and_drops_missing() -> None:
    route = respx.get(
        FredRateClient.URL, params={"id": "DGS3MO", "cosd": "2026-01-01"}
    ).mock(
        return_value=httpx.Response(
            200, text="observation_date,DGS3MO\n2026-06-11,3.78\n2026-06-12,.\n"
        )
    )

    frame = FredRateClient().history(date(2026, 1, 1))

    assert route.called
    assert frame.to_dict("records") == [{"session": date(2026, 6, 11), "rate": 0.0378}]


@respx.mock
def test_state_street_discovers_and_normalizes_spy_distributions() -> None:
    workbook = BytesIO()
    pd.DataFrame(
        {
            "Ticker": ["SPY", "OTHER"],
            "Ex Date": ["2026-03-20", "2026-03-20"],
            "DIVIDEND ($)": [1.75, 2.0],
        }
    ).to_excel(workbook, index=False)
    page_url = StateStreetDistributionClient.PAGE_URL
    xlsx_url = "https://www.ssga.com/library-content/products/fund-data/etfs/us/distributions.xlsx"
    respx.get(page_url).mock(
        return_value=httpx.Response(
            200,
            text=f'<a href="{xlsx_url}">Historical ETF Dividend Distributions</a>',
        )
    )
    respx.get(xlsx_url).mock(return_value=httpx.Response(200, content=workbook.getvalue()))

    frame = StateStreetDistributionClient().history()

    assert frame.to_dict("records") == [{"ex_date": date(2026, 3, 20), "amount": 1.75}]
