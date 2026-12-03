---
name: bodycam-render-qa
description: Render and quality-check Bodycam Studio timelines and deliverables.
---

# Bodycam Render Qa

From the project root run `tools/venv/Scripts/python.exe scripts/render.py <timeline.json> <output.mp4>`; add `--software` if NVENC is unavailable. The script expects `shots` with positive `duration`; footage shots have `start`, while graphic shots have `label` and `title`. It reads only `source/original.webm` for footage and creates intermediate segments under `renders/<output-stem>`.

Inspect the complete final export: picture, crop, transitions, sync, audio, captions, privacy masks and factual labels. Probe runtime, dimensions and streams; compare edit timing with the timeline and distinguish overlap from unique source coverage. Check masks in the rendered coordinate space and throughout motion. Record concrete findings and fixes; do not mark unchecked deliverables complete. Render locally only, never upload.
