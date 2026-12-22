# Package validation report

Validation run for this ZIP build:

- `python -m compileall -q .` — passed.
- `python -m unittest discover -s tests -v` — 16 tests passed.
- `python -m pytest -q` — 26 tests passed.

These tests validate Python syntax, app/source contracts, story validation, audio adapter fallbacks, and ComfyUI adapter behavior under tests/mocks. They do **not** prove that a live GPU is available, Wan 2.1 weights are installed, a user-specific API workflow is compatible, or that the generated video matches the reference. A real 5-second GPU render remains an integration/visual acceptance test after configuring the GPU host and API workflow.
