from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class AssistantQueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    dataset_id: UUID | None = None
    session_id: str | None = Field(default=None, max_length=64)


class AssistantChartSpec(BaseModel):
    chart_type: str = "bar"
    title: str = ""
    x_key: str = "label"
    y_key: str = "value"
    data: list[dict[str, Any]] = Field(default_factory=list)


class AssistantQueryResponse(BaseModel):
    session_id: str
    question: str
    answer: str
    generated_sql: str | None = None
    rows: list[dict[str, Any]] = Field(default_factory=list)
    chart: AssistantChartSpec | None = None
    provider_used: str = "analytical_planner"


class AssistantSessionItem(BaseModel):
    session_id: str
    updated_at: str
    messages: list[dict[str, Any]] = Field(default_factory=list)
