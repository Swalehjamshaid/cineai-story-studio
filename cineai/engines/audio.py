from __future__ import annotations

import re
import shutil
import subprocess
import wave
from pathlib import Path

VOICE_CANDIDATES = {
    "en": ("en", "en-us", "en-gb"),
    "ur": ("ur", "ur-pk"),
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
    "en": "English",
    "ur": "Urdu",
    "ar": "Arabic",
    "hi": "Hindi",
    "fa": "Persian",
    "fr": "French",
    "es": "Spanish",
    "de": "German",
    "ru": "Russian",
    "it": "Italian",
    "pt": "Portuguese",
    "bn": "Bengali",
    "zh": "Chinese",
    "ja": "Japanese",
    "tr": "Turkish",
}


def detect_script_language(text: str, default: str = "en") -> str:
    """Detect language from writing system when Auto is selected."""
    text = text or ""

    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    if re.search(r"[\u0980-\u09FF]", text):
        return "bn"
    if re.search(r"[\u3040-\u30FF]", text):
        return "ja"
    if re.search(r"[\u4E00-\u9FFF]", text):
        return "zh"
    if re.search(r"[\u0400-\u04FF]", text):
        return "ru"

    if re.search(r"[\u0600-\u06FF]", text):
        if default in {"ur", "ar", "fa"}:
            return default
        return "ar"

    return default if default in VOICE_CANDIDATES else "en"


def _find_espeak() -> str:
    executable = shutil.which("espeak-ng") or shutil.which("espeak")

    if not executable:
        raise RuntimeError(
            "eSpeak NG is not installed. Install espeak-ng and "
            "espeak-ng-data in the Dockerfile."
        )

    return executable


def _voice_works(executable: str, voice: str) -> bool:
    """
    Test a voice directly instead of parsing the eSpeak --voices table.
    A successful quiet test indicates that eSpeak accepts the voice.
    """
    try:
        result = subprocess.run(
            [executable, "-v", voice, "-q", "CineAI voice test"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        return result.returncode == 0

    except (OSError, subprocess.SubprocessError):
        return False


def find_available_voice(executable: str, language: str) -> str:
    candidates = VOICE_CANDIDATES.get(language)

    if not candidates:
        raise RuntimeError(
            f"Unsupported narration language: {language}"
        )

    for voice in candidates:
        if _voice_works(executable, voice):
            return voice

    name = LANGUAGE_NAMES.get(language, language)

    raise RuntimeError(
        f"No working eSpeak NG voice was found for {name}. "
        f"Tested voices: {', '.join(candidates)}. "
        "Check the installed eSpeak NG voice data in Railway."
    )


def create_narration(
    text: str,
    output: str | Path,
    language: str = "en",
    speed: int = 150,
) -> bool:
    """Generate a WAV narration file using a verified local eSpeak voice."""

    text = (text or "").strip()
    output = Path(output)

    if not text:
        raise ValueError("Narration text is empty.")

    # Respect the language selected by the user.
    # Automatic script detection is used only when language='auto'.
    language = (language or "en").lower().strip()

    if language == "auto":
        language = detect_script_language(text, "en")

    # Support locale-style selections such as en-US and ur-PK.
    language = language.replace("_", "-").split("-")[0]

    if language not in VOICE_CANDIDATES:
        raise RuntimeError(
            f"Unsupported narration language: {language}"
        )

    executable = _find_espeak()

    # Verify the voice before generating the actual narration.
    voice = find_available_voice(executable, language)

    output.parent.mkdir(parents=True, exist_ok=True)

    safe_speed = max(120, min(int(speed), 185))

    try:
        result = subprocess.run(
            [
                executable,
                "-v", voice,
                "-s", str(safe_speed),
                "-w", str(output),
                text[:12000],
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )

    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"Narration generation timed out for {language}."
        ) from exc

    except OSError as exc:
        raise RuntimeError(
            f"Could not start eSpeak NG: {exc}"
        ) from exc

    if result.returncode != 0:
        raise RuntimeError(
            f"eSpeak NG failed using voice {voice}: "
            f"{(result.stderr or result.stdout or 'No diagnostic')[-1500:]}"
        )

    if not output.is_file() or output.stat().st_size < 1000:
        raise RuntimeError(
            f"Narration WAV was not created correctly for voice {voice}."
        )

    # Confirm that the generated file is a readable WAV.
    try:
        with wave.open(str(output), "rb") as wav:
            if wav.getnframes() <= 0:
                raise RuntimeError("Narration WAV contains no audio frames.")

    except (wave.Error, OSError) as exc:
        raise RuntimeError(
            f"Generated narration is not a valid WAV file: {exc}"
        ) from exc

    print(
        f"CINEAI_NARRATION_OK language={language} voice={voice} "
        f"bytes={output.stat().st_size}",
        flush=True,
    )

    return True
