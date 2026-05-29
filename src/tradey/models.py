from dataclasses import dataclass, field


@dataclass(frozen=True)
class MoomooConfig:
    host: str
    port: int
    trade_env: str
    security_firm: str
    trade_password_plain: str = field(repr=False)


@dataclass(frozen=True)
class TradingConfig:
    watch_symbol: str
    max_position_value_rm: float
    max_daily_loss_rm: float
    require_manual_approval_live: bool
    lot_size: int
    quote_timeout_seconds: float


@dataclass(frozen=True)
class AppConfig:
    moomoo: MoomooConfig
    trading: TradingConfig


@dataclass(frozen=True)
class QuoteSnapshot:
    symbol: str
    last_price: float
    open_price: float
    high_price: float
    low_price: float
    prev_close_price: float


@dataclass(frozen=True)
class RiskDecision:
    allowed: bool
    reason: str


@dataclass(frozen=True)
class AgentRecommendation:
    direction: str
    confidence: float
    reasoning: str
    risk_approved: bool


@dataclass(frozen=True)
class OrderIntent:
    idempotency_key: str
    created_at_utc: str
    mode: str
    symbol: str
    side: str
    quantity: int
    reference_price: float
    risk_reasoning: str
    signal_summary: str


@dataclass(frozen=True)
class AccountSnapshot:
    account_id: str
    currency: str
    total_assets: float | None
    cash: float | None
    market_value: float | None


@dataclass(frozen=True)
class PositionSnapshot:
    symbol: str
    quantity: float
    market_value: float | None
    unrealized_pl: float | None


@dataclass(frozen=True)
class ExecutionAcknowledgement:
    idempotency_key: str
    state: str
    mode: str
    acknowledged_at_utc: str
    reason: str
