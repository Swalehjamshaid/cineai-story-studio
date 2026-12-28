
from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from cineai.config import settings

_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine

    if _engine is not None:
        return _engine

    url = settings.database_url

    if not url:
        raise RuntimeError("DATABASE_URL is not configured.")

    if url.startswith("postgres://"):
        url = url.replace(
            "postgres://",
            "postgresql+psycopg://",
            1
        )
    elif url.startswith("postgresql://") and "+psycopg" not in url:
        url = url.replace(
            "postgresql://",
            "postgresql+psycopg://",
            1
        )

    _engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=1,
        pool_recycle=1800
    )

    return _engine


def init_db() -> None:
    with get_engine().begin() as conn:

        # Create table if it does not already exist
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS cineai_render_jobs (
                id BIGSERIAL PRIMARY KEY,
                title VARCHAR(160) NOT NULL,
                status VARCHAR(24) NOT NULL,
                file_size_bytes BIGINT NOT NULL DEFAULT 0,
                error TEXT,
                output_path TEXT,
                engine VARCHAR(80),
                duration_seconds INTEGER,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))

        # Safely update an existing table
        conn.execute(text("""
            ALTER TABLE cineai_render_jobs
            ADD COLUMN IF NOT EXISTS file_size_bytes BIGINT NOT NULL DEFAULT 0
        """))
        conn.execute(text("""
            ALTER TABLE cineai_render_jobs
            ADD COLUMN IF NOT EXISTS output_path TEXT
        """))
        conn.execute(text("""
            ALTER TABLE cineai_render_jobs
            ADD COLUMN IF NOT EXISTS engine VARCHAR(80)
        """))
        conn.execute(text("""
            ALTER TABLE cineai_render_jobs
            ADD COLUMN IF NOT EXISTS duration_seconds INTEGER
        """))

        # Create index if missing
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS
            ix_cineai_render_jobs_created_at
            ON cineai_render_jobs(created_at DESC)
        """))


def save_job(
    title: str,
    status: str,
    file_size: int = 0,
    error: str | None = None,
    output_path: str | None = None,
    engine: str | None = None,
    duration_seconds: int | None = None,
) -> int:

    with get_engine().begin() as conn:

        result = conn.execute(
            text("""
                INSERT INTO cineai_render_jobs
                (title, status, file_size_bytes, error, output_path, engine, duration_seconds)
                VALUES (:title, :status, :size, :error, :output_path, :engine, :duration_seconds)
                RETURNING id
            """),
            {
                "title": title[:160],
                "status": status,
                "size": max(0, int(file_size)),
                "error": error,
                "output_path": output_path,
                "engine": engine,
                "duration_seconds": duration_seconds,
            }
        )

        return int(result.scalar_one())


def list_completed_jobs(limit: int = 20) -> list[dict]:
    """Return recent completed jobs; paths are resolved against the web-service volume."""
    with get_engine().connect() as conn:
        rows = conn.execute(text("""
            SELECT id, title, status, file_size_bytes, output_path, engine, duration_seconds, created_at
            FROM cineai_render_jobs WHERE status = 'completed' AND output_path IS NOT NULL
            ORDER BY created_at DESC LIMIT :limit
        """), {"limit": max(1, min(int(limit), 100))}).mappings().all()
        return [dict(row) for row in rows]


def get_job(job_id: int) -> dict | None:
    with get_engine().connect() as conn:
        row = conn.execute(text("""
            SELECT id, title, status, file_size_bytes, error, output_path, engine, duration_seconds, created_at
            FROM cineai_render_jobs WHERE id = :job_id
        """), {"job_id": int(job_id)}).mappings().first()
        return dict(row) if row else None


def enqueue_colab_job(
    payload: dict,
    genre: str = "Drama",
    duration_seconds: int = 10,
    language: str = "en",
    voice: str = "en-US-AriaNeural",
    aspect_ratio: str = "16:9",
) -> int:
    """Insert one Colab job into the additive queue table; never alters existing records."""
    import json
    from sqlalchemy import text
    with get_engine().begin() as conn:
        result = conn.execute(
            text("""
                INSERT INTO cineai_colab_jobs
                (prompt, genre, duration_seconds, language, voice, aspect_ratio, status)
                VALUES (:prompt, :genre, :duration, :language, :voice, :aspect, 'queued')
                RETURNING id
            """),
            {
                "prompt": json.dumps(payload, ensure_ascii=False),
                "genre": genre,
                "duration": max(5, min(int(duration_seconds), 600)),
                "language": language,
                "voice": voice,
                "aspect": aspect_ratio,
            },
        )
        return int(result.scalar_one())


def get_colab_job(job_id: int) -> dict | None:
    from sqlalchemy import text
    with get_engine().connect() as conn:
        row = conn.execute(
            text("""
                SELECT id, status, progress, total_scenes, completed_scenes,
                       output_video, output_audio, error, created_at, updated_at
                FROM cineai_colab_jobs WHERE id = :job_id
            """),
            {"job_id": int(job_id)},
        ).mappings().first()
        return dict(row) if row else None
