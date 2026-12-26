"""Style-specific visual direction for CineAI video-generation engines."""
from __future__ import annotations

LIVE_ACTION_STYLE = """Photorealistic live-action feature-film cinematography. Real human performers with anatomically correct faces, hands and bodies; believable skin texture, natural eyes and subtle facial acting. Physically plausible movement with clear weight transfer, foot contact, body mechanics, clothing and hair reacting to motion. Detailed real-world locations, practical props, atmospheric depth, natural motivated lighting, realistic shadows, cinematic color grading, shallow depth of field where appropriate. Film-camera composition, deliberate shot size and motivated camera movement. Continuous temporal motion, not a still image or slideshow."""

STYLE_PRESETS = {
    "Realistic Live-Action Cinema": LIVE_ACTION_STYLE,
    "Pixar-style 3D Animation": "High-end stylized 3D animated feature film, expressive consistent characters, detailed materials, appealing facial animation, physically coherent body motion, cinematic lighting and professional animated-film composition.",
    "Anime Cinema": "Premium original anime feature-film aesthetic, consistent character design, expressive hand-drawn-inspired motion, detailed backgrounds, dynamic but readable action choreography and cinematic shot composition.",
    "Cinematic storybook": "Painterly cinematic storybook illustration with coherent scene composition.",
    "Motion comic": "Premium motion-comic visual direction with illustrated characters and controlled motion.",
}

NEGATIVE_LIVE_ACTION = (
    "cartoon, anime, illustration, painting, 3D toy, plastic skin, game-engine look, "
    "static pose, frozen subject, still image, slideshow, image zoom, morphing face, "
    "extra fingers, deformed hands, duplicate people, floating objects, text, subtitles, "
    "logo, watermark, low resolution, flicker, temporal inconsistency"
)

def visual_direction(style: str) -> str:
    return STYLE_PRESETS.get(style, STYLE_PRESETS["Realistic Live-Action Cinema"])
