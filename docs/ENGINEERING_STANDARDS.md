# CineAI engineering standards and current conformance

This document records the engineering baseline used by this repository. It is not a claim of certification or a completed external audit.

## Security — OWASP

Design references: OWASP ASVS 4.0.3 and OWASP Top 10.

Implemented in this starter:
- Secrets are read from environment variables; no secret is stored in source.
- SQL statements use SQLAlchemy parameter binding.
- The renderer validates scene count, duration and field lengths.
- The Docker image runs as a non-root user.
- The app does not expose a public render-worker endpoint.
- Streamlit's XSRF protection is enabled in `.streamlit/config.toml`.

Not yet implemented and required before public multi-user launch:
- Authentication, MFA options, password reset and session lifecycle.
- Project-level authorization and tenant isolation.
- Rate limiting and abuse controls for screenplay generation and rendering.
- Security headers and a formal threat model.
- Dependency vulnerability scanning, SBOM generation and penetration testing.
- Audit trail for administrative and account events.

## Accessibility — WCAG 2.2 AA target

The UI uses semantic Streamlit controls, labels, keyboard-operable buttons and a high-contrast dark theme. Streamlit's generated DOM and custom CSS must still be audited with automated and manual accessibility tools before claiming WCAG 2.2 AA conformance. Add captions/transcripts and keyboard/screen-reader tests for future media workflows.

## Privacy and data governance

- Store only render metadata in PostgreSQL; do not store video binaries in database rows.
- Keep API credentials in Railway Variables.
- Publish a privacy notice, retention schedule, deletion workflow, lawful-basis assessment and subprocessors list before accepting public users.
- Do not send personal or sensitive user data to the screenplay provider unless the user has been informed and the use is appropriate.
- Groq requests leave the Railway environment; local rendering does not.

## Reliability and operations

- Health of the web app is provided by Streamlit; do not configure `/health` unless an endpoint is added.
- Rendering is synchronous and runs in the web process. Keep scene count and duration capped.
- Add durable job queue, progress polling, cancellation and persistent artifact storage before scaling to concurrent public users.
- Back up PostgreSQL and test restore procedures.
- Monitor Railway CPU, memory, network egress, database connections and failed renders.
- Use staged deployments and rollback to the previous known-good image.

## Internationalization

The UI has an initial language selector and narration language mapping. This is not full localization. Before launch, externalize all UI strings, implement locale-aware dates/numbers, RTL layout for Arabic/Urdu, translation review and subtitles/captions. Voice-model availability and quality vary by language.

## Media and intellectual property

Use only original, user-provided or appropriately licensed artwork, fonts, audio and voice models. Record asset source and licence metadata. The current renderer creates procedural artwork and does not use stock content.

## Release gates

Do not describe CineAI as production-ready for unrestricted public SaaS use until authentication, authorization, privacy, accessibility, abuse prevention, observability, backup/restore, concurrency testing and external security review are complete.
