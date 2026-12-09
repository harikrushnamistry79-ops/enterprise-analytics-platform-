FROM node:22-alpine AS frontend_builder

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci

COPY frontend/ ./
ENV VITE_API_BASE_URL=/api/v1 \
    VITE_WS_BASE_URL=
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app \
    FRONTEND_DIST_DIR=/app/frontend_dist \
    PORT=8000

WORKDIR /app

COPY backend/pyproject.toml backend/requirements.txt ./
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libpq5 \
    curl \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir --prefer-binary -r requirements.txt \
    && apt-get purge -y --auto-remove build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/ ./
COPY data_engineering/ ./data_engineering/
COPY ml/ ./ml/
COPY --from=frontend_builder /frontend/dist /app/frontend_dist

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && if [ \"$SEED_DEMO_DATA\" = \"true\" ]; then python -m app.db.seed --with-demo; else python -m app.db.seed; fi && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
