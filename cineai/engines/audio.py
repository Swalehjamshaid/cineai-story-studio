from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

# Voice identifiers vary by eSpeak NG build. We deliberately fail clearly
# when a requested voice is not installed rather than silently speaking English.
VOICE_CANDIDATES = {
    "en": ("en", "en-us", "en-gb"),
    "ur": ("ur",),
    "ar": ("ar",),
    "hi": ("hi",),
    "fa": ("fa",),
    "fr": ("fr",),
    "es": ("es",),
    "de": ("de",),
    "ru": ("ru",),
    "it": ("it",),
    "pt": ("pt",),
    "bn": ("bn",),
    "zh": ("zh", "zh-yue"),
    "ja": ("ja",),
    "tr": ("tr",),
}

LANGUAGE_NAMES = {
    "en": "English", "ur": "Urdu", "ar": "Arabic", "hi": "Hindi",
    "fa": "Persian", "fr": "French", "es": "Spanish", "de": "German",
    "ru": "Russian", "it": "Italian", "pt": "Portuguese",
    "bn": "Bengali", "zh": "Chinese", "ja": "Japanese", "tr": "Turkish",
}

def detect_script_language(text: str, default: str = "en") -> str:
    """Best-effort script detection. Arabic script is ambiguous (Urdu/Persian/Arabic)."""
    text = text or ""
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    if re.search(r"[\u0980-\u09FF]", text):
        return "bn"
    if re.search(r"[\u3040-\u30FF\u4E00-\u9FFF]", text):
        return "ja" if re.search(r"[\u3040-\u30FF]", text) else "zh"
    if re.search(r"[\u0400-\u04FF]", text):
        return "ru"
    if re.search(r"[\u0600-\u06FF]", text):
        # Arabic, Urdu and Persian share this script; require user's selected language.
        return default if default in {"ur", "ar", "fa"} else "ar"
    return default if default in VOICE_CANDIDATES else "en"

def _available_voices(executable: str) -> set[str]:
    try:
        result = subprocess.run(
            [executable, "--voices"], capture_output=True, text=True,
            timeout=15, check=False
        )
        names = set()
        for line in (result.stdout or "").splitlines():
            parts = line.split()
            if parts:
                names.add(parts[-1].strip().lower())
        return names
    except (OSError, subprocess.SubprocessError):
        return set()

def create_narration(
    text: str,
    output: str | Path,
    language: str = "en",
    speed: int = 150,
) -> bool:
    """Create WAV narration using an installed eSpeak NG voice."""
    text = (text or "").strip()
    output = Path(output)
    if not text:
        raise ValueError("Narration text is empty.")
    executable = shutil.which("espeak-ng") or shutil.which("espeak")
    if not executable:
        raise RuntimeError("eSpeak NG is not installed in the Railway container.")
    language = detect_script_language(text, language)
    candidates = VOICE_CANDIDATES.get(language)
    if not candidates:
        raise RuntimeError(f"Unsupported narration language: {language}")
    available = _available_voices(executable)
    voice = next((v for v in candidates if not available or v.lower() in available), None)
    if not voice:
        raise RuntimeError(
            f"No eSpeak voice for {LANGUAGE_NAMES.get(language, language)} is installed. "
            f"Available voices should include one of: {', '.join(candidates)}. "
            "Install the matching eSpeak NG voice data in Docker."
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [executable, "-v", voice, "-s", str(max(120, min(speed, 185))),
         "-w", str(output), text[:12000]],
        capture_output=True, text=True, timeout=180, check=False
    )
    if result.returncode != 0 or not output.is_file() or output.stat().st_size < 1000:
        raise RuntimeError(
            f"eSpeak narration failed for voice {voice}: "
            f"{(result.stderr or result.stdout or 'No diagnostic returned')[-1500:]}"
        )
    return True
