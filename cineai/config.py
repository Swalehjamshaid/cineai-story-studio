"""Central CineAI configuration.

Change this file for defaults; environment variables override values in Railway,
Deepnote and worker deployments. Never place credentials in source control.
"""
from __future__ import annotations

from dataclasses import dataclass
import os


def _int(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float, minimum: float = 0.0) -> float:
    try:
        return max(minimum, float(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # Core services
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    database_url: str = os.getenv("DATABASE_URL", "")

    # Default output profile
    render_width: int = _int("CINEAI_WIDTH", 640)
    render_height: int = _int("CINEAI_HEIGHT", 360)
    render_fps: int = _int("CINEAI_FPS", 24)
    max_scenes: int = _int("CINEAI_MAX_SCENES", 60)
    default_duration_seconds: int = _int("CINEAI_DEFAULT_DURATION_SECONDS", 60)
    min_duration_seconds: int = _int("CINEAI_MIN_DURATION_SECONDS", 5)
    max_duration_seconds: int = _int("CINEAI_MAX_DURATION_SECONDS", 1800)
    default_aspect_ratio: str = os.getenv("CINEAI_DEFAULT_ASPECT_RATIO", "16:9")
    allowed_resolutions: tuple[str, ...] = tuple(x.strip() for x in os.getenv("CINEAI_ALLOWED_RESOLUTIONS", "480p,720p,1080p").split(",") if x.strip())
    allowed_aspect_ratios: tuple[str, ...] = tuple(x.strip() for x in os.getenv("CINEAI_ALLOWED_ASPECT_RATIOS", "16:9,9:16,1:1").split(",") if x.strip())

    # Worker orchestration
    worker_provider: str = os.getenv("CINEAI_WORKER_PROVIDER", "deepnote")
    worker_url: str = os.getenv("CINEAI_WORKER_URL", "")
    worker_token: str = os.getenv("CINEAI_WORKER_TOKEN", "")
    worker_timeout_seconds: int = _int("CINEAI_WORKER_TIMEOUT_SECONDS", 10800)
    worker_max_retries: int = _int("CINEAI_WORKER_MAX_RETRIES", 2, 0)
    worker_fallback_enabled: bool = _bool("CINEAI_WORKER_FALLBACK_ENABLED", True)
    worker_jobs_at_once: int = 1

    # Live progress and ETA
    progress_refresh_seconds: float = _float("CINEAI_PROGRESS_REFRESH_SECONDS", 1.0, 1.0)
    progress_eta_mode: str = os.getenv("CINEAI_PROGRESS_ETA_MODE", "dynamic")
    progress_show_activity_log: bool = _bool("CINEAI_PROGRESS_SHOW_ACTIVITY_LOG", True)
    progress_show_errors: bool = _bool("CINEAI_PROGRESS_SHOW_ERRORS", True)
    progress_show_retry_status: bool = _bool("CINEAI_PROGRESS_SHOW_RETRY_STATUS", True)

    # Notifications
    notifications_website_enabled: bool = _bool("CINEAI_NOTIFICATIONS_WEBSITE", True)
    notifications_email_enabled: bool = _bool("CINEAI_NOTIFICATIONS_EMAIL", True)
    smtp_host: str = os.getenv("CINEAI_SMTP_HOST", "")
    smtp_port: int = _int("CINEAI_SMTP_PORT", 587)
    smtp_username: str = os.getenv("CINEAI_SMTP_USERNAME", "")
    smtp_password: str = os.getenv("CINEAI_SMTP_PASSWORD", "")
    email_from: str = os.getenv("CINEAI_EMAIL_FROM", "")

    # Storage / access / operations
    storage_backend: str = os.getenv("CINEAI_STORAGE_BACKEND", "postgres")
    export_dir: str = os.getenv("CINEAI_EXPORT_DIR", "/app/exports")
    public_registration: bool = _bool("CINEAI_PUBLIC_REGISTRATION", False)
    require_admin_approval: bool = _bool("CINEAI_REQUIRE_ADMIN_APPROVAL", True)
    rate_limit_per_minute: int = _int("CINEAI_RATE_LIMIT_PER_MINUTE", 10)
    audit_log_enabled: bool = _bool("CINEAI_AUDIT_LOG_ENABLED", True)


settings = Settings()
