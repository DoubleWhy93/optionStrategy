from datetime import date, datetime, time, timezone
from typing import Any

import httpx
import pandas as pd

from option_strategy.providers import ProviderError


class YahooPriceClient:
    BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/SPY"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(
            headers={
                "Accept": "application/json,text/plain,*/*",
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/126.0.0.0 Safari/537.36"
                ),
            },
            timeout=30.0,
        )

    def daily_spy(self, start: date, end: date) -> pd.DataFrame:
        response = self.client.get(
            self.BASE_URL,
            params={
                "period1": self._epoch(start),
                "period2": self._epoch(end) + 24 * 60 * 60,
                "interval": "1d",
                "events": "history",
                "includeAdjustedClose": "true",
            },
        )
        response.raise_for_status()
        payload = response.json()
        chart = payload.get("chart", {})
        error = chart.get("error")
        if error is not None:
            raise ProviderError(error.get("description", "Yahoo chart request failed"))
        results = chart.get("result") or []
        if not results:
            return pd.DataFrame(
                columns=[
                    "session",
                    "open",
                    "high",
                    "low",
                    "close",
                    "adjusted_close",
                    "volume",
                ]
            )
        result = results[0]
        timestamps = result.get("timestamp") or []
        indicators = result.get("indicators", {})
        quotes = (indicators.get("quote") or [{}])[0]
        adjusted = (indicators.get("adjclose") or [{}])[0].get("adjclose") or []

        rows: list[dict[str, Any]] = []
        for index, timestamp in enumerate(timestamps):
            row = {
                "session": datetime.fromtimestamp(timestamp, tz=timezone.utc).date(),
                "open": self._indexed(quotes, "open", index),
                "high": self._indexed(quotes, "high", index),
                "low": self._indexed(quotes, "low", index),
                "close": self._indexed(quotes, "close", index),
                "adjusted_close": adjusted[index] if index < len(adjusted) else None,
                "volume": self._indexed(quotes, "volume", index),
            }
            if row["close"] is not None:
                rows.append(row)
        return pd.DataFrame(rows).sort_values("session").reset_index(drop=True)

    @staticmethod
    def _epoch(value: date) -> int:
        return int(datetime.combine(value, time.min, tzinfo=timezone.utc).timestamp())

    @staticmethod
    def _indexed(payload: dict[str, list[Any]], key: str, index: int) -> Any:
        values = payload.get(key) or []
        return values[index] if index < len(values) else None
