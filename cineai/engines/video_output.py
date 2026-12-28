"""Blender render-output configuration helpers (no bpy import required)."""
from __future__ import annotations

from pathlib import Path


def configure_video_output(scene, output_path: str | Path) -> None:
    """Configure Blender's FFmpeg video output across Blender 4.x and 5.x.

    Blender 5.0+ filters file_format values by image_settings.media_type.
    VIDEO must therefore be selected before assigning FFMPEG.
    """
    render = scene.render
    image_settings = render.image_settings
    if hasattr(image_settings, "media_type"):
        image_settings.media_type = "VIDEO"
    image_settings.file_format = "FFMPEG"
    render.filepath = str(output_path)
    render.use_file_extension = True
    image_settings.color_mode = "RGB"
    render.ffmpeg.format = "MPEG4"
    render.ffmpeg.codec = "H264"
    render.ffmpeg.constant_rate_factor = "MEDIUM"
    render.ffmpeg.ffmpeg_preset = "REALTIME"
    render.ffmpeg.audio_codec = "AAC"

