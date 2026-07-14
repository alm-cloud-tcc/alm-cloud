"""Application configuration (12-factor; secrets via environment).

Settings are read from environment variables (and an optional local ``.env``).
No secret is hard-coded; keep secrets out of source and inject them via environment.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ALM_", env_file=".env", extra="ignore")

    app_name: str = "ALM - Asset and Liability Management (EFPC/BD)"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"

    # Database. Defaults to a local SQLite file so the API runs with zero setup;
    # production uses PostgreSQL on Cloud SQL via this same URL.
    database_url: str = "sqlite:///./alm.db"

    # Security (JWT fallback auth). Override in every real deployment.
    secret_key: str = "dev-insecure-change-me"
    access_token_expire_minutes: int = 15
    algorithm: str = "HS256"

    # Google (GCP) OIDC sign-in. The client ID is public (not a secret); when it
    # is empty, Google sign-in is disabled and only email/password auth is used.
    google_client_id: str = ""
    google_default_role: str = "viewer"
    google_allowed_domain: str = ""  # empty = accept any Google account

    # Seed/demo bootstrap user (development convenience only).
    seed_admin_email: str = "admin@example.com"
    seed_admin_password: str = "admin123"

    # CORS
    cors_origins: list[str] = ["http://localhost:4200", "http://localhost:8080"]

    # Numerical defaults
    duration_bump: float = 0.0001  # 1 bp symmetric bump for effective duration

    # Scheduled recomputation routine. Disabled by default; enabled in the
    # container/demo run. In production the same routine is triggered on a fixed
    # schedule (e.g. Cloud Scheduler) through the ``/jobs/recompute`` endpoint.
    scheduler_enabled: bool = False
    scheduler_interval_seconds: int = 86_400  # daily

    # Live market data (no offline fallback). All sources are fetched at runtime.
    brapi_token: str = ""  # brapi.dev free-tier token for B3 equities (optional but recommended)
    brapi_base_url: str = "https://brapi.dev/api"
    # Tesouro Direto is discovered dynamically via the Tesouro Transparente CKAN
    # API (package_show), so a changed resource URL keeps working. Set
    # ``tesouro_csv_url`` only to pin a specific CSV and skip discovery.
    tesouro_ckan_base_url: str = "https://www.tesourotransparente.gov.br/ckan"
    tesouro_dataset_id: str = "df56aa42-484a-4a59-8184-7676580c81e3"
    tesouro_csv_url: str = ""  # optional explicit override; empty = auto-discover
    market_http_timeout: float = 12.0

    # Forecasting study execution. When ``forecast_bucket``/``forecast_job`` are
    # set (cloud), results are read from and written to GCS and regeneration runs
    # as a dedicated Cloud Run Job. When empty (local/dev), the study reads/writes
    # local files and regeneration runs as an in-process subprocess.
    gcp_project: str = ""
    gcp_region: str = "southamerica-east1"
    forecast_bucket: str = ""  # GCS bucket holding results.json and the snapshot
    forecast_job: str = ""  # Cloud Run Job name that runs the study


@lru_cache
def get_settings() -> Settings:
    return Settings()
