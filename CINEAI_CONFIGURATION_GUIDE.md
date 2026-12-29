# CineAI central configuration guide

Most deployment defaults are centralized in `cineai/config.py` (`Settings`).
Change a default there for all environments, or set the matching environment
variable in Railway/Deepnote to override it without editing Python code.
Restart/redeploy the service after changing configuration.

## Confirmed progress defaults (requirements 31–35)

- `CINEAI_PROGRESS_REFRESH_SECONDS=1`
- `CINEAI_PROGRESS_ETA_MODE=dynamic`
- `CINEAI_PROGRESS_SHOW_ACTIVITY_LOG=true`
- `CINEAI_PROGRESS_SHOW_ERRORS=true`
- `CINEAI_PROGRESS_SHOW_RETRY_STATUS=true`
- `CINEAI_NOTIFICATIONS_WEBSITE=true`
- `CINEAI_NOTIFICATIONS_EMAIL=true`
- `CINEAI_WORKER_MAX_RETRIES=2`
- `CINEAI_WORKER_FALLBACK_ENABLED=true`
- `CINEAI_WORKER_JOBS_AT_ONCE=1` is intentionally fixed to one job at a time.

The settings provide the single source for desired refresh cadence and UI
features. The actual UI must poll persisted PostgreSQL progress and the worker
must write truthful stage/scene/elapsed/ETA/log/error/retry updates; a config
value alone does not create those runtime behaviors. Do not display 100% until
the final MP4 has been stored and verified.

## Common changes

| What to change | Setting / environment variable |
|---|---|
| Default video size | `CINEAI_WIDTH`, `CINEAI_HEIGHT` |
| Frame rate | `CINEAI_FPS` (default 24) |
| Max scenes | `CINEAI_MAX_SCENES` |
| Default duration | `CINEAI_DEFAULT_DURATION_SECONDS` |
| Max movie duration | `CINEAI_MAX_DURATION_SECONDS` (1800 = 30 min) |
| Available resolutions | `CINEAI_ALLOWED_RESOLUTIONS` |
| Aspect ratios | `CINEAI_ALLOWED_ASPECT_RATIOS` |
| Worker provider / URL | `CINEAI_WORKER_PROVIDER`, `CINEAI_WORKER_URL` |
| Worker secret | `CINEAI_WORKER_TOKEN` (set as secret; never commit) |
| Retry count / fallback | `CINEAI_WORKER_MAX_RETRIES`, `CINEAI_WORKER_FALLBACK_ENABLED` |
| Email transport | `CINEAI_SMTP_*`, `CINEAI_EMAIL_FROM` |
| Storage backend | `CINEAI_STORAGE_BACKEND` |
| Registration / approval | `CINEAI_PUBLIC_REGISTRATION`, `CINEAI_REQUIRE_ADMIN_APPROVAL` |

## Important implementation boundary

This archive is the supplied CineAI application with a centralized settings
layer added. It is **not a claim that every item in the 35-point product
specification is already implemented**. In particular, authentication/roles,
admin approval, complete email delivery, end-to-end progress polling, retry and
worker failover, and all resolution/duration combinations require application
and database integration plus deployment testing. The existing renderer and
worker integrations remain in place. Verify the configured worker's actual
capabilities before enabling a model/resolution/duration combination.

## Secrets

Set credentials only in Railway Variables / the worker's secret manager. Do not
paste tokens into source files, notebooks, README files, or Git commits. Rotate
any credential that has previously been exposed in a chat or repository.
