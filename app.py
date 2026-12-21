from __future__ import annotations

import tempfile
from pathlib import Path
import streamlit as st

from cineai.config import settings
from cineai.database import init_db, save_job
from cineai.story import generate_story, validate_story
from cineai.engines.renderer import render_movie

st.set_page_config(page_title="CineAI — Story Studio", page_icon="🎬", layout="wide")
st.title("🎬 CineAI Story Studio")
st.caption("Create an illustrated or stylized 3D animated film.")

db_ready, db_error = False, None
try:
    init_db()
    db_ready = True
except Exception as exc:
    db_error = str(exc)

LANGUAGES = {
    "English": "en", "Urdu": "ur", "Arabic": "ar", "Hindi": "hi",
    "Persian": "fa", "French": "fr", "Spanish": "es", "German": "de",
    "Russian": "ru", "Italian": "it", "Portuguese": "pt",
    "Bengali": "bn", "Chinese": "zh", "Japanese": "ja", "Turkish": "tr",
}

with st.sidebar:
    st.header("Production setup")
    scene_count = st.slider("Scenes", 2, min(8, settings.max_scenes), 2)
    scene_seconds = st.slider("Duration per scene (seconds)", 2, 8, 3)
    production_engine = st.selectbox("Production engine", ["Illustrated Movie", "Blender 3D Movie"])
    visual_style = st.selectbox("Visual direction", [
        "Cinematic storybook", "Motion comic", "Anime-inspired original artwork",
        "Fantasy adventure", "Noir graphic novel", "Children's illustration",
        "Educational explainer"
    ])
    language_name = st.selectbox("Story and narration language", list(LANGUAGES), index=0)
    language_code = LANGUAGES[language_name]
    fps = st.selectbox("Frames per second", [8, 12, 24], index=0)
    resolution = st.selectbox("Resolution", ["640 × 360", "1280 × 720"], index=0)
    audience = st.selectbox("Audience", ["General audience", "Children", "Young adults", "Educational"])
    tone = st.selectbox("Story tone", ["Adventurous", "Emotional", "Inspirational", "Mysterious", "Funny", "Educational"])
    if db_ready:
        st.success("Database connected")
    else:
        st.warning("Database unavailable")
        if db_error:
            st.caption(db_error[:400])

st.subheader("Your creative brief")
idea = st.text_area("Story concept", height=130, placeholder="Describe the story you want to turn into a movie...")
generate = st.button("✦ Develop screenplay", type="primary", use_container_width=True)

if generate:
    if len(idea.strip()) < 10:
        st.error("Please enter a story idea of at least 10 characters.")
    else:
        try:
            language_instruction = (
                f"\n\nIMPORTANT: Write the complete screenplay, scene titles, descriptions, "
                f"visual prompts and narration in {language_name}. Keep all spoken narration "
                f"in {language_name}. Do not switch to English."
            )
            with st.spinner("Developing screenplay..."):
                story = generate_story(
                    idea.strip() + language_instruction,
                    scene_count, visual_style, audience, tone
                )
                validate_story(story, scene_count)
            st.session_state["cineai_story"] = story
            st.session_state["cineai_settings"] = {
                "scene_seconds": scene_seconds, "style": visual_style,
                "language": language_code, "production_engine": production_engine,
                "fps": fps, "resolution": resolution,
            }
            st.session_state.pop("cineai_video", None)
            st.success("Screenplay ready.")
        except Exception as exc:
            st.error(f"Screenplay generation failed: {exc}")

story = st.session_state.get("cineai_story")
if story:
    st.divider()
    st.header(story.get("title", "Untitled CineAI Film"))
    st.write(story.get("logline", ""))
    for i, scene in enumerate(story.get("scenes", []), 1):
        with st.expander(f"{i:02d} · {scene.get('title', 'Scene')}"):
            st.write(scene.get("description", ""))
            st.caption("VISUAL DIRECTION")
            st.write(scene.get("visual_prompt", ""))
            st.caption("NARRATION")
            st.write(scene.get("narration", ""))

    cfg = st.session_state.get("cineai_settings", {})
    st.info(f"Selected engine: {cfg.get('production_engine')} · Language: {cfg.get('language')}")
    approved = st.checkbox("I have reviewed this screenplay and want to render the MP4.")
    if st.button("🎥 Render my film", type="primary", disabled=not approved):
        progress = st.progress(0, text="Preparing production...")
        try:
            with tempfile.TemporaryDirectory(prefix="cineai-") as tmp:
                output = Path(tmp) / "cineai_movie.mp4"
                if cfg.get("production_engine") == "Blender 3D Movie":
                    from cineai.engines.blender_renderer import render_3d_movie
                    width, height = (1280, 720) if cfg.get("resolution") == "1280 × 720" else (640, 360)
                    progress.progress(10, text="Rendering 3D scenes...")
                    render_3d_movie(
                        story=story, output_path=output,
                        scene_seconds=int(cfg.get("scene_seconds", 3)),
                        fps=int(cfg.get("fps", 8)), width=width, height=height,
                        threads=2, language=cfg.get("language", "en"),
                    )
                else:
                    render_movie(
                        story, output, int(cfg.get("scene_seconds", 3)),
                        cfg.get("style", "Cinematic storybook"), cfg.get("language", "en")
                    )
                if not output.is_file() or output.stat().st_size == 0:
                    raise RuntimeError("Renderer did not create an MP4.")
                video = output.read_bytes()
            progress.progress(100, text="Movie ready")
            job_id = save_job(story.get("title", "CineAI film"), "completed", len(video), None) if db_ready else None
            st.session_state["cineai_video"] = video
            st.session_state["cineai_job_id"] = job_id
            st.session_state["cineai_video_engine"] = cfg.get("production_engine")
            st.success("Your film is ready.")
        except Exception as exc:
            progress.empty()
            if db_ready:
                try:
                    save_job(story.get("title", "CineAI film"), "failed", 0, str(exc)[:1500])
                except Exception:
                    pass
            st.error(f"Movie rendering failed: {exc}")

video = st.session_state.get("cineai_video")
if video:
    st.divider()
    st.subheader("Your finished film")
    st.caption(f"Engine: {st.session_state.get('cineai_video_engine', 'Unknown')}")
    st.video(video)
    st.download_button("⬇ Download MP4", video, "cineai_movie.mp4", "video/mp4", type="primary")
    st.caption(f"{len(video)/1024/1024:.1f} MB")
