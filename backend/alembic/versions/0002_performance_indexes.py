"""Add composite and partial PostgreSQL indexes for hot analytics, ML, and Beat queries.

Revision ID: 0002_performance_indexes
Revises: 0001_initial_schema
Create Date: 2026-12-09 23:50:00
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_performance_indexes"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_datasets_company_dept", "datasets", ["company_id", "department"])
    op.create_index(
        "ix_ml_models_active_lookup",
        "ml_models",
        ["company_id", "task_type", "is_active"],
    )
    op.create_index(
        "ix_notifications_company_cat_created",
        "notifications",
        ["company_id", "category", "created_at"],
    )
    op.create_index(
        "ix_reports_next_run",
        "reports",
        ["next_run_at"],
        postgresql_where=sa.text("next_run_at IS NOT NULL"),
    )
    op.create_index("ix_audit_logs_action_created", "audit_logs", ["action", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_action_created", table_name="audit_logs")
    op.drop_index("ix_reports_next_run", table_name="reports")
    op.drop_index("ix_notifications_company_cat_created", table_name="notifications")
    op.drop_index("ix_ml_models_active_lookup", table_name="ml_models")
    op.drop_index("ix_datasets_company_dept", table_name="datasets")
