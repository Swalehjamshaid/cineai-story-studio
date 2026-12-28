"""
Kaggle launcher for CineAI Wan 2.1 GPU worker.
Run from a Kaggle notebook after installing requirements and cloudflared:
    %cd /kaggle/working/cineai-story-studio-main/gpu-worker
    %env CINEAI_GPU_TOKEN=YOUR_LONG_RANDOM_TOKEN
    !python kaggle_start.py
"""
from __future__ import annotations
import os, sys, time, shutil, subprocess, threading, re, urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
LOG = Path("/kaggle/working/cineai_worker.log")
PORT = int(os.getenv("PORT", "8000"))

def log(message: str) -> None:
    line = f"[CINEAI-KAGGLE] {time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

def pump(name, proc):
    for line in iter(proc.stdout.readline, ""):
        log(f"{name}: {line.rstrip()}")
    log(f"{name} process exited with code {proc.poll()}")

token = os.getenv("CINEAI_GPU_TOKEN", "").strip()
if not token:
    raise SystemExit("Set CINEAI_GPU_TOKEN in Kaggle Secrets or notebook environment before starting.")
cloudflared = shutil.which("cloudflared")
if not cloudflared:
    raise SystemExit("cloudflared is not installed. Install cloudflared before running this launcher.")
if not (BASE / "main.py").is_file():
    raise SystemExit(f"Worker main.py not found: {BASE / 'main.py'}")

os.environ.setdefault("CINEAI_OUTPUT_DIR", "/kaggle/working/cineai_outputs")
Path(os.environ["CINEAI_OUTPUT_DIR"]).mkdir(parents=True, exist_ok=True)

try:
    import torch
    log(f"PyTorch={torch.__version__}; CUDA={torch.cuda.is_available()}")
    if torch.cuda.is_available():
        log(f"GPU={torch.cuda.get_device_name(0)}; VRAM={torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")
    else:
        log("WARNING: CUDA GPU not detected; Wan generation will fail.")
except Exception as exc:
    log(f"GPU detection error: {exc}")

env = os.environ.copy()
server = subprocess.Popen(
    [sys.executable, "-u", "-m", "uvicorn", "main:APP",
     "--host", "0.0.0.0", "--port", str(PORT), "--workers", "1",
     "--log-level", "info"],
    cwd=str(BASE), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    text=True, bufsize=1
)
threading.Thread(target=pump, args=("API", server), daemon=True).start()
log(f"API server process started on port {PORT}")

local_health = f"http://127.0.0.1:{PORT}/health"
for attempt in range(60):
    if server.poll() is not None:
        raise SystemExit("API server exited; inspect the API log lines above.")
    try:
        with urllib.request.urlopen(local_health, timeout=2) as response:
            log(f"LOCAL HEALTH HTTP {response.status}: {response.read().decode()[:1000]}")
        break
    except Exception:
        time.sleep(2)
else:
    raise SystemExit("Local API did not become healthy within 120 seconds.")

tunnel = subprocess.Popen(
    [cloudflared, "tunnel", "--url", f"http://127.0.0.1:{PORT}", "--no-autoupdate"],
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
)
def tunnel_pump():
    for line in iter(tunnel.stdout.readline, ""):
        clean = line.rstrip()
        log(f"CLOUDFLARE: {clean}")
        match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", clean)
        if match:
            url = match.group(0)
            log(f"PUBLIC_WORKER_URL={url}")
            log(f"RAILWAY_VARIABLE CINEAI_GPU_WORKER_URL={url}")
            log("Set CINEAI_GPU_TOKEN in Railway to the same token configured in Kaggle.")
threading.Thread(target=tunnel_pump, daemon=True).start()

log("Worker and tunnel launcher is active. Keep this Kaggle cell running.")
log(f"Log file: {LOG}")
while server.poll() is None and tunnel.poll() is None:
    time.sleep(5)
log(f"Launcher stopping. API={server.poll()} Tunnel={tunnel.poll()}")
