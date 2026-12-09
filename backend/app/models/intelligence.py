from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.models.enums import (
    MLTaskType,
    NotificationCategory,
    NotificationSeverity,
    ReportFormat,
    ReportType,
)


class MLModel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Versioned ML model metadata and evaluation telemetry."""

    __tablename__ = "ml_models"
    __table_args__ = (
        Index("ix_ml_models_company_task", "company_id", "task_type"),
        Index("ix_ml_models_active_lookup", "company_id", "task_type", "is_active"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("datasets.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    task_type: Mapped[MLTaskType] = mapped_column(
        str_enum(MLTaskType, "ml_task_type"),
        nullable=False,
    )
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    artifact_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    feature_columns: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    predictions: Mapped[list[Prediction]] = relationship(
        back_populates="model", cascade="all, delete-orphan"
    )


class Prediction(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Inference log linking input summaries, predicted outputs, and confidence scores."""

    __tablename__ = "predictions"
    __table_args__ = (
        Index("ix_predictions_company_created", "company_id", "created_at"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ml_models.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("datasets.id", ondelete="SET NULL"),
        nullable=True,
    )
    input_summary: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    prediction_output: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    model: Mapped[MLModel] = relationship(back_populates="predictions")


class Report(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Scheduled or ad-hoc PDF/Excel executive report definitions and generated artifacts."""

    __tablename__ = "reports"
    __table_args__ = (
        Index("ix_reports_company_type", "company_id", "report_type"),
        Index(
            "ix_reports_next_run",
            "next_run_at",
            postgresql_where=text("next_run_at IS NOT NULL"),
        ),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    report_type: Mapped[ReportType] = mapped_column(
        str_enum(ReportType, "report_type"),
        nullable=False,
    )
    format: Mapped[ReportFormat] = mapped_column(
        str_enum(ReportFormat, "report_format"),
        nullable=False,
    )
    cron_expression: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recipient_emails: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    artifact_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """In-app and streaming alert notifications scoped to company/user."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_company_unread", "company_id", "is_read"),
        Index("ix_notifications_company_cat_created", "company_id", "category", "created_at"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    severity: Mapped[NotificationSeverity] = mapped_column(
        str_enum(NotificationSeverity, "notification_severity"),
        nullable=False,
        default=NotificationSeverity.INFO,
    )
    category: Mapped[NotificationCategory] = mapped_column(
        str_enum(NotificationCategory, "notification_category"),
        nullable=False,
        default=NotificationCategory.SYSTEM,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class AuditLog(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Immutable security and compliance audit trail across tenants and admin actions."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_company_created", "company_id", "created_at"),
        Index("ix_audit_logs_action_created", "action", "created_at"),
    )

    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
