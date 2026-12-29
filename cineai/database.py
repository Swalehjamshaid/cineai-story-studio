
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

        # Additive remote-worker queue. This table is separate from render history;
        # existing CineAI tables and records are preserved.
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS cineai_colab_jobs (
                id BIGSERIAL PRIMARY KEY,
                prompt TEXT NOT NULL,
                genre VARCHAR(80) NOT NULL DEFAULT 'Drama',
                duration_seconds INTEGER NOT NULL DEFAULT 5,
                language VARCHAR(16) NOT NULL DEFAULT 'en',
                voice VARCHAR(120) NOT NULL DEFAULT 'en-US-AriaNeural',
                aspect_ratio VARCHAR(16) NOT NULL DEFAULT '16:9',
                status VARCHAR(24) NOT NULL DEFAULT 'queued',
                progress INTEGER NOT NULL DEFAULT 0,
                total_scenes INTEGER NOT NULL DEFAULT 0,
                completed_scenes INTEGER NOT NULL DEFAULT 0,
                output_video TEXT,
                output_audio TEXT,
                error TEXT,
                worker_id VARCHAR(160),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                started_at TIMESTAMPTZ,
                completed_at TIMESTAMPTZ,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        # Additive compatibility migration for older queue tables. Existing jobs
        # and unrelated tables are preserved; only missing queue columns are added.
        queue_migrations = [
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS prompt TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS genre VARCHAR(80) NOT NULL DEFAULT 'Drama'",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS duration_seconds INTEGER NOT NULL DEFAULT 5",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS language VARCHAR(16) NOT NULL DEFAULT 'en'",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS voice VARCHAR(120) NOT NULL DEFAULT 'en-US-AriaNeural'",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS aspect_ratio VARCHAR(16) NOT NULL DEFAULT '16:9'",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS status VARCHAR(24) NOT NULL DEFAULT 'queued'",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS progress INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS total_scenes INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS completed_scenes INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS output_video TEXT",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS output_audio TEXT",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS error TEXT",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS worker_id VARCHAR(160)",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ",
            "ALTER TABLE cineai_colab_jobs ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()",
        ]
        for statement in queue_migrations:
            conn.execute(text(statement))

        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_cineai_colab_jobs_queue
            ON cineai_colab_jobs(status, created_at)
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
    voice: str | None = None,
    aspect_ratio: str = "16:9",
) -> int:
    """Insert one remote-worker job into the additive Railway queue; preserve existing records."""
    import json
    from sqlalchemy import text
    allowed_durations = {5, 20, 30, 60, 120, 180}
    duration_seconds = int(duration_seconds)
    if duration_seconds not in allowed_durations:
        raise ValueError(
            f"Remote worker duration must be one of {sorted(allowed_durations)} seconds."
        )
    language_voices = {
        "en": "en-US-AriaNeural", "ur": "ur-PK-UzmaNeural", "ar": "ar-SA-ZariyahNeural",
        "hi": "hi-IN-SwaraNeural", "bn": "bn-BD-NabanitaNeural", "zh": "zh-CN-XiaoxiaoNeural",
        "ja": "ja-JP-NanamiNeural", "ko": "ko-KR-SunHiNeural", "fr": "fr-FR-DeniseNeural",
        "de": "de-DE-KatjaNeural", "es": "es-ES-ElviraNeural", "pt": "pt-BR-FranciscaNeural",
        "ru": "ru-RU-SvetlanaNeural", "tr": "tr-TR-EmelNeural", "it": "it-IT-ElsaNeural",
        "nl": "nl-NL-ColetteNeural", "id": "id-ID-GadisNeural", "th": "th-TH-PremwadeeNeural",
        "vi": "vi-VN-HoaiMyNeural", "pa": "pa-IN-OjasNeural",
    }
    language_key = str(language or "en").lower().split("-")[0]
    voice = (voice or language_voices.get(language_key, language_voices["en"])).strip()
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
                "duration": int(duration_seconds),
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
