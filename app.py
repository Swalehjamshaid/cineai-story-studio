from __future__ import annotations

import tempfile
from contextlib import nullcontext
import shutil
import os
import time
from pathlib import Path
from typing import Any

import streamlit as st

from cineai.config import settings
from cineai.database import init_db, save_job, list_completed_jobs, get_job, get_engine
from cineai.story import generate_story, validate_story
from cineai.engines.renderer import render_movie

# Production engine implementations are dispatched centrally by provider_hub:
# render_3d_movie(...), render_fast_movie(...), render_on_gpu_worker(...),
# render_movie(...), and cineai.engines.character_animation remain available
# behind that integration boundary.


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
db_check_time = None

try:
    # init_db() alone may only create/check the schema. Perform a real read
    # through the same database layer used by the production-history panel.
    init_db()
    list_completed_jobs(1)
    db_ready = True
    db_check_time = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
except Exception as exc:
    db_error = f"{type(exc).__name__}: {exc}"
    db_ready = False


# ---------------------------------------------------------------------------
# Sidebar: production controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🎬 CineAI")
    st.caption("STORY STUDIO")
    st.divider()

    st.markdown("**Production setup**")
    duration_choice = st.selectbox(
        "Video duration",
        ["5 seconds", "20 seconds", "30 seconds", "1 minute", "2 minutes", "3 minutes"],
        index=0,
        help="The Deepnote + Hugging Face remote worker supports these six target durations. Other local engines remain limited to their existing runtime capability.",
    )
    duration_seconds_map = {
        "5 seconds": 5, "20 seconds": 20, "30 seconds": 30,
        "1 minute": 60, "2 minutes": 120, "3 minutes": 180,
    }
    target_seconds = duration_seconds_map[duration_choice]
    target_minutes = max(1, round(target_seconds / 60))
    remote_scene_counts = {5: 3, 20: 10, 30: 14, 60: 28, 120: 55, 180: 82}
    scene_count = remote_scene_counts[target_seconds]
    scene_seconds = max(1, round(target_seconds / scene_count))
    st.caption(f"Remote production plan: approximately {scene_count} short generated clips · target {target_seconds} seconds")
    if target_seconds < 60:
        st.caption(f"Target runtime: {target_seconds} seconds")
    else:
        st.caption(f"Target runtime: {target_minutes} minute(s) · {target_seconds} seconds")

    blender_configured = Path("/opt/blender/blender").is_file() or (
        shutil.which(os.getenv("BLENDER_PATH", "")) is not None
    )
    engine_options = ["Colab + Hugging Face (Remote Worker)", "3D Cartoon Film (Blender + Python)", "Professional 3D Film (Cycles CPU)", "Character Animation (CPU)", "Fast Cinematic (CPU)", "Illustrated Movie"]
    if os.getenv("HF_SPACE_ID", "Jimygenious/cineai-wan21-gpu-worker").strip():
        engine_options.insert(0, "Hugging Face Wan 2.1 + Voice")
    if os.getenv("CINEAI_BLENDER_GPU_URL") and os.getenv("CINEAI_BLENDER_GPU_TOKEN"):
        engine_options.insert(0, "Blender GPU (Cycles OptiX/CUDA)")
    if os.getenv("CINEAI_LTX_WORKER_URL") and os.getenv("CINEAI_LTX_TOKEN"):
        engine_options.insert(0, "LTX-Video 13B Cinematic (NVIDIA GPU)")
    if os.getenv("CINEAI_GPU_WORKER_URL") and os.getenv("CINEAI_GPU_TOKEN"):
        engine_options.insert(1 if engine_options and engine_options[0].startswith("LTX-Video") else 0, "Wan 2.1 Cinematic (NVIDIA GPU)")
    if os.getenv("CINEAI_CUSTOM_PROVIDER_URL") and os.getenv("CINEAI_CUSTOM_PROVIDER_TOKEN"):
        engine_options.insert(0, "Flexible Provider Hub (CineAI v1 API)")
    if blender_configured:
        engine_options.append("Blender 3D Movie")
    # The Railway -> PostgreSQL -> Deepnote -> Hugging Face queue is the
    # default production path for this deployment. Other engines remain
    # selectable, but must not silently bypass the Deepnote queue.
    default_engine_index = engine_options.index("Colab + Hugging Face (Remote Worker)")
    production_engine = st.selectbox(
        "Production engine", engine_options, index=default_engine_index,
        help="Blender GPU uses the separate NVIDIA Cycles worker. It is selected by default when its URL and token are configured."
    )
    with st.expander("Compute fleet diagnostics", expanded=False):
        st.caption("Check registered Kaggle and remote video workers without exposing their API tokens.")
        if st.button("Check worker connections", key="cineai_check_worker_fleet"):
            try:
                from cineai.engines.provider_hub import check_worker_fleet
                st.json(check_worker_fleet())
            except Exception as fleet_exc:
                st.error(f"Worker configuration check failed: {fleet_exc}")
    wan_generation_type = "text_to_video"
    wan_reference_image = None
    if production_engine == "Wan 2.1 Cinematic (NVIDIA GPU)":
        wan_generation_type = st.radio(
            "Wan generation mode",
            ["text_to_video", "image_to_video"],
            format_func=lambda value: "Text to video" if value == "text_to_video" else "Image to video",
            horizontal=True,
            help="Image-to-video uses the larger Wan 2.1 I2V 14B checkpoint and requires substantially more GPU memory."
        )
        if wan_generation_type == "image_to_video":
            wan_reference_image = st.file_uploader(
                "Reference image",
                type=["png", "jpg", "jpeg", "webp"],
                help="Upload one character or scene reference image (maximum 12 MB)."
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
        index=0,
        help="Start with 640×360 for CPU previews; use HD after benchmarking.",
    )
    blender_fps = st.selectbox(
        "Frames per second",
        [6, 8, 12, 15, 24],
        index=2,
        help="12 FPS is the recommended CPU preview; use 24 FPS after benchmarking.",
    )
    render_threads = st.selectbox("CPU render threads", [1, 2, 3, 4, 6], index=3)
    ltx_profile = st.selectbox(
        "AI video quality profile",
        ["13B Dev — Highest Quality", "13B Distilled — Balanced", "2B Distilled — Faster"],
        index=0,
        help="13B Dev is the quality-first profile and needs substantial NVIDIA GPU memory. Distilled profiles trade some quality for speed and lower memory use.",
    )
    st.caption("Maximum 10 seconds per video. Railway hosts CineAI + PostgreSQL; professional Blender GPU rendering runs on a separate NVIDIA worker.")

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
    st.caption("GPU-accelerated rendering when an NVIDIA worker is configured • Open-source production tools")

    st.divider()
    st.markdown("**Open-source toolchain status**")
    tool_rows = [
        ("LTX-Video GPU worker", bool(os.getenv("CINEAI_LTX_WORKER_URL") and os.getenv("CINEAI_LTX_TOKEN")), "Official LTX-Video 13B/2B inference on separate NVIDIA GPU service"),
        ("Hugging Face Wan 2.1 + Voice", bool(os.getenv("HF_SPACE_ID", "Jimygenious/cineai-wan21-gpu-worker").strip()), "Remote Wan 2.1 + Piper worker; Railway assembles and stores job metadata"),
        ("Wan 2.1 GPU worker", bool(os.getenv("CINEAI_GPU_WORKER_URL") and os.getenv("CINEAI_GPU_TOKEN")), "Optional alternate NVIDIA GPU service"),
        ("Blender 3D", Path("/opt/blender/blender").is_file() or shutil.which(os.getenv("BLENDER_PATH", "")) is not None, "Bundled Blender; GPU acceleration requires the separate NVIDIA worker"),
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
        st.success("PostgreSQL read check successful")
        if db_check_time:
            st.caption(f"Last checked: {db_check_time}")
    else:
        st.error("PostgreSQL is not verified. CineAI can still render, but job history may not save.")
        if db_error:
            st.code(db_error[:1200])
        st.caption(
            "Check that the Railway app service has DATABASE_URL referencing the "
            "PostgreSQL service, then redeploy. A successful app startup is not "
            "proof that database reads and writes work."
        )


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

    if selected_engine == "Blender GPU (Cycles OptiX/CUDA)":
        st.info("Professional Blender Cycles rendering on a separate NVIDIA GPU worker. The app requests 16 samples by default (configurable with CINEAI_CYCLES_SAMPLES), while retaining resolution and frame rate. Actual GPU acceleration depends on the worker's Blender Cycles device configuration.")
    elif selected_engine == "Colab + Hugging Face (Remote Worker)":
        st.info("Your screenplay is queued in Railway PostgreSQL. The Deepnote worker polls this queue, calls your Hugging Face Wan 2.1 Space for short clips, assembles the requested runtime with FFmpeg, and records status/output paths in PostgreSQL. Deepnote files are not automatically downloadable from Railway; configure shared object storage or a delivery endpoint for in-app playback/download.")
    elif selected_engine == "Hugging Face Wan 2.1 + Voice":
        st.info("Hugging Face Wan 2.1 generates short scene clips and Piper narration. Railway runs the screenplay workflow, calls the Space, assembles scenes/audio with FFmpeg, and records the finished job in PostgreSQL. The current build targets short 3–10 second tests; free ZeroGPU quotas and queue times apply.")
    elif selected_engine == "Wan 2.1 Cinematic (NVIDIA GPU)":
        st.info("Wan 2.1 generates video on your separate NVIDIA GPU worker. Text-to-video uses the 1.3B checkpoint; image-to-video uses the larger 14B checkpoint. Railway remains responsible for CineAI and PostgreSQL. Each output is limited to 3–10 seconds.")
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
    elif selected_engine in ("3D Cartoon Film (Blender + Python)", "Blender 3D Movie", "Professional 3D Film (Cycles CPU)"):
        st.info(
            "Blender renders stylized 3D cartoon scenes using Python-generated characters, materials, lighting, animation and Cycles CPU. Configure the separate Blender NVIDIA GPU worker for OptiX/CUDA production rendering. "
            "Completed MP4 files are written under CINEAI_EXPORT_DIR; persistence across deployments requires a Railway Volume. "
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
            if selected_engine == "Colab + Hugging Face (Remote Worker)":
                try:
                    from cineai.database import enqueue_colab_job
                    payload = dict(story)
                    payload["style"] = cfg.get("style", "Cinematic storybook")
                    queue_id = enqueue_colab_job(
                        payload=payload,
                        genre=cfg.get("genre", "Drama"),
                        duration_seconds=int(cfg.get("target_seconds", 10)),
                        language=selected_language,
                    )
                    st.session_state["cineai_colab_job_id"] = queue_id
                    st.success(f"Movie job #{queue_id} submitted to the Railway queue. Keep your Deepnote worker cell running.")
                    st.info("The Deepnote worker will claim this job from cineai_colab_jobs. The generated MP4 is initially stored in the Deepnote output directory; Railway records its path and job status.")
                except Exception as queue_exc:
                    st.error(f"Could not queue Colab job: {type(queue_exc).__name__}: {queue_exc}")
            else:
                if target_seconds > 10:
                    st.error(
                        "Durations above 10 seconds are currently supported only by "
                        "Colab + Hugging Face (Remote Worker). Select that engine to "
                        "submit this movie to your Deepnote worker."
                    )
                    st.stop()
                progress = st.progress(0, text="Preparing your movie...")
                status_line = st.empty()
                timing_cols = st.columns(3)
                elapsed_started = time.monotonic()
                timing_cols[0].metric("Completed", "0%")
                timing_cols[1].metric("Elapsed", "0 sec")
                timing_cols[2].metric("Estimated remaining", "Calculating…")
                output = None
                target_seconds = int(cfg.get("target_seconds", 5))
                try:
                    from cineai.duration import validate_video_duration
                    target_seconds = validate_video_duration(target_seconds)
                    export_root = Path(os.getenv("CINEAI_EXPORT_DIR", "/data/exports"))
                    export_root.mkdir(parents=True, exist_ok=True)
                    import uuid
                    output = export_root / f"cineai_{uuid.uuid4().hex}.mp4"

                    with st.spinner("Rendering through CineAI Provider Hub (Railway + connected workers)..."):
                        if "setup required" in selected_engine:
                            raise RuntimeError("Selected video engine is not configured. Set the required Railway variables and verify connectivity first.")
                        if selected_engine == "Wan 2.1 Cinematic (NVIDIA GPU)" and wan_generation_type == "image_to_video" and wan_reference_image is None:
                            raise RuntimeError("Upload a reference image for Wan image-to-video.")

                        resolution_choice = cfg.get("blender_resolution", "640 × 360 (Fast Preview)")
                        width, height = (1920, 1080) if "1920" in resolution_choice else ((1280, 720) if "1280" in resolution_choice else (640, 360))
                        profile_map = {"13B Dev — Highest Quality": "quality", "13B Distilled — Balanced": "balanced", "2B Distilled — Faster": "fast"}

                        def hub_progress(pct, message):
                            pct = max(0, min(100, int(pct)))
                            progress.progress(min(96, max(2, pct)), text=str(message))
                            elapsed = int(time.monotonic() - elapsed_started)
                            timing_cols[0].metric("Completed", f"{pct}%")
                            timing_cols[1].metric("Elapsed", f"{elapsed} sec")
                            timing_cols[2].metric("Estimated remaining", "Worker calculating…")
                            status_line.caption(str(message))

                        from cineai.engines.provider_hub import render_selected
                        render_selected(
                            engine=selected_engine, story=story, output_path=output,
                            target_seconds=target_seconds, language=selected_language,
                            style=cfg.get("style", "Cinematic storybook"),
                            scene_seconds=int(cfg.get("scene_seconds", 3)),
                            fps=int(cfg.get("blender_fps", 24)), width=width, height=height,
                            threads=int(cfg.get("render_threads", 4)), progress_callback=hub_progress,
                            image_bytes=wan_reference_image.getvalue() if wan_reference_image is not None else None,
                            ltx_profile=profile_map.get(ltx_profile, "balanced"),
                            samples=max(2, min(64, int(os.getenv("CINEAI_CYCLES_SAMPLES", "16")))),
                        )

                    if not output.is_file() or output.stat().st_size < 1024:
                        raise RuntimeError("The renderer did not create a valid MP4 file.")
                    video = output.read_bytes()
                    progress.progress(100, text="Movie ready")
                    timing_cols[0].metric("Completed", "100%")
                    timing_cols[1].metric("Elapsed", f"{int(time.monotonic() - elapsed_started)} sec")
                    timing_cols[2].metric("Estimated remaining", "0 sec")
                    status_line.success("All production stages completed and MP4 verified.")

                    # Keep the rendered MP4 available even if PostgreSQL writes fail.
                    # A failed DB insert must never make a successful render look lost.
                    job_id = None
                    db_save_error = None
                    if db_ready:
                        try:
                            job_id = save_job(
                                story.get("title", "Untitled CineAI Film"),
                                "completed",
                                len(video),
                                None,
                                str(output),
                                selected_engine,
                                target_seconds,
                            )
                        except Exception as db_exc:
                            db_save_error = f"{type(db_exc).__name__}: {db_exc}"

                    st.session_state["cineai_video"] = video
                    st.session_state["cineai_job_id"] = job_id
                    st.session_state["cineai_video_path"] = str(output)
                    st.session_state["cineai_video_engine"] = selected_engine

                    if job_id is not None:
                        st.success(f"Your film is rendered and its database record was saved (Job #{job_id}).")
                    elif db_save_error:
                        st.warning(
                            "The MP4 rendered successfully, but PostgreSQL could not save its job record. "
                            "The video is available below; see the database error."
                        )
                        st.code(db_save_error[:1200])
                    else:
                        st.warning(
                            "The MP4 rendered successfully, but PostgreSQL was unavailable, "
                            "so this job was not recorded in production history."
                        )
                except Exception as exc:
                    progress.empty()
                    db_save_error = None
                    if db_ready:
                        try:
                            save_job(
                                story.get("title", "Untitled CineAI Film"),
                                "failed",
                                0,
                                str(exc)[:1500],
                                None,
                                selected_engine,
                                target_seconds,
                            )
                        except Exception as db_exc:
                            db_save_error = f"{type(db_exc).__name__}: {db_exc}"

                    st.error(f"Movie rendering failed: {exc}")
                    if db_save_error:
                        st.warning("The failure details could not be written to PostgreSQL.")
                        st.code(db_save_error[:1200])


# ---------------------------------------------------------------------------
# Deepnote remote job status + retrieve MP4 bytes from Railway PostgreSQL
# ---------------------------------------------------------------------------
def load_remote_movie(job_id: int):
    """Fetch the verified MP4 binary stored by the Deepnote worker."""
    from sqlalchemy import text
    with get_engine().connect() as conn:
        row = conn.execute(text("""
            SELECT f.filename, f.mime_type, f.file_size_bytes, f.sha256,
                   f.video_data, j.status, j.output_video
            FROM cineai_movie_files AS f
            JOIN cineai_colab_jobs AS j ON j.id = f.job_id
            WHERE f.job_id = :job_id AND j.status = 'completed'
        """), {"job_id": int(job_id)}).mappings().first()
    if not row:
        return None
    # psycopg/SQLAlchemy may return BYTEA as memoryview; Streamlit needs raw bytes.
    data = bytes(row["video_data"]) if row["video_data"] is not None else b""
    if len(data) < 1024:
        raise RuntimeError(f"The stored video is too small to be a valid MP4 ({len(data)} bytes).")
    # Verify stored bytes against SHA-256 before serving them.
    import hashlib
    digest = hashlib.sha256(data).hexdigest()
    if digest != row["sha256"]:
        raise RuntimeError("Stored MP4 checksum does not match the worker's verified checksum.")
    # A real MP4 normally contains an ftyp box near the beginning. A checksum
    # only proves byte integrity; it does not prove the file is a playable MP4.
    if b"ftyp" not in data[:64] or b"moov" not in data or b"mdat" not in data:
        raise RuntimeError("The database bytes pass checksum verification but do not contain the required MP4 atoms (ftyp/moov/mdat). The worker must re-encode and re-upload this job.")
    return {"data": data, "filename": row["filename"] or f"cineai_{job_id}.mp4",
            "mime_type": "video/mp4", "size": len(data), "sha256": digest}


colab_job_id = st.session_state.get("cineai_colab_job_id")
if colab_job_id and db_ready:
    try:
        from cineai.database import get_colab_job
        remote_job = get_colab_job(int(colab_job_id))
        if remote_job:
            st.markdown("### Deepnote movie generation status")
            st.write(f"Job #{remote_job['id']} · Status: **{remote_job['status']}** · Progress: **{remote_job.get('progress', 0)}%**")
            total = int(remote_job.get("total_scenes") or 0)
            done = int(remote_job.get("completed_scenes") or 0)
            if total:
                st.progress(min(100, max(0, int(remote_job.get("progress") or 0))),
                            text=f"Scenes completed: {done}/{total}")
            if remote_job.get("error"):
                st.error(remote_job["error"])
            if remote_job.get("status") == "completed":
                try:
                    movie = load_remote_movie(int(colab_job_id))
                    if movie:
                        st.success("MP4 retrieved from Railway PostgreSQL; checksum and MP4 container markers verified.")
                        # Explicit MIME type avoids browser/Streamlit guessing the video format.
                        st.video(movie["data"], format="video/mp4")
                        st.download_button(
                            "⬇ Download completed MP4",
                            data=movie["data"],
                            file_name=movie["filename"] or f"cineai_{colab_job_id}.mp4",
                            mime="video/mp4",
                            type="primary",
                            key=f"remote_movie_download_{colab_job_id}",
                        )
                        st.caption(f"{movie['size'] / 1024 / 1024:.2f} MB · SHA-256 verified · MP4 container checked · Railway PostgreSQL")
                    else:
                        st.warning("Job is marked completed, but no MP4 row was found in cineai_movie_files. Check the worker upload/verification logs.")
                except Exception as movie_exc:
                    st.error(f"Could not retrieve the completed MP4 from Railway: {type(movie_exc).__name__}: {movie_exc}")
            elif remote_job.get("output_video"):
                st.caption("Worker output reference: " + str(remote_job["output_video"]))
            if st.button("Refresh Deepnote job status", key="refresh_deepnote_job"):
                st.rerun()
    except Exception as remote_status_exc:
        st.warning(f"Could not read Deepnote job status: {remote_status_exc}")


# ---------------------------------------------------------------------------
# Finished movie
# ---------------------------------------------------------------------------
video = st.session_state.get("cineai_video")
if not video and db_ready and st.session_state.get("cineai_job_id"):
    try:
        recovered = get_job(int(st.session_state["cineai_job_id"]))
        recovered_path = Path(recovered["output_path"]) if recovered and recovered.get("output_path") else None
        if recovered_path and recovered_path.is_file():
            video = recovered_path.read_bytes()
            st.session_state["cineai_video"] = video
    except Exception as recovery_error:
        st.warning(f"Could not recover the current movie: {recovery_error}")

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

if db_ready:
    with st.expander("🎬 Completed Deepnote movies — play or download again", expanded=False):
        try:
            from sqlalchemy import text
            with get_engine().connect() as conn:
                remote_history = conn.execute(text("""
                    SELECT j.id, j.prompt, j.duration_seconds, j.language,
                           f.filename, f.file_size_bytes
                    FROM cineai_colab_jobs j
                    JOIN cineai_movie_files f ON f.job_id = j.id
                    WHERE j.status = 'completed'
                    ORDER BY j.completed_at DESC NULLS LAST, j.id DESC
                    LIMIT 30
                """)).mappings().all()
            if not remote_history:
                st.caption("No verified Deepnote movies are stored yet.")
            for item in remote_history:
                try:
                    import json
                    payload = json.loads(item["prompt"]) if isinstance(item["prompt"], str) else (item["prompt"] or {})
                except Exception:
                    payload = {}
                title = payload.get("title") or f"CineAI Movie #{item['id']}"
                c1, c2 = st.columns([3, 1])
                c1.markdown(f"**{title}**")
                c1.caption(f"Job #{item['id']} · {item['duration_seconds']} sec · {item['language']} · {int(item['file_size_bytes']) / 1024 / 1024:.2f} MB")
                if c2.button("Load movie", key=f"load_remote_{item['id']}"):
                    st.session_state["cineai_colab_job_id"] = int(item["id"])
                    st.rerun()
        except Exception as remote_history_error:
            st.warning(f"Deepnote movie history unavailable: {remote_history_error}")

    with st.expander("📚 Previous local productions — download without rendering again", expanded=False):
        try:
            recent_jobs = list_completed_jobs(30)
            if not recent_jobs:
                st.caption("No saved productions yet. Attach a Railway Volume at /data to preserve MP4 files across deployments.")
            for saved in recent_jobs:
                saved_path = Path(saved["output_path"]) if saved.get("output_path") else None
                cols = st.columns([2.2, 1, 1])
                cols[0].markdown(f"**{saved['title']}**  ")
                cols[0].caption(f"Job #{saved['id']} · {saved.get('engine') or 'CineAI'} · {saved.get('duration_seconds') or '?'} sec")
                if saved_path and saved_path.is_file():
                    data = saved_path.read_bytes()
                    cols[1].download_button("Download MP4", data=data, file_name=f"cineai_{saved['id']}.mp4", mime="video/mp4", key=f"saved_download_{saved['id']}")
                    if cols[2].button("Preview", key=f"saved_preview_{saved['id']}"):
                        st.session_state["cineai_video"] = data
                        st.session_state["cineai_job_id"] = saved["id"]
                        st.session_state["cineai_video_engine"] = saved.get("engine") or "CineAI"
                        st.rerun()
                else:
                    cols[1].warning("File unavailable")
                    cols[2].caption("Check Railway Volume mount")
        except Exception as history_error:
            st.warning(f"Production history unavailable: {history_error}")

st.divider()
st.caption(
    "CineAI Story Studio · AI Video · Blender 3D · Local multilingual narration · "
    "FFmpeg · Railway PostgreSQL"
)
