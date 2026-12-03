---
name: bodycam-narration
description: Write and produce factual narration and graphics for a Bodycam Studio edit.
---

# Bodycam Narration

Read the case brief and approved edit structure. Write concise narration that attributes reported claims, identifies unknowns, and leaves space for original audio. Use on-screen cards for context, not unsupported conclusions. Check names, dates and source labels against evidence; avoid implying that a citation or arrest establishes guilt.

For local voice generation, run `tools/venv/Scripts/python.exe scripts/narrate.py <text-file> <output-wav> [--voice <name>]` from the project root. Listen to pronunciation, pacing and duration. `scripts/render.py` generates simple cards and source overlays from timeline JSON; verify text fits the intended aspect ratio and that each card is readable.
