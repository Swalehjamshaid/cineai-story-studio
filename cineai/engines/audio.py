from __future__ import annotations
import shutil, subprocess
from pathlib import Path

def create_narration(text: str, output: Path, language: str = "en") -> bool:
    """Use locally installed eSpeak NG; no paid or remote TTS service."""
    if not text.strip():
        return False
    executable = shutil.which("espeak-ng") or shutil.which("espeak")
    if not executable:
        return False
    voice = {"en":"en", "ur":"ur", "ar":"ar", "fr":"fr", "es":"es"}.get(language, "en")
    try:
        subprocess.run([executable, "-v", voice, "-s", "150", "-w", str(output), text[:12000]],
                       check=True, capture_output=True, timeout=180)
        return output.exists() and output.stat().st_size > 1000
    except (subprocess.SubprocessError, OSError):
        return False
