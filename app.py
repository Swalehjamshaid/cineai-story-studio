from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import streamlit as st

from cineai.config import settings
from cineai.database import init_db, save_job
from cineai.story import generate_story, validate_story
from cineai.engines.renderer import render_movie


st.set_page_config(
    page_title="CineAI — Story Studio",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# CineAI visual theme
# ---------------------------------------------------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
:root { --cineai-accent:#8b7cff; --cineai-ink:#f3f2ff; }
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
.stApp {
 background:
 radial-gradient(ellipse at 8% 0%, rgba(113,91,255,.17), transparent 34%),
 radial-gradient(ellipse at 92% 8%, rgba(25,180,190,.10), transparent 30%),
 #090b14;
 color:var(--cineai-ink);
}
.block-container {max-width:1500px;padding-top:1.6rem;padding-bottom:3.2rem;}
[data-testid="stSidebar"] {
 background:linear-gradient(180deg,#111426,#0c101c);
 border-right:1px solid rgba(255,255,255,.08);
}
.hero {
 position:relative;overflow:hidden;border:1px solid rgba(255,255,255,.12);
 border-radius:24px;padding:2.1rem 2.2rem;
 background:linear-gradient(115deg,rgba(99,82,210,.25),rgba(21,135,151,.13) 55%,rgba(255,255,255,.035));
 box-shadow:0 22px 70px rgba(0,0,0,.23);margin-bottom:1.25rem;
}
.hero:after {
 content:'✦';position:absolute;right:5%;top:-40px;font-size:190px;
 color:rgba(255,255,255,.045);font-family:serif;
}
.eyebrow {letter-spacing:.18em;text-transform:uppercase;font-size:.72rem;font-weight:700;color:#aaa0ff;}
.hero h1 {font-family:'Space Grotesk',sans-serif;font-size:clamp(2.1rem,4vw,3.6rem);line-height:1.05;margin:.4rem 0 .7rem;color:#fff;}
.hero p {font-size:1.03rem;color:#c5c7d7;max-width:680px;margin:0;}
.section-kicker {color:#a9a2ff;text-transform:uppercase;letter-spacing:.13em;font-size:.68rem;font-weight:700;margin-bottom:.25rem;}
.panel {background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.09);border-radius:18px;padding:1rem 1.15rem;}
.metric {font-family:'Space Grotesk',sans-serif;font-size:1.55rem;font-weight:700;color:#fff;}
.muted {color:#a5a9bd;font-size:.88rem;}
.scene-card {background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.09);border-radius:15px;padding:1rem;margin:.55rem 0;}
div.stButton>button[kind="primary"],div.stFormSubmitButton>button[kind="primary"] {
 background:linear-gradient(100deg,#7565ed,#4f8fe9);border:0;color:white;
 border-radius:12px;font-weight:700;min-height:2.8rem;
}
div.stButton>button,div.stDownloadButton>button {border-radius:12px;min-height:2.65rem;}
[data-testid="stTextArea"] textarea,[data-testid="stTextInput"] input {
 background:#111625;border:1px solid rgba(255,255,255,.13);border-radius:12px;
}
[data-testid="stExpander"] {border:1px solid rgba(255,255,255,.09);border-radius:14px;background:rgba(255,255,255,.025);}
hr {border-color:rgba(255,255,255,.09);}
footer {visibility:hidden;}
</style>
<div class="hero">
 <div class="eyebrow">AI-assisted film production • CPU edition</div>
 <h1>Make stories move.</h1>
 <p>Turn an idea into a screenplay, storyboard and illustrated or 3D animated film — with multilingual narration and MP4 export inside CineAI.</p>
</div>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Language settings. The selected language is used for screenplay generation
# and passed to the local narration engine. The narration engine must have the
# corresponding eSpeak NG voice installed in the Railway image.
# ---------------------------------------------------------------------------
LANGUAGES = {
    "English": "en",
    "Urdu": "ur",
    "Arabic": "ar",
    "Hindi": "hi",
    "Persian": "fa",
    "French": "fr",
    "Spanish": "es",
    "German": "de",
    "Russian": "ru",
    "Italian": "it",
    "Portuguese": "pt",
    "Bengali": "bn",
    "Chinese": "zh",
    "Japanese": "ja",
    "Turkish": "tr",
}


def language_instruction(language_name: str) -> str:
    """Append a clear output-language instruction without changing story.py's API."""
    return (
        f"\n\nIMPORTANT LANGUAGE REQUIREMENT: Write the complete screenplay, "
        f"character names/descriptions, scene descriptions, visual prompts, "
        f"dialogue and narration in {language_name}. Do not translate the "
        f"language requirement itself. Use natural, fluent {language_name}."
    )


# ---------------------------------------------------------------------------
# Database initialization. The existing database module remains the source
# of truth; this page only creates/saves jobs through its existing functions.
# ---------------------------------------------------------------------------
db_ready = False
db_error = None
try:
    init_db()
    db_ready = True
except Exception as exc:
    db_error = str(exc)


# ---------------------------------------------------------------------------
# Sidebar: production controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🎬 CineAI")
    st.caption("STORY STUDIO")
    st.divider()

    st.markdown("**Production setup**")
    scene_count = st.slider(
        "Scenes", min_value=2, max_value=min(8, settings.max_scenes), value=2
    )
    scene_seconds = st.slider(
        "Duration per scene (seconds)", min_value=2, max_value=8, value=3
    )

    production_engine = st.selectbox(
        "Production engine",
        ["Blender 3D Movie", "Illustrated Movie"],
        index=0,
        help="Blender creates the 3D animated MP4. Illustrated Movie uses your existing renderer.",
    )

    visual_style = st.selectbox(
        "Visual direction",
        [
            "Cinematic storybook",
            "Motion comic",
            "Anime-inspired original artwork",
            "Fantasy adventure",
            "Noir graphic novel",
            "Children's illustration",
            "Educational explainer",
        ],
        index=0,
    )

    language = st.selectbox(
        "Screenplay and narration language",
        list(LANGUAGES.keys()),
        index=1,
        help="The selected language is used for screenplay text and local narration.",
    )
    language_code = LANGUAGES[language]

    st.divider()
    st.markdown("**Blender render settings**")
    blender_resolution = st.selectbox(
        "Resolution",
        ["640 × 360 (Fast Preview)", "1280 × 720 (HD)"],
        index=0,
        help="Use Fast Preview on Railway CPU. HD takes substantially longer.",
    )
    blender_fps = st.selectbox(
        "Frames per second",
        [8, 12, 15, 24],
        index=0,
        help="8 FPS is the fastest preview setting. Higher FPS increases render time.",
    )
    render_threads = st.selectbox("CPU render threads", [1, 2, 3, 4], index=1)

    st.divider()
    st.markdown("**Audio production**")
    st.caption(
        "Spoken narration uses local eSpeak NG. Voice availability and pronunciation vary by installed language."
    )

    st.divider()
    st.markdown("**Production components**")
    st.markdown(
        '<div class="muted">✦ Groq screenplay assistance<br>'
        '✦ Blender 3D animation<br>'
        '✦ Local eSpeak NG narration<br>'
        '✦ FFmpeg MP4/audio processing<br>'
        '✦ Railway PostgreSQL job records</div>',
        unsafe_allow_html=True,
    )
    st.divider()
    st.caption("CPU-friendly • Open-source production tools")

    if db_ready:
        st.success("Database connected")
    else:
        st.warning("Database unavailable. Check Railway DATABASE_URL and PostgreSQL status.")
        if db_error:
            st.caption(db_error[:500])


# ---------------------------------------------------------------------------
# Creative brief and capability panel
# ---------------------------------------------------------------------------
main_col, info_col = st.columns([1.35, .65], gap="large")

with main_col:
    st.markdown(
        '<div class="section-kicker">01 / Your creative brief</div>',
        unsafe_allow_html=True,
    )
    st.subheader("What are we making today?")
    idea = st.text_area(
        "Story concept",
        height=150,
        label_visibility="collapsed",
        placeholder=(
            "A young cartographer discovers a hidden city beneath the desert. "
            "The city is powered by forgotten memories..."
        ),
    )

    c1, c2 = st.columns(2)
    with c1:
        audience = st.selectbox(
            "Audience",
            ["General audience", "Children", "Young adults", "Educational"],
        )
    with c2:
        tone = st.selectbox(
            "Story tone",
            ["Adventurous", "Emotional", "Inspirational", "Mysterious", "Funny", "Educational"],
        )

    generate = st.button(
        "✦  Develop screenplay",
        type="primary",
        use_container_width=True,
    )

with info_col:
    st.markdown(
        '<div class="section-kicker">02 / Studio capabilities</div>',
        unsafe_allow_html=True,
    )
    st.markdown("""
    <div class="panel">
      <div class="metric">01</div><b>Story development</b>
      <div class="muted">Logline, characters, scene arcs and narration.</div><hr>
      <div class="metric">02</div><b>Animated visual production</b>
      <div class="muted">Blender 3D characters, scene motion and camera movement.</div><hr>
      <div class="metric">03</div><b>Voice and film export</b>
      <div class="muted">Local narration, FFmpeg audio/video muxing and MP4 download.</div>
    </div>
    """, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Screenplay generation
# ---------------------------------------------------------------------------
if generate:
    if len(idea.strip()) < 20:
        st.error("Please describe your story in at least 20 characters.")
    else:
        try:
            with st.spinner("Building your screenplay and scene plan..."):
                prompt = idea.strip() + language_instruction(language)
                story = generate_story(
                    prompt,
                    scene_count,
                    visual_style,
                    audience,
                    tone,
                )
                validate_story(story, scene_count)

            st.session_state["cineai_story"] = story
            st.session_state["cineai_settings"] = {
                "scene_seconds": scene_seconds,
                "style": visual_style,
                "language": language_code,
                "language_name": language,
                "production_engine": production_engine,
                "blender_resolution": blender_resolution,
                "blender_fps": blender_fps,
                "render_threads": render_threads,
            }
            st.session_state.pop("cineai_video", None)
            st.session_state.pop("cineai_job_id", None)
            st.success("Your screenplay is ready for review.")
        except Exception as exc:
            st.error(f"Screenplay generation failed: {exc}")


# ---------------------------------------------------------------------------
# Screenplay review and production
# ---------------------------------------------------------------------------
story: dict[str, Any] | None = st.session_state.get("cineai_story")

if story:
    st.divider()
    st.markdown(
        '<div class="section-kicker">03 / Screenplay & storyboard</div>',
        unsafe_allow_html=True,
    )
    st.title(story.get("title", "Untitled CineAI Film"))
    st.write(story.get("logline", ""))

    characters = story.get("characters", [])
    if characters:
        st.markdown("**Character bible**")
        cols = st.columns(min(3, len(characters)))
        for i, character in enumerate(characters):
            with cols[i % len(cols)]:
                name = str(character.get("name", "Character"))
                description = str(character.get("description", ""))
                st.markdown(
                    f'<div class="panel"><b>{name}</b>'
                    f'<div class="muted">{description}</div></div>',
                    unsafe_allow_html=True,
                )

    st.markdown("**Scene sequence**")
    for idx, scene in enumerate(story.get("scenes", []), start=1):
        with st.expander(
            f"{idx:02d}  ·  {scene.get('title', f'Scene {idx}')}",
            expanded=(idx == 1),
        ):
            st.write(scene.get("description", ""))
            st.caption("VISUAL DIRECTION")
            st.write(scene.get("visual_prompt", ""))
            st.caption("NARRATION / DIALOGUE")
            st.write(scene.get("narration", ""))

    st.markdown(
        '<div class="section-kicker">04 / Production</div>',
        unsafe_allow_html=True,
    )

    cfg = st.session_state.get("cineai_settings", {})
    selected_engine = cfg.get("production_engine", "Blender 3D Movie")
    selected_language = cfg.get("language", "en")
    selected_language_name = cfg.get("language_name", selected_language)

    if selected_engine == "Blender 3D Movie":
        st.info(
            "Fast preview: 2 scenes, 3 seconds per scene, 8 FPS and 640 × 360. "
            "Increase these settings only after a successful preview."
        )
    else:
        st.info(
            "The existing illustrated renderer will create the MP4. "
            "Its animation and narration features depend on renderer.py."
        )

    st.caption(
        f"Engine: {selected_engine} · Language: {selected_language_name} · Narration: local eSpeak NG"
    )

    with st.form("cineai_render_confirmation"):
        approved = st.checkbox(
            "I have reviewed this screenplay and want to render the MP4."
        )
        render_clicked = st.form_submit_button(
            "🎥  Render my film",
            type="primary",
            use_container_width=True,
        )

    if render_clicked:
        if not approved:
            st.error("Please confirm your screenplay review.")
        else:
            progress = st.progress(0, text="Preparing your movie...")
            try:
                with st.spinner("Rendering your film. Please keep this page open..."):
                    with tempfile.TemporaryDirectory(prefix="cineai-") as tmp:
                        output = Path(tmp) / "cineai_movie.mp4"

                        if selected_engine == "Blender 3D Movie":
                            try:
                                from cineai.engines.blender_renderer import render_3d_movie
                            except ImportError as exc:
                                raise RuntimeError(
                                    "Blender integration is missing. Confirm these files "
                                    "are committed to GitHub: "
                                    "cineai/engines/blender_renderer.py and "
                                    "cineai/engines/blender_scene.py."
                                ) from exc

                            if cfg.get("blender_resolution") == "1280 × 720 (HD)":
                                width, height = 1280, 720
                            else:
                                width, height = 640, 360

                            progress.progress(8, text="Starting Blender 3D renderer...")
                            render_3d_movie(
                                story=story,
                                output_path=output,
                                scene_seconds=int(cfg.get("scene_seconds", 3)),
                                fps=int(cfg.get("blender_fps", 8)),
                                width=width,
                                height=height,
                                threads=int(cfg.get("render_threads", 2)),
                                language=selected_language,
                            )
                            progress.progress(95, text="Finalizing video and audio...")
                        else:
                            progress.progress(10, text="Starting illustrated renderer...")
                            render_movie(
                                story,
                                output,
                                int(cfg.get("scene_seconds", 3)),
                                cfg.get("style", "Cinematic storybook"),
                                selected_language,
                            )
                            progress.progress(95, text="Finalizing MP4...")

                        if not output.is_file() or output.stat().st_size < 1024:
                            raise RuntimeError(
                                "The renderer did not create a valid MP4 file. "
                                "Check the Railway deployment logs."
                            )
                        video = output.read_bytes()

                progress.progress(100, text="Movie ready")

                job_id = None
                if db_ready:
                    job_id = save_job(
                        story.get("title", "Untitled CineAI Film"),
                        "completed",
                        len(video),
                        None,
                    )

                st.session_state["cineai_video"] = video
                st.session_state["cineai_job_id"] = job_id
                st.session_state["cineai_video_engine"] = selected_engine
                st.success("Your film has been rendered.")
            except Exception as exc:
                progress.empty()
                if db_ready:
                    try:
                        save_job(
                            story.get("title", "Untitled CineAI Film"),
                            "failed",
                            0,
                            str(exc)[:1500],
                        )
                    except Exception:
                        pass
                st.error(f"Movie rendering failed: {exc}")


# ---------------------------------------------------------------------------
# Finished movie
# ---------------------------------------------------------------------------
video = st.session_state.get("cineai_video")

if video:
    st.divider()
    st.markdown(
        '<div class="section-kicker">05 / Finished production</div>',
        unsafe_allow_html=True,
    )
    st.subheader("Your film is ready")
    st.caption(
        f"Production engine: "
        f"{st.session_state.get('cineai_video_engine', 'Blender 3D Movie')}"
    )
    st.video(video)
    st.download_button(
        "⬇  Download MP4",
        video,
        file_name="cineai_movie.mp4",
        mime="video/mp4",
        type="primary",
    )
    st.caption(f"{len(video) / 1024 / 1024:.1f} MB · MP4")
    if st.session_state.get("cineai_job_id"):
        st.caption(
            f"Production reference: {st.session_state['cineai_job_id']}"
        )

st.divider()
st.caption(
    "CineAI Story Studio · Blender 3D · Local multilingual narration · "
    "FFmpeg · Railway PostgreSQL"
)
