# Deployment Guide

## 1. Preparing Production Secrets

Before deploying with Docker Compose or on a cloud VM, copy `.env.example` to `.env` and replace all placeholder secrets:

```bash
cp .env.example .env
python -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print('CREDENTIALS_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

Set `APP_ENV=production`, `DEBUG=false`, and strong passwords for `POSTGRES_*`, `MONGO_ROOT_PASSWORD`, and `MINIO_ROOT_PASSWORD`.

## 2. Full-Stack Docker Deployment (Single Command)

Run the complete production stack (PostgreSQL 16, MongoDB 7, Redis 7, MinIO, Mailpit, Kafka KRaft, Alembic Migrate/Seed, FastAPI, Celery Worker/Beat, Spark Master/Worker/Streaming, and React + Nginx):

```bash
docker compose -f infrastructure/compose/docker-compose.prod.yml --env-file .env up -d --build
```

Verify container status:

```bash
docker compose -f infrastructure/compose/docker-compose.prod.yml ps
```

- Web UI & Reverse Proxy: `http://localhost` (or `http://<server-ip>:${FRONTEND_PORT:-80}`)
- Healthcheck: `http://localhost/api/v1/health`
- Mailpit Inbox (dev email viewer): `http://localhost:8025`

## 3. Cloud Production Considerations

1. **TLS Termination**: Place Caddy, Traefik, or a cloud Application Load Balancer (AWS ALB / Cloudflare Tunnel) in front of Nginx port `80` with Let's Encrypt HTTPS certificates. Set `BACKEND_CORS_ORIGINS` and `FRONTEND_URL` to your HTTPS domain.
2. **Managed Storage & Databases**: Swap containerized Postgres/Mongo/Redis/MinIO by overriding `DATABASE_URL`, `MONGO_URL`, `REDIS_URL`, and `MINIO_ENDPOINT` (e.g., AWS RDS, ElastiCache, and S3) without modifying application code.
3. **Horizontal Compute Scaling**:
   - Scale Spark workers (`docker compose ... up -d --scale spark-worker=3`) for multi-million-row batch throughput.
   - Scale Celery workers (`--scale celery-worker=3`) for concurrent ML training and report generation.
4. **Local Free AI Assistant**: Run `ollama serve` and `ollama pull qwen2.5-coder:7b` (point `OLLAMA_BASE_URL` to host/container URL) for $0 natural-language SQL generation.
