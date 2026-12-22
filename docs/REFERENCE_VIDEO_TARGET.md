# Reference-video target and honest acceptance criteria

The supplied reference file inspected for this package is 14.6 seconds, 1280x720, 30 FPS, H.264 video with no audio stream. It is the visual target, not a claim that this package has already reproduced it.

For a first generation acceptance test, use one 5-second scene and assess:

- visibly continuous generated motion (not a still image with pan/zoom);
- human-like anatomy and stable faces/clothing across the clip;
- coherent physical action and contact, with no obvious temporal flicker;
- plausible lighting, shadows, depth, and environment;
- camera movement that supports the action rather than obscuring it;
- no captions, logos, watermarks, or unintended text;
- a playable MP4 with the expected duration and frame rate.

Suggested prompt direction: "Photorealistic live-action historical action film, two adult warriors in detailed period-appropriate clothing perform a carefully choreographed sword exchange in a sunlit stone courtyard, background extras remain naturally active, realistic weight transfer and footwork, cinematic tracking camera, natural daylight, physically plausible motion, detailed faces and fabric, continuous action, grounded film cinematography."

Suggested negative direction: "cartoon, anime, illustration, game render, plastic skin, frozen pose, slideshow, still frame, jitter, flicker, morphing faces, changing costumes, duplicated people, extra limbs, broken hands, floating weapons, impossible contact, text, subtitles, logo, watermark."

Quality is determined by the selected model checkpoint, workflow, prompts, reference conditioning, GPU memory, and human review—not by Python code alone. No output quality or render time is guaranteed.
