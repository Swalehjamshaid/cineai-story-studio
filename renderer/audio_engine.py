from pathlib import Path

def create_narration(text, output_path, language='en'):
    if not (text or '').strip(): return False
    try:
        from gtts import gTTS
        Path(output_path).parent.mkdir(parents=True,exist_ok=True)
        gTTS(text=text,lang=language).save(str(output_path))
        return Path(output_path).exists() and Path(output_path).stat().st_size>0
    except Exception:
        return False
