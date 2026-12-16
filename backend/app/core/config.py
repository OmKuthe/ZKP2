# backend/app/core/config.py
"""
Configuration loader.

Loads environment variables from `.env.<ENVIRONMENT>` where ENVIRONMENT is
one of: `local`, `prod`. Must be set explicitly — no silent fallback.

Step 5 changes:
  - Added CORS_ORIGINS (comma-separated env var, parsed to list).
    Default local: ["*"] for convenience. Default prod: REQUIRED, no wildcard.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

_ENVIRONMENT = os.getenv("ENVIRONMENT", "").strip().lower()
if _ENVIRONMENT not in ("local", "prod"):
    raise RuntimeError(
        "ENVIRONMENT must be 'local' or 'prod' "
        f"(got {_ENVIRONMENT!r}). Set it before starting the app:\n"
        "  PowerShell (per-shell):   $env:ENVIRONMENT = 'local'\n"
        "  or use:                   .\\scripts\\run_local.ps1\n"
        "  On Render: set ENVIRONMENT=prod in Environment Variables."
    )

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ENV_FILE = _BACKEND_DIR / f".env.{_ENVIRONMENT}"

if _ENV_FILE.exists():
    load_dotenv(_ENV_FILE, override=False)


def _parse_csv(value: str) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


class Settings:
    """Application settings."""

    ENVIRONMENT: str = _ENVIRONMENT

    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./v2.db")

    JWT_SECRET: str = os.getenv("JWT_SECRET", "")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_HOURS: int = 24

    QR_MASTER_SECRET: str = os.getenv("QR_MASTER_SECRET", "")
    QR_CHALLENGE_TTL: int = 30

    APP_NAME: str = "ZKAttend Phase 2A"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = os.getenv("DEBUG", "True").lower() == "true"

    # CORS — comma-separated origins. "*" allowed only in local.
    CORS_ORIGINS: list[str] = _parse_csv(os.getenv("CORS_ORIGINS", "*"))

    DEFAULT_COMPANY_TZ: str = os.getenv("DEFAULT_COMPANY_TZ", "Asia/Kolkata")
    REVERIFY_TIMEOUT_MIN: int = int(os.getenv("REVERIFY_TIMEOUT_MIN", "5"))
    V2_WRITE_EVENTS: bool = os.getenv("V2_WRITE_EVENTS", "true").lower() == "true"
    V2_CHALLENGES_ENABLED: bool = os.getenv("V2_CHALLENGES_ENABLED", "false").lower() == "true"
    V2_CHALLENGE_INTERVAL_MIN: int = int(os.getenv("V2_CHALLENGE_INTERVAL_MIN", "20"))
    V2_CHALLENGE_JITTER_MIN: int = int(os.getenv("V2_CHALLENGE_JITTER_MIN", "5"))

    V2_CHALLENGE_SWEEP_INTERVAL_SEC: int = int(os.getenv("V2_CHALLENGE_SWEEP_INTERVAL_SEC", "30"))
    EXPO_PUSH_URL: str = os.getenv("EXPO_PUSH_URL", "https://exp.host/--/api/v2/push/send")


settings = Settings()


_DEV_SECRET_VALUES = {
    "JWT_SECRET": {"", "dev-secret-change-me", "dev-secret"},
    "QR_MASTER_SECRET": {"", "dev-qr-secret"},
}

if settings.ENVIRONMENT == "prod":
    for _secret_name, _bad in _DEV_SECRET_VALUES.items():
        if getattr(settings, _secret_name) in _bad:
            raise RuntimeError(
                f"{_secret_name} is unset or uses a dev default in prod. "
                f'Generate: python -c "import secrets; print(secrets.token_hex(32))"'
            )
    if settings.DEBUG:
        raise RuntimeError("DEBUG must be False in prod (set DEBUG=False).")
    if "sqlite" in settings.DATABASE_URL.lower():
        raise RuntimeError(
            "Refusing to run prod on SQLite. Set DATABASE_URL to Postgres."
        )
    if not settings.CORS_ORIGINS or "*" in settings.CORS_ORIGINS:
        raise RuntimeError(
            "CORS_ORIGINS must be an explicit list in prod (no wildcard '*'). "
            "Example: CORS_ORIGINS=https://admin.zkattend.app,https://app.zkattend.app"
        )