from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.models.enums import CompanyStatus, IndustryType

if TYPE_CHECKING:
    from app.models.auth import Role, User
    from app.models.data import DataSource, Dataset


class SubscriptionPlan(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """SaaS subscription tier defining storage, user, streaming, and AI quotas."""

    __tablename__ = "subscription_plans"

    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    max_storage_mb: Mapped[int] = mapped_column(Integer, nullable=False, default=1024)
    max_rows_per_dataset: Mapped[int] = mapped_column(Integer, nullable=False, default=1_000_000)
    max_users: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    streaming_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ai_queries_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    price_monthly: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    companies: Mapped[list[Company]] = relationship(back_populates="plan")


class Company(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tenant organization owning isolated datasets, models, dashboards, and users."""

    __tablename__ = "companies"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    industry: Mapped[IndustryType] = mapped_column(
        str_enum(IndustryType, "industry_type"),
        nullable=False,
        default=IndustryType.IT_COMPANIES,
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscription_plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[CompanyStatus] = mapped_column(
        str_enum(CompanyStatus, "company_status"),
        nullable=False,
        default=CompanyStatus.ONBOARDING,
    )
    settings_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    plan: Mapped[SubscriptionPlan] = relationship(back_populates="companies")
    users: Mapped[list[User]] = relationship(back_populates="company", cascade="all, delete-orphan")
    roles: Mapped[list[Role]] = relationship(back_populates="company", cascade="all, delete-orphan")
    data_sources: Mapped[list[DataSource]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    datasets: Mapped[list[Dataset]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
