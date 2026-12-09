# Enterprise Big Data Analytics & Automation Platform

A production-structured, multi-tenant Big Data Analytics, Machine Learning, Real-Time Streaming, Guardrailed AI BI, and Automated Reporting SaaS platform built with **FastAPI**, **React + TypeScript**, **Apache Spark (PySpark)**, **Apache Kafka (KRaft)**, **PostgreSQL 16 (Row-Level Security)**, **MongoDB 7**, **Redis 7**, **Scikit-learn / XGBoost**, and **MinIO**.

## Completed Platform Capabilities (Phases 1–14)

- **Multi-Tenant Authentication & RBAC**: Argon2id password hashing, JWT access/refresh rotation + Redis revocation, email verification/reset, PostgreSQL `FORCE ROW LEVEL SECURITY`, and 5 system roles (`super_admin`, `admin`, `manager`, `analyst`, `employee`).
- **Multi-Source Data Ingestion**: Validated `.csv`, `.xlsx`, `.json` uploads to MinIO Bronze, Fernet-encrypted external PostgreSQL & SSRF-protected REST API connectors, schema/quality profiling, and MongoDB preview storage.
- **Distributed PySpark Medallion Pipeline**: `Bronze -> Silver -> Gold` cleaning, normalization, deduplication, median/categorical imputation, partitioned Parquet storage, and Celery job orchestration.
- **Real-Time Streaming & Alerts**: Kafka KRaft topic ingestion, Spark Structured Streaming micro-batch anomaly detection, PostgreSQL alerts, and tenant-scoped Redis Pub/Sub -> WebSocket (`/ws/v1/stream`) live UI updates.
- **Analytics Studio & Interactive Dashboard**: Descriptive, diagnostic (IQR/Z-score), Pearson correlation, linear trend forecasting, comparative breakdowns, and Redis-cached KPI dashboards.
- **7-Task Machine Learning Studio**: Sales forecasting, churn prediction, fraud/anomaly detection, customer segmentation, demand forecasting, product recommendation, and employee performance analysis with MinIO versioning & Seaborn evaluation charts.
- **Guardrailed AI BI Assistant**: Local Ollama / pluggable LLM + `sqlglot` AST SQL firewall (`SELECT`-only, allowlisted tables, read-only `analytics_reader` role, 4s timeout) + Recharts visual answers.
- **Automated Reporting & SuperAdmin Console**: Daily/weekly/monthly ReportLab PDF & OpenPyXL Excel reports via Celery Beat + Mailpit/SMTP, plus SuperAdmin tenant/plan governance, RBAC permissions matrix, and audit log viewer.

## Documentation

- [Installation Guide](docs/installation-guide.md)
- [System Architecture](docs/architecture.md)
- [API Reference](docs/api-reference.md)
- [Deployment Guide](docs/deployment-guide.md)
- [Industry Templates](docs/industry-templates.md)

## Quick Start (Full Docker Stack)

```bash
cp .env.example .env
docker compose -f infrastructure/compose/docker-compose.prod.yml --env-file .env up -d --build
```
