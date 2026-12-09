# Installation & Setup Guide

This guide explains **every installation and setup command** for running the full Enterprise Big Data Analytics & Automation Platform locally (hybrid mode) or via full Docker Compose.

---

## 1. Install Prerequisites (Windows PowerShell)

Your system requires:
- **Node.js 22+ / 24** (`node --version`) and **npm**
- **Git** (`git --version`)
- **Python 3.12 (64-bit)** (full binary wheel support for PySpark 3.5, XGBoost, Scikit-learn):
  ```powershell
  winget install -e --id Python.Python.3.12
  ```
- **Docker Desktop for Windows (WSL 2 Backend)**:
  ```powershell
  winget install -e --id Docker.DockerDesktop
  ```

---

## 2. Configure Environment Variables

```powershell
Copy-Item .env.example .env
```

---

## 3. Start Backing Databases & Big Data Stack

Core services (PostgreSQL 16, MongoDB 7, Redis 7, MinIO, Mailpit):
```powershell
docker compose -f infrastructure/compose/docker-compose.yml --env-file .env up -d
```

Optional Big Data + Streaming services (Kafka KRaft, Spark Master/Worker/Streaming, Celery Worker & Beat):
```powershell
docker compose -f infrastructure/compose/docker-compose.yml -f infrastructure/compose/docker-compose.bigdata.yml --env-file .env up -d --build
```

---

## 4. Install Python Dependencies & Migrate Database

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"

alembic upgrade head
python -m app.db.seed --with-demo
```
*Dev demo credentials created only when `--with-demo` is passed*:
- SuperAdmin: `superadmin@datapulse.local` / `Demo1234!`
- Company Admin: `admin@apexdemo.local` / `Demo1234!`
- Analyst: `analyst@apexdemo.local` / `Demo1234!`
- Manager: `manager@apexdemo.local` / `Demo1234!`

---

## 5. Run Backend, Frontend, and Tests

Start FastAPI:
```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Start Frontend (inside `frontend/`):
```powershell
cd frontend
npm install
npm run dev
```

Run tests & benchmarks:
```powershell
# Backend unit, security, contract, and ML suites
pytest tests/unit tests/security tests/integration tests/performance

# Live PostgreSQL RLS test (when Postgres container is up)
$env:RUN_INTEGRATION_TESTS="1"; pytest tests/integration/test_rls_isolation_pg.py

# Synthetic 250k-row analytics & ML benchmark
python scripts/benchmark_synthetic.py --rows 250000

# Frontend tests & TypeScript check
cd frontend
npm test
npm run typecheck
```
