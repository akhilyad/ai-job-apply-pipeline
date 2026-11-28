"""Application settings, plan definitions, and environment configuration."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

TIER_CONFIG = {
    "free": {
        "name": "Free",
        "price_monthly_usd": 0,
        "max_base_cvs": 1,
        "daily_scrape_limit": 15,
        "monthly_tailoring_credits": 3,
        "monthly_auto_apply_credits": 0,
        "priority_queue": False,
        "proxy_enabled": False,
        "hitl_pause_resume": False,
    },
    "pro": {
        "name": "Pro",
        "price_monthly_usd": 29,
        "max_base_cvs": 3,
        "daily_scrape_limit": None,
        "monthly_tailoring_credits": 75,
        "monthly_auto_apply_credits": 50,
        "priority_queue": False,
        "proxy_enabled": False,
        "hitl_pause_resume": True,
    },
    "max": {
        "name": "Max",
        "price_monthly_usd": 69,
        "max_base_cvs": None,
        "daily_scrape_limit": None,
        "monthly_tailoring_credits": 250,
        "monthly_auto_apply_credits": 200,
        "priority_queue": True,
        "proxy_enabled": True,
        "hitl_pause_resume": True,
    },
}

TOPUP_PACK = {
    "price_usd": 15,
    "tailoring_credits": 50,
    "auto_apply_credits": 40,
}


_IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


def _default_database_url() -> str:
    env_url = (
        os.environ.get("DATABASE_URL_POOLED")
        or os.environ.get("POSTGRES_URL")
        or os.environ.get("PRISMA_DATABASE_URL")
        or os.environ.get("POSTGRES_PRISMA_URL")
        or ""
    )
    if env_url:
        return env_url
    return "sqlite:////tmp/applypilot_local.db" if _IS_VERCEL else "sqlite:///./applypilot_local.db"


def _default_storage_backend() -> str:
    if os.environ.get("BLOB_READ_WRITE_TOKEN"):
        return "vercel_blob"
    return "local"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "production" if _IS_VERCEL else "development"
    database_url: str = _default_database_url()
    database_url_pooled: str = ""
    redis_url: str = "redis://localhost:6379/0"
    use_local_worker: bool = True

    jwt_secret: str = "dev-change-this-to-32-plus-byte-random-secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    vault_master_key: str = "dev-32-byte-aes256-master-key-01"

    storage_backend: str = _default_storage_backend()
    blob_read_write_token: str = ""
    local_storage_dir: str = "/tmp/object_storage" if _IS_VERCEL else str(Path(__file__).resolve().parents[2] / "object_storage")
    s3_endpoint_url: str = ""
    s3_bucket: str = "applypilot-artifacts"
    s3_access_key: str = ""
    s3_secret_key: str = ""

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_pro_monthly: str = ""
    stripe_price_max_monthly: str = ""
    stripe_price_topup_one_time: str = ""
    frontend_url: str = "http://localhost:3000"

    max_tier_proxy_url: str = ""
    browser_ws_endpoint: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
