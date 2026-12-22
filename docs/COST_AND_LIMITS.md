# Cost and capacity model

## Zero-additional-software-spend design

This build uses open-source Python packages and system tools. It does not require a paid video-generation API, a GPU provider, a second Railway worker service or a paid TTS API.

The existing Railway app and PostgreSQL still incur the account's normal Railway usage charges. Free-tier access to external services (including Groq, if used) can have limits and can change.

## Railway cost calculation

Use Railway's current usage dashboard and pricing page for the authoritative amount. Cost is driven by actual CPU-seconds, memory GB-seconds, volume usage and outbound data. The app cannot promise a zero bill or a fixed monthly bill.

Approximate resource formula:
- CPU charge = vCPU-seconds used × current per-vCPU-second rate.
- Memory charge = GB-seconds used × current per-GB-second rate.
- Network charge = billable outbound GB × current egress rate.
- Add PostgreSQL and any volume charges shown by Railway.

## Cost-control defaults

- One application service; no always-on worker.
- CPU render settings default to 1280×720, 24 fps and a maximum of 8 scenes.
- Render work is synchronous and temporary files are removed after each job.
- Keep output short until real Railway usage has been measured.
- Do not increase replicas, CPU or memory without checking usage and approving the cost.

## Capacity limitation

This is a procedural illustrated motion-comic renderer. It is not a diffusion text-to-video model, not photorealistic AI video generation, and not full skeletal character animation. CPU-only hosting is not a practical substitute for GPU video generation.
