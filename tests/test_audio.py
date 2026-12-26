"""Offline unit tests for the multilingual neural-first narration adapter."""
import io
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from cineai.engines import audio


def wav_bytes():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22050)
        wav.writeframes(b"\x00\x00" * 2205)
    return buffer.getvalue()


class AudioAdapterTests(unittest.TestCase):
    def test_all_app_languages_have_fallback_candidates(self):
        expected = {"en", "ur", "ar", "hi", "fa", "fr", "es", "de", "ru", "it", "pt", "bn", "zh", "ja", "tr"}
        self.assertTrue(expected.issubset(audio.VOICE_CANDIDATES))

    def test_detects_hindi_script(self):
        self.assertEqual(audio.detect_script_language("नमस्ते दुनिया"), "hi")

    def test_detects_bengali_script(self):
        self.assertEqual(audio.detect_script_language("বাংলা ভাষা"), "bn")

    def test_kokoro_endpoint_appends_openai_path(self):
        with patch.dict("os.environ", {"KOKORO_TTS_URL": "http://localhost:7860"}):
            self.assertEqual(audio._kokoro_endpoint(), "http://localhost:7860/v1/audio/speech")

    def test_kokoro_response_must_be_valid_wav(self):
        class Response(io.BytesIO):
            headers = {"Content-Type": "audio/wav"}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.close()

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "voice.wav"
            with patch.dict("os.environ", {"KOKORO_TTS_URL": "http://localhost:7860"}), \
                 patch("cineai.engines.audio.urllib.request.urlopen", return_value=Response(wav_bytes())):
                self.assertTrue(audio._create_kokoro_narration("Hello CineAI", target, "en", 1.0))
            with wave.open(str(target), "rb") as result:
                self.assertGreater(result.getnframes(), 0)

    def test_invalid_kokoro_audio_falls_back(self):
        class Response(io.BytesIO):
            headers = {"Content-Type": "application/json"}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.close()

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "voice.wav"
            with patch.dict("os.environ", {"KOKORO_TTS_URL": "http://localhost:7860"}), \
                 patch("cineai.engines.audio.urllib.request.urlopen", return_value=Response(b'{"error":"bad"}')):
                self.assertFalse(audio._create_kokoro_narration("Hello", target, "en", 1.0))
            self.assertFalse(target.exists())

    def test_create_narration_uses_neural_provider_when_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "voice.wav"
            with patch("cineai.engines.audio._create_kokoro_narration", return_value=True) as neural:
                self.assertTrue(audio.create_narration("Hello there", target, "en"))
                neural.assert_called_once()

    def test_create_narration_uses_piper_before_espeak(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "voice.wav"
            with patch("cineai.engines.audio._create_kokoro_narration", return_value=False), \
                 patch("cineai.engines.audio._create_piper_narration", return_value=True) as piper, \
                 patch("cineai.engines.audio._create_espeak_narration") as espeak:
                self.assertTrue(audio.create_narration("Hello there", target, "en"))
                piper.assert_called_once()
                espeak.assert_not_called()

    def test_create_narration_falls_back_to_espeak(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "voice.wav"
            def write_fallback(text, output, language, speed):
                Path(output).write_bytes(wav_bytes())
                return True
            with patch("cineai.engines.audio._create_kokoro_narration", return_value=False), \
                 patch("cineai.engines.audio._create_espeak_narration", side_effect=write_fallback):
                self.assertTrue(audio.create_narration("Hello there", target, "en"))
            with wave.open(str(target), "rb") as result:
                self.assertGreater(result.getnframes(), 0)

    def test_unsupported_language_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "Unsupported narration language"):
                audio.create_narration("Hello there", Path(tmp) / "voice.wav", "xx")

    def test_empty_narration_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "empty"):
                audio.create_narration("  ", Path(tmp) / "empty.wav")


if __name__ == "__main__":
    unittest.main()
