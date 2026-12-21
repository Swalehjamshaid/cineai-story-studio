from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import arabic_reshaper
from bidi.algorithm import get_display

RTL_LANGS = {"ur", "ar", "fa", "he"}

FONT_MAP = {
    "ur": "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "ar": "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "fa": "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "hi": "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "bn": "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
    "default": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
}


def _resolve_font(lang: str) -> str:
    path = FONT_MAP.get(lang, FONT_MAP["default"])
    if Path(path).is_file():
        return path
    for alt in (
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if Path(alt).is_file():
            return alt
    return FONT_MAP["default"]


def make_caption_png(
    text: str,
    lang: str,
    out_path: Path,
    width: int,
    height: int = 150,
    font_size: int = 34,
) -> Path:
    text = (text or "").strip()
    if not text:
        return out_path

    if lang in RTL_LANGS:
        text = get_display(arabic_reshaper.reshape(text))

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(_resolve_font(lang), font_size)

    words = text.split()
    lines, line = [], ""
    max_w = width - 80
    for w in words:
        test = (line + " " + w).strip()
        if draw.textlength(test, font=font) > max_w and line:
            lines.append(line)
            line = w
        else:
            line = test
    if line:
        lines.append(line)

    y = 12
    for ln in lines[:2]:
        bbox = draw.textbbox((0, 0), ln, font=font)
        tw = bbox[2] - bbox[0]
        x = (width - tw) // 2
        draw.text((x + 2, y + 2), ln, font=font, fill=(0, 0, 0, 190))
        draw.text((x, y), ln, font=font, fill=(255, 255, 255, 255))
        y += font_size + 12

    img.save(out_path)
    return out_path
