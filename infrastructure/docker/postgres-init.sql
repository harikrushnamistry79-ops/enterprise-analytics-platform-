-- =============================================================================
-- PostgreSQL 16 Initialization Script
-- Executed automatically on first container startup via /docker-entrypoint-initdb.d
-- =============================================================================

-- Enable cryptographic and UUID helpers
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Create non-superuser application role (enforces Row-Level Security)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'platform_app') THEN
        CREATE ROLE platform_app WITH LOGIN PASSWORD 'platform_app_dev_password'
            NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT;
    END IF;

    -- Read-only role reserved for the Phase 10 AI BI Assistant
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'analytics_reader') THEN
        CREATE ROLE analytics_reader WITH LOGIN PASSWORD 'analytics_reader_dev_password'
            NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT;
    END IF;
END
$$;

-- Allow platform_app to use schema public and read/write tables created by postgres (Alembic)
GRANT USAGE ON SCHEMA public TO platform_app;
GRANT USAGE ON SCHEMA public TO analytics_reader;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO platform_app;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO platform_app;
