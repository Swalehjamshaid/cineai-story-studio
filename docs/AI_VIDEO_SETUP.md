# AI video generation setup

CineAI now has an optional **AI Video (Replicate)** production engine. It submits
one text-to-video generation request per screenplay scene, downloads each clip,
normalizes the clips to 1280x720 / 24 FPS, joins them, and adds the configured
narration track.

## Railway Variables

Set these in Railway → your service → Variables:

- `REPLICATE_API_TOKEN`: your Replicate API token.
- `REPLICATE_MODEL`: model owner/name, for example the exact text-to-video model slug shown by Replicate.
- `REPLICATE_INPUT_JSON`: optional JSON object matching that model's input schema.
- `REPLICATE_POLL_TIMEOUT`: optional per-scene timeout in seconds (default 900).

**Important:** Replicate models do not share one universal input schema. Check the
selected model's API page and set `REPLICATE_INPUT_JSON` to its exact input names.
Use these supported placeholders in string values:

- `{{prompt}}` — scene prompt, including the screenplay character bible.
- `{{duration}}` — requested scene duration in seconds.
- `{{aspect_ratio}}` — `16:9`.
- `{{seed}}` — generated integer seed.

Example only (use only if the selected model supports these exact fields):

```json
{
  "prompt": "{{prompt}}",
  "duration": "{{duration}}",
  "aspect_ratio": "{{aspect_ratio}}"
}
```

The default payload uses `prompt`, `duration`, and `aspect_ratio`. If your chosen
model uses fields such as `video_length`, `resolution`, `negative_prompt`, or
a version-specific schema, change the JSON template accordingly.

## Recommended workflow

1. Test with 2–3 scenes and the model's shortest supported clip duration.
2. Confirm the model accepts the input template and returns an MP4 URL.
3. Review character continuity. Text-to-video models may still change faces,
   clothing, or props between scenes; a persistent reference-image workflow is a
   later enhancement and requires a model that accepts image references.
4. Only increase scene count and duration after a successful short test.

## Costs and deployment

AI video generation is a paid external service and may take several minutes per
scene. Replicate usage is billed by the selected model/provider. Railway hosts
the Streamlit app, orchestration, PostgreSQL job records, and FFmpeg assembly;
video inference runs on the external provider, not on Railway CPU.

The existing Blender and illustrated engines remain available as alternatives.
