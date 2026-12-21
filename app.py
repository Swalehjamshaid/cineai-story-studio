import os, json, uuid, subprocess, tempfile, shutil
from pathlib import Path
from datetime import datetime, timezone

import streamlit as st
from PIL import Image, ImageDraw
from gtts import gTTS
from openai import OpenAI
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

APP_NAME = "CineAI Story Studio"
DATA_DIR = Path(os.getenv("DATA_DIR", "/tmp/cineai"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.getenv("DATABASE_URL", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_TEXT_MODEL = os.getenv("OPENAI_TEXT_MODEL", "gpt-4.1-mini")
OPENAI_IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1")

st.set_page_config(page_title=APP_NAME, page_icon="🎬", layout="wide")

def db_engine():
    if not DATABASE_URL:
        return None
    url = DATABASE_URL
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://") and "+psycopg" not in url:
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True)

def init_db():
    eng = db_engine()
    if eng is None:
        return False, "DATABASE_URL is not set; projects will be available for this session only."
    try:
        with eng.begin() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS cineai_projects (
                    id VARCHAR(36) PRIMARY KEY,
                    title TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    language VARCHAR(40) NOT NULL,
                    style VARCHAR(80) NOT NULL,
                    duration_seconds INTEGER NOT NULL,
                    script_json JSONB,
                    video_path TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
        return True, "Railway PostgreSQL connected."
    except Exception as e:
        return False, f"Database connection issue: {e}"

def make_script(prompt, language, style, duration, client):
    instructions = f"""
Create a short animated story production plan in {language}.
Style: {style}. Target duration: {duration} seconds.
Return ONLY valid JSON with this structure:
{{
 "title": "short title",
 "logline": "one sentence",
 "narration": "complete narration text",
 "scenes": [
  {{
   "scene_number": 1,
   "duration_seconds": 12,
   "visual_prompt": "detailed image prompt, no text in image",
   "narration": "spoken narration for this scene"
  }}
 ]
}}
Use 4 to 8 scenes. Keep the story coherent, family-friendly, original, visually specific.
Do not imitate any living artist or copyrighted franchise. Keep total scene durations near target.
"""
    response = client.chat.completions.create(
        model=OPENAI_TEXT_MODEL,
        messages=[
            {"role":"system","content":instructions},
            {"role":"user","content":prompt}
        ],
        response_format={"type":"json_object"},
        temperature=0.8,
    )
    return json.loads(response.choices[0].message.content)

def create_placeholder(path, title, scene_no, prompt):
    img = Image.new("RGB", (1280, 720), (28, 38, 62))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((60, 60, 1220, 660), radius=35, fill=(47, 67, 100), outline=(120,160,210), width=4)
    d.text((100, 110), title[:70], fill="white")
    d.text((100, 190), f"Scene {scene_no}", fill=(230,230,240))
    words = prompt[:180]
    d.text((100, 260), words, fill=(220,230,245))
    d.text((100, 610), "Demo artwork — configure OPENAI_API_KEY for AI images", fill=(255,220,150))
    img.save(path)

def generate_scene_image(client, prompt, path):
    result = client.images.generate(
        model=OPENAI_IMAGE_MODEL,
        prompt=prompt + ". Cinematic original 3D animated film still, clear composition, no words, no captions.",
        size="1536x1024",
    )
    import base64
    raw = base64.b64decode(result.data[0].b64_json)
    Path(path).write_bytes(raw)

def make_video(project_dir, script, use_ai_images, client):
    scene_files, audio_files = [], []
    for idx, scene in enumerate(script["scenes"], start=1):
        image_path = project_dir / f"scene_{idx:02d}.png"
        audio_path = project_dir / f"scene_{idx:02d}.mp3"
        if use_ai_images:
            generate_scene_image(client, scene["visual_prompt"], image_path)
        else:
            create_placeholder(image_path, script["title"], idx, scene["visual_prompt"])
        narration = (scene.get("narration") or "").strip()
        if narration:
            gTTS(text=narration, lang="en" if st.session_state.language == "English" else "en").save(str(audio_path))
        else:
            gTTS(text=script["title"], lang="en").save(str(audio_path))
        scene_files.append(image_path)
        audio_files.append(audio_path)

    # Render each scene to MP4 with a still image and narration; concatenate with FFmpeg.
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is not installed in this runtime.")
    clips = []
    for idx, (img, aud) in enumerate(zip(scene_files, audio_files), start=1):
        clip = project_dir / f"clip_{idx:02d}.mp4"
        cmd = [ffmpeg, "-y", "-loop", "1", "-i", str(img), "-i", str(aud),
               "-c:v", "libx264", "-tune", "stillimage", "-c:a", "aac",
               "-b:a", "192k", "-pix_fmt", "yuv420p", "-shortest",
               "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
               str(clip)]
        subprocess.run(cmd, check=True, capture_output=True)
        clips.append(clip)
    concat_file = project_dir / "concat.txt"
    concat_file.write_text("".join(f"file '{p.as_posix()}'\n" for p in clips), encoding="utf-8")
    output = project_dir / "final_story.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
                    "-c", "copy", str(output)], check=True, capture_output=True)
    return output

def save_project(project_id, title, prompt, language, style, duration, script, video_path):
    eng = db_engine()
    if eng is None:
        return
    with eng.begin() as conn:
        conn.execute(text("""
            INSERT INTO cineai_projects
            (id,title,prompt,language,style,duration_seconds,script_json,video_path)
            VALUES (:id,:title,:prompt,:language,:style,:duration,:script,:video)
            ON CONFLICT (id) DO UPDATE SET script_json=EXCLUDED.script_json, video_path=EXCLUDED.video_path
        """), {
            "id": project_id, "title": title, "prompt": prompt, "language": language,
            "style": style, "duration": duration, "script": json.dumps(script), "video": str(video_path)
        })

st.title("🎬 CineAI Story Studio")
st.caption("Turn a story idea into a narrated illustrated video. This MVP creates scene artwork, narration and an MP4 slideshow-style animation.")
db_ok, db_msg = init_db()
if db_ok:
    st.success(db_msg)
else:
    st.info(db_msg)

with st.sidebar:
    st.header("Create your story")
    prompt = st.text_area("Story idea", "A curious young fox discovers a glowing tree that helps a lost bird find its way home.", height=130)
    language = st.selectbox("Narration language", ["English", "Urdu", "Spanish", "French", "Arabic"])
    style = st.selectbox("Visual style", ["Original 3D animated film", "2D cartoon", "Anime-inspired original style", "Watercolour storybook"])
    duration = st.select_slider("Target duration", options=[30, 45, 60, 90, 120, 180], value=60)
    use_ai_images = st.checkbox("Generate AI scene images (requires OpenAI API key)", value=bool(OPENAI_API_KEY))
    create = st.button("✨ Generate animated story", type="primary", use_container_width=True)

if "language" not in st.session_state:
    st.session_state.language = language
st.session_state.language = language

if create:
    if len(prompt.strip()) < 10:
        st.error("Please enter a more detailed story idea.")
        st.stop()
    if use_ai_images and not OPENAI_API_KEY:
        st.error("Add OPENAI_API_KEY in Railway Variables to generate AI images.")
        st.stop()
    client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
    project_id = str(uuid.uuid4())
    project_dir = DATA_DIR / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    try:
        with st.status("Producing your story...", expanded=True) as status:
            if client:
                st.write("Writing screenplay and scene plan...")
                script = make_script(prompt, language, style, duration, client)
            else:
                script = {
                    "title": "The Little Light",
                    "logline": prompt,
                    "narration": prompt,
                    "scenes": [
                        {"scene_number":1,"duration_seconds":15,"visual_prompt":"A magical forest at sunrise, friendly small animal hero","narration":prompt},
                        {"scene_number":2,"duration_seconds":15,"visual_prompt":"The hero discovers a glowing object in the forest","narration":"A surprising discovery changes the journey."},
                        {"scene_number":3,"duration_seconds":15,"visual_prompt":"A heartwarming happy ending in a colourful forest","narration":"With courage and kindness, everything finds its place."}
                    ]
                }
            st.write(f"Script ready: {script.get('title','Untitled')}")
            st.write("Creating scene artwork and narration, then rendering MP4...")
            video_path = make_video(project_dir, script, use_ai_images, client)
            save_project(project_id, script.get("title","Untitled"), prompt, language, style, duration, script, video_path)
            status.update(label="Story production complete", state="complete")
        st.session_state["last_video"] = str(video_path)
        st.session_state["last_script"] = script
        st.session_state["last_dir"] = str(project_dir)
        st.success("Your animated story is ready.")
    except Exception as e:
        st.error(f"Production failed: {e}")
        st.info("Check Railway logs and confirm the required API key and FFmpeg runtime are configured.")

if "last_script" in st.session_state:
    script = st.session_state["last_script"]
    st.subheader(script.get("title", "Your Story"))
    st.write(script.get("logline", ""))
    video_path = Path(st.session_state["last_video"])
    if video_path.exists():
        st.video(str(video_path))
        st.download_button("⬇️ Download MP4", video_path.read_bytes(), file_name="cineai_animated_story.mp4", mime="video/mp4")
    with st.expander("View generated screenplay and scenes"):
        st.json(script)

st.divider()
st.caption("MVP limitations: scene images are assembled with camera-style still-image motion, not full character animation. Real AI video clips, persistent cloud media storage, authentication, payments and multi-user production queues are planned next.")
