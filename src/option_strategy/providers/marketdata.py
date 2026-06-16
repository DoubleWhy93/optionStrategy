from datetime import date, datetime, timezone
from typing import Any

import httpx
import pandas as pd

from option_strategy.domain import OptionQuote
from option_strategy.providers import ProviderError


class MarketDataClient:
    BASE_URL = "https://api.marketdata.app/v1"

    def __init__(self, token: str, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            timeout=30.0,
        )

    def daily_spy(self, start: date, end: date) -> pd.DataFrame:
        payload = self._get(
            "/stocks/candles/D/SPY/",
            {"from": start.isoformat(), "to": end.isoformat()},
        )
        return pd.DataFrame(
            {
                "session": [self._epoch_date(value) for value in payload.get("t", [])],
                "close": payload.get("c", []),
                "updated_at": [self._epoch_datetime(value) for value in payload.get("t", [])],
            }
        )

    def expirations(self, as_of: date | None = None) -> list[date]:
        params = {"date": as_of.isoformat()} if as_of else None
        payload = self._get("/options/expirations/SPY/", params)
        return sorted(date.fromisoformat(value) for value in payload.get("expirations", []))

    def call_chain(self, expiration: date, as_of: date | None = None) -> pd.DataFrame:
        params = {"expiration": expiration.isoformat(), "side": "call"}
        if as_of:
            params["date"] = as_of.isoformat()
        payload = self._get("/options/chain/SPY/", params)
        mappings = {
            "optionSymbol": "option_symbol",
            "underlyingPrice": "underlying_price",
            "strike": "strike",
            "expiration": "expiration",
            "dte": "dte",
            "bid": "bid",
            "ask": "ask",
            "mid": "midpoint",
            "last": "last",
            "openInterest": "open_interest",
            "volume": "volume",
            "iv": "implied_volatility",
            "delta": "delta",
            "updated": "updated_at",
        }
        columns: dict[str, list[Any]] = {}
        for source, target in mappings.items():
            if source in payload:
                values = payload[source]
                if source == "expiration":
                    values = [self._epoch_date(value) for value in values]
                elif source == "updated":
                    values = [self._epoch_datetime(value) for value in values]
                columns[target] = values
        return pd.DataFrame(columns)

    def option_quote(self, option_symbol: str, as_of: date) -> OptionQuote | None:
        payload = self._get(
            f"/options/quotes/{option_symbol}/", {"date": as_of.isoformat()}
        )
        if not payload.get("optionSymbol"):
            return None
        return OptionQuote(
            option_symbol=payload["optionSymbol"][0],
            quote_date=as_of,
            updated_at=self._epoch_datetime(payload["updated"][0]),
            underlying_price=float(payload["underlyingPrice"][0]),
            strike=float(payload["strike"][0]),
            expiration=self._epoch_date(payload["expiration"][0]),
            dte=int(payload["dte"][0]),
            bid=float(payload["bid"][0]),
            ask=float(payload["ask"][0]),
            midpoint=float(payload["mid"][0]),
            open_interest=self._optional_int(payload, "openInterest"),
            volume=self._optional_int(payload, "volume"),
            implied_volatility=self._optional_float(payload, "iv"),
            delta=self._optional_float(payload, "delta"),
        )

    def _get(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        response = self.client.get(f"{self.BASE_URL}{path}", params=params)
        response.raise_for_status()
        payload = response.json()
        if payload.get("s") != "ok":
            raise ProviderError(payload.get("errmsg", "MarketData request failed"))
        return payload

    @staticmethod
    def _epoch_datetime(value: int) -> datetime:
        return datetime.fromtimestamp(value, tz=timezone.utc)

    @classmethod
    def _epoch_date(cls, value: int) -> date:
        return cls._epoch_datetime(value).date()

    @staticmethod
    def _optional_int(payload: dict[str, Any], key: str) -> int | None:
        value = payload.get(key, [None])[0]
        return None if value is None else int(value)

    @staticmethod
    def _optional_float(payload: dict[str, Any], key: str) -> float | None:
        value = payload.get(key, [None])[0]
        return None if value is None else float(value)
