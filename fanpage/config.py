"""Application configuration, loaded from the environment (.env in dev)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
PUBLIC_DIR = BASE_DIR / "public"
DATA_DIR = BASE_DIR / "data"


def _database_url() -> str:
    """Local dev uses SQLite; production uses DATABASE_URL (e.g. Neon Postgres)."""
    raw = (os.environ.get("DATABASE_URL") or "").strip()
    if not raw:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return "sqlite:///" + str(DATA_DIR / "fanpage.db")
    # Managed hosts hand out postgres:// URLs; point them at the psycopg 3 driver.
    if raw.startswith("postgres://"):
        raw = "postgresql+psycopg://" + raw[len("postgres://"):]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://"):]
    return raw


class Config:
    PUBLIC_DIR = PUBLIC_DIR

    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "default")
    MAX_IMAGE_BYTES = 8 * 1024 * 1024

    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    MAX_CONTENT_LENGTH = MAX_IMAGE_BYTES

    RATELIMIT_APPLICATION = os.environ.get("RATELIMIT_APPLICATION", "120 per minute")
    RATELIMIT_ADMIN_VERIFY = os.environ.get("RATELIMIT_ADMIN_VERIFY", "5 per minute")
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True
    RATELIMIT_HEADER_RETRY_AFTER_VALUE = "delta-seconds"

    # Only trust forwarded client IPs when deployed behind a known proxy chain.
    TRUSTED_PROXY_HOPS = int(os.environ.get("TRUSTED_PROXY_HOPS", "0"))

    @property
    def IS_SQLITE(self) -> bool:  # noqa: N802
        return self.SQLALCHEMY_DATABASE_URI.startswith("sqlite")


if Config.SQLALCHEMY_DATABASE_URI.startswith("sqlite"):
    Config.SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {"check_same_thread": False}
