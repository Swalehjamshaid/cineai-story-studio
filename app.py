from __future__ import annotations

import tempfile
import shutil
import os
import time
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
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Space+Grotesk:wght@500;600;700&display=swap');
:root { --cineai-accent:#9b8cff; --cineai-cyan:#67d8e5; --cineai-ink:#f5f4ff; }
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
.stApp { background:radial-gradient(ellipse at 8% 0%,rgba(113,91,255,.20),transparent 34%),radial-gradient(ellipse at 95% 4%,rgba(25,180,190,.13),transparent 31%),linear-gradient(145deg,#080a12 0%,#0c1020 55%,#090d17 100%); color:var(--cineai-ink); }
.block-container {max-width:1540px;padding-top:1.25rem;padding-bottom:3.5rem;}
[data-testid="stSidebar"] {background:linear-gradient(180deg,#111426 0%,#0b101c 100%);border-right:1px solid rgba(255,255,255,.09);}
[data-testid="stSidebar"] .block-container {padding-top:1.5rem;}
.hero {position:relative;overflow:hidden;border:1px solid rgba(255,255,255,.13);border-radius:28px;padding:2.35rem 2.5rem;background:linear-gradient(112deg,rgba(111,91,239,.29),rgba(19,155,171,.15) 58%,rgba(255,255,255,.035));box-shadow:0 26px 90px rgba(0,0,0,.28);margin-bottom:1.15rem;}
.hero:before {content:'';position:absolute;width:340px;height:340px;right:-80px;top:-170px;border-radius:50%;background:radial-gradient(circle,rgba(155,140,255,.28),transparent 68%);}
.hero:after {content:'✦';position:absolute;right:6%;top:-48px;font-size:220px;color:rgba(255,255,255,.045);font-family:serif;}
.eyebrow {letter-spacing:.19em;text-transform:uppercase;font-size:.70rem;font-weight:800;color:#b8afff;}
.hero h1 {font-family:'Space Grotesk',sans-serif;font-size:clamp(2.25rem,4.2vw,3.85rem);letter-spacing:-.045em;line-height:1.02;margin:.55rem 0 .8rem;color:#fff;position:relative;z-index:1;}
.hero p {font-size:1.02rem;line-height:1.65;color:#c8cadb;max-width:760px;margin:0;position:relative;z-index:1;}
.hero-tags {display:flex;flex-wrap:wrap;gap:.55rem;margin-top:1.25rem;position:relative;z-index:1;}
.hero-tag {font-size:.72rem;font-weight:700;color:#e8e5ff;border:1px solid rgba(255,255,255,.15);background:rgba(9,12,25,.35);padding:.42rem .7rem;border-radius:999px;}
.section-kicker {color:#b4aaff;text-transform:uppercase;letter-spacing:.15em;font-size:.68rem;font-weight:800;margin-bottom:.3rem;}
.panel {background:linear-gradient(145deg,rgba(255,255,255,.065),rgba(255,255,255,.025));border:1px solid rgba(255,255,255,.10);border-radius:19px;padding:1.1rem 1.2rem;box-shadow:0 12px 35px rgba(0,0,0,.10);}
.metric {font-family:'Space Grotesk',sans-serif;font-size:1.65rem;font-weight:700;letter-spacing:-.04em;color:#fff;}
.muted {color:#aeb3c9;font-size:.86rem;line-height:1.55;}
.scene-card {background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.10);border-radius:16px;padding:1rem;margin:.55rem 0;}
div.stButton>button[kind="primary"],div.stFormSubmitButton>button[kind="primary"] {background:linear-gradient(105deg,#7867ef,#4f91e9);border:1px solid rgba(255,255,255,.12);color:white;border-radius:13px;font-weight:800;min-height:2.9rem;box-shadow:0 8px 24px rgba(91,102,225,.23);transition:transform .15s ease,filter .15s ease;}
div.stButton>button[kind="primary"]:hover,div.stFormSubmitButton>button[kind="primary"]:hover {filter:brightness(1.12);transform:translateY(-1px);}
div.stButton>button,div.stDownloadButton>button {border-radius:12px;min-height:2.65rem;border:1px solid rgba(255,255,255,.12);}
[data-testid="stTextArea"] textarea,[data-testid="stTextInput"] input,[data-baseweb="select"] > div {background:#111625;border:1px solid rgba(255,255,255,.13);border-radius:12px;color:#f6f5ff;}
[data-testid="stExpander"] {border:1px solid rgba(255,255,255,.10);border-radius:15px;background:rgba(255,255,255,.025);}
[data-testid="stMetric"] {background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.08);padding:14px 16px;border-radius:16px;}
[data-testid="stMetricLabel"] {color:#aeb3c9;}
hr {border-color:rgba(255,255,255,.09);}
.stCaption, [data-testid="stCaptionContainer"] {color:#9ea5bd;}
footer {visibility:hidden;}
</style>
<div class="hero">
 <div class="eyebrow">Cinematic creation workspace · powered by open-source tools</div>
 <h1>Make stories move.</h1>
 <p>From a single idea to a screenplay, storyboard, animated production and finished MP4. Shape the story, direct the look, choose the voice and bring your film to life.</p>
 <div class="hero-tags"><span class="hero-tag">✦ AI screenplay</span><span class="hero-tag">◈ Blender 3D</span><span class="hero-tag">♫ Multilingual voice</span><span class="hero-tag">▶ MP4 studio</span></div>
</div>
""", unsafe_allow_html=True)

# Studio overview strip
status_cols = st.columns(4)
for col, value, label in zip(status_cols, ["01", "15", "3D", "MP4"], ["Create a screenplay", "Languages configured", "Animation engine", "Export format"]):
    with col:
        st.markdown(f'<div class="panel"><div class="metric">{value}</div><div class="muted">{label}</div></div>', unsafe_allow_html=True)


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
    duration_choice = st.selectbox(
        "Video duration (maximum 10 seconds)",
        ["3 seconds", "5 seconds", "8 seconds", "10 seconds"],
        index=1,
        help="This CineAI build enforces a maximum output duration of 10 seconds.",
    )
    duration_seconds_map = {
        "3 seconds": 3, "5 seconds": 5, "8 seconds": 8, "10 seconds": 10,
    }
    target_seconds = duration_seconds_map[duration_choice]
    target_minutes = max(1, round(target_seconds / 60))
    scene_count = 1 if target_seconds <= 5 else 2
    scene_seconds = target_seconds // scene_count
    st.caption(f"Scene plan: {scene_count} scene(s) · {scene_seconds} seconds per scene · total {target_seconds} seconds")
    st.caption(f"Target runtime: {target_seconds} sec · approx. {scene_seconds} sec per scene" if target_seconds < 60 else f"Target runtime: {target_minutes} min · approx. {scene_seconds} sec per scene")

    blender_configured = Path("/opt/blender/blender").is_file() or (
        shutil.which(os.getenv("BLENDER_PATH", "")) is not None
    )
    engine_options = ["Professional 3D Film (Cycles CPU)", "Character Animation (CPU)", "Fast Cinematic (CPU)", "Illustrated Movie"]
    if os.getenv("CINEAI_LTX_WORKER_URL") and os.getenv("CINEAI_LTX_TOKEN"):
        engine_options.insert(0, "LTX-Video 13B Cinematic (NVIDIA GPU)")
    if os.getenv("CINEAI_GPU_WORKER_URL") and os.getenv("CINEAI_GPU_TOKEN"):
        engine_options.insert(1 if engine_options and engine_options[0].startswith("LTX-Video") else 0, "Wan 2.1 Cinematic (NVIDIA GPU)")
    if blender_configured:
        engine_options.append("Blender 3D Movie")
    production_engine = st.selectbox(
        "Production engine", engine_options, index=0,
        help="LTX-Video 13B uses a separate NVIDIA GPU worker for high-quality AI video. CPU engines are stylized alternatives."
    )

    visual_style = st.selectbox(
        "Visual direction",
        [
            "Cinematic 3D Feature Film",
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
        ["640 × 360 (Fast Preview)", "1280 × 720 (HD)", "1920 × 1080 (Full HD)"],
        index=1,
        help="720p HD is the cinematic target. A three-minute CPU render can take hours; test a short sequence first.",
    )
    blender_fps = st.selectbox(
        "Frames per second",
        [6, 8, 12, 15, 24],
        index=4,
        help="24 FPS is the cinematic target. Lower frame rates reduce CPU render time.",
    )
    render_threads = st.selectbox("CPU render threads", [1, 2, 3, 4], index=1)
    ltx_profile = st.selectbox(
        "AI video quality profile",
        ["13B Dev — Highest Quality", "13B Distilled — Balanced", "2B Distilled — Faster"],
        index=0,
        help="13B Dev is the quality-first profile and needs substantial NVIDIA GPU memory. Distilled profiles trade some quality for speed and lower memory use.",
    )
    st.caption("Maximum 10 seconds per video. Railway hosts CineAI + PostgreSQL; LTX inference runs on a separate NVIDIA GPU worker.")

    st.divider()
    st.markdown("**Audio production**")
    st.caption(
        "Voice priority: self-hosted Kokoro neural TTS, configured local Piper neural model, "
        "then eSpeak NG safety fallback. Voice quality and language coverage depend on installed models."
    )

    st.divider()
    st.markdown("**Production components**")
    st.markdown(
        '<div class="muted">✦ Groq screenplay + shot direction<br>'
        '✦ LTX-Video cinematic AI generation<br>'
        '✦ Blender 3D animation<br>'
        '✦ Neural multilingual voices + offline fallback<br>'
        '✦ FFmpeg MP4/audio processing<br>'
        '✦ Railway PostgreSQL job records</div>',
        unsafe_allow_html=True,
    )
    st.divider()
    st.caption("CPU-friendly • Open-source production tools")

    st.divider()
    st.markdown("**Open-source toolchain status**")
    tool_rows = [
        ("LTX-Video GPU worker", bool(os.getenv("CINEAI_LTX_WORKER_URL") and os.getenv("CINEAI_LTX_TOKEN")), "Official LTX-Video 13B/2B inference on separate NVIDIA GPU service"),
        ("Wan 2.1 GPU worker", bool(os.getenv("CINEAI_GPU_WORKER_URL") and os.getenv("CINEAI_GPU_TOKEN")), "Optional alternate NVIDIA GPU service"),
        ("Blender 3D", Path("/opt/blender/blender").is_file() or shutil.which(os.getenv("BLENDER_PATH", "")) is not None, "Bundled Blender 5.2.5 + Cycles CPU"),
        ("FFmpeg", shutil.which(os.getenv("FFMPEG_PATH", "ffmpeg")) is not None, "Video/audio assembly"),
        ("FFprobe", shutil.which(os.getenv("FFPROBE_PATH", "ffprobe")) is not None, "Output validation"),
        ("Piper TTS", shutil.which(os.getenv("PIPER_PATH", "piper")) is not None, "Local neural voice; model also required"),
        ("eSpeak NG", shutil.which("espeak-ng") is not None or shutil.which("espeak") is not None, "Offline speech fallback"),
        ("ComfyUI", bool(os.getenv("COMFYUI_URL") and os.getenv("COMFYUI_WORKFLOW_JSON")
            and Path(os.getenv("COMFYUI_WORKFLOW_JSON", "")).is_file()
            and os.getenv("COMFYUI_PROMPT_NODE_ID")), "Requires reachable GPU host, API workflow file and prompt node"),
        ("Wan video model", bool(os.getenv("COMFYUI_WORKFLOW_JSON") and Path(os.getenv("COMFYUI_WORKFLOW_JSON", "")).is_file()
            and os.getenv("COMFYUI_PROMPT_NODE_ID")), "Wan is available only through a compatible ComfyUI workflow"),
        ("Kokoro TTS", bool(os.getenv("KOKORO_TTS_URL")), "Self-hosted neural voice endpoint configured"),
        ("OpenToonz", shutil.which("opentoonz") is not None, "Optional 2D animation tool"),
    ]
    for tool_name, available, purpose in tool_rows:
        marker = "🟢" if available else "⚪"
        st.caption(f"{marker} **{tool_name}** — {purpose}" + ("" if available else " · not detected/configured"))
    st.caption("Green = executable/configuration detected, not proof of a successful render. GPU video models require compatible hardware and model files.")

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

    c1, c2, c3 = st.columns(3)
    with c1:
        genre = st.selectbox(
            "Movie genre",
            ["Fantasy", "Adventure", "Action", "Comedy", "Drama", "Romance", "Science fiction", "Mystery", "Horror", "Historical", "Documentary"],
        )
    with c2:
        audience = st.selectbox(
            "Audience",
            ["General audience", "Children", "Young adults", "Educational"],
        )
    with c3:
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
                prompt = (
                    idea.strip()
                    + f"\n\nMOVIE GENRE: {genre}. Create the screenplay firmly within this genre."
                    + language_instruction(language)
                )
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
                "target_seconds": target_seconds,
                "target_minutes": target_minutes,
                "scene_count": scene_count,
                "style": visual_style,
                "genre": genre,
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

    if selected_engine == "Wan 2.1 Cinematic (NVIDIA GPU)":
        st.info("Wan 2.1 generates photorealistic AI video on your separate NVIDIA GPU worker. Railway remains responsible for the studio and PostgreSQL. Each video is limited to 3–10 seconds.")
    elif "setup required" in selected_engine:
        st.error("This engine is not configured on Railway. Select Fast Cinematic (CPU), or complete the setup variables before choosing this engine.")
    elif selected_engine == "AI Video (Replicate)":
        st.info(
            "AI Video creates a separate generated video clip for every screenplay scene, "
            "then assembles them into a 1280 × 720, 24 FPS movie. Configure "
            "REPLICATE_API_TOKEN, REPLICATE_MODEL and (if needed) REPLICATE_INPUT_JSON "
            "in Railway Variables before rendering."
        )
    elif selected_engine == "ComfyUI (Open Source)":
        st.info(
            "ComfyUI runs an exported open-source video workflow on your own GPU computer. "
            "Configure COMFYUI_URL, COMFYUI_WORKFLOW_JSON, COMFYUI_PROMPT_NODE_ID and COMFYUI_PROMPT_INPUT. "
            "No paid video API is required; local GPU hardware is required for practical generation."
        )
    elif selected_engine in ("Blender 3D Movie", "Professional 3D Film (Cycles CPU)"):
        st.info(
            "Blender renders procedural 3D scenes locally using the bundled Blender Cycles CPU engine. "
            "Fast Preview is optimized for Railway CPU; detailed 1080p renders take longer. "
            "For stronger neural narration, configure a self-hosted KokoroTTS endpoint or a local Piper voice model. "
            "eSpeak NG is retained only as a last-resort fallback."
        )
    else:
        st.info("Illustrated Movie uses still artwork with camera motion. This build limits every rendered video to a maximum of 10 seconds.")

    st.caption(
        f"Engine: {selected_engine} · Language: {selected_language_name} · Narration: Kokoro neural TTS → local Piper neural TTS → eSpeak fallback"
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
            status_line = st.empty()
            timing_cols = st.columns(3)
            elapsed_started = time.monotonic()
            timing_cols[0].metric("Completed", "0%")
            timing_cols[1].metric("Elapsed", "0 sec")
            timing_cols[2].metric("Estimated remaining", "Calculating…")
            try:
                from cineai.duration import validate_video_duration
                target_seconds = validate_video_duration(int(cfg.get("target_seconds", 5)))
                with st.spinner("Rendering your short video (maximum 10 seconds)..."):
                    with tempfile.TemporaryDirectory(prefix="cineai-") as tmp:
                        export_dir = os.getenv("CINEAI_EXPORT_DIR", "").strip()
                        if export_dir:
                            export_root = Path(export_dir)
                            export_root.mkdir(parents=True, exist_ok=True)
                            import uuid
                            output = export_root / f"cineai_{uuid.uuid4().hex}.mp4"
                        else:
                            output = Path(tmp) / "cineai_movie.mp4"

                        if "setup required" in selected_engine:
                            raise RuntimeError("Selected video engine is not configured. Set the required Railway variables and verify connectivity first.")
                        if selected_engine == "LTX-Video 13B Cinematic (NVIDIA GPU)":
                            from cineai.engines.ltx_worker_client import render_on_ltx_worker
                            profile_map = {
                                "13B Dev — Highest Quality": "quality",
                                "13B Distilled — Balanced": "balanced",
                                "2B Distilled — Faster": "fast",
                            }
                            def ltx_progress(pct, message):
                                shown = min(94, max(5, int(pct * 0.90)))
                                progress.progress(shown, text=message)
                                elapsed = int(time.monotonic() - elapsed_started)
                                timing_cols[0].metric("Completed", f"{pct}%")
                                timing_cols[1].metric("Elapsed", f"{elapsed} sec")
                                timing_cols[2].metric("Estimated remaining", "GPU worker calculating…")
                                status_line.caption(message)
                            render_on_ltx_worker(
                                story=story, output_path=output,
                                target_seconds=target_seconds,
                                profile=profile_map[ltx_profile],
                                language=selected_language,
                                progress_callback=ltx_progress,
                            )
                            progress.progress(95, text="LTX video generated — validating MP4…")
                        elif selected_engine == "Wan 2.1 Cinematic (NVIDIA GPU)":
                            from cineai.engines.gpu_worker_client import render_on_gpu_worker
                            def gpu_progress(pct, message):
                                shown = min(94, max(5, int(pct * 0.90)))
                                progress.progress(shown, text=message)
                                elapsed = int(time.monotonic() - elapsed_started)
                                timing_cols[0].metric("Completed", f"{pct}%")
                                timing_cols[1].metric("Elapsed", f"{elapsed} sec")
                                timing_cols[2].metric("Estimated remaining", "GPU worker calculating…")
                                status_line.caption(message)
                            render_on_gpu_worker(
                                story=story, output_path=output,
                                target_seconds=target_seconds,
                                language=selected_language, progress_callback=gpu_progress,
                            )
                            progress.progress(95, text="Wan video generated — validating MP4…")
                        elif selected_engine in ("Character Animation (CPU)", "Fast Cinematic (CPU)", "Illustrated Movie"):
                            if selected_engine == "Character Animation (CPU)":
                                from cineai.engines.character_animation import render_character_movie as render_fast_movie
                            else:
                                from cineai.engines.fast_movie_renderer import render_fast_movie
                            target_seconds = validate_video_duration(int(cfg.get("target_seconds", 5)))
                            def fast_progress(done, total, message):
                                pct = min(92, 8 + int(84 * done / max(1, total)))
                                progress.progress(pct, text=message)
                                elapsed = max(1.0, time.monotonic() - elapsed_started)
                                rate = done / elapsed
                                eta = (total - done) / rate if rate > 0 else 0
                                timing_cols[0].metric("Completed", f"{pct}%")
                                timing_cols[1].metric("Elapsed", f"{int(elapsed)} sec")
                                timing_cols[2].metric("Estimated remaining", f"{int(eta)} sec" if rate > 0 else "Calculating…")
                                status_line.caption(message + " · ETA is based on completed scenes; final audio and muxing follow.")
                            width = 640 if "640" in cfg.get("blender_resolution", "") else 1280
                            height = 360 if width == 640 else 720
                            render_fast_movie(
                                story=story, output_path=output, duration_seconds=target_seconds,
                                style=cfg.get("style", "Cinematic storybook"), language=selected_language,
                                width=width, height=height, fps=min(int(cfg.get("blender_fps", 8)), 8),
                                progress_callback=fast_progress,
                            )
                            progress.progress(95, text="Validating final MP4...")
                        elif selected_engine in ("Blender 3D Movie", "Professional 3D Film (Cycles CPU)"):
                            try:
                                from cineai.engines.blender_renderer import render_3d_movie
                            except ImportError as exc:
                                raise RuntimeError(
                                    "Blender integration is missing. Confirm these files "
                                    "are committed to GitHub: "
                                    "cineai/engines/blender_renderer.py and "
                                    "cineai/engines/blender_scene.py."
                                ) from exc

                            resolution_choice = cfg.get("blender_resolution", "640 × 360 (Fast Preview)")
                            if resolution_choice == "1920 × 1080 (Full HD)":
                                width, height = 1920, 1080
                            elif resolution_choice == "1280 × 720 (HD)":
                                width, height = 1280, 720
                            else:
                                width, height = 640, 360

                            progress.progress(8, text="Starting Blender 3D renderer...")
                            total_frames = max(1, len(story.get("scenes", [])) * int(cfg.get("scene_seconds", 3)) * int(cfg.get("blender_fps", 12)))
                            def blender_progress(done, total, message):
                                # Frame-level percentage is real Blender output; finalization is a separate stage.
                                frame_pct = min(82, 8 + int(74 * done / max(1, total)))
                                elapsed = max(1.0, time.monotonic() - elapsed_started)
                                rate = done / elapsed
                                remaining_frames = max(0, total - done)
                                eta = remaining_frames / rate if rate > 0 else 0
                                progress.progress(frame_pct, text=message)
                                timing_cols[0].metric("Completed", f"{frame_pct}%")
                                timing_cols[1].metric("Elapsed", f"{int(elapsed)} sec")
                                timing_cols[2].metric("Estimated remaining", f"{int(eta)} sec" if rate > 0 else "Calculating…")
                                status_line.caption(f"Blender frame progress: {done:,} / {total:,} · {rate:.2f} frames/sec · ETA is an estimate and updates during rendering.")
                            render_3d_movie(
                                story=story,
                                output_path=output,
                                scene_seconds=int(cfg.get("scene_seconds", 3)),
                                fps=int(cfg.get("blender_fps", 24)),
                                width=width,
                                height=height,
                                threads=int(cfg.get("render_threads", 2)),
                                language=selected_language,
                                progress_callback=blender_progress,
                            )
                            progress.progress(88, text="Blender render complete — generating narration and final mix...")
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
                timing_cols[0].metric("Completed", "100%")
                timing_cols[1].metric("Elapsed", f"{int(time.monotonic() - elapsed_started)} sec")
                timing_cols[2].metric("Estimated remaining", "0 sec")
                status_line.success("All production stages completed and MP4 verified.")

                job_id = None
                if db_ready:
                    job_id = save_job(
                        story.get("title", "Untitled CineAI Film"),
                        "completed",
                        len(video),
                        None,
                        str(output) if os.getenv("CINEAI_EXPORT_DIR", "").strip() else None,
                        selected_engine,
                        target_seconds,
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
                            None,
                            selected_engine,
                            int(cfg.get("target_seconds", 5)),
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
    "CineAI Story Studio · AI Video · Blender 3D · Local multilingual narration · "
    "FFmpeg · Railway PostgreSQL"
)
