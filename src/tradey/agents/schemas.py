from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class MarketContext(BaseModel):
    symbol: str
    last_price: float
    open_price: float
    high_price: float
    low_price: float
    prev_close_price: float
    mode: Literal["SIMULATE", "REAL"]


class AgentSignal(BaseModel):
    agent_name: str
    direction: Literal["BUY", "SELL", "HOLD"]
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str
    timestamp: str


class PipelineOutput(BaseModel):
    signals: list[AgentSignal]
    risk_approved: bool
    risk_reasoning: str
    final_action: Literal["BUY", "SELL", "HOLD", "BLOCKED"]
