from dataclasses import dataclass
import os

@dataclass(frozen=True)
class Settings:
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    database_url: str = os.getenv("DATABASE_URL", "")
    render_width: int = int(os.getenv("CINEAI_WIDTH", "1280"))
    render_height: int = int(os.getenv("CINEAI_HEIGHT", "720"))
    render_fps: int = int(os.getenv("CINEAI_FPS", "24"))
    max_scenes: int = int(os.getenv("CINEAI_MAX_SCENES", "60"))

settings = Settings()
