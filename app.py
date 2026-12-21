from __future__ import annotations

import tempfile
from pathlib import Path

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

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
:root { --cineai-accent:#8b7cff; --cineai-ink:#f3f2ff; }
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
.stApp { background:
 radial-gradient(ellipse at 8% 0%, rgba(113,91,255,.17), transparent 34%),
 radial-gradient(ellipse at 92% 8%, rgba(25,180,190,.10), transparent 30%),
 #090b14; color:var(--cineai-ink); }
.block-container {max-width:1500px;padding-top:1.6rem;padding-bottom:3.2rem;}
[data-testid="stSidebar"] {background:linear-gradient(180deg,#111426,#0c101c);border-right:1px solid rgba(255,255,255,.08);}
.hero {position:relative;overflow:hidden;border:1px solid rgba(255,255,255,.12);border-radius:24px;
padding:2.1rem 2.2rem;background:linear-gradient(115deg,rgba(99,82,210,.25),rgba(21,135,151,.13) 55%,rgba(255,255,255,.035));
box-shadow:0 22px 70px rgba(0,0,0,.23);margin-bottom:1.25rem;}
.hero:after {content:'✦';position:absolute;right:5%;top:-40px;font-size:190px;color:rgba(255,255,255,.045);font-family:serif;}
.eyebrow {letter-spacing:.18em;text-transform:uppercase;font-size:.72rem;font-weight:700;color:#aaa0ff;}
.hero h1 {font-family:'Space Grotesk',sans-serif;font-size:clamp(2.1rem,4vw,3.6rem);line-height:1.05;margin:.4rem 0 .7rem;color:#fff;}
.hero p {font-size:1.03rem;color:#c5c7d7;max-width:680px;margin:0;}
.section-kicker {color:#a9a2ff;text-transform:uppercase;letter-spacing:.13em;font-size:.68rem;font-weight:700;margin-bottom:.25rem;}
.panel {background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.09);border-radius:18px;padding:1rem 1.15rem;}
.metric {font-family:'Space Grotesk',sans-serif;font-size:1.55rem;font-weight:700;color:#fff;}
.muted {color:#a5a9bd;font-size:.88rem;}
.scene-card {background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.09);border-radius:15px;padding:1rem;margin:.55rem 0;}
div.stButton>button[kind="primary"],div.stFormSubmitButton>button[kind="primary"] {background:linear-gradient(100deg,#7565ed,#4f8fe9);border:0;color:white;border-radius:12px;font-weight:700;min-height:2.8rem;}
div.stButton>button,div.stDownloadButton>button {border-radius:12px;min-height:2.65rem;}
[data-testid="stTextArea"] textarea,[data-testid="stTextInput"] input {background:#111625;border:1px solid rgba(255,255,255,.13);border-radius:12px;}
[data-testid="stExpander"] {border:1px solid rgba(255,255,255,.09);border-radius:14px;background:rgba(255,255,255,.025);}
hr {border-color:rgba(255,255,255,.09);}
footer {visibility:hidden;}
</style>
<div class="hero">
 <div class="eyebrow">AI-assisted film production • CPU edition</div>
 <h1>Make stories move.</h1>
 <p>Turn an idea into a screenplay, storyboard and illustrated or 3D animated film — all inside your CineAI workspace.</p>
</div>
""", unsafe_allow_html=True)


# Database initialization is non-destructive: creates only CineAI's own table.
db_ready = False
db_error = None
try:
    init_db()
    db_ready = True
except Exception as exc:
    db_error = str(exc)


with st.sidebar:
    st.markdown("## 🎬 CineAI")
    st.caption("STORY STUDIO")
    st.divider()

    st.markdown("**Production setup**")
    scene_count = st.slider("Scenes", 2, min(8, settings.max_scenes), 2)
    scene_seconds = st.slider("Duration per scene", 2, 8, 3)

    production_engine = st.selectbox(
        "Production engine",
        ["Illustrated Movie", "Blender 3D Movie"],
        help="Illustrated Movie uses your existing renderer. Blender 3D Movie uses the new headless Blender engine.",
    )

    visual_style = st.selectbox("Visual direction", [
        "Cinematic storybook", "Motion comic", "Anime-inspired original artwork",
        "Fantasy adventure", "Noir graphic novel", "Children's illustration",
        "Educational explainer"
    ])

    language = st.selectbox(
        "Narration language",
        [
            "Auto-detect from story script",
            "English", "Urdu", "Arabic", "French", "Spanish",
            "German", "Hindi", "Persian", "Russian", "Chinese",
            "Japanese", "Turkish", "Italian", "Portuguese", "Bengali",
        ],
        help="Auto-detect selects a voice from the script. For Urdu and Arabic, choose the language explicitly when the writing system could be ambiguous.",
    )
    language_code = {
        "Auto-detect from story script": "auto",
        "English": "en",
        "Urdu": "ur",
        "Arabic": "ar",
        "French": "fr",
        "Spanish": "es",
        "German": "de",
        "Hindi": "hi",
        "Persian": "fa",
        "Russian": "ru",
        "Chinese": "zh",
        "Japanese": "ja",
        "Turkish": "tr",
        "Italian": "it",
        "Portuguese": "pt",
        "Bengali": "bn",
    }[language]

    if production_engine == "Blender 3D Movie":
        st.divider()
        st.markdown("**Blender render settings**")
        blender_resolution = st.selectbox(
            "Resolution",
            ["640 × 360", "1280 × 720"],
            index=0,
            help="Start with 640 × 360 on CPU to keep Railway render times manageable.",
        )
        blender_fps = st.selectbox("Frames per second", [8, 12, 24], index=0)
        st.caption("Blender renders on the Railway application container CPU.")
    else:
        blender_resolution = "640 × 360"
        blender_fps = 12

    st.divider()
    st.markdown("**Your production engine**")
    st.markdown(
        '<div class="muted">✦ Groq screenplay assistance<br>'
        '✦ Existing illustrated renderer<br>'
        '✦ Blender 3D rendering (when installed)<br>'
        '✦ FFmpeg video processing<br>'
        '✦ Railway PostgreSQL records</div>',
        unsafe_allow_html=True,
    )
    st.divider()
    st.caption("CPU-friendly • Open-source production tools")

    if db_ready:
        st.success("Database connected")
    else:
        st.warning(
            "Database unavailable. Check the Railway DATABASE_URL and PostgreSQL service status."
        )
        if db_error:
            st.caption(db_error[:500])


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
      <div class="metric">02</div><b>Visual production</b>
      <div class="muted">Illustrated artwork or Blender 3D scenes.</div><hr>
      <div class="metric">03</div><b>Film export</b>
      <div class="muted">MP4 encoding and download from your session.</div>
    </div>
    """, unsafe_allow_html=True)


if generate:
    if len(idea.strip()) < 20:
        st.error("Please describe your story in at least 20 characters.")
    else:
        try:
            with st.spinner("Building your screenplay and scene plan..."):
                story = generate_story(
                    idea.strip(),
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
                "production_engine": production_engine,
                "blender_resolution": blender_resolution,
                "blender_fps": blender_fps,
            }
            st.session_state.pop("cineai_video", None)
            st.success("Your screenplay is ready for review.")
        except Exception as exc:
            st.error(f"Screenplay generation failed: {exc}")


story = st.session_state.get("cineai_story")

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
        for i, ch in enumerate(characters):
            with cols[i % len(cols)]:
                st.markdown(
                    f'<div class="panel"><b>{ch.get("name", "Character")}</b>'
                    f'<div class="muted">{ch.get("description", "")}</div></div>',
                    unsafe_allow_html=True,
                )

    st.markdown("**Scene sequence**")
    for idx, scene in enumerate(story["scenes"], start=1):
        with st.expander(
            f"{idx:02d}  ·  {scene['title']}",
            expanded=(idx == 1),
        ):
            st.write(scene["description"])
            st.caption("VISUAL DIRECTION")
            st.write(scene["visual_prompt"])
            st.caption("NARRATION")
            st.write(scene["narration"])

    st.markdown(
        '<div class="section-kicker">04 / Production</div>',
        unsafe_allow_html=True,
    )

    cfg = st.session_state.get("cineai_settings", {})
    selected_engine = cfg.get("production_engine", "Illustrated Movie")

    if selected_engine == "Blender 3D Movie":
        st.info(
            "Fast preview defaults: 2 scenes, 3 seconds per scene, 8 FPS and 640 × 360. "
            "Higher scene counts, frame rates and resolutions take longer to render."
        )
    else:
        st.info(
            "Review the scenes above before rendering. The existing illustrated renderer "
            "will create the MP4."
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
            try:
                progress = st.progress(0, text="Preparing your movie...")
                with st.spinner("Rendering your film. Please keep this page open..."):
                    with tempfile.TemporaryDirectory(prefix="cineai-") as tmp:
                        output = Path(tmp) / "cineai_movie.mp4"

                        if selected_engine == "Blender 3D Movie":
                            try:
                                from cineai.engines.blender_renderer import render_3d_movie
                            except ImportError as exc:
                                raise RuntimeError(
                                    "Blender integration files are not installed yet. "
                                    "Add cineai/engines/blender_renderer.py and "
                                    "cineai/engines/blender_scene.py, then redeploy."
                                ) from exc

                            width, height = (
                                (1280, 720)
                                if cfg.get("blender_resolution") == "1280 × 720"
                                else (640, 360)
                            )

                            progress.progress(10, text="Starting Blender renderer...")
                            render_3d_movie(
                                story=story,
                                output_path=output,
                                scene_seconds=int(cfg.get("scene_seconds", 3)),
                                fps=int(cfg.get("blender_fps", 8)),
                                width=width,
                                height=height,
                                threads=2,
                                language=cfg.get("language", "auto"),
                            )
                            progress.progress(95, text="Finalizing MP4...")
                        else:
                            render_movie(
                                story,
                                output,
                                int(cfg.get("scene_seconds", 5)),
                                cfg.get("style", "Cinematic storybook"),
                                cfg.get("language", "en"),
                            )

                        if not output.exists() or output.stat().st_size == 0:
                            raise RuntimeError("The renderer did not create a valid MP4 file.")

                        video = output.read_bytes()
                progress.progress(100, text="Movie ready")

                job_id = None
                if db_ready:
                    job_id = save_job(
                        story["title"],
                        "completed",
                        len(video),
                        None,
                    )

                st.session_state["cineai_video"] = video
                st.session_state["cineai_job_id"] = job_id
                st.session_state["cineai_video_engine"] = selected_engine
                st.success("Your film has been rendered.")

            except Exception as exc:
                if "progress" in locals():
                    progress.empty()
                if db_ready:
                    try:
                        save_job(
                            story["title"],
                            "failed",
                            0,
                            str(exc)[:1500],
                        )
                    except Exception:
                        pass
                st.error(f"Movie rendering failed: {exc}")


video = st.session_state.get("cineai_video")

if video:
    st.divider()
    st.markdown(
        '<div class="section-kicker">05 / Finished production</div>',
        unsafe_allow_html=True,
    )
    st.subheader("Your film is ready")
    st.caption(
        f"Production engine: {st.session_state.get('cineai_video_engine', 'Illustrated Movie')}"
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
    "CineAI Story Studio · Illustrated and Blender 3D production · Open-source components"
)
