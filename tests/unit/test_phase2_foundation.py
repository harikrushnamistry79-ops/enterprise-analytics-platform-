from __future__ import annotations

import uuid

import pytest

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    verify_password,
)
from app.models import Base
from app.models.enums import IndustryType, RoleName


def test_all_15_core_tables_registered() -> None:
    expected_tables = {
        "subscription_plans",
        "companies",
        "permissions",
        "roles",
        "role_permissions",
        "users",
        "data_sources",
        "datasets",
        "processing_jobs",
        "analytics_results",
        "ml_models",
        "predictions",
        "reports",
        "notifications",
        "audit_logs",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))


def test_settings_url_generation_and_prod_guard() -> None:
    dev_settings = Settings(APP_ENV="development")
    assert "asyncpg" in dev_settings.effective_database_url
    assert "platform_app" in dev_settings.effective_database_url
    assert "postgres" in dev_settings.effective_migration_url
    assert "analytics_reader" in dev_settings.effective_readonly_database_url

    with pytest.raises(ValueError):
        Settings(APP_ENV="production")


def test_password_jwt_and_fernet_helpers() -> None:
    hashed = hash_password("StrongPass123!")
    assert hashed != "StrongPass123!"
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass!", hashed) is False

    user_id = str(uuid.uuid4())
    company_id = str(uuid.uuid4())
    token = create_access_token(subject=user_id, company_id=company_id, role=RoleName.ANALYST.value)
    decoded = decode_token(token)
    assert decoded["sub"] == user_id
    assert decoded["company_id"] == company_id
    assert decoded["role"] == "analyst"

    encrypted = encrypt_secret('{"host":"db.example.com","password":"secret"}')
    assert "secret" not in encrypted
    assert "db.example.com" in decrypt_secret(encrypted)


def test_supported_industries_count() -> None:
    assert len(list(IndustryType)) == 8
