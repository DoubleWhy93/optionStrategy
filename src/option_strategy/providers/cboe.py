from io import StringIO

import httpx
import pandas as pd


class CboeVixClient:
    URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=30.0)

    def history(self) -> pd.DataFrame:
        response = self.client.get(self.URL)
        response.raise_for_status()
        frame = pd.read_csv(StringIO(response.text))
        return pd.DataFrame(
            {
                "session": pd.to_datetime(frame["DATE"]).dt.date,
                "close": pd.to_numeric(frame["CLOSE"]),
            }
        ).sort_values("session", ignore_index=True)
