---
name: bodycam-narration
description: Write and produce factual narration and graphics for a Bodycam Studio edit.
---

# Bodycam Narration

Read the case brief and approved edit structure. Write concise narration that attributes reported claims, identifies unknowns, and leaves space for original audio. Use on-screen cards for context, not unsupported conclusions. Check names, dates and source labels against evidence; avoid implying that a citation or arrest establishes guilt.

For local voice generation, run `tools/venv/Scripts/python.exe scripts/narrate.py <text-file> <output-wav> [--voice <name>]` from the project root. Listen to pronunciation, pacing and duration. `scripts/render.py` generates simple cards and source overlays from timeline JSON; verify text fits the intended aspect ratio and that each card is readable.

## Viewer notices

Reuse the standard opening PNG via the Bodycam Edit skill for documentaries. Shorts open on a suitable moving bodycam moment without the standard 12-second notice. Use scene-specific warnings, privacy labels or factual qualifications as needed. Place a warning before the relevant material and put factual attribution or an unverified outcome next to the claim it qualifies. Include credits and case references in the description. Verify notices against the actual edit during the legal-risk and fact checks.
