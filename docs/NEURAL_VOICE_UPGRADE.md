# CineAI voice production — neural-first configuration

CineAI uses a provider cascade so a missing neural model does not silently break the movie:

1. **KokoroTTS** — preferred neural voice provider through an OpenAI-compatible `/v1/audio/speech` endpoint.
2. **Piper** — optional local neural TTS model, useful when the binary and a compatible voice model are installed on the rendering machine.
3. **eSpeak NG** — last-resort offline fallback. It is intelligible but is not intended to be the premium cinematic voice.

No code can guarantee “world-class” voice quality without testing the actual model, voice, language, pronunciation and audio mix. Evaluate each language with fluent speakers before publishing. Urdu support must be tested with a specifically compatible Urdu model; the standard Kokoro voice map in this project does not claim native Urdu coverage.

## Preferred Kokoro neural service

Deploy a KokoroTTS-compatible service on a machine with suitable resources. It may be self-hosted without per-character API fees, but compute and hosting are not necessarily free. Configure these variables in CineAI:

- `KOKORO_TTS_URL` — service base URL or complete `/v1/audio/speech` endpoint.
- `KOKORO_TTS_MODEL` — default `kokoro`.
- `KOKORO_TTS_TIMEOUT` — default `180` seconds.
- `KOKORO_TTS_API_KEY` — optional bearer token if the service requires it.

Default voice mappings are in `cineai/engines/audio.py`. Override exact IDs reported by the deployed service with `KOKORO_VOICE_EN`, `KOKORO_VOICE_HI`, `KOKORO_VOICE_FR`, `KOKORO_VOICE_ES`, `KOKORO_VOICE_IT`, `KOKORO_VOICE_PT`, `KOKORO_VOICE_JA` or `KOKORO_VOICE_ZH`.

## Optional local Piper neural voice

Install Piper on the rendering host and download a compatible `.onnx` voice model plus its matching `.onnx.json` configuration from a trusted model source. Check the model's language, speaker, sample quality and licence before use. Do not assume a model is commercially licensed merely because the runtime is open source.

Set:

- `PIPER_PATH` — executable path or command name; default `piper`.
- `PIPER_MODEL` — path to the default `.onnx` voice model.
- `PIPER_MODEL_UR`, `PIPER_MODEL_EN`, etc. — optional per-language model path overrides. These override `PIPER_MODEL` for that language.
- `PIPER_CONFIG` — optional matching `.onnx.json` path.
- `PIPER_TIMEOUT` — default `180` seconds.

Piper is deliberately not installed in the Railway web image by default: the executable and voice model distribution varies, and model files can be large. Install it on a dedicated local rendering worker or mount the model from persistent storage. Keep model files outside ephemeral temporary directories.

## Audio finishing

Blender renders each scene. CineAI synthesizes scene narration, concatenates the WAV files, normalizes loudness toward -16 LUFS / -1.5 dBTP, pads the track to movie duration and muxes AAC audio into the MP4. This is a sensible web-video starting point, not a substitute for human mixing, dialogue editing, licensed music and final mastering.

## Language and voice QA checklist

For each target language, test a 30–60 second script containing names, numbers, punctuation and natural dialogue. A fluent reviewer should score:

- pronunciation and accent authenticity;
- prosody, pauses and emotional delivery;
- intelligibility on phone speakers;
- clipping, hiss, distortion and loudness consistency;
- timing against the scene and subtitles;
- model and voice licence suitability.

Do not label a language “premium” or “production-ready” until it passes review. For Urdu, Arabic and other right-to-left languages, also verify Unicode text handling, caption shaping and subtitle direction independently of the speech engine.

## Railway cost boundary

The Railway application can orchestrate the project, but running a high-quality neural voice model and Blender together on a small CPU service can be slow and memory intensive. For no additional hosted-service spending, use the user's own computer as the rendering host and keep Railway for the web app and PostgreSQL. A self-hosted Kokoro service still consumes compute, even if the software has no licence fee.
