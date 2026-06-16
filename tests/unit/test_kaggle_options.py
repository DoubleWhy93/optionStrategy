import json
from datetime import date

from option_strategy.providers.kaggle_options import KaggleOptionsStore


def _record(
    contract_id: str,
    quote_date: str,
    expiration: str,
    option_type: str = "call",
) -> dict[str, str]:
    return {
        "contractID": contract_id,
        "symbol": "SPY",
        "expiration": expiration,
        "strike": "500.00",
        "type": option_type,
        "last": "10.00",
        "mark": "10.10",
        "bid": "10.00",
        "bid_size": "100",
        "ask": "10.20",
        "ask_size": "100",
        "volume": "50",
        "open_interest": "200",
        "date": quote_date,
        "implied_volatility": "0.20",
        "delta": "0.50",
        "gamma": "0.01",
        "theta": "-0.02",
        "vega": "0.10",
        "rho": "0.01",
    }


def test_imports_calls_and_serves_chain_and_quote(tmp_path) -> None:
    source = tmp_path / "spy_options_data_24.json"
    source.write_text(
        json.dumps(
            [
                [
                    _record("SPY240301C00500000", "2024-01-02", "2024-03-01"),
                    _record(
                        "SPY240301P00500000",
                        "2024-01-02",
                        "2024-03-01",
                        option_type="put",
                    ),
                ],
                [_record("SPY240301C00500000", "2024-01-03", "2024-03-01")],
            ]
        ),
        encoding="utf-8",
    )
    store = KaggleOptionsStore(tmp_path)

    imported = store.import_year(2024)
    chain = store.call_chain(date(2024, 1, 2))
    quote = store.option_quote("SPY240301C00500000", date(2024, 1, 3))

    assert imported == 2
    assert chain["option_symbol"].tolist() == ["SPY240301C00500000"]
    assert chain.loc[0, "dte"] == 59
    assert quote is not None
    assert quote.bid == 10.0
    assert quote.open_interest == 200


def test_reports_available_years_from_imported_partitions(tmp_path) -> None:
    (tmp_path / "calls_2023.parquet").touch()
    (tmp_path / "calls_2024.parquet").touch()
    assert KaggleOptionsStore(tmp_path).available_years() == [2023, 2024]
