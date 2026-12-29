"""
CineAI Colab worker — Railway PostgreSQL queue + Hugging Face video inference.
Run this file in Google Colab after setting HF_TOKEN and DATABASE_URL in Secrets.
The Railway app writes screenplay JSON into cineai_colab_jobs.prompt.
Outputs are saved under Google Drive/MyDrive/CineAI and their paths are recorded in PostgreSQL.

Important: Hugging Face Inference Providers may charge for video generation.
Colab sessions are temporary. This worker does not promise 10-minute feature-film quality.
"""
import os, sys, time, json, math, traceback, subprocess, shutil, re
from pathlib import Path
from getpass import getpass
from urllib.parse import urlparse

def secret(name):
    try:
        from google.colab import userdata
        value = userdata.get(name)
        if value:
            return value.strip()
    except Exception:
        pass
    return os.environ.get(name, "").strip()

HF_TOKEN = secret("HF_TOKEN") or getpass("Hugging Face token: ")
DATABASE_URL = secret("DATABASE_URL") or getpass("Railway PUBLIC PostgreSQL URL: ")
if not HF_TOKEN:
    raise RuntimeError("HF_TOKEN is required.")
p = urlparse(DATABASE_URL)
if p.scheme not in ("postgres", "postgresql") or not p.hostname or not p.port:
    raise ValueError("DATABASE_URL must be the complete Railway PUBLIC PostgreSQL URL including host and port.")
if "railway.internal" in p.hostname:
    raise ValueError("Use Railway Postgres > Connect > Public Network URL, not the private hostname.")

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "huggingface_hub", "psycopg[binary]", "edge-tts"], check=True)
if not shutil.which("ffmpeg"):
    subprocess.run(["apt-get", "update", "-qq"], check=True)
    subprocess.run(["apt-get", "install", "-y", "-qq", "ffmpeg"], check=True)

import psycopg
from psycopg.rows import dict_row
from huggingface_hub import InferenceClient

try:
    from google.colab import drive
    drive.mount("/content/drive")
    OUTPUT = Path("/content/drive/MyDrive/CineAI")
except Exception:
    OUTPUT = Path("/content/CineAI-output")
OUTPUT.mkdir(parents=True, exist_ok=True)

MODEL_ID = os.getenv("CINEAI_HF_MODEL", "Wan-AI/Wan2.2-TI2V-5B")
PROVIDER = os.getenv("CINEAI_HF_PROVIDER", "fal-ai")
POLL_SECONDS = 10
MAX_DURATION_SECONDS = 600
MAX_SCENES = 120
client = InferenceClient(provider=PROVIDER, api_key=HF_TOKEN, timeout=900)
conn = psycopg.connect(DATABASE_URL, sslmode="require", connect_timeout=25,
                       autocommit=True, row_factory=dict_row)

def claim():
    with conn.cursor() as cur:
        cur.execute("""
          WITH picked AS (
            SELECT id FROM cineai_colab_jobs
            WHERE status='queued'
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED LIMIT 1
          )
          UPDATE cineai_colab_jobs j
          SET status='processing', worker_id='colab-hf-worker',
              started_at=NOW(), updated_at=NOW(), error=NULL
          FROM picked WHERE j.id=picked.id
          RETURNING j.*
        """)
        return cur.fetchone()

def update(job_id, **kw):
    allowed = {"status","progress","total_scenes","completed_scenes",
               "output_video","output_audio","error","completed_at"}
    kw = {k:v for k,v in kw.items() if k in allowed}
    if not kw: return
    sets = [f"{k}=%s" for k in kw]
    vals = list(kw.values()) + [job_id]
    with conn.cursor() as cur:
        cur.execute(f"UPDATE cineai_colab_jobs SET {', '.join(sets)}, updated_at=NOW() WHERE id=%s", vals)

def make_prompts(payload, n):
    if isinstance(payload, dict) and isinstance(payload.get("scenes"), list):
        scenes = [s for s in payload["scenes"] if isinstance(s, dict)]
    else:
        scenes = []
    if not scenes:
        premise = payload.get("prompt","") if isinstance(payload,dict) else str(payload)
        scenes = [{"title":"Scene", "visual_prompt":premise, "action":premise, "narration":premise}]
    title = payload.get("title","CineAI film") if isinstance(payload,dict) else "CineAI film"
    characters = payload.get("characters",[]) if isinstance(payload,dict) else []
    cast = "; ".join(f"{c.get('name','Character')}: {c.get('description','')}" for c in characters if isinstance(c,dict))
    prompts=[]
    for i in range(n):
        s=scenes[min(i,len(scenes)-1)]
        prompts.append(
          f"Create cinematic moving video scene {i+1} of {n} for {title}. "
          f"Visual direction: {s.get('visual_prompt') or s.get('visual') or s.get('description','')}. "
          f"Action: {s.get('action','')}. Camera: {s.get('camera','cinematic camera movement')}. "
          f"Character continuity: {cast}. Maintain same character appearance, clothing and environment. "
          "Natural motion, expressive acting, detailed cinematic lighting, no text, subtitles, logos or watermark."
        )
    return scenes, prompts

def tts(text, path, voice):
    import asyncio, edge_tts
    async def run():
        await edge_tts.Communicate(text or " ", voice).save(str(path))
    asyncio.run(run())
    return path

def ffmpeg(args):
    subprocess.run(["ffmpeg","-y",*args],check=True,capture_output=True,text=True)

def process(job):
    jid=job["id"]
    try:
        payload=json.loads(job["prompt"])
    except Exception:
        payload={"prompt":job["prompt"],"title":job.get("genre","CineAI")}
    if not isinstance(payload,dict): payload={"prompt":str(payload)}
    duration=max(5,min(int(job.get("duration_seconds") or 10),MAX_DURATION_SECONDS))
    n=min(MAX_SCENES,max(1,math.ceil(duration/5)))
    scenes,prompts=make_prompts(payload,n)
    folder=OUTPUT/f"job_{jid}"
    folder.mkdir(parents=True,exist_ok=True)
    update(jid,total_scenes=n,progress=1)
    clips=[]; audios=[]
    voice=job.get("voice") or "en-US-AriaNeural"
    for i,prompt in enumerate(prompts):
        # Tested minimal Hugging Face call path: explicit fal-ai provider, no optional kwargs.
        result=client.text_to_video(prompt,model=MODEL_ID)
        if not isinstance(result,(bytes,bytearray)) or len(result)<10000:
            raise RuntimeError(f"HF returned invalid video bytes for scene {i+1}.")
        clip=folder/f"scene_{i+1:03d}.mp4"; clip.write_bytes(result); clips.append(clip)
        scene=scenes[min(i,len(scenes)-1)]
        narration=str(scene.get("narration") or scene.get("dialogue") or "")
        audio=folder/f"voice_{i+1:03d}.mp3"
        tts(narration,audio,voice); audios.append(audio)
        update(jid,completed_scenes=i+1,progress=min(95,int((i+1)/n*90)))
    concat=folder/"clips.txt"
    concat.write_text("".join(f"file '{x.as_posix()}'\n" for x in clips),encoding="utf-8")
    video=folder/f"cineai_{jid}.mp4"
    ffmpeg(["-f","concat","-safe","0","-i",str(concat),"-c:v","libx264","-preset","veryfast","-crf","20","-pix_fmt","yuv420p","-movflags","+faststart",str(video)])
    audio_list=folder/"audio.txt"
    audio_list.write_text("".join(f"file '{x.as_posix()}'\n" for x in audios),encoding="utf-8")
    audio=folder/f"cineai_{jid}_audio.mp3"
    ffmpeg(["-f","concat","-safe","0","-i",str(audio_list),"-c:a","libmp3lame","-b:a","192k",str(audio)])
    # Colab Drive path is stored; configure a shared/public Drive delivery workflow before
    # expecting the Railway web container to serve this path directly.
    update(jid,status="completed",progress=100,output_video=str(video),
           output_audio=str(audio),completed_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    print(f"Completed job {jid}: {video}")

print("CineAI Colab worker online. Polling Railway queue.")
print("Model:",MODEL_ID,"Provider:",PROVIDER)
try:
    while True:
        job=claim()
        if not job:
            time.sleep(POLL_SECONDS); continue
        print("Processing job",job["id"])
        try:
            process(job)
        except Exception as e:
            traceback.print_exc()
            update(job["id"],status="failed",error=f"{type(e).__name__}: {e}"[:4000])
finally:
    conn.close()
