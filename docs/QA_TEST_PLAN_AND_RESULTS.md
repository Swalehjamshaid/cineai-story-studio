# CineAI QA Test Plan and Results

Date: 22 December 2026
Target: CineAI Railway Fast 10-Minute package

## Test questionnaire / acceptance checklist

### A. Startup and configuration
1. Does the application compile without Python syntax errors?
2. Does the app start when required Python packages are installed?
3. Does it handle missing DATABASE_URL without crashing the entire UI?
4. Does it identify whether Blender, FFmpeg, ComfyUI and Replicate are configured?
5. Does an unconfigured engine show a setup warning rather than silently pretending to work?

### B. Story and screenplay
6. Can a short story prompt produce a valid screenplay?
7. Does screenplay validation reject missing required scene fields?
8. Does it reject a scene count that differs from the requested count?
9. Can fallback screenplay generation produce a long-form scene list?
10. Are character references and scene descriptions retained?

### C. Rendering and export
11. Can Fast Cinematic render a valid MP4 from multiple scenes?
12. Does output duration match the requested duration?
13. Does output use the requested dimensions and frame rate?
14. Does progress advance after each completed scene?
15. Does the renderer fail clearly if FFmpeg is missing?
16. Does the renderer reject a screenplay with no scenes?
17. Does final output pass a file-size and media-probe check?
18. Can the app offer the completed MP4 for download?

### D. Audio
19. Does narration use configured Kokoro when available?
20. Does it fall back to a configured Piper model?
21. Does it use eSpeak NG only as a final fallback?
22. Does the audio mux stage preserve the requested movie duration?
23. Is the selected language passed to narration generation?

### E. Optional engines
24. Does ComfyUI require a URL, workflow file and prompt node configuration?
25. Does Replicate require a token and model identifier?
26. Does Blender appear only when its executable is installed?
27. Do engine failures report actionable setup/runtime errors?

### F. Railway and long-running production
28. Does PostgreSQL job history save only when the DB is available?
29. Are media files stored persistently rather than relying only on a temporary directory?
30. Can a long render survive a Streamlit rerun, container restart or deployment restart?
31. Does a 10-minute render complete within the five-minute target on the actual Railway service?
32. Does a real Urdu narration render produce intelligible speech and correctly synchronized audio?

## Automated test results

- Python compileall: PASS.
- Pytest: 28 passed.
- 30-second Fast Cinematic integration render: PASS.
- 30-second MP4 probe: PASS; H.264, 640x360, 8 FPS, exactly 30.000 seconds.
- 10-minute Fast Cinematic CPU benchmark: PASS in the test container; H.264, 640x360, 12 FPS, exactly 600.000 seconds; 30 scene callbacks; output 9,158,249 bytes; measured wall time 12.95 seconds; peak RSS 99,544 KB.

## Important limitations / tests not completed

- The 10-minute benchmark was run in this test container, not on the user's Railway deployment. Railway CPU allocation and concurrent load differ. The five-minute target is therefore NOT certified for Railway until repeated there.
- The benchmark used empty narration fields. Full 10-minute speech synthesis and audio mux were not benchmarked.
- Streamlit is not installed in this isolated test runtime, so a browser-based UI session was not run.
- No Railway DATABASE_URL, Groq key, ComfyUI endpoint/workflow, Replicate token/model, or Kokoro/Piper service credentials were available. Live external service and database tests were not run.
- Blender executable is not installed in this isolated test runtime; Blender rendering was not exercised.
- Docker image build and live Railway deployment were not run.
- Current renderer creates illustrated still scenes with FFmpeg camera motion. It is not full character animation or AI-generated video footage.
- Current app writes the render into a temporary directory and holds the MP4 in Streamlit session memory for download. Durable media storage and restart-safe job resumption are not verified and should be implemented before treating long renders as production-resilient.

## Verdict

The Fast Cinematic rendering core passes local functional and 10-minute duration tests in this environment. The core is promising for the requested speed target, but end-to-end Railway readiness is not yet certified. Complete the outstanding Railway, audio, persistence, UI and external-engine tests before claiming production readiness.
