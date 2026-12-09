# API Reference (`/api/v1` & `/ws/v1`)

All REST endpoints return a uniform JSON envelope:

```json
{
  "success": true,
  "data": {},
  "meta": { "page": 1, "limit": 25, "total": 100 },
  "error": null
}
```

Interactive OpenAPI documentation is served automatically at `/docs` and `/redoc` when FastAPI is running.

## Endpoint Catalog

### System
- `GET /api/v1/health` — Checks live connectivity for PostgreSQL, MongoDB, Redis, and MinIO.

### Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/register` — Registers new company + initial Admin user (sends verification token).
- `POST /api/v1/auth/verify-email` — Marks user email verified.
- `POST /api/v1/auth/login` — Issues JWT access + refresh tokens and returns user permissions.
- `POST /api/v1/auth/refresh` — Rotates refresh token (revokes old `jti` in Redis).
- `POST /api/v1/auth/logout` — Revokes active JWT `jti` in Redis.
- `POST /api/v1/auth/forgot-password` & `POST /api/v1/auth/reset-password` — Time-limited reset flow.
- `GET /api/v1/auth/me` — Returns current authenticated user summary & permissions.

### Companies & Users (`/api/v1/companies`, `/api/v1/users`)
- `GET /api/v1/companies/industries` — Lists all 8 industry templates.
- `GET /api/v1/companies/current`, `POST /api/v1/companies/onboard`, `PATCH /api/v1/companies/current`.
- `GET /api/v1/users`, `POST /api/v1/users/invite`, `PATCH /api/v1/users/{id}`, `DELETE /api/v1/users/{id}`.

### Data Ingestion & Datasets (`/api/v1/ingest`, `/api/v1/datasets`)
- `POST /api/v1/ingest/upload` — Multipart upload (`.csv`, `.xlsx`, `.json`) with magic-byte validation, quota check, MinIO Bronze upload, and profiling.
- `GET /api/v1/ingest/history` — Recent tenant uploads.
- `POST /api/v1/ingest/sources`, `GET /api/v1/ingest/sources`, `POST /api/v1/ingest/sources/{id}/sync`, `DELETE /api/v1/ingest/sources/{id}` — Fernet-encrypted PostgreSQL/REST API connectors.
- `POST /api/v1/ingest/events` — JSON real-time event ingestion.
- `GET /api/v1/datasets`, `GET /api/v1/datasets/{id}`, `GET /api/v1/datasets/{id}/preview`, `GET /api/v1/datasets/{id}/profile`, `DELETE /api/v1/datasets/{id}`.

### Big Data Processing & Streaming (`/api/v1/jobs`, `/api/v1/realtime`, `/ws/v1/stream`)
- `GET /api/v1/jobs`, `GET /api/v1/jobs/{id}`, `POST /api/v1/jobs/trigger/{dataset_id}`, `POST /api/v1/jobs/{id}/cancel`.
- `GET /api/v1/realtime/status`, `GET /api/v1/realtime/events`, `GET /api/v1/realtime/alerts`, `POST /api/v1/realtime/alerts/{id}/read`, `POST /api/v1/realtime/simulator/burst`.
- `WS /ws/v1/stream?token=<access_jwt>` — Tenant-isolated Redis Pub/Sub live event stream.

### Analytics, ML, AI Assistant & Reports
- `GET /api/v1/analytics/dashboard` (Redis-cached KPI overview).
- `GET /api/v1/analytics/descriptive/{id}`, `/diagnostic/{id}`, `/correlations/{id}`, `/trends/{id}`, `/compare/{id}`.
- `GET /api/v1/ml/models`, `POST /api/v1/ml/train`, `POST /api/v1/ml/models/{id}/activate`, `POST /api/v1/ml/models/{id}/predict`, `GET /api/v1/ml/predictions`, `GET /api/v1/ml/models/{id}/chart`.
- `POST /api/v1/assistant/query`, `GET /api/v1/assistant/history`, `DELETE /api/v1/assistant/history/{session_id}`.
- `GET /api/v1/reports`, `POST /api/v1/reports/generate`, `POST /api/v1/reports/{id}/run`, `GET /api/v1/reports/{id}/download`, `DELETE /api/v1/reports/{id}`.

### Admin Governance (`/api/v1/admin`)
- `GET /api/v1/admin/overview`, `GET /api/v1/admin/companies`, `PATCH /api/v1/admin/companies/{id}`.
- `GET /api/v1/admin/plans`, `PATCH /api/v1/admin/plans/{id}`.
- `GET /api/v1/admin/jobs`, `GET /api/v1/admin/datasets`, `GET /api/v1/admin/audit-logs`.
- `GET /api/v1/admin/permissions`, `GET /api/v1/admin/roles`, `PUT /api/v1/admin/roles/{id}/permissions`.
