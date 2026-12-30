from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any

import streamlit as st
from sqlalchemy import text

from cineai.database import (
    init_db,
    get_engine,
    enqueue_colab_job,
    get_colab_job,
)
from cineai.story import generate_story, validate_story


# ---------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------
st.set_page_config(
    page_title="CineAI Story Studio",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      .stApp { background: #0b1020; color: #f5f6ff; }
      [data-testid="stSidebar"] { background: #11182b; }
      .block-container { max-width: 1120px; padding-top: 1.5rem; }
      .hero {
        padding: 1.7rem; border-radius: 18px; margin-bottom: 1.2rem;
        background: linear-gradient(115deg,#28245a,#12394b);
        border: 1px solid #465078;
      }
      .hero h1 { margin: 0; color: white; }
      .hero p { color: #d4d9ed; margin-bottom: 0; }
    </style>
    <div class="hero">
      <h1>🎬 CineAI Story Studio</h1>
      <p>Create a story, generate your screenplay, and send it to your Deepnote
      + Wan 2.1 worker. Your completed MP4 is saved in Railway PostgreSQL.</p>
    </div>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------
@st.cache_resource
def database_ready() -> tuple[bool, str]:
    try:
        init_db()
        # Verify an actual connection/read, not only successful initialization.
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, ""
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


db_ready, db_error = database_ready()


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
LANGUAGES = {
    "Urdu": "ur",
    "English": "en",
    "Arabic": "ar",
    "Hindi": "hi",
    "French": "fr",
    "Spanish": "es",
    "German": "de",
}


def safe_mp4_filename(value: Any, job_id: int) -> str:
    """Always return a safe .mp4 filename; never trust a DB extension."""
    name = str(value or "").strip()
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
    if not name:
        name = f"cineai_movie_{job_id}"
    # Remove any existing extension, including an incorrect .htm/.html.
    name = re.sub(r"\.(mp4|m4v|mov|webm|htm|html)$", "", name, flags=re.I)
    name = name[:100].strip("._-") or f"cineai_movie_{job_id}"
    return f"{name}.mp4"


def load_remote_movie(job_id: int) -> dict[str, Any] | None:
    """Read the exact MP4 bytes from Railway and verify their SHA-256."""
    with get_engine().connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT filename, mime_type, file_size_bytes, sha256, video_data
                FROM cineai_movie_files
                WHERE job_id = :job_id
                LIMIT 1
                """
            ),
            {"job_id": int(job_id)},
        ).mappings().first()

    if not row:
        return None

    data = row["video_data"]
    if data is None:
        raise RuntimeError("The database record exists, but video_data is empty.")

    data = bytes(data)
    if len(data) < 1024:
        raise RuntimeError(f"MP4 is too small ({len(data)} bytes).")

    actual_hash = hashlib.sha256(data).hexdigest()
    expected_hash = str(row["sha256"] or "").strip().lower()
    if expected_hash and actual_hash != expected_hash:
        raise RuntimeError("MP4 SHA-256 verification failed.")

    # Basic MP4 box checks. These do not guarantee that the video stream decodes.
    if b"ftyp" not in data[:64] or b"moov" not in data or b"mdat" not in data:
        raise RuntimeError(
            "The stored file does not contain the expected MP4 boxes. "
            "The Deepnote worker must re-encode and upload the MP4."
        )

    return {
        "data": data,
        "filename": safe_mp4_filename(row["filename"], job_id),
        "size": len(data),
        "sha256": actual_hash,
    }


def get_recent_remote_jobs(limit: int = 15):
    with get_engine().connect() as conn:
        return conn.execute(
            text(
                """
                SELECT j.id, j.prompt, j.duration_seconds, j.language,
                       j.status, j.progress, f.filename, f.file_size_bytes
                FROM cineai_colab_jobs AS j
                LEFT JOIN cineai_movie_files AS f ON f.job_id = j.id
                ORDER BY j.created_at DESC NULLS LAST, j.id DESC
                LIMIT :limit
                """
            ),
            {"limit": int(limit)},
        ).mappings().all()


# ---------------------------------------------------------------------
# Sidebar: simple production settings
# ---------------------------------------------------------------------
with st.sidebar:
    st.header("Production settings")
    duration_label = st.selectbox(
        "Movie duration",
        ["5 seconds", "20 seconds", "30 seconds", "1 minute", "2 minutes", "3 minutes"],
    )
    duration_seconds = {
        "5 seconds": 5,
        "20 seconds": 20,
        "30 seconds": 30,
        "1 minute": 60,
        "2 minutes": 120,
        "3 minutes": 180,
    }[duration_label]

    visual_style = st.selectbox(
        "Visual style",
        [
            "Cinematic 3D Feature Film",
            "Cinematic storybook",
            "Children's illustration",
            "Anime-inspired original artwork",
            "Fantasy adventure",
            "Motion comic",
        ],
    )
    language_name = st.selectbox("Story and voice language", list(LANGUAGES))
    language_code = LANGUAGES[language_name]

    st.divider()
    if db_ready:
        st.success("Railway PostgreSQL connected")
    else:
        st.error("Database connection failed")
        st.code(db_error[:1000])


# ---------------------------------------------------------------------
# Create screenplay
# ---------------------------------------------------------------------
st.subheader("1. Describe your story")
idea = st.text_area(
    "Story idea",
    height=120,
    placeholder="A young boy finds a magical key that opens a hidden world...",
)
col1, col2, col3 = st.columns(3)
with col1:
    genre = st.selectbox(
        "Genre",
        ["Adventure", "Fantasy", "Comedy", "Drama", "Action", "Mystery", "Educational"],
    )
with col2:
    audience = st.selectbox(
        "Audience",
        ["General audience", "Children", "Young adults", "Educational"],
    )
with col3:
    tone = st.selectbox(
        "Tone",
        ["Adventurous", "Emotional", "Inspirational", "Funny", "Mysterious"],
    )

if st.button("✍️ Generate screenplay", type="primary", use_container_width=True):
    if len(idea.strip()) < 10:
        st.error("Please enter a little more detail about your story.")
    else:
        try:
            scene_counts = {5: 3, 20: 10, 30: 14, 60: 28, 120: 55, 180: 82}
            count = scene_counts[duration_seconds]
            prompt = (
                f"{idea.strip()}\n\nGenre: {genre}. Audience: {audience}. "
                f"Tone: {tone}. Write the complete screenplay, character details, "
                f"scene descriptions, visual prompts and narration in {language_name}."
            )
            with st.spinner("Creating your screenplay..."):
                story = generate_story(prompt, count, visual_style, audience, tone)
                validate_story(story, count)

            st.session_state["cineai_story"] = story
            st.session_state["cineai_job_duration"] = duration_seconds
            st.session_state["cineai_job_language"] = language_code
            st.session_state["cineai_job_style"] = visual_style
            st.session_state.pop("cineai_colab_job_id", None)
            st.success("Screenplay created.")
        except Exception as exc:
            st.error(f"Screenplay generation failed: {type(exc).__name__}: {exc}")


# ---------------------------------------------------------------------
# Review screenplay and submit to Deepnote
# ---------------------------------------------------------------------
story = st.session_state.get("cineai_story")
if story:
    st.divider()
    st.subheader("2. Review your screenplay")
    st.title(story.get("title", "Untitled CineAI Movie"))
    if story.get("logline"):
        st.write(story["logline"])

    for index, scene in enumerate(story.get("scenes", []), start=1):
        with st.expander(f"Scene {index}: {scene.get('title', '')}", expanded=index == 1):
            st.write(scene.get("description", ""))
            if scene.get("visual_prompt"):
                st.caption("Visual prompt")
                st.write(scene["visual_prompt"])
            if scene.get("narration"):
                st.caption("Narration / dialogue")
                st.write(scene["narration"])

    st.subheader("3. Send movie to production")
    st.caption(
        f"Duration: {st.session_state.get('cineai_job_duration', 5)} seconds · "
        f"Language: {st.session_state.get('cineai_job_language', 'ur')} · "
        f"Engine: Deepnote + Hugging Face Wan 2.1"
    )

    if st.button("🎥 Start movie production", type="primary", use_container_width=True):
        if not db_ready:
            st.error("Railway PostgreSQL is not connected. Fix DATABASE_URL first.")
        else:
            try:
                payload = dict(story)
                payload["style"] = st.session_state.get(
                    "cineai_job_style", "Cinematic storybook"
                )
                job_id = enqueue_colab_job(
                    payload=payload,
                    genre=genre,
                    duration_seconds=int(st.session_state.get("cineai_job_duration", 5)),
                    language=st.session_state.get("cineai_job_language", "ur"),
                )
                st.session_state["cineai_colab_job_id"] = int(job_id)
                st.success(f"Movie job #{job_id} submitted to Railway.")
                st.info("Keep your Deepnote worker running. It will pick up this job.")
            except Exception as exc:
                st.error(f"Could not submit the job: {type(exc).__name__}: {exc}")


# ---------------------------------------------------------------------
# Job status, MP4 playback and download
# ---------------------------------------------------------------------
job_id = st.session_state.get("cineai_colab_job_id")
if job_id and db_ready:
    st.divider()
    st.subheader("4. Movie production status")

    try:
        job = get_colab_job(int(job_id))
        if not job:
            st.warning("The job was not found in Railway PostgreSQL.")
        else:
            status = str(job.get("status", "unknown")).lower()
            progress = int(job.get("progress") or 0)
            st.write(f"**Job #{job_id}** · Status: **{status.title()}**")
            st.progress(max(0, min(100, progress)), text=f"{progress}% complete")

            if job.get("error"):
                st.error(str(job["error"]))

            if status == "completed":
                movie = load_remote_movie(int(job_id))
                if not movie:
                    st.warning(
                        "The job is completed, but its MP4 has not been uploaded "
                        "to cineai_movie_files yet. Check the Deepnote upload logs."
                    )
                else:
                    st.success("Your MP4 has been retrieved and its SHA-256 checksum verified.")
                    st.video(movie["data"], format="video/mp4")
                    st.download_button(
                        label="⬇ Download MP4",
                        data=movie["data"],
                        file_name=f"cineai_movie_{int(job_id)}.mp4",
                        mime="video/mp4",
                        type="primary",
                        key=f"cineai_download_{int(job_id)}",
                        use_container_width=True,
                    )
                    st.caption(
                        f"{movie['size'] / (1024 * 1024):.2f} MB · "
                        f"SHA-256: {movie['sha256'][:16]}…"
                    )
            elif status in ("failed", "error"):
                st.error("Production failed. Review the worker error above.")
            else:
                st.info("Your Deepnote worker is still processing this movie.")
    except Exception as exc:
        st.error(f"Could not load job status or MP4: {type(exc).__name__}: {exc}")

    if st.button("🔄 Refresh job status", use_container_width=True):
        st.rerun()


# ---------------------------------------------------------------------
# Previous jobs
# ---------------------------------------------------------------------
if db_ready:
    with st.expander("Previous movie jobs"):
        try:
            jobs = get_recent_remote_jobs(15)
            if not jobs:
                st.caption("No movie jobs found.")
            for item in jobs:
                title = f"CineAI Movie #{item['id']}"
                try:
                    prompt_data = item["prompt"]
                    if isinstance(prompt_data, str):
                        prompt_data = json.loads(prompt_data)
                    if isinstance(prompt_data, dict):
                        title = prompt_data.get("title") or title
                except Exception:
                    pass

                left, right = st.columns([4, 1])
                left.markdown(f"**{title}**")
                left.caption(
                    f"Job #{item['id']} · {item['status']} · "
                    f"{item['duration_seconds'] or '?'} sec"
                )
                if right.button("Open", key=f"open_movie_job_{item['id']}"):
                    st.session_state["cineai_colab_job_id"] = int(item["id"])
                    st.rerun()
        except Exception as exc:
            st.warning(f"Could not load job history: {type(exc).__name__}: {exc}")


st.divider()
st.caption("CineAI · Railway PostgreSQL · Deepnote · Wan 2.1 · Nawa Urdu TTS · FFmpeg")
