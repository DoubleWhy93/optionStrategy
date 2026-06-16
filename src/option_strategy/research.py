import json
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import exchange_calendars as xcals
import pandas as pd

from option_strategy.backtest import BacktestRunner, BacktestSelection
from option_strategy.cache import ParquetCache
from option_strategy.config import Settings
from option_strategy.domain import OptionQuote, SelectionDecision
from option_strategy.providers.cboe import CboeVixClient
from option_strategy.providers.fred import FredRateClient
from option_strategy.providers.kaggle_options import KaggleOptionsStore
from option_strategy.providers.marketdata import MarketDataClient
from option_strategy.providers.state_street import StateStreetDistributionClient
from option_strategy.providers.yahoo_prices import YahooPriceClient
from option_strategy.reporting import write_backtest_report
from option_strategy.selection_engine.forecast import build_historical_outcomes
from option_strategy.selection_engine.market_context import build_market_context
from option_strategy.selection_engine.selector import (
    prepare_candidate,
    select_candidate,
    simulate_candidate,
)


def eligible_expirations(
    evaluation_date: date, expirations: list[date]
) -> list[date]:
    return sorted(
        expiration
        for expiration in expirations
        if 45 <= (expiration - evaluation_date).days <= 90
    )


def future_exit_session(evaluation_date: date, holding_days: int) -> date:
    calendar = xcals.get_calendar("XNYS")
    session = calendar.date_to_session(pd.Timestamp(evaluation_date), direction="none")
    return calendar.session_offset(session, holding_days).date()


class ResearchService:
    def __init__(
        self,
        settings: Settings | None = None,
        marketdata: MarketDataClient | None = None,
        yahoo_prices: YahooPriceClient | None = None,
        kaggle_options: KaggleOptionsStore | None = None,
        cboe: CboeVixClient | None = None,
        fred: FredRateClient | None = None,
        state_street: StateStreetDistributionClient | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.cache = ParquetCache(self.settings.cache_dir)
        self.marketdata = marketdata or MarketDataClient(self.settings.marketdata_token)
        self.yahoo_prices = yahoo_prices or YahooPriceClient()
        self.kaggle_options = kaggle_options or KaggleOptionsStore(
            self.settings.kaggle_options_dir
        )
        self.cboe = cboe or CboeVixClient()
        self.fred = fred or FredRateClient()
        self.state_street = state_street or StateStreetDistributionClient()

    def refresh(self, through: date | None = None) -> None:
        through = through or date.today()
        requested_start = through.replace(year=through.year - self.settings.cache_history_years)
        start = requested_start
        if self.cache.exists("daily/spy"):
            existing, _ = self.cache.read("daily/spy")
            if not existing.empty:
                earliest = min(existing["session"])
                latest = max(existing["session"])
                if earliest <= requested_start and latest >= through:
                    start = latest + timedelta(days=1)
        if start <= through:
            spy = self.yahoo_prices.daily_spy(requested_start, through)
            if not spy.empty:
                self.cache.merge(
                    "daily/spy",
                    spy,
                    keys=["session"],
                    metadata=self._metadata("yahoo"),
                )
        self.cache.merge(
            "daily/vix",
            self.cboe.history(),
            keys=["session"],
            metadata=self._metadata("cboe"),
        )
        self.cache.merge(
            "daily/rates",
            self.fred.history(
                through.replace(year=through.year - self.settings.cache_history_years)
            ),
            keys=["session"],
            metadata=self._metadata("fred:DGS3MO"),
        )
        self.cache.merge(
            "distributions/spy",
            self.state_street.history(),
            keys=["ex_date"],
            metadata=self._metadata("state_street"),
        )

    def selection_for_date(
        self, evaluation_date: date, current_chain: bool = False
    ) -> tuple[BacktestSelection, list[dict], list[dict]]:
        spy, _ = self.cache.read("daily/spy")
        vix, _ = self.cache.read("daily/vix")
        rates, _ = self.cache.read("daily/rates")
        distributions, _ = self.cache.read("distributions/spy")
        context = build_market_context(evaluation_date, spy, rates, distributions)
        outcomes = build_historical_outcomes(
            spy,
            vix,
            evaluation_date,
            self.settings.forecast_lookback_years,
            self.settings.holding_trading_days,
        )
        exit_session = future_exit_session(
            evaluation_date, self.settings.holding_trading_days
        )
        as_of = None if current_chain else evaluation_date
        expirations = eligible_expirations(
            evaluation_date, self._expirations(as_of, evaluation_date)
        )
        ranked: list[tuple[Any, float]] = []
        ranking_records: list[dict] = []
        skips: list[dict] = []
        quotes: dict[str, OptionQuote] = {}
        for expiration in expirations:
            chain = self._chain(expiration, as_of, evaluation_date)
            for _, row in chain.iterrows():
                quote = self._row_to_quote(row, evaluation_date, context.spot)
                if quote.updated_at.date() != evaluation_date:
                    skips.append(
                        {
                            "evaluation_date": evaluation_date,
                            "option_symbol": quote.option_symbol,
                            "reason": "stale_quote",
                        }
                    )
                    continue
                prepared = prepare_candidate(quote, self.settings, context)
                if prepared.candidate is None:
                    skips.append(
                        {
                            "evaluation_date": evaluation_date,
                            "option_symbol": quote.option_symbol,
                            "reason": prepared.reason,
                        }
                    )
                    continue
                candidate = prepared.candidate
                metrics = simulate_candidate(
                    candidate,
                    context,
                    outcomes,
                    exit_session,
                    self.settings.downside_floor,
                )
                relative_spread = (candidate.ask - candidate.bid) / candidate.midpoint
                ranked.append((metrics, relative_spread))
                quotes[candidate.option_symbol] = candidate
                ranking_records.append(
                    {
                        "evaluation_date": evaluation_date,
                        **asdict(metrics),
                        "relative_spread": relative_spread,
                    }
                )
        decision = select_candidate(evaluation_date, ranked)
        selected_quote = (
            quotes.get(decision.selected_option_symbol)
            if decision.selected_option_symbol
            else None
        )
        return BacktestSelection(decision, selected_quote), ranking_records, skips

    def option_quote(self, option_symbol: str, as_of: date) -> OptionQuote | None:
        try:
            quote = self.kaggle_options.option_quote(option_symbol, as_of)
            if quote is not None:
                return quote
        except FileNotFoundError:
            pass
        dataset = f"options/quotes/{as_of.isoformat()}_{option_symbol}"
        if self.cache.exists(dataset):
            frame, _ = self.cache.read(dataset)
            return None if frame.empty else self._row_to_quote(frame.iloc[0], as_of)
        quote = self.marketdata.option_quote(option_symbol, as_of)
        frame = pd.DataFrame([] if quote is None else [asdict(quote)])
        self.cache.write(dataset, frame, self._metadata("marketdata"))
        return quote

    def _expirations(self, as_of: date | None, cache_date: date) -> list[date]:
        if as_of is not None:
            frame = self.kaggle_options.call_chain(as_of)
            return sorted(frame["expiration"].drop_duplicates().tolist())
        dataset = f"options/expirations/{cache_date.isoformat()}"
        if self.cache.exists(dataset):
            frame, _ = self.cache.read(dataset)
            return sorted(frame["expiration"].tolist())
        expirations = self.marketdata.expirations(as_of)
        self.cache.write(
            dataset,
            pd.DataFrame({"expiration": expirations}),
            self._metadata("marketdata"),
        )
        return expirations

    def _chain(
        self, expiration: date, as_of: date | None, cache_date: date
    ) -> pd.DataFrame:
        if as_of is not None:
            frame = self.kaggle_options.call_chain(as_of)
            return frame[frame["expiration"] == expiration].reset_index(drop=True)
        label = cache_date.isoformat()
        dataset = f"options/chains/{label}_{expiration.isoformat()}"
        if self.cache.exists(dataset):
            return self.cache.read(dataset)[0]
        frame = self.marketdata.call_chain(expiration, as_of)
        self.cache.write(dataset, frame, self._metadata("marketdata"))
        return frame

    @staticmethod
    def _row_to_quote(
        row: pd.Series,
        quote_date: date,
        fallback_underlying_price: float | None = None,
    ) -> OptionQuote:
        def optional(name: str, cast):
            value = row.get(name)
            return None if value is None or pd.isna(value) else cast(value)

        updated = row.get("updated_at")
        if isinstance(updated, pd.Timestamp):
            updated = updated.to_pydatetime()
        if not isinstance(updated, datetime):
            updated = datetime.combine(quote_date, datetime.min.time(), tzinfo=timezone.utc)
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        expiration = row["expiration"]
        if isinstance(expiration, pd.Timestamp):
            expiration = expiration.date()
        underlying = row.get("underlying_price", fallback_underlying_price)
        if underlying is None or pd.isna(underlying):
            underlying = fallback_underlying_price
        return OptionQuote(
            option_symbol=str(row["option_symbol"]),
            quote_date=quote_date,
            updated_at=updated,
            underlying_price=float("nan") if underlying is None else float(underlying),
            strike=float(row["strike"]),
            expiration=expiration,
            dte=int(row["dte"]),
            bid=float(row["bid"]),
            ask=float(row["ask"]),
            midpoint=float(row["midpoint"]),
            open_interest=optional("open_interest", int),
            volume=optional("volume", int),
            implied_volatility=optional("implied_volatility", float),
            delta=optional("delta", float),
        )

    @staticmethod
    def _metadata(source: str) -> dict:
        return {
            "source": source,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }


def refresh_data() -> None:
    service = ResearchService()
    service.refresh()
    print(f"refreshed daily cache at {service.settings.cache_dir}")


def run_current_selection(as_of: date | None = None) -> SelectionDecision:
    service = ResearchService()
    service.refresh()
    spy, _ = service.cache.read("daily/spy")
    evaluation_date = as_of or max(spy["session"])
    selection, rankings, skips = service.selection_for_date(
        evaluation_date, current_chain=as_of is None
    )
    output = service.settings.reports_dir / "select" / evaluation_date.isoformat()
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rankings).to_csv(output / "rankings.csv", index=False)
    pd.DataFrame(skips).to_csv(output / "skips.csv", index=False)
    (output / "decision.json").write_text(
        json.dumps(asdict(selection.decision), default=str, indent=2),
        encoding="utf-8",
    )
    print(selection.decision.reason)
    return selection.decision


def run_smoke_test(as_of: date | None = None):
    service = ResearchService()
    service.refresh()
    spy, _ = service.cache.read("daily/spy")
    sessions = sorted(spy["session"])
    evaluation_date = as_of or sessions[-22]
    return _run_backtest(service, evaluation_date, evaluation_date)


def run_backtest(
    start: date | None = None,
    end: date | None = None,
    years: int | None = None,
):
    service = ResearchService()
    service.refresh()
    spy, _ = service.cache.read("daily/spy")
    sessions = sorted(spy["session"])
    if years is not None:
        end = sessions[-22]
        start = end.replace(year=end.year - years)
    assert start is not None and end is not None
    return _run_backtest(service, start, end)


def _run_backtest(service: ResearchService, start: date, end: date):
    spy, spy_metadata = service.cache.read("daily/spy")
    rankings: list[dict] = []
    selection_skips: list[dict] = []

    def selection_loader(session: date, exit_session: date) -> BacktestSelection:
        selection, records, skips = service.selection_for_date(session)
        rankings.extend(records)
        selection_skips.extend(skips)
        return selection

    runner = BacktestRunner(
        spy,
        selection_loader,
        service.option_quote,
        starting_cash=service.settings.starting_cash,
        risk_fraction=service.settings.risk_fraction,
        holding_days=service.settings.holding_trading_days,
    )
    result = runner.run(start, end)
    result.rankings.extend(rankings)
    result.skips.extend(selection_skips)
    output = service.settings.reports_dir / "backtest" / f"{start}_{end}"
    config = service.settings.model_dump(exclude={"marketdata_token"})
    write_backtest_report(result, output, config, {"spy": spy_metadata})
    print(f"backtest report: {output}")
    return result
