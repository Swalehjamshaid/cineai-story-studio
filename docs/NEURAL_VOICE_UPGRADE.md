# CineAI Neural Voice Upgrade

## What changed

- `cineai/engines/audio.py` keeps the existing `create_narration(text, output, language, speed)` API.
- When a KokoroTTS OpenAI-compatible endpoint is configured and a matching voice is mapped, CineAI requests a neural WAV voice.
- If the service is not configured, unavailable, or has no mapped voice for the selected language, CineAI uses the existing local eSpeak NG fallback.
- The Streamlit audio description now reflects the neural-first/fallback design.

## Important language coverage

The app currently offers English, Urdu, Arabic, Hindi, Persian, French, Spanish, German, Russian, Italian, Portuguese, Bengali, Chinese, Japanese and Turkish.

The standard Kokoro voice map in this integration is deliberately limited to voice IDs documented for English, Hindi, French, Spanish, Italian, Portuguese, Japanese and Mandarin Chinese. This does **not** mean Kokoro provides a verified neural voice for every language in CineAI. Urdu, Arabic, Persian, Russian, Bengali and Turkish continue through eSpeak until a compatible, licensed neural voice model is selected and tested. German and Vietnamese can be enabled by setting their exact voice IDs after checking the deployed KokoroTTS voice list.

## Railway deployment configuration

1. Deploy a KokoroTTS server as a separate Railway service (or another reachable private service) using its official container instructions: https://github.com/hangry-labs/kokoroTTS
2. Enable/download the voice/model packs needed by your projects. The standard multilingual package covers English, Japanese, Mandarin, Spanish, French, Hindi, Italian and Brazilian Portuguese; optional packs add other languages.
3. In the CineAI Railway service, add:
   - `KOKORO_TTS_URL` = the internal base URL of the KokoroTTS service, e.g. `http://kokoro-tts.railway.internal:7860`
   - `KOKORO_TTS_MODEL` = `kokoro`
   - `KOKORO_TTS_TIMEOUT` = `180`
   - `KOKORO_TTS_API_KEY` = only if your TTS service is configured to require one
4. Redeploy CineAI. The adapter calls the OpenAI-compatible `/v1/audio/speech` endpoint and requests WAV output.
5. Check Railway logs for `CINEAI_TTS_PROVIDER=kokoro`. If the service cannot return a valid WAV, CineAI logs a warning and falls back to eSpeak NG.

Optional voice overrides:

- `KOKORO_VOICE_EN=af_heart`
- `KOKORO_VOICE_HI=hf_alpha`
- `KOKORO_VOICE_FR=ff_siwis`
- `KOKORO_VOICE_ES=ef_dora`
- `KOKORO_VOICE_IT=if_sara`
- `KOKORO_VOICE_PT=pf_dora`
- `KOKORO_VOICE_JA=jf_alpha`
- `KOKORO_VOICE_ZH=zf_xiaobei`

Use the exact voice IDs shown by your deployed KokoroTTS server. IDs can differ between model distributions.

## Resource and operational notes

- Keep TTS as a separate Railway service rather than loading a large neural model inside the Streamlit process. This isolates model memory from Blender rendering.
- Use Railway private networking where available; do not expose an unauthenticated TTS endpoint publicly.
- Neural voice generation adds latency. The renderer currently generates scene narration sequentially, so longer scripts will take longer to synthesize.
- The current movie renderer still uses one narration voice for the complete narration track. Per-character voice casting, emotion tags, dialogue turn scheduling, lip-sync and background music mixing are later upgrades, not included in this patch.
- No model can be described as natural or production-ready for a language until its output is listened to and evaluated by fluent speakers.

## Verification

Run from the project root:

```bash
python -m compileall -q app.py cineai
```

Then deploy to a staging Railway environment and generate a short 2-scene sample in each target language. Check the logs and listen to the resulting MP4 before promoting the change.
