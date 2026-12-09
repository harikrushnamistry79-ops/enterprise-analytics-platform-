<#
.SYNOPSIS
    Windows PowerShell helper script for Phase 2+ platform tasks.
.EXAMPLE
    .\scripts\dev.ps1 up
    .\scripts\dev.ps1 migrate
    .\scripts\dev.ps1 seed
    .\scripts\dev.ps1 api
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("up", "down", "ps", "logs", "migrate", "seed", "api", "test")]
    [string]$Action
)

$ErrorActionPreference = "Stop"
$ComposeFile = "infrastructure/compose/docker-compose.yml"

switch ($Action) {
    "up" {
        docker compose -f $ComposeFile --env-file .env up -d
    }
    "down" {
        docker compose -f $ComposeFile --env-file .env down
    }
    "ps" {
        docker compose -f $ComposeFile --env-file .env ps
    }
    "logs" {
        docker compose -f $ComposeFile --env-file .env logs -f
    }
    "migrate" {
        Push-Location backend
        try { alembic upgrade head } finally { Pop-Location }
    }
    "seed" {
        Push-Location backend
        try { python -m app.db.seed --with-demo } finally { Pop-Location }
    }
    "api" {
        Push-Location backend
        try { uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 } finally { Pop-Location }
    }
    "test" {
        pytest tests
    }
}
