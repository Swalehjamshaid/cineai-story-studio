# CineAI Flexible Provider Hub

This update introduces `cineai/engines/provider_hub.py` as the single app-facing integration point for remote video providers. The first installation changes `app.py` once to route remote render choices through the hub. Thereafter, compatible providers can be configured with Railway variables; provider-specific protocol adaptations are isolated in `provider_hub.py`.

## Existing providers retained

- Wan 2.1 worker: existing CineAI `/v1/jobs` protocol.
- Blender Cycles GPU worker: existing CineAI `/v1/jobs` protocol, through its established client.
- LTX worker: existing CineAI `/v1/jobs` protocol, through its established client.
- Custom compatible provider: any worker/API adapter implementing the CineAI v1 contract below.

## Custom provider contract

The configured base URL must implement:

1. `GET /health` returning JSON with `status: ready` (the app selection is shown when URL and token are configured).
2. `POST /v1/jobs` with JSON `{"story": {...}, "target_seconds": 5, "language": "en", "generation_type": "text_to_video"}` and `Authorization: Bearer TOKEN`; response `{"job_id": "..."}`.
3. `GET /v1/jobs/{job_id}` returning JSON status (`queued`, `running`, `completed`, `failed`), optional `progress` and `message`.
4. `GET /v1/jobs/{job_id}/video` returning the MP4 bytes.

An NVIDIA NIM or other vendor API whose request/status/download contract differs needs a thin adapter. Put that adapter in this one hub file; don't rewrite app.py or database.py. This avoids falsely claiming every vendor API is wire-compatible.

## Railway variables

### One Wan worker (backward compatible)

- `CINEAI_GPU_WORKER_URL` = public HTTPS base URL
- `CINEAI_GPU_TOKEN` = same bearer token as the worker

### Multiple Wan workers (up to 10 or more; each must implement the same CineAI Wan `/v1/jobs` API)

Set `CINEAI_GPU_WORKERS_JSON` to a JSON array, e.g.

```json
[
  {"name":"kaggle-gpu-01","url":"https://worker-01.example","token":"SECRET_01"},
  {"name":"kaggle-gpu-02","url":"https://worker-02.example","token":"SECRET_02"}
]
```

The hub health-checks the configured workers and distributes each new render request randomly across healthy workers. Each worker must have its own unique public URL and matching token. A Kaggle Quick Tunnel URL changes when the notebook restarts; update the corresponding JSON entry. Keep notebooks alive while jobs run.

### Custom API/adapter

- `CINEAI_CUSTOM_PROVIDER_URL` = public HTTPS base URL of a CineAI-v1-compatible adapter
- `CINEAI_CUSTOM_PROVIDER_TOKEN` = matching bearer token
- `CINEAI_PROVIDER_TIMEOUT` = optional seconds (default 7200)
- `CINEAI_PROVIDER_POLL_SECONDS` = optional seconds (default 4)

### CPU worker fleet diagnostics

`CINEAI_CPU_WORKERS_JSON` accepts a JSON array of `{name,url,token}` entries and `check_worker_fleet()` can health-check them. **The current Kaggle CPU Worker v3 is a CPU task/metadata worker, not an MP4 video renderer.** It can be listed and health-checked, but it is not automatically sent video-generation jobs by this hub. To use CPU notebooks for scene rendering, they must implement a defined scene-task contract and return renderable scene assets; to act as full render workers, they must implement the CineAI v1 video contract.

## NVIDIA API support

A vendor API is not automatically interchangeable just because it generates video. If its API matches the CineAI v1 contract, configure it as a custom provider. Otherwise add its request/auth/status/download adapter in `provider_hub.py` only. NVIDIA NIM product/version/endpoint details must be verified against the exact NIM deployment before enabling it.

## Important limits

- This build's UI currently enforces 3–10 second outputs. It does not become a 10-minute film renderer merely by adding workers.
- Ten Kaggle notebooks are not guaranteed to run concurrently; Kaggle controls session availability, GPU quotas, idle shutdown and network/tunnel lifetime. The hub can use up to ten registered workers when they are actually online.
- PostgreSQL remains the source of truth for the existing completed/failed render history. This hub does not store video blobs in PostgreSQL.
- Never put tokens in source files or public notebooks. Use private Railway variables and rotate any token already shared in chat.

## Validate

```bash
python -m compileall -q app.py cineai
python -m pytest -q
```

## Unified compute routing (updated)

`app.py` now calls one public entry point: `cineai.engines.provider_hub.render_selected()`.
All compute routing lives in `cineai/engines/provider_hub.py`. The first deployment
requires the updated `app.py` and this hub module; after that, worker/provider additions
are made through Railway variables or adapters in this one hub file.

### Railway CPU + remote CPU fleet

- Railway's own container CPU is the default for local CPU engines. This uses the
  CPU/RAM allocated to the Railway service; it is not a separate unlimited processor.
- Remote CPU offload is optional. Set `CINEAI_CPU_RENDER_MODE=auto` to try compatible
  remote workers and fall back to Railway CPU, or `remote` to require remote workers.
- `CINEAI_CPU_FALLBACK=true` allows Railway CPU fallback when remote workers fail.
- `CINEAI_CPU_WORKERS_JSON` is a JSON array with any number of workers (10 is fine),
  for example:

```json
[
  {"name":"kaggle-cpu-01","url":"https://worker-01.example","token":"SECRET_1","protocol":"cineai_v1"},
  {"name":"kaggle-cpu-02","url":"https://worker-02.example","token":"SECRET_2","protocol":"cineai_v1"}
]
```

The worker must implement the CineAI v1 contract: `GET /health`, `POST /v1/jobs`,
`GET /v1/jobs/{job_id}`, and `GET /v1/jobs/{job_id}/video`, returning a valid MP4.
The current Kaggle CPU Worker v3 health/metadata API does not implement that contract;
it will not be falsely treated as an MP4 renderer. It can be health-checked, but needs
an adapter/worker upgrade before it can receive full video render jobs.

### GPU fleet

`CINEAI_GPU_WORKERS_JSON` uses the same JSON array structure and CineAI v1 contract.
It can contain multiple Wan-compatible GPU workers. `CINEAI_GPU_WORKER_URL` and
`CINEAI_GPU_TOKEN` remain supported for one legacy worker.

### External APIs

`CINEAI_CUSTOM_PROVIDER_URL` and `CINEAI_CUSTOM_PROVIDER_TOKEN` work for services
that implement CineAI v1. NVIDIA NIM, Replicate, or other APIs with different routes,
request bodies, callback semantics, or output formats need a provider adapter in
`cineai/engines/provider_hub.py`; an API key alone cannot make incompatible APIs work.

### Railway variables

- `CINEAI_CPU_RENDER_MODE=railway` (safe default)
- `CINEAI_CPU_FALLBACK=true`
- `CINEAI_CPU_WORKERS_JSON=[...]` (optional)
- `CINEAI_GPU_WORKERS_JSON=[...]` (optional)
- Existing `DATABASE_URL` is unchanged. PostgreSQL remains the app's persistence layer.

Health checks only prove reachability. Actual rendering requires the full CineAI v1
job protocol and a compatible model/runtime on the worker.
