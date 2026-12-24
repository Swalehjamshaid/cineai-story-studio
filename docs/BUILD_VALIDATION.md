# Build validation

Validation performed in the packaging environment:

- Python `compileall`: passed.
- Unit tests: 16 passed.
- Fast-renderer smoke test: generated a 5-second MP4 at 320x180, 8 FPS with narration fallback in the packaging environment.
- ZIP integrity: checked after packaging.

These checks do not certify Railway deployment, the user's PostgreSQL connection, Railway resource capacity, or a 10-minute rendering time. The smoke test was a low-resolution local test, not a Railway production benchmark.
