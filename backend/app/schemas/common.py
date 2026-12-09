from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ErrorDetail(BaseModel):
    code: str
    message: str


class PaginationMeta(BaseModel):
    page: int
    limit: int
    total: int


class APIResponse(BaseModel, Generic[T]):
    success: bool = True
    data: T | None = None
    meta: PaginationMeta | None = None
    error: ErrorDetail | None = None


def ok(data: T, meta: PaginationMeta | None = None) -> APIResponse[T]:
    return APIResponse(success=True, data=data, meta=meta, error=None)
