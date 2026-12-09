from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import NotificationSeverity


class StreamEventIngestItem(BaseModel):
    event_id: str | None = None
    event_type: Literal["order", "payment", "anomaly", "sensor", "login"] = "order"
    department: str = Field(default="General", max_length=100)
    amount: float = Field(default=0.0, ge=0.0)
    velocity_1h: int = Field(default=1, ge=0)
    summary: str = Field(default="Incoming business event", max_length=400)
    is_simulated: bool = False


class StreamIngestBatchRequest(BaseModel):
    events: list[StreamEventIngestItem] = Field(min_length=1, max_length=500)


class SimulatorBurstRequest(BaseModel):
    count: int = Field(default=8, ge=1, le=50)


class StreamDispatchResponse(BaseModel):
    accepted_count: int
    flagged_count: int
    transport: str
    events: list[dict[str, Any]]


class RealtimeStatusResponse(BaseModel):
    kafka_connected: bool
    topic: str
    total_events: int
    anomaly_count: int
    total_amount: float


class AnomalyAlertSummary(BaseModel):
    id: UUID
    severity: NotificationSeverity
    title: str
    message: str
    is_read: bool
    is_simulated: bool
    created_at: datetime
