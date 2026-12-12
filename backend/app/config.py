"""Application settings, loaded from environment variables / backend/.env.

The only thing you need to set for Supabase is DATABASE_URL. If it is empty the
app falls back to a local SQLite file so it can run with zero setup.
"""
import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Database -----------------------------------------------------------
    # Supabase -> Project Settings -> Database -> Connection string (URI).
    # e.g. postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres
    database_url: str = ""

    # --- Auth ----------------------------------------------------------------
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    # --- App -----------------------------------------------------------------
    cors_origins: str = "http://localhost:3000"
    default_commission_rate: float = 0.10  # 10% marketplace commission
    delivery_fee: float = 0.0
    auto_seed: bool = True  # seed demo data on first start

    # --- Scraper / price pipeline ---------------------------------------------
    scraper_mode: str = "mock"  # mock | live
    scraper_pincode: str = "560001"
    scraper_lat: float = 12.9716
    scraper_lon: float = 77.5946
    scraper_queries: str = "amul milk,tata salt,aashirvaad atta,fortune oil,maggi"
    scraper_min_delay_s: float = 3.0  # politeness delay between requests per platform
    scraper_max_retries: int = 3
    refresh_interval_minutes: int = 30
    match_threshold: int = 82  # fuzzy score (0-100) to treat two listings as the same product

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url.strip()
        if not url:
            # Serverless hosts (Vercel) only allow writes under /tmp. That copy is per-instance and
            # ephemeral - fine for a demo, but set DATABASE_URL (Supabase) for real persistence.
            if os.environ.get("VERCEL"):
                return "sqlite:////tmp/local.db"
            return "sqlite:///./local.db"
        # Supabase gives postgres:// or postgresql:// - use the psycopg3 driver.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    @property
    def is_sqlite(self) -> bool:
        return self.sqlalchemy_url.startswith("sqlite")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
