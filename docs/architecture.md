# System Architecture Guide

## Overview

The **Enterprise Big Data Analytics & Automation Platform** separates the **Control Plane** (FastAPI, PostgreSQL 16, MongoDB 7, Redis 7) from the **Distributed Compute & Streaming Plane** (Apache Spark 3.5, Apache Kafka 3.8 KRaft, Celery Workers, MinIO S3A Data Lake).

## Core Architectural Pillars

1. **Multi-Tenant Defense-in-Depth (`backend/app/core/database.py`, `0001_initial_schema_and_rls.py`)**
   - Every tenant-owned PostgreSQL table includes `company_id` and `FORCE ROW LEVEL SECURITY`.
   - Authenticated routes execute inside `tenant_rls_session(company_id)` which binds `app.current_company_id` via parameterized `SELECT set_config('app.current_company_id', :cid, true)`.
   - Platform SuperAdmin operations are gated by the `admin:platform` RBAC permission (`get_platform_db`).

2. **Medallion Lakehouse (`data_engineering/spark/jobs/`)**
   - **Bronze**: Immutable raw CSV/XLSX/JSON files and DB/API snapshots stored in `s3a://datalake/bronze/company_<id>/dataset_<id>/`.
   - **Silver**: Cleaned, normalized, deduplicated, Snappy-compressed Parquet partitioned by `_ingested_year_month`.
   - **Gold**: Aggregated KPI marts materialized into Gold Parquet and PostgreSQL `analytics_results`.

3. **Real-Time Streaming (`data_engineering/spark/streaming/`, `backend/app/api/v1/realtime.py`)**
   - Events flow into Kafka KRaft topic `tenant.events` partitioned by `company_id`.
   - Spark Structured Streaming computes micro-batch anomaly alerts, writes `Notification` records to PostgreSQL, and publishes live updates over Redis Pub/Sub (`ws:channel:company:<id>`) to `/ws/v1/stream`.

4. **7-Task ML Studio (`ml/`)**
   - Unified `ColumnTransformer` + `Pipeline` trainers for Sales Forecasting, Customer Churn, Fraud/Anomaly Detection, Customer Segmentation, Demand Forecasting, Item Recommendations, and Employee Performance, with joblib bundles and Seaborn PNG charts versioned in MinIO.

5. **Guardrailed AI BI Assistant (`backend/app/services/ai_assistant/`)**
   - Uses local Ollama (or optional OpenAI-compatible endpoint) + deterministic analytical planner.
   - All generated SQL passes through `sqlglot` AST validation (`SELECT`-only, allowlisted analytics tables, blocked unsafe Postgres functions, max `LIMIT 200`) and executes as read-only role `analytics_reader` with a 4s `statement_timeout`.

6. **Automated Reporting (`backend/app/services/reporting/`, `backend/app/workers/`)**
   - Celery Beat checks due `daily`, `weekly`, and `monthly` reports every 15 minutes, generating ReportLab PDFs or OpenPyXL Excel workbooks, archiving to MinIO, and dispatching emails via Mailpit/SMTP.
