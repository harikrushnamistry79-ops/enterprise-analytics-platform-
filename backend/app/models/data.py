from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.models.enums import AnalysisType, DatasetStatus, JobStatus, JobType, SourceType

if TYPE_CHECKING:
    from app.models.tenant import Company


class DataSource(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """External database, API, upload channel, or Kafka stream configured for a company."""

    __tablename__ = "data_sources"
    __table_args__ = (
        Index("ix_data_sources_company_type", "company_id", "source_type"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[SourceType] = mapped_column(
        str_enum(SourceType, "source_type"),
        nullable=False,
    )
    # Encrypted JSON credentials (never exposed in plain API responses)
    encrypted_config: Mapped[str | None] = mapped_column(Text, nullable=True)
    sync_schedule: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    company: Mapped[Company] = relationship(back_populates="data_sources")
    datasets: Mapped[list[Dataset]] = relationship(back_populates="source")


class Dataset(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Registered dataset across Bronze (raw), Silver (cleaned), and Gold (aggregated) layers."""

    __tablename__ = "datasets"
    __table_args__ = (
        Index("ix_datasets_company_status", "company_id", "status"),
        Index("ix_datasets_company_created", "company_id", "created_at"),
        Index("ix_datasets_company_dept", "company_id", "department"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("data_sources.id", ondelete="SET NULL"),
        nullable=True,
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str] = mapped_column(String(100), nullable=False, default="General")
    file_format: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    silver_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    gold_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    column_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    schema_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[DatasetStatus] = mapped_column(
        str_enum(DatasetStatus, "dataset_status"),
        nullable=False,
        default=DatasetStatus.RAW,
    )
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    company: Mapped[Company] = relationship(back_populates="datasets")
    source: Mapped[DataSource | None] = relationship(back_populates="datasets")
    jobs: Mapped[list[ProcessingJob]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )
    analytics_results: Mapped[list[AnalyticsResult]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )


class ProcessingJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Execution telemetry for PySpark batch, streaming, sync, and ML training jobs."""

    __tablename__ = "processing_jobs"
    __table_args__ = (
        Index("ix_processing_jobs_company_status", "company_id", "status"),
        Index("ix_processing_jobs_company_created", "company_id", "created_at"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    triggered_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_type: Mapped[JobType] = mapped_column(
        str_enum(JobType, "job_type"),
        nullable=False,
    )
    engine: Mapped[str] = mapped_column(String(50), nullable=False, default="pyspark")
    status: Mapped[JobStatus] = mapped_column(
        str_enum(JobStatus, "job_status"),
        nullable=False,
        default=JobStatus.QUEUED,
    )
    records_in: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    records_out: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    records_dropped: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    duration_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    dataset: Mapped[Dataset | None] = relationship(back_populates="jobs")


class AnalyticsResult(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Persisted descriptive, diagnostic, trend, and correlation outputs per tenant."""

    __tablename__ = "analytics_results"
    __table_args__ = (
        Index("ix_analytics_results_company_type", "company_id", "analysis_type"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    analysis_type: Mapped[AnalysisType] = mapped_column(
        str_enum(AnalysisType, "analysis_type"),
        nullable=False,
    )
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    dataset: Mapped[Dataset] = relationship(back_populates="analytics_results")
