import json
import os
from pathlib import Path
from uuid import uuid4

import pandas as pd


class ParquetCache:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def exists(self, dataset: str) -> bool:
        parquet_path, metadata_path = self._paths(dataset)
        return parquet_path.exists() and metadata_path.exists()

    def read(self, dataset: str) -> tuple[pd.DataFrame, dict]:
        parquet_path, metadata_path = self._paths(dataset)
        if not parquet_path.exists() or not metadata_path.exists():
            raise FileNotFoundError(dataset)
        frame = pd.read_parquet(parquet_path)
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        return frame, metadata

    def write(self, dataset: str, frame: pd.DataFrame, metadata: dict) -> None:
        parquet_path, metadata_path = self._paths(dataset)
        parquet_path.parent.mkdir(parents=True, exist_ok=True)
        suffix = uuid4().hex
        temporary_parquet = parquet_path.with_suffix(f".{suffix}.tmp.parquet")
        temporary_metadata = metadata_path.with_suffix(f".{suffix}.tmp.json")
        try:
            frame.to_parquet(temporary_parquet, index=False)
            temporary_metadata.write_text(
                json.dumps(metadata, indent=2, sort_keys=True),
                encoding="utf-8",
            )
            os.replace(temporary_parquet, parquet_path)
            os.replace(temporary_metadata, metadata_path)
        finally:
            temporary_parquet.unlink(missing_ok=True)
            temporary_metadata.unlink(missing_ok=True)

    def merge(
        self,
        dataset: str,
        frame: pd.DataFrame,
        keys: list[str],
        metadata: dict,
    ) -> None:
        if self.exists(dataset):
            existing, _ = self.read(dataset)
            merged = pd.concat([existing, frame], ignore_index=True)
        else:
            merged = frame.copy()
        merged = (
            merged.drop_duplicates(subset=keys, keep="last")
            .sort_values(keys)
            .reset_index(drop=True)
        )
        if merged.duplicated(subset=keys).any():
            raise ValueError(f"duplicate cache keys remain for {dataset}: {keys}")
        self.write(dataset, merged, metadata)

    def _paths(self, dataset: str) -> tuple[Path, Path]:
        base = self.root / Path(dataset)
        return base.with_suffix(".parquet"), base.with_suffix(".metadata.json")
