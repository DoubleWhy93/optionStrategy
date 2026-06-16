from io import StringIO
from datetime import date

import httpx
import pandas as pd


class FredRateClient:
    URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=1000.0)

    def history(self, start: date | None = None) -> pd.DataFrame:
        params = {"id": "DGS3MO"}
        if start:
            params["cosd"] = start.isoformat()
        response = self.client.get(self.URL, params=params)
        response.raise_for_status()
        frame = pd.read_csv(StringIO(response.text), na_values=".")
        frame["DGS3MO"] = pd.to_numeric(frame["DGS3MO"], errors="coerce")
        frame = frame.dropna(subset=["DGS3MO"])
        return pd.DataFrame(
            {
                "session": pd.to_datetime(frame["observation_date"]).dt.date,
                "rate": frame["DGS3MO"] / 100.0,
            }
        ).sort_values("session", ignore_index=True)
