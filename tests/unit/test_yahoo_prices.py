from datetime import date

import httpx
import respx

from option_strategy.providers.yahoo_prices import YahooPriceClient


def test_yahoo_client_uses_browser_user_agent_by_default() -> None:
    client = YahooPriceClient()

    assert "Mozilla" in client.client.headers["User-Agent"]


@respx.mock
def test_yahoo_chart_normalizes_raw_and_adjusted_spy_prices() -> None:
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/SPY").mock(
        return_value=httpx.Response(
            200,
            json={
                "chart": {
                    "result": [
                        {
                            "timestamp": [1514903400],
                            "indicators": {
                                "quote": [
                                    {
                                        "open": [267.84],
                                        "high": [268.81],
                                        "low": [267.40],
                                        "close": [268.77],
                                        "volume": [86655700],
                                    }
                                ],
                                "adjclose": [{"adjclose": [240.42]}],
                            },
                        }
                    ],
                    "error": None,
                }
            },
        )
    )

    frame = YahooPriceClient().daily_spy(date(2018, 1, 2), date(2018, 1, 2))

    assert frame.to_dict("records") == [
        {
            "session": date(2018, 1, 2),
            "open": 267.84,
            "high": 268.81,
            "low": 267.40,
            "close": 268.77,
            "adjusted_close": 240.42,
            "volume": 86655700,
        }
    ]


@respx.mock
def test_yahoo_chart_error_raises_provider_error() -> None:
    from option_strategy.providers import ProviderError

    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/SPY").mock(
        return_value=httpx.Response(
            200,
            json={"chart": {"result": None, "error": {"description": "blocked"}}},
        )
    )

    try:
        YahooPriceClient().daily_spy(date(2018, 1, 2), date(2018, 1, 2))
    except ProviderError as error:
        assert "blocked" in str(error)
    else:
        raise AssertionError("expected ProviderError")
