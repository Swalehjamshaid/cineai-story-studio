# FILE: cineai/engines/audio.py
# PROJECT: CineAI Story Studio
# PURPOSE: Multilingual neural narration with a reliable local fallback.
#
# Neural mode uses an OpenAI-compatible KokoroTTS endpoint when configured.
# Set KOKORO_TTS_URL to the base URL of your KokoroTTS service. If the service
# is unavailable or the selected language has no mapped Kokoro voice, CineAI
# tries a configured local Piper neural model, then eSpeak NG as a last resort.

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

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
    "en": "English", "ur": "Urdu", "ar": "Arabic", "hi": "Hindi",
    "fa": "Persian", "fr": "French", "es": "Spanish", "de": "German",
    "ru": "Russian", "it": "Italian", "pt": "Portuguese", "bn": "Bengali",
    "zh": "Chinese", "ja": "Japanese", "tr": "Turkish",
}

# Voice IDs supported by the standard Kokoro multilingual model family.
# German and Vietnamese require the corresponding additional KokoroTTS packs.
KOKORO_VOICES = {
    "en": "af_heart",
    "hi": "hf_alpha",
    "fr": "ff_siwis",
    "es": "ef_dora",
    "it": "if_sara",
    "pt": "pf_dora",
    "ja": "jf_alpha",
    "zh": "zf_xiaobei",
    # German/Vietnamese packs vary by KokoroTTS distribution. Enable them
    # explicitly with KOKORO_VOICE_DE / KOKORO_VOICE_VI after checking IDs.
}

SCRIPT_RANGES = (
    (r"[\u0900-\u097F]", "hi"),
    (r"[\u0980-\u09FF]", "bn"),
    (r"[\u3040-\u30FF]", "ja"),
    (r"[\u4E00-\u9FFF]", "zh"),
    (r"[\u0400-\u04FF]", "ru"),
)


def detect_script_language(text: str, default: str = "en") -> str:
    """Best-effort script detection; Arabic-script text needs user context."""
    text = text or ""
    for pattern, language in SCRIPT_RANGES:
        if re.search(pattern, text):
            return language
    if re.search(r"[\u0600-\u06FF]", text):
        return default if default in {"ur", "ar", "fa"} else "ar"
    return default if default in VOICE_CANDIDATES else "en"


def _find_espeak() -> str:
    executable = shutil.which("espeak-ng") or shutil.which("espeak")
    if not executable:
        raise RuntimeError("Neither espeak-ng nor espeak is installed in the container.")
    return executable


def _voice_works(executable: str, voice: str) -> bool:
    try:
        result = subprocess.run(
            [executable, "-v", voice, "-q", "CineAI voice test"],
            capture_output=True, text=True, timeout=15, check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def find_available_voice(executable: str, language: str) -> str:
    candidates = VOICE_CANDIDATES.get(language)
    if not candidates:
        raise RuntimeError(f"Unsupported narration language: {language}")
    for voice in candidates:
        if _voice_works(executable, voice):
            return voice
    raise RuntimeError(
        f"No installed eSpeak voice found for {LANGUAGE_NAMES.get(language, language)}. "
        f"Tested: {', '.join(candidates)}."
    )


def _kokoro_endpoint() -> str:
    base = os.getenv("KOKORO_TTS_URL", "").strip().rstrip("/")
    if not base:
        return ""
    if base.endswith("/v1/audio/speech"):
        return base
    return base + "/v1/audio/speech"


def _create_kokoro_narration(text: str, output: Path, language: str, speed: float) -> bool:
    """Call a configured KokoroTTS OpenAI-compatible speech endpoint."""
    endpoint = _kokoro_endpoint()
    voice = KOKORO_VOICES.get(language)
    if not endpoint or not voice:
        return False

    # Optional deployment overrides allow a particular model pack/voice name.
    voice = os.getenv(f"KOKORO_VOICE_{language.upper()}", voice)
    payload: dict[str, Any] = {
        "model": os.getenv("KOKORO_TTS_MODEL", "kokoro"),
        "input": text[:12000],
        "voice": voice,
        "response_format": "wav",
        "speed": max(0.75, min(float(speed), 1.25)),
    }
    headers = {"Content-Type": "application/json", "Accept": "audio/wav, audio/*"}
    api_key = os.getenv("KOKORO_TTS_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    request = urllib.request.Request(
        endpoint, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
    )
    timeout = max(20, min(int(os.getenv("KOKORO_TTS_TIMEOUT", "180")), 600))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            content_type = response.headers.get("Content-Type", "").lower()
            data = response.read()
        if not data or "json" in content_type:
            raise RuntimeError(
                "KokoroTTS did not return audio bytes. Check its OpenAI-compatible endpoint configuration."
            )
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)
        # Validate actual WAV output; some compatible servers ignore response_format.
        with wave.open(str(output), "rb") as wav:
            if wav.getnframes() <= 0:
                raise RuntimeError("KokoroTTS returned an empty WAV file.")
        print(f"CINEAI_TTS_PROVIDER=kokoro language={language} voice={voice}", flush=True)
        return True
    except (urllib.error.URLError, TimeoutError, OSError, wave.Error, RuntimeError) as exc:
        print(f"CINEAI_KOKORO_WARNING language={language}: {exc}", flush=True)
        output.unlink(missing_ok=True)
        return False


def _create_piper_narration(text: str, output: Path, language: str, speed: int) -> bool:
    """Generate speech with a locally installed Piper neural voice model.

    Configure PIPER_MODEL or a language-specific PIPER_MODEL_<LANG> path.
    Piper and its model are optional so the base Railway image stays lightweight.
    """
    executable = os.getenv("PIPER_PATH", "piper").strip() or "piper"
    executable_path = shutil.which(executable)
    if not executable_path:
        return False

    model = os.getenv(f"PIPER_MODEL_{language.upper()}", "").strip() or os.getenv("PIPER_MODEL", "").strip()
    if not model or not Path(model).is_file():
        return False

    output.parent.mkdir(parents=True, exist_ok=True)
    command = [executable_path, "--model", model, "--output_file", str(output)]
    config = os.getenv("PIPER_CONFIG", "").strip()
    if config and Path(config).is_file():
        command.extend(["--config", config])
    # Piper controls prosody through model/config; do not distort pitch to fake speed.
    timeout = max(30, min(int(os.getenv("PIPER_TIMEOUT", "180")), 600))
    try:
        result = subprocess.run(
            command, input=text[:12000], capture_output=True, text=True,
            timeout=timeout, check=False,
        )
        if result.returncode != 0 or not output.is_file() or output.stat().st_size < 1000:
            detail = (result.stderr or result.stdout or "No diagnostic")[-1200:]
            print(f"CINEAI_PIPER_WARNING language={language}: {detail}", flush=True)
            output.unlink(missing_ok=True)
            return False
        with wave.open(str(output), "rb") as wav:
            if wav.getnframes() <= 0:
                raise RuntimeError("Piper returned an empty WAV file.")
        print(f"CINEAI_TTS_PROVIDER=piper language={language} model={Path(model).name}", flush=True)
        return True
    except (OSError, subprocess.SubprocessError, wave.Error, RuntimeError) as exc:
        print(f"CINEAI_PIPER_WARNING language={language}: {exc}", flush=True)
        output.unlink(missing_ok=True)
        return False


def _create_espeak_narration(text: str, output: Path, language: str, speed: int) -> bool:
    executable = _find_espeak()
    voice = find_available_voice(executable, language)
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [executable, "-v", voice, "-s", str(max(120, min(int(speed), 185))), "-w", str(output), text[:12000]],
        capture_output=True, text=True, timeout=180, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"eSpeak NG failed using voice {voice}: "
            f"{(result.stderr or result.stdout or 'No diagnostic')[-1200:]}"
        )
    print(f"CINEAI_TTS_PROVIDER=espeak language={language} voice={voice}", flush=True)
    return True


def create_narration(
    text: str,
    output: str | Path,
    language: str = "en",
    speed: int = 150,
) -> bool:
    """Generate narration: Kokoro neural voice first, eSpeak NG fallback.

    The existing renderer API is preserved. `speed` remains the legacy
    eSpeak words-per-minute setting; it is converted to a modest neural rate.
    """
    text = (text or "").strip()
    output = Path(output)
    if not text:
        raise ValueError("Narration text is empty.")

    language = (language or "en").lower().strip()
    if language == "auto":
        language = detect_script_language(text, "en")
    language = language.replace("_", "-").split("-")[0]
    if language not in VOICE_CANDIDATES:
        raise RuntimeError(f"Unsupported narration language: {language}")

    neural_speed = max(0.80, min(float(speed) / 150.0, 1.20))
    if _create_kokoro_narration(text, output, language, neural_speed):
        return True

    if _create_piper_narration(text, output, language, speed):
        return True

    _create_espeak_narration(text, output, language, speed)
    if not output.is_file() or output.stat().st_size < 1000:
        raise RuntimeError(f"Narration WAV was not created correctly for {language}.")
    try:
        with wave.open(str(output), "rb") as wav:
            if wav.getnframes() <= 0:
                raise RuntimeError("Narration WAV contains no audio frames.")
    except (wave.Error, OSError) as exc:
        raise RuntimeError(f"Generated narration is not a valid WAV file: {exc}") from exc
    return True
