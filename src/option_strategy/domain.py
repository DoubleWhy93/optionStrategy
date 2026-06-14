from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass(frozen=True)
class DailyBar:
    session: date
    close: float


@dataclass(frozen=True)
class Distribution:
    ex_date: date
    amount: float


@dataclass(frozen=True)
class OptionQuote:
    option_symbol: str
    quote_date: date
    updated_at: datetime
    underlying_price: float
    strike: float
    expiration: date
    dte: int
    bid: float
    ask: float
    midpoint: float
    open_interest: int | None = None
    volume: int | None = None
    implied_volatility: float | None = None
    delta: float | None = None


@dataclass(frozen=True)
class HistoricalOutcome:
    start_date: date
    end_date: date
    spy_return: float
    vix_change: float


@dataclass(frozen=True)
class CandidateMetrics:
    option_symbol: str
    expected_return: float
    expected_downside: float
    adjusted_downside: float
    probability_of_profit: float
    average_loss_when_losing: float
    risk_adjusted_score: float
    return_percentiles: dict[str, float] = field(default_factory=dict)
    zero_observed_downside: bool = False


@dataclass(frozen=True)
class SelectionDecision:
    evaluation_date: date
    selected_option_symbol: str | None
    reason: str
    metrics: CandidateMetrics | None = None


@dataclass(frozen=True)
class Position:
    option_symbol: str
    entry_date: date
    exit_date: date
    contracts: int
    entry_ask: float


@dataclass(frozen=True)
class ClosedTrade:
    position: Position
    exit_bid: float
    proceeds: float
    profit: float
    return_fraction: float


@dataclass(frozen=True)
class PortfolioSnapshot:
    session: date
    cash: float
    open_position_value: float
    portfolio_value: float
