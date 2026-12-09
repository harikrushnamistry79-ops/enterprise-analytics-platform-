from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote_plus

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Centralized application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_ENV_FILE), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "Enterprise Big Data Analytics & Automation Platform"
    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Security
    JWT_SECRET_KEY: str = "dev-only-replace-with-at-least-32-chars-random-secret-key"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CREDENTIALS_ENCRYPTION_KEY: str = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="

    # PostgreSQL
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "enterprise_analytics"
    POSTGRES_SUPERUSER: str = "postgres"
    POSTGRES_SUPERUSER_PASSWORD: str = "postgres_dev_password"
    POSTGRES_APP_USER: str = "platform_app"
    POSTGRES_APP_PASSWORD: str = "platform_app_dev_password"
    POSTGRES_READONLY_USER: str = "analytics_reader"
    POSTGRES_READONLY_PASSWORD: str = "analytics_reader_dev_password"

    DATABASE_URL: str = ""
    DATABASE_SYNC_URL: str = ""
    DATABASE_MIGRATION_URL: str = ""
    DATABASE_READONLY_URL: str = ""

    # MongoDB
    MONGO_HOST: str = "localhost"
    MONGO_PORT: int = 27017
    MONGO_ROOT_USER: str = "mongoadmin"
    MONGO_ROOT_PASSWORD: str = "mongo_dev_password"
    MONGO_DB: str = "analytics_nosql"
    MONGO_URL: str = ""

    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str = ""
    REDIS_DB_CACHE: int = 0
    REDIS_DB_BROKER: int = 1
    REDIS_DB_BACKEND: int = 2
    REDIS_URL: str = ""

    # MinIO / S3-Compatible Storage
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ROOT_USER: str = "minioadmin"
    MINIO_ROOT_PASSWORD: str = "minio_dev_password"
    MINIO_BUCKET: str = "datalake"
    MINIO_USE_SSL: bool = False
    MINIO_REGION: str = "us-east-1"

    # SMTP / Email
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@enterprise-analytics.local"
    SMTP_USE_TLS: bool = False

    # Kafka & Spark
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_EVENTS_TOPIC: str = "tenant.events"
    SPARK_MASTER: str = "local[*]"
    SPARK_APP_NAME: str = "EnterpriseAnalyticsSpark"

    # AI BI Assistant
    LLM_PROVIDER: str = "ollama"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5-coder:7b"
    LLM_API_KEY: str = ""

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        if self.APP_ENV == "production":
            if self.JWT_SECRET_KEY.startswith("dev-only-") or len(self.JWT_SECRET_KEY) < 32:
                raise ValueError("JWT_SECRET_KEY must be a strong 32+ character secret in production.")
            if self.CREDENTIALS_ENCRYPTION_KEY == "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=":
                raise ValueError("CREDENTIALS_ENCRYPTION_KEY must be rotated in production.")
        return self

    def _build_pg_url(self, driver: str, user: str, password: str) -> str:
        encoded_user = quote_plus(user)
        encoded_pass = quote_plus(password)
        return (
            f"postgresql+{driver}://{encoded_user}:{encoded_pass}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @staticmethod
    def _normalize_pg_driver(url: str, driver: str) -> str:
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        for prefix in ("postgresql+asyncpg://", "postgresql+psycopg://", "postgresql+psycopg2://", "postgresql://"):
            if url.startswith(prefix):
                return f"postgresql+{driver}://" + url[len(prefix) :]
        return url

    @property
    def effective_database_url(self) -> str:
        """Async URL using runtime role (or normalized DATABASE_URL in PaaS environments)."""
        if self.DATABASE_URL:
            return self._normalize_pg_driver(self.DATABASE_URL, "asyncpg")
        return self._build_pg_url("asyncpg", self.POSTGRES_APP_USER, self.POSTGRES_APP_PASSWORD)

    @property
    def effective_sync_database_url(self) -> str:
        """Sync URL using psycopg for Celery / PySpark / reporting jobs."""
        if self.DATABASE_SYNC_URL:
            return self._normalize_pg_driver(self.DATABASE_SYNC_URL, "psycopg")
        if self.DATABASE_URL:
            return self._normalize_pg_driver(self.DATABASE_URL, "psycopg")
        return self._build_pg_url("psycopg", self.POSTGRES_APP_USER, self.POSTGRES_APP_PASSWORD)

    @property
    def effective_migration_url(self) -> str:
        """Async URL using owner/superuser role for Alembic DDL migrations."""
        if self.DATABASE_MIGRATION_URL:
            return self._normalize_pg_driver(self.DATABASE_MIGRATION_URL, "asyncpg")
        if self.DATABASE_URL:
            return self._normalize_pg_driver(self.DATABASE_URL, "asyncpg")
        return self._build_pg_url(
            "asyncpg", self.POSTGRES_SUPERUSER, self.POSTGRES_SUPERUSER_PASSWORD
        )

    @property
    def effective_readonly_database_url(self) -> str:
        """Read-only async URL reserved for the AI BI Assistant."""
        if self.DATABASE_READONLY_URL:
            return self._normalize_pg_driver(self.DATABASE_READONLY_URL, "asyncpg")
        if self.DATABASE_URL:
            return self._normalize_pg_driver(self.DATABASE_URL, "asyncpg")
        return self._build_pg_url(
            "asyncpg", self.POSTGRES_READONLY_USER, self.POSTGRES_READONLY_PASSWORD
        )

    @property
    def effective_mongo_url(self) -> str:
        if self.MONGO_URL:
            return self.MONGO_URL
        user = quote_plus(self.MONGO_ROOT_USER)
        password = quote_plus(self.MONGO_ROOT_PASSWORD)
        return (
            f"mongodb://{user}:{password}@{self.MONGO_HOST}:{self.MONGO_PORT}"
            f"/{self.MONGO_DB}?authSource=admin"
        )

    @property
    def effective_redis_url(self) -> str:
        if self.REDIS_URL:
            return self.REDIS_URL
        auth = f":{quote_plus(self.REDIS_PASSWORD)}@" if self.REDIS_PASSWORD else ""
        return f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB_CACHE}"

    @property
    def celery_broker_url(self) -> str:
        if self.REDIS_URL:
            return self.REDIS_URL
        auth = f":{quote_plus(self.REDIS_PASSWORD)}@" if self.REDIS_PASSWORD else ""
        return f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB_BROKER}"

    @property
    def celery_result_backend(self) -> str:
        if self.REDIS_URL:
            return self.REDIS_URL
        auth = f":{quote_plus(self.REDIS_PASSWORD)}@" if self.REDIS_PASSWORD else ""
        return f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB_BACKEND}"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
