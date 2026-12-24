"""Hard runtime limits shared by CineAI rendering engines."""
from __future__ import annotations

MAX_VIDEO_SECONDS = 10
MIN_VIDEO_SECONDS = 3


def validate_video_duration(seconds: int | float) -> int:
    try:
        value = int(seconds)
    except (TypeError, ValueError) as exc:
        raise ValueError("Video duration must be a whole number of seconds.") from exc
    if value < MIN_VIDEO_SECONDS or value > MAX_VIDEO_SECONDS:
        raise ValueError(
            f"CineAI videos must be between {MIN_VIDEO_SECONDS} and "
            f"{MAX_VIDEO_SECONDS} seconds. Requested: {value} seconds."
        )
    return value
