from datetime import date

import pandas as pd
import pytest

from option_strategy.cache import ParquetCache


def test_write_then_read_round_trip(tmp_path) -> None:
    cache = ParquetCache(tmp_path)
    frame = pd.DataFrame({"session": [date(2026, 6, 12)], "close": [741.75]})

    cache.write(
        "daily/spy",
        frame,
        {"source": "marketdata", "retrieved_at": "2026-06-14T00:00:00Z"},
    )

    result, metadata = cache.read("daily/spy")
    pd.testing.assert_frame_equal(result, frame)
    assert metadata["source"] == "marketdata"


def test_merge_by_key_replaces_existing_rows(tmp_path) -> None:
    cache = ParquetCache(tmp_path)
    original = pd.DataFrame({"session": [date(2026, 6, 12)], "close": [741.75]})
    newer = pd.DataFrame({"session": [date(2026, 6, 12)], "close": [742.0]})
    cache.write("daily/spy", original, {"source": "marketdata"})

    cache.merge("daily/spy", newer, keys=["session"], metadata={"source": "marketdata"})

    assert cache.read("daily/spy")[0].to_dict("records") == [
        {"session": date(2026, 6, 12), "close": 742.0}
    ]


def test_merge_sorts_by_key(tmp_path) -> None:
    cache = ParquetCache(tmp_path)
    cache.write(
        "daily/spy",
        pd.DataFrame({"session": [date(2026, 6, 13)], "close": [743.0]}),
        {},
    )

    cache.merge(
        "daily/spy",
        pd.DataFrame({"session": [date(2026, 6, 12)], "close": [742.0]}),
        keys=["session"],
        metadata={},
    )

    assert cache.read("daily/spy")[0]["session"].tolist() == [
        date(2026, 6, 12),
        date(2026, 6, 13),
    ]


def test_read_missing_dataset_raises_file_not_found(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        ParquetCache(tmp_path).read("daily/spy")
