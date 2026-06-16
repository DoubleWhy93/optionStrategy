from io import BytesIO
from urllib.parse import urljoin

import httpx
import pandas as pd
from bs4 import BeautifulSoup

from option_strategy.providers import ProviderError


class StateStreetDistributionClient:
    PAGE_URL = "https://www.ssga.com/us/en/intermediary/resources/documents/etf-dividend-distributions"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(follow_redirects=True, timeout=30.0)

    def history(self) -> pd.DataFrame:
        page = self.client.get(self.PAGE_URL)
        page.raise_for_status()
        workbook_url = self._discover_workbook_url(page.text)
        workbook = self.client.get(workbook_url)
        workbook.raise_for_status()
        frame = pd.read_excel(BytesIO(workbook.content))
        columns = {str(column).strip().lower(): column for column in frame.columns}
        ticker = self._find_column(columns, "ticker", "fund ticker")
        ex_date = self._find_column(columns, "ex date", "ex-date", "ex-date date")
        amount = self._find_column(
            columns,
            "dividend ($)",
            "distribution",
            "distribution amount",
            "amount",
        )
        spy = frame[frame[ticker].astype(str).str.upper().eq("SPY")].copy()
        normalized = pd.DataFrame(
            {
                "ex_date": pd.to_datetime(spy[ex_date]).dt.date,
                "amount": pd.to_numeric(spy[amount]),
            }
        )
        return normalized.sort_values("ex_date", ignore_index=True)

    def _discover_workbook_url(self, html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        for link in soup.find_all("a", href=True):
            text = link.get_text(" ", strip=True).lower()
            href = link["href"]
            if "historical" in text and "distribution" in text and ".xlsx" in href:
                return urljoin(self.PAGE_URL, href)
        raise ProviderError("State Street historical distribution workbook link not found")

    @staticmethod
    def _find_column(columns: dict[str, object], *names: str) -> object:
        for name in names:
            if name in columns:
                return columns[name]
        raise ProviderError(f"required State Street column not found: {names[0]}")
