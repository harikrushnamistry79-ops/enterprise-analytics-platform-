from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

TenantAssignableRole = Literal["admin", "manager", "analyst", "employee"]


class UserInviteRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    department: str = Field(default="General", min_length=2, max_length=100)
    role: TenantAssignableRole = "analyst"
    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateRequest(BaseModel):
    role: TenantAssignableRole | None = None
    department: str | None = Field(default=None, min_length=2, max_length=100)
    is_active: bool | None = None


class UserListItem(BaseModel):
    id: UUID
    company_id: UUID
    email: EmailStr
    full_name: str
    department: str
    role: str
    is_verified: bool
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime
