import os
import json
import uuid
import base64
import subprocess
import shutil
from pathlib import Path

import streamlit as st
from PIL import Image, ImageDraw
from gtts import gTTS
from groq import Groq
from openai import OpenAI
from magic_hour import Client as MagicHourClient
from sqlalchemy import create_engine, text

# ---------------------------------------------------------------------
# CineAI Story Studio
# Groq: screenplay/story/scene prompts
# OpenAI Images: optional scene artwork
# gTTS: narration
# FFmpeg: MP4 assembly
# Railway PostgreSQL: project records
# ---------------------------------------------------------------------

APP_NAME = "CineAI Story Studio"
DATA_DIR = Path(os.getenv("DATA_DIR", "/tmp/cineai"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1").strip()
MAGIC_HOUR_API_KEY = os.getenv("MAGIC_HOUR_API_KEY", "").strip()
MAGIC_HOUR_MODEL = os.getenv("MAGIC_HOUR_MODEL", "ltx-2.5").strip()

LANGUAGE_CODES = {
    "English": "en",
    "Urdu": "ur",
    "Spanish": "es",
    "French": "fr",
    "Arabic": "ar",
}

st.set_page_config(page_title=APP_NAME, page_icon="🎬", layout="wide")


# ----------------------------- Database ------------------------------

def get_database_engine():
    if not DATABASE_URL:
        return None

    url = DATABASE_URL
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://") and "+psycopg" not in url:
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)

    return create_engine(url, pool_pre_ping=True, pool_recycle=300)


def init_db():
    engine = get_database_engine()
    if engine is None:
        return False, "DATABASE_URL is not configured. Projects will not be saved permanently."

    try:
        with engine.begin() as connection:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS cineai_projects (
                    id VARCHAR(36) PRIMARY KEY,
                    title TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    language VARCHAR(40) NOT NULL,
                    style VARCHAR(100) NOT NULL,
                    duration_seconds INTEGER NOT NULL,
                    script_json JSONB,
                    video_path TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
        return True, "Railway PostgreSQL connected."
    except Exception as exc:
        return False, f"Database connection issue: {exc}"


def save_project(project_id, title, prompt, language, style, duration, script, video_path):
    engine = get_database_engine()
    if engine is None:
        return

    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO cineai_projects
                (id, title, prompt, language, style, duration_seconds, script_json, video_path)
            VALUES
                (:id, :title, :prompt, :language, :style, :duration,
                 CAST(:script AS JSONB), :video_path)
            ON CONFLICT (id) DO UPDATE SET
                script_json = EXCLUDED.script_json,
                video_path = EXCLUDED.video_path
        """), {
            "id": project_id,
            "title": title,
            "prompt": prompt,
            "language": language,
            "style": style,
            "duration": duration,
            "script": json.dumps(script, ensure_ascii=False),
            "video_path": str(video_path),
        })


# -------------------------- AI screenplay ----------------------------

def make_script(prompt, language, style, duration, groq_client):
    """Generate a structured, original story using Groq."""
    system_prompt = f"""
You are a professional animated-film screenwriter and storyboard planner.

Create an original, family-friendly animated story in {language}.
Visual direction: {style}.
Target video duration: approximately {duration} seconds.

Return ONLY valid JSON with exactly this general structure:
{{
  "title": "short memorable title",
  "logline": "one-sentence story summary",
  "narration": "complete narration",
  "scenes": [
    {{
      "scene_number": 1,
      "duration_seconds": 12,
      "visual_prompt": "specific cinematic image prompt for this scene",
      "narration": "spoken narration for this scene",
      "camera_direction": "subtle camera movement suggestion"
    }}
  ]
}}

Requirements:
- Create 4 to 8 scenes.
- Make the scenes form a clear beginning, middle, and satisfying ending.
- Keep the total scene duration close to the requested duration.
- Keep the same main characters visually consistent in every scene.
- Repeat each important character's defining appearance in relevant visual prompts.
- Describe setting, lighting, composition, emotion, and action in every visual prompt.
- Do not request text, subtitles, logos, watermarks, or written words inside images.
- Write narration in the requested language.
- Do not imitate copyrighted franchises or living artists.
- Return valid JSON only, with no Markdown fences.
"""

    response = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
        temperature=0.75,
    )

    raw = response.choices[0].message.content
    script = json.loads(raw)

    # Validate and normalize the model response so downstream rendering is reliable.
    if not isinstance(script, dict) or not isinstance(script.get("scenes"), list):
        raise ValueError("Groq returned an invalid screenplay structure.")

    scenes = script["scenes"][:8]
    if len(scenes) < 2:
        raise ValueError("Groq returned too few scenes. Please try another story prompt.")

    normalized = []
    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            continue
        visual_prompt = str(scene.get("visual_prompt", "")).strip()
        narration = str(scene.get("narration", "")).strip()
        if not visual_prompt:
            visual_prompt = f"Cinematic {style} scene based on: {prompt}"
        if not narration:
            narration = str(script.get("narration", prompt)).strip()

        normalized.append({
            "scene_number": index,
            "duration_seconds": max(3, int(scene.get("duration_seconds", duration // len(scenes)))),
            "visual_prompt": visual_prompt,
            "narration": narration,
            "camera_direction": str(scene.get("camera_direction", "Slow cinematic push-in")),
        })

    if not normalized:
        raise ValueError("Groq did not provide usable scenes.")

    script["scenes"] = normalized
    script["title"] = str(script.get("title") or "Your Animated Story")
    script["logline"] = str(script.get("logline") or prompt)
    script["narration"] = str(script.get("narration") or " ".join(
        scene["narration"] for scene in normalized
    ))
    return script


# ----------------------------- Artwork --------------------------------

def create_placeholder(path, title, scene_no, prompt):
    """Fallback artwork for testing when no image provider key is configured."""
    image = Image.new("RGB", (1280, 720), (28, 38, 62))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (55, 55, 1225, 665),
        radius=32,
        fill=(47, 67, 100),
        outline=(120, 160, 210),
        width=4,
    )
    draw.text((95, 105), title[:70], fill="white")
    draw.text((95, 180), f"Scene {scene_no}", fill=(230, 230, 240))
    draw.text((95, 250), prompt[:180], fill=(220, 230, 245))
    draw.text((95, 610), "Demo artwork — add OPENAI_API_KEY for generated images",
              fill=(255, 220, 150))
    image.save(path)


def generate_scene_image(image_client, prompt, path, style):
    """Generate one image per scene using OpenAI Images."""
    result = image_client.images.generate(
        model=OPENAI_IMAGE_MODEL,
        prompt=(
            f"{prompt}. Visual style: {style}. "
            "Original cinematic animated film still, high-quality composition, "
            "expressive characters, consistent character design, no text, "
            "no subtitles, no logo, no watermark."
        ),
        size="1536x1024",
    )

    image_data = result.data[0]
    if getattr(image_data, "b64_json", None):
        Path(path).write_bytes(base64.b64decode(image_data.b64_json))
    elif getattr(image_data, "url", None):
        # OpenAI image responses are normally base64 for this workflow.
        # Fail clearly rather than silently producing a blank frame.
        raise RuntimeError("Image provider returned a URL instead of image data.")
    else:
        raise RuntimeError("Image provider returned no image data.")


# -------------------------- Audio and video ---------------------------

def make_narration(text_value, audio_path, language):
    language_code = LANGUAGE_CODES.get(language, "en")
    try:
        gTTS(text=text_value, lang=language_code).save(str(audio_path))
    except Exception as exc:
        raise RuntimeError(
            f"Text-to-speech failed for {language}. Check Railway network access "
            f"or choose English narration. Details: {exc}"
        )


def make_video(project_dir, script, use_magic_hour, magic_client, image_client,
               language, style, progress=None):
    """Render real Magic Hour video clips when configured; otherwise use the existing illustrated fallback."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is not installed in this Railway container.")

    clip_files = []
    scenes = script["scenes"]

    for index, scene in enumerate(scenes, start=1):
        audio_path = project_dir / f"scene_{index:02d}.mp3"
        clip_path = project_dir / f"clip_{index:02d}.mp4"

        narration = scene.get("narration") or script.get("narration") or script["title"]
        if progress:
            progress.write(f"Creating narration for scene {index}/{len(scenes)}...")
        make_narration(narration, audio_path, language)

        if use_magic_hour:
            if magic_client is None:
                raise RuntimeError("MAGIC_HOUR_API_KEY is required for AI video scenes.")

            # Current LTX-2.5 supports short text-to-video generations.
            # Generate a real moving scene for each Groq-written visual prompt.
            scene_prompt = (
                f"{scene['visual_prompt']}. "
                f"Visual style: {style}. "
                f"Camera direction: {scene.get('camera_direction', 'cinematic movement')}. "
                "Original animated film scene, coherent motion, expressive characters, "
                "high visual quality, no text, no subtitles, no logos, no watermark."
            )
            if progress:
                progress.write(f"Generating real AI video for scene {index}/{len(scenes)} with Magic Hour...")

            # Request a short clip. The SDK waits for completion and downloads the output.
            result = magic_client.v1.text_to_video.generate(
                end_seconds=5.0,
                style={"prompt": scene_prompt},
                aspect_ratio="16:9",
                audio=False,
                model=MAGIC_HOUR_MODEL,
                name=f"CineAI scene {index}",
                resolution="480p",
                wait_for_completion=True,
                download_outputs=True,
                download_directory=str(project_dir),
                max_wait_seconds=600,
            )

            downloaded = getattr(result, "downloaded_paths", None) or []
            if not downloaded:
                raise RuntimeError(
                    f"Magic Hour did not return a downloaded video for scene {index}. "
                    f"Project ID: {getattr(result, 'id', 'unknown')}; "
                    f"status: {getattr(result, 'status', 'unknown')}."
                )
            generated_video = Path(downloaded[0])
            if not generated_video.exists():
                raise RuntimeError(f"Magic Hour output file was not found: {generated_video}")

            # Loop the short generated scene under narration, then encode a consistent MP4 clip.
            mux_command = [
                ffmpeg, "-y",
                "-stream_loop", "-1", "-i", str(generated_video),
                "-i", str(audio_path),
                "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setsar=1",
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "libx264", "-preset", "veryfast",
                "-c:a", "aac", "-b:a", "192k",
                "-pix_fmt", "yuv420p", "-shortest",
                "-movflags", "+faststart", str(clip_path),
            ]
            completed = subprocess.run(mux_command, capture_output=True, text=True)
            if completed.returncode != 0:
                raise RuntimeError(
                    f"FFmpeg could not combine Magic Hour video and narration: "
                    f"{completed.stderr[-1500:]}"
                )
        else:
            # Preserve the original demo-image workflow when Magic Hour is not selected.
            image_path = project_dir / f"scene_{index:02d}.png"
            if image_client is not None:
                generate_scene_image(image_client, scene["visual_prompt"], image_path, style)
            else:
                create_placeholder(image_path, script["title"], index, scene["visual_prompt"])

            if progress:
                progress.write(f"Rendering illustrated fallback scene {index}/{len(scenes)}...")
            video_filter = (
                "scale=1400:788,"
                "zoompan=z='min(zoom+0.0008,1.08)':d=125:"
                "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                "s=1280x720:fps=25,"
                "setsar=1,format=yuv420p"
            )
            command = [
                ffmpeg, "-y",
                "-loop", "1", "-i", str(image_path),
                "-i", str(audio_path),
                "-vf", video_filter,
                "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
                "-c:a", "aac", "-b:a", "192k", "-pix_fmt", "yuv420p",
                "-shortest", str(clip_path),
            ]
            completed = subprocess.run(command, capture_output=True, text=True)
            if completed.returncode != 0:
                raise RuntimeError(f"FFmpeg scene rendering failed: {completed.stderr[-1500:]}")

        clip_files.append(clip_path)

    if progress:
        progress.write("Combining scenes into the final MP4...")

    concat_file = project_dir / "concat.txt"
    concat_file.write_text(
        "".join(f"file '{clip.resolve().as_posix()}'\n" for clip in clip_files),
        encoding="utf-8",
    )

    output_path = project_dir / "final_story.mp4"
    completed = subprocess.run(
        [
            ffmpeg, "-y", "-f", "concat", "-safe", "0",
            "-i", str(concat_file), "-c", "copy",
            "-movflags", "+faststart", str(output_path),
        ],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"FFmpeg final assembly failed: {completed.stderr[-1500:]}")
    return output_path


# ------------------------------- UI -----------------------------------

st.title("🎬 CineAI Story Studio")
st.caption(
    "Create an original narrated illustrated story. Groq writes the screenplay; "
    "image generation creates scene artwork; Python and FFmpeg assemble the MP4."
)

db_ok, db_message = init_db()
if db_ok:
    st.success(db_message)
else:
    st.warning(db_message)

if GROQ_API_KEY:
    st.success(f"Groq screenplay engine configured ({GROQ_MODEL}).")
else:
    st.error("GROQ_API_KEY is missing. Add it in Railway Variables to generate stories.")

if MAGIC_HOUR_API_KEY:
    st.info(f"Magic Hour video generation is configured ({MAGIC_HOUR_MODEL}).")
else:
    st.info(
        "MAGIC_HOUR_API_KEY is not configured. The app will use illustrated demo scenes, "
        "not AI-generated moving video."
    )

with st.sidebar:
    st.header("Create your story")
    story_prompt = st.text_area(
        "Story idea",
        "A curious young fox discovers a glowing tree that helps a lost bird find its way home.",
        height=140,
    )
    narration_language = st.selectbox(
        "Narration language",
        ["English", "Urdu", "Spanish", "French", "Arabic"],
    )
    visual_style = st.selectbox(
        "Visual style",
        [
            "Original 3D animated film",
            "2D cartoon",
            "Anime-inspired original style",
            "Watercolour storybook",
        ],
    )
    target_duration = st.select_slider(
        "Target duration (seconds)",
        options=[30, 45, 60, 90, 120, 180],
        value=60,
    )
    generate_ai_video = st.checkbox(
        "Generate real AI video scenes (requires MAGIC_HOUR_API_KEY)",
        value=bool(MAGIC_HOUR_API_KEY),
        disabled=not bool(MAGIC_HOUR_API_KEY),
    )
    generate_button = st.button(
        "✨ Generate animated story",
        type="primary",
        use_container_width=True,
        disabled=not bool(GROQ_API_KEY),
    )

if generate_button:
    if len(story_prompt.strip()) < 10:
        st.error("Please enter a story idea with at least 10 characters.")
        st.stop()

    if generate_ai_video and not MAGIC_HOUR_API_KEY:
        st.error("Add MAGIC_HOUR_API_KEY in Railway Variables.")
        st.stop()

    groq_client = Groq(api_key=GROQ_API_KEY)
    magic_client = MagicHourClient(token=MAGIC_HOUR_API_KEY) if generate_ai_video else None
    image_client = OpenAI(api_key=OPENAI_API_KEY) if (OPENAI_API_KEY and not generate_ai_video) else None

    project_id = str(uuid.uuid4())
    project_directory = DATA_DIR / project_id
    project_directory.mkdir(parents=True, exist_ok=True)

    try:
        with st.status("Producing your story...", expanded=True) as status:
            st.write("Groq is writing the screenplay and scene plan...")
            screenplay = make_script(
                story_prompt,
                narration_language,
                visual_style,
                target_duration,
                groq_client,
            )

            st.subheader(screenplay["title"])
            st.write(screenplay["logline"])
            st.write(f"Screenplay created with {len(screenplay['scenes'])} scenes.")

            st.write("Producing scene artwork, narration and MP4...")
            video_file = make_video(
                project_directory,
                screenplay,
                generate_ai_video,
                magic_client,
                image_client,
                narration_language,
                visual_style,
                progress=st,
            )

            try:
                save_project(
                    project_id,
                    screenplay["title"],
                    story_prompt,
                    narration_language,
                    visual_style,
                    target_duration,
                    screenplay,
                    video_file,
                )
            except Exception as db_exc:
                st.warning(f"Video was created, but the project record could not be saved: {db_exc}")

            status.update(label="Story production complete", state="complete")

        st.session_state["last_video"] = str(video_file)
        st.session_state["last_script"] = screenplay
        st.success("Your story video is ready.")

    except Exception as exc:
        st.error(f"Production failed: {exc}")
        st.info(
            "Check Railway deployment logs. Confirm GROQ_API_KEY is valid. "
            "If AI video is enabled, also check MAGIC_HOUR_API_KEY, Magic Hour model access and available credits."
        )

if "last_script" in st.session_state:
    screenplay = st.session_state["last_script"]
    st.divider()
    st.header(screenplay.get("title", "Your Story"))
    st.write(screenplay.get("logline", ""))

    video_file = Path(st.session_state.get("last_video", ""))
    if video_file.exists():
        st.video(str(video_file))
        st.download_button(
            "⬇️ Download MP4",
            data=video_file.read_bytes(),
            file_name="cineai_animated_story.mp4",
            mime="video/mp4",
        )

    with st.expander("View generated screenplay and scene prompts"):
        st.json(screenplay)

st.divider()
st.caption(
    "When Magic Hour is enabled, the MVP generates short moving AI video scenes and combines them "
    "with narration. Longer scene durations may loop the generated short clip. Full feature-film "
    "production, durable customer media storage, authentication, payments and background queues "
    "remain future production milestones."
)
