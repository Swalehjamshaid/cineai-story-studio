# ================================================================
# CINEAI DEEPNOTE WORKER
# Railway PostgreSQL queue + Hugging Face Gradio Space + FFmpeg
# Supports requested durations: 5s, 20s, 30s, 1m, 2m, 3m
# Paste this entire file into ONE Deepnote Python cell and run it.
# Required Deepnote project secrets:
#   DATABASE_URL = Railway PostgreSQL PUBLIC URL (not railway.internal)
#   HF_TOKEN     = Hugging Face token (if the Space is private/gated)
# Optional:
#   HF_SPACE_ID  = Jimygenious/cineai-wan21-gpu-worker
#   CINEAI_OUTPUT_DIR = /work/CineAI_Output
# ================================================================

import os, sys, time, json, math, shutil, traceback, subprocess, re, threading, asyncio
from pathlib import Path
from urllib.parse import urlparse
from getpass import getpass

# ---- Install dependencies in this notebook environment ----
subprocess.run([
    sys.executable, "-m", "pip", "install", "-q",
    "psycopg[binary]", "gradio_client>=1.5,<2", "huggingface_hub",
    "edge-tts", "imageio-ffmpeg", "requests"
], check=True)

import psycopg
import requests
import edge_tts
import imageio_ffmpeg
from psycopg.rows import dict_row
from gradio_client import Client
from huggingface_hub import HfApi

# ---- Configuration ----
SPACE_ID = os.getenv("HF_SPACE_ID", "Jimygenious/cineai-wan21-gpu-worker").strip()
WORKER_ID = os.getenv("CINEAI_WORKER_ID", "deepnote-cineai-worker").strip()
POLL_SECONDS = int(os.getenv("CINEAI_POLL_SECONDS", "8"))
OUTPUT_ROOT = Path(os.getenv("CINEAI_OUTPUT_DIR", "/work/CineAI_Output"))
OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SUPPORTED_DURATIONS = (5, 20, 30, 60, 120, 180)
ESTIMATED_CLIP_SECONDS = 33 / 15  # Space endpoint: 33 frames at 15 FPS ~= 2.2s
MAX_SCENES = 90                 # 3 minutes needs about 82 clips
SCENE_RETRIES = 3
SPACE_API = "/generate_video_and_voice"

# ---- Secrets: prefer Deepnote Environment variables / Secrets ----
def secret(name):
    value = os.getenv(name, "").strip()
    if value:
        return value
    return getpass(f"Enter {name} (hidden): ").strip()

DATABASE_URL = secret("DATABASE_URL")
HF_TOKEN = os.getenv("HF_TOKEN", "").strip()
if not HF_TOKEN:
    # Public Spaces may not need a token. Ask only if the user wants to supply one.
    print("HF_TOKEN not set; continuing anonymously for a public Space.")

parsed = urlparse(DATABASE_URL)
if parsed.scheme not in ("postgres", "postgresql") or not parsed.hostname:
    raise ValueError("DATABASE_URL must be a valid Railway PostgreSQL public URL.")
if "railway.internal" in parsed.hostname:
    raise ValueError("Use Railway's PUBLIC PostgreSQL URL; Deepnote cannot resolve railway.internal.")

api = HfApi(token=HF_TOKEN or None)
print("CineAI worker starting")
print("Hugging Face Space:", SPACE_ID)
print("Output directory:", OUTPUT_ROOT)

# ---- 20 language voice options (Edge TTS voice availability can change) ----
LANGUAGES = {
    "en": ("English", "en-US-AriaNeural"),
    "ur": ("Urdu", "ur-PK-UzmaNeural"),
    "ar": ("Arabic", "ar-SA-ZariyahNeural"),
    "hi": ("Hindi", "hi-IN-SwaraNeural"),
    "bn": ("Bengali", "bn-BD-NabanitaNeural"),
    "zh": ("Chinese", "zh-CN-XiaoxiaoNeural"),
    "ja": ("Japanese", "ja-JP-NanamiNeural"),
    "ko": ("Korean", "ko-KR-SunHiNeural"),
    "fr": ("French", "fr-FR-DeniseNeural"),
    "de": ("German", "de-DE-KatjaNeural"),
    "es": ("Spanish", "es-ES-ElviraNeural"),
    "pt": ("Portuguese", "pt-BR-FranciscaNeural"),
    "ru": ("Russian", "ru-RU-SvetlanaNeural"),
    "tr": ("Turkish", "tr-TR-EmelNeural"),
    "it": ("Italian", "it-IT-ElsaNeural"),
    "nl": ("Dutch", "nl-NL-ColetteNeural"),
    "id": ("Indonesian", "id-ID-GadisNeural"),
    "th": ("Thai", "th-TH-PremwadeeNeural"),
    "vi": ("Vietnamese", "vi-VN-HoaiMyNeural"),
    "pa": ("Punjabi", "pa-IN-OjasNeural"),
}

STYLE_DIRECTIONS = {
    "3d cartoon": "high-quality stylized 3D animated family film, expressive characters",
    "2d animation": "hand-drawn 2D animation, clean line art, painted backgrounds",
    "anime": "original anime-inspired animation, expressive acting, detailed backgrounds",
    "clay animation": "stop-motion clay animation, tactile clay surfaces, miniature sets",
    "paper cutout": "layered paper-cutout animation, textured paper and dimensional shadows",
    "pixel art": "coherent animated pixel-art world, retro game visual language",
    "watercolor": "watercolor animated illustration, flowing pigment and soft painted scenery",
    "storybook": "storybook illustration brought to life, warm colors and gentle motion",
    "realistic": "cinematic realistic visual style, natural environments and believable movement",
    "fantasy": "original fantasy animation, magical environments and cinematic light",
    "sci-fi": "original science-fiction animation, futuristic environments and technology",
    "educational": "bright educational animation, clear visual demonstrations and friendly characters",
    "comic": "comic-book animation, bold shapes, dynamic panels and expressive action",
    "chibi": "cute chibi character animation, rounded proportions and colorful backgrounds",
    "3d realistic": "polished realistic 3D animation, detailed materials and cinematic lighting",
    "cinematic 3d feature film": "cinematic high-end 3D animated feature film, expressive characters, detailed environments",
    "cinematic storybook": "cinematic storybook illustration animation, warm painterly backgrounds and gentle motion",
    "motion comic": "dynamic motion-comic animation, illustrated panels, expressive poses and cinematic transitions",
    "anime-inspired original artwork": "original anime-inspired animation, expressive acting and detailed painted backgrounds",
    "fantasy adventure": "cinematic fantasy adventure animation, magical environments and heroic action",
    "noir graphic novel": "noir graphic-novel animation, dramatic shadows, inked textures and cinematic framing",
    "children's illustration": "bright children's book illustration animation, friendly characters and playful colors",
    "educational explainer": "clear educational animation, friendly characters and visual demonstrations",
}

# ---- Database connection and schema verification ----
def connect_db():
    return psycopg.connect(
        DATABASE_URL, sslmode="require", connect_timeout=30,
        autocommit=True, row_factory=dict_row
    )

conn = connect_db()
with conn.cursor() as cur:
    cur.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = 'cineai_colab_jobs'
    """)
    columns = {row["column_name"] for row in cur.fetchall()}
required = {
    "id", "prompt", "genre", "duration_seconds", "language", "voice",
    "aspect_ratio", "status", "progress", "total_scenes", "completed_scenes",
    "output_video", "output_audio", "error", "worker_id", "created_at",
    "started_at", "completed_at", "updated_at"
}
missing = required - columns
if missing:
    raise RuntimeError(
        "Railway cineai_colab_jobs is missing columns: " + ", ".join(sorted(missing))
        + ". Deploy the matching Railway app/database schema before running this worker."
    )
print("SUCCESS: Connected to Railway PostgreSQL; queue schema verified.")

# ---- Hugging Face Space status / connection ----
def space_status():
    try:
        info = api.space_info(SPACE_ID, token=HF_TOKEN or None)
        runtime = getattr(info, "runtime", None)
        return str(getattr(runtime, "stage", "UNKNOWN")).upper() if runtime else "UNKNOWN"
    except Exception as exc:
        print("Space status lookup warning:", str(exc)[:500])
        return "UNKNOWN"

def connect_space():
    stage = space_status()
    print("Hugging Face Space status:", stage)
    if "PAUSED" in stage:
        raise RuntimeError(
            f"Hugging Face Space {SPACE_ID} is PAUSED. Resume/restart it in its owner dashboard: "
            f"https://huggingface.co/spaces/{SPACE_ID} . Code cannot reliably wake a manually paused Space."
        )
    last = None
    for attempt in range(1, 6):
        try:
            client = Client(SPACE_ID, hf_token=HF_TOKEN or None, verbose=False)
            print("SUCCESS: Connected to Hugging Face Space.")
            return client
        except Exception as exc:
            last = exc
            print(f"Space connection attempt {attempt}/5 failed: {exc}")
            if attempt < 5:
                time.sleep(15 * attempt)
    raise RuntimeError(f"Cannot connect to Hugging Face Space: {last}")

space = connect_space()

# ---- General helpers ----
def validate_duration(value):
    value = int(value or 30)
    if value not in SUPPORTED_DURATIONS:
        raise ValueError(f"Unsupported duration {value}s. Allowed: {SUPPORTED_DURATIONS}")
    return value

def expected_scene_count(seconds):
    return min(MAX_SCENES, math.ceil(seconds / ESTIMATED_CLIP_SECONDS))

def parse_payload(raw):
    try:
        obj = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        obj = {"prompt": str(raw)}
    if isinstance(obj, str):
        obj = {"prompt": obj}
    return obj if isinstance(obj, dict) else {"prompt": str(obj)}

def update_job(job_id, **fields):
    allowed = {
        "status", "progress", "total_scenes", "completed_scenes", "output_video",
        "output_audio", "error", "worker_id", "started_at", "completed_at"
    }
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    # Values are parameterized; only the fixed allow-listed column names enter SQL.
    sets = []
    vals = []
    for key, value in fields.items():
        if key == "completed_at" and value == "now()":
            sets.append("completed_at = NOW()")
        else:
            sets.append(f"{key} = %s")
            vals.append(value)
    vals.append(int(job_id))
    with conn.cursor() as cur:
        cur.execute(
            f"UPDATE cineai_colab_jobs SET {', '.join(sets)}, updated_at=NOW() WHERE id=%s",
            vals
        )

def claim_job():
    with conn.cursor() as cur:
        cur.execute("""
            WITH next_job AS (
                SELECT id FROM cineai_colab_jobs
                WHERE status='queued'
                ORDER BY created_at ASC
                FOR UPDATE SKIP LOCKED LIMIT 1
            )
            UPDATE cineai_colab_jobs j
            SET status='processing', worker_id=%s,
                started_at=NOW(), updated_at=NOW(), error=NULL
            FROM next_job WHERE j.id=next_job.id
            RETURNING j.*
        """, (WORKER_ID,))
        return cur.fetchone()

def scene_source(payload):
    scenes = payload.get("scenes") or []
    return [s for s in scenes if isinstance(s, dict)] if isinstance(scenes, list) else []

def build_scene_prompts(payload, count):
    source_scenes = scene_source(payload)
    story = str(payload.get("prompt") or payload.get("story") or payload.get("logline") or "")
    if not story and source_scenes:
        story = " ".join(str(s.get("visual_prompt") or s.get("description") or "") for s in source_scenes)
    if not story:
        raise ValueError("Job has no story/prompt text.")
    title = str(payload.get("title") or "CineAI Movie")
    genre = str(payload.get("genre") or "Drama")
    style_key = str(payload.get("animation_style") or payload.get("style") or "3d cartoon").lower()
    style = STYLE_DIRECTIONS.get(style_key, STYLE_DIRECTIONS["3d cartoon"])
    characters = payload.get("characters") or []
    cast = "; ".join(
        f"{c.get('name','Character')}: {c.get('description','')}" for c in characters if isinstance(c, dict)
    )
    prompts, narration = [], []
    for i in range(count):
        if source_scenes:
            s = source_scenes[min(len(source_scenes)-1, int(i * len(source_scenes) / count))]
        else:
            s = {}
        visual = str(s.get("visual_prompt") or s.get("visual") or s.get("description") or story)
        action = str(s.get("action") or f"Show the next story beat, shot {i+1} of {count}.")
        camera = str(s.get("camera") or "motivated cinematic camera movement")
        prompts.append(
            f"Create a cinematic animated film shot, shot {i+1} of {count}. "
            f"Film: {title}. Genre: {genre}. Visual style: {style}. "
            f"Story: {story}. Scene visual: {visual}. Action: {action}. Camera: {camera}. "
            f"Character continuity: {cast}. Keep character identity, face, clothing, colors "
            "and proportions consistent. Show clear purposeful movement, coherent anatomy, "
            "expressive acting, detailed environment and professional lighting. "
            "No captions, subtitles, text, logos or watermarks."
        )
        line = str(s.get("narration") or s.get("dialogue") or "").strip()
        narration.append(line)
    if not any(narration):
        narration = [story]
    return prompts, narration, story, style_key

def get_voice(job, payload):
    lang = str(job.get("language") or payload.get("language") or "en").lower().split("-")[0]
    lang_name, default_voice = LANGUAGES.get(lang, LANGUAGES["en"])
    # Railway stores a default English voice for legacy rows. When no explicit
    # voice was selected, use the voice matching the selected language.
    stored_voice = str(job.get("voice") or "").strip()
    payload_voice = str(payload.get("voice") or "").strip()
    if payload_voice:
        voice = payload_voice
    elif stored_voice and not (stored_voice == "en-US-AriaNeural" and lang != "en"):
        voice = stored_voice
    else:
        voice = default_voice
    return lang, lang_name, voice

def download_result(value, destination):
    """Handle Gradio file output as local path, dict path/url, or URL."""
    source = value
    if isinstance(value, dict):
        source = value.get("path") or value.get("url") or value.get("name")
    if not source:
        raise RuntimeError("Hugging Face returned an empty file result.")
    source = str(source)
    p = Path(source)
    if p.is_file():
        shutil.copy2(p, destination)
    elif source.startswith("http://") or source.startswith("https://"):
        response = requests.get(source, timeout=300)
        response.raise_for_status()
        destination.write_bytes(response.content)
    else:
        raise RuntimeError(f"Cannot access Hugging Face returned file: {source[:300]}")
    if not destination.exists() or destination.stat().st_size < 1024:
        raise RuntimeError("Downloaded scene file is empty or invalid.")
    return destination

def run_ffmpeg(args, timeout=1800):
    proc = subprocess.run(
        [FFMPEG, "-hide_banner", "-loglevel", "error", "-y"] + [str(x) for x in args],
        capture_output=True, text=True, timeout=timeout
    )
    if proc.returncode:
        raise RuntimeError("FFmpeg failed: " + (proc.stderr or "")[-3000:])

def probe_duration(path):
    p = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", p.stderr or "")
    return int(m.group(1))*3600 + int(m.group(2))*60 + float(m.group(3)) if m else None

def tts_to_file(text, voice, output):
    async def make():
        await edge_tts.Communicate(text, voice).save(str(output))
    errors = []
    def runner():
        try:
            asyncio.run(make())
        except Exception as e:
            errors.append(e)
    t = threading.Thread(target=runner)
    t.start(); t.join()
    if errors:
        raise RuntimeError(f"Narration generation failed: {errors[0]}")
    if not output.exists() or output.stat().st_size < 500:
        raise RuntimeError("Narration audio file was not created.")

# ---- Process one Railway queue job ----
def process_job(job):
    jid = int(job["id"])
    payload = parse_payload(job.get("prompt", ""))
    duration = validate_duration(job.get("duration_seconds", 30))
    count = expected_scene_count(duration)
    lang, lang_name, voice = get_voice(job, payload)
    prompts, narration_parts, story, style = build_scene_prompts(payload, count)
    job_dir = OUTPUT_ROOT / f"job_{jid}"
    job_dir.mkdir(parents=True, exist_ok=True)
    update_job(jid, total_scenes=count, completed_scenes=0, progress=1, worker_id=WORKER_ID)
    print(f"\nJOB {jid}: {duration}s | {count} scenes | {lang_name} | {style}")
    clips = []

    for i, prompt in enumerate(prompts, 1):
        clip = job_dir / f"scene_{i:03d}.mp4"
        # Retain completed clips if the Deepnote cell/session is restarted.
        if not clip.exists() or clip.stat().st_size < 1024:
            last_error = None
            for attempt in range(1, SCENE_RETRIES + 1):
                try:
                    if "PAUSED" in space_status():
                        raise RuntimeError("Hugging Face Space became PAUSED during rendering.")
                    scene_text = narration_parts[i-1] if i-1 < len(narration_parts) else ""
                    result = space.predict(
                        prompt,
                        "blurry, flickering, distorted anatomy, low quality, watermark, text",
                        scene_text,
                        42 + i,
                        480, 352, 33, 10,
                        api_name=SPACE_API
                    )
                    if not isinstance(result, (list, tuple)) or len(result) < 1:
                        raise RuntimeError(f"Unexpected Space response: {result!r}")
                    download_result(result[0], clip)
                    break
                except Exception as exc:
                    last_error = exc
                    print(f"Scene {i}/{count}, attempt {attempt}/{SCENE_RETRIES} failed: {exc}")
                    if attempt < SCENE_RETRIES:
                        time.sleep(12 * attempt)
            else:
                raise RuntimeError(f"Scene {i}/{count} failed after retries: {last_error}")
        clips.append(clip)
        done = i
        update_job(jid, completed_scenes=done, progress=min(85, int(done/count*80)))
        print(f"Scene {done}/{count} ready ({clip.stat().st_size:,} bytes)")

    # Normalize all clips to a common format before concatenation.
    ratio = str(job.get("aspect_ratio") or payload.get("aspect_ratio") or "16:9")
    dimensions = {"16:9": (1280,720), "9:16": (720,1280), "1:1": (720,720), "4:3": (960,720)}
    width, height = dimensions.get(ratio, dimensions["16:9"])
    normalized = []
    for i, clip in enumerate(clips, 1):
        out = job_dir / f"normalized_{i:03d}.mp4"
        run_ffmpeg([
            "-i", clip,
            "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps=24,format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", out
        ])
        normalized.append(out)

    concat = job_dir / "concat.txt"
    concat.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in normalized), encoding="utf-8")
    silent = job_dir / "joined_silent.mp4"
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", concat, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", silent])

    # Create narration in the selected language/voice, then mux it with the movie.
    narration_text = " ".join(x for x in narration_parts if x).strip() or story
    audio = job_dir / f"cineai_{jid}_narration.mp3"
    tts_to_file(narration_text, voice, audio)
    final = job_dir / f"cineai_{jid}_{duration}s.mp4"
    # -t guarantees requested duration only if generated visuals are at least that long.
    available = probe_duration(silent) or 0
    if available < duration - 0.25:
        raise RuntimeError(
            f"Generated footage is only {available:.1f}s; requested {duration}s. "
            "The Hugging Face Space returned shorter clips than its expected 2.2s. "
            "No fake duration extension was applied."
        )
    run_ffmpeg([
        "-i", silent, "-i", audio,
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", "setpts=PTS-STARTPTS", "-af", "apad",
        "-t", str(duration), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", final
    ])
    actual = probe_duration(final)
    if not final.exists() or final.stat().st_size < 10000:
        raise RuntimeError("Final MP4 validation failed.")
    if actual is None or actual < duration - 1:
        raise RuntimeError(f"Final MP4 duration check failed: got {actual}, expected {duration}s.")

    update_job(
        jid, status="completed", progress=100, completed_scenes=count,
        output_video=str(final.resolve()), output_audio=str(audio.resolve()),
        completed_at="now()"
    )
    print(f"SUCCESS: Job {jid} completed: {final} ({actual:.1f}s)")

# ---- Worker loop ----
print("\nCINEAI DEEPNOTE WORKER ONLINE")
print("Queue: cineai_colab_jobs | Durations: 5, 20, 30, 60, 120, 180 seconds")
print("Scene counts:", {d: expected_scene_count(d) for d in SUPPORTED_DURATIONS})
print("Styles:", ", ".join(STYLE_DIRECTIONS))
print("Languages:", len(LANGUAGES))
print("Output:", OUTPUT_ROOT.resolve())
print("Stop execution to stop the worker. Keep this cell running while Railway submits jobs.")

try:
    while True:
        try:
            job = claim_job()
        except Exception as db_exc:
            print("Railway DB connection issue; reconnecting:", db_exc)
            try:
                conn.close()
            except Exception:
                pass
            time.sleep(5)
            conn = connect_db()
            continue
        if not job:
            time.sleep(POLL_SECONDS)
            continue
        print(f"\nClaimed Railway job #{job['id']}")
        try:
            process_job(job)
        except Exception as exc:
            traceback.print_exc()
            try:
                update_job(int(job["id"]), status="failed", error=f"{type(exc).__name__}: {exc}"[:4000])
            except Exception as db_exc:
                print("Could not write failure status to Railway:", db_exc)
            print(f"Job #{job['id']} failed; see Railway row error field.")
except KeyboardInterrupt:
    print("CineAI worker stopped by user.")
finally:
    try:
        conn.close()
    except Exception:
        pass
