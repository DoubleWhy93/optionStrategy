from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any

import ijson
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from option_strategy.domain import OptionQuote


class KaggleOptionsStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def available_years(self) -> list[int]:
        return sorted(
            int(path.stem.removeprefix("calls_"))
            for path in self.root.glob("calls_*.parquet")
        )

    def import_year(self, year: int, chunk_size: int = 100_000) -> int:
        source = self.root / f"spy_options_data_{str(year)[-2:]}.json"
        target = self.root / f"calls_{year}.parquet"
        if not source.exists():
            raise FileNotFoundError(source)
        writer: pq.ParquetWriter | None = None
        rows: list[dict[str, Any]] = []
        imported = 0
        try:
            with source.open("rb") as handle:
                for record in ijson.items(handle, "item.item"):
                    if record.get("symbol") != "SPY" or record.get("type") != "call":
                        continue
                    normalized = self._normalize_record(record)
                    if normalized is None:
                        continue
                    rows.append(normalized)
                    if len(rows) >= chunk_size:
                        writer = self._write_chunk(target, rows, writer)
                        imported += len(rows)
                        rows.clear()
            if rows:
                writer = self._write_chunk(target, rows, writer)
                imported += len(rows)
        finally:
            if writer is not None:
                writer.close()
        return imported

    def call_chain(self, as_of: date) -> pd.DataFrame:
        frame = self._read_year(as_of.year, [("quote_date", "==", as_of)])
        return frame.sort_values(["expiration", "strike"]).reset_index(drop=True)

    def option_quote(self, option_symbol: str, as_of: date) -> OptionQuote | None:
        frame = self._read_year(
            as_of.year,
            [("quote_date", "==", as_of), ("option_symbol", "==", option_symbol)],
        )
        if frame.empty:
            return None
        row = frame.iloc[0]
        return OptionQuote(
            option_symbol=str(row["option_symbol"]),
            quote_date=as_of,
            updated_at=datetime.combine(as_of, time(21), tzinfo=timezone.utc),
            underlying_price=float("nan"),
            strike=float(row["strike"]),
            expiration=row["expiration"],
            dte=int(row["dte"]),
            bid=float(row["bid"]),
            ask=float(row["ask"]),
            midpoint=float(row["midpoint"]),
            open_interest=int(row["open_interest"]),
            volume=int(row["volume"]),
            implied_volatility=float(row["implied_volatility"]),
            delta=float(row["delta"]),
        )

    def _read_year(
        self, year: int, filters: list[tuple[str, str, object]]
    ) -> pd.DataFrame:
        target = self.root / f"calls_{year}.parquet"
        if not target.exists():
            raise FileNotFoundError(target)
        return pd.read_parquet(target, filters=filters)

    @staticmethod
    def _normalize_record(record: dict[str, str]) -> dict[str, Any] | None:
        try:
            quote_date = date.fromisoformat(record["date"])
            expiration = date.fromisoformat(record["expiration"])
            bid = float(record["bid"])
            ask = float(record["ask"])
            return {
                "option_symbol": record["contractID"],
                "quote_date": quote_date,
                "expiration": expiration,
                "dte": (expiration - quote_date).days,
                "strike": float(record["strike"]),
                "bid": bid,
                "ask": ask,
                "midpoint": (bid + ask) / 2,
                "volume": int(record["volume"]),
                "open_interest": int(record["open_interest"]),
                "implied_volatility": float(record["implied_volatility"]),
                "delta": float(record["delta"]),
            }
        except (KeyError, TypeError, ValueError):
            return None

    @staticmethod
    def _write_chunk(
        target: Path,
        rows: list[dict[str, Any]],
        writer: pq.ParquetWriter | None,
    ) -> pq.ParquetWriter:
        table = pa.Table.from_pylist(rows)
        if writer is None:
            target.parent.mkdir(parents=True, exist_ok=True)
            writer = pq.ParquetWriter(target, table.schema, compression="zstd")
        writer.write_table(table)
        return writer
