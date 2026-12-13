---
name: bodycam-narration
description: Write and produce factual narration and graphics for a Bodycam Studio edit.
---

# Bodycam Narration

Follow [Bodycam adaptive routing](../../../docs/adaptive-routing.md) for stage assignments, reasoning effort and approval gates. Apply only the stages relevant to this task.

Use docs/motion.md and templates/documentary-motion.json for consistent map, document, timestamp, lower-third, chapter, timeline and summary graphics. Use verified text, source attribution and cleared imagery. Check readability, highlight position and overlay collisions in motion.

Read the case brief and approved edit structure. Write concise narration that attributes reported claims, identifies unknowns, and leaves space for original audio. Use on-screen cards for context, not unsupported conclusions. Check names, dates and source labels against evidence; avoid implying that a citation or arrest establishes guilt.

For local voice generation, run `tools/venv/Scripts/python.exe scripts/narrate.py <text-file> <output-wav> [--voice <name>]` from the project root. Listen to pronunciation, pacing and duration. `scripts/render.py` generates simple cards and source overlays from timeline JSON; verify text fits the intended aspect ratio and that each card is readable.

## Viewer notices

Reuse the standard opening PNG via the Bodycam Edit skill for documentaries. Shorts open on a suitable moving bodycam moment without the standard 12-second notice. Use scene-specific warnings, privacy labels or factual qualifications as needed. Place a warning before the relevant material and put factual attribution or an unverified outcome next to the claim it qualifies. Keep public descriptions concise. Lead with the story, credit the agency, attribute reported claims and retain relevant outcome uncertainty. Keep case, report and request numbers and routine notes about playback speed, narration and thumbnail processing in private production records. Handle any required disclosures separately. For long-form videos, follow the summary with chapters and relevant hashtags. For Shorts, use a brief standalone story beat and relevant hashtags. Keep pinned comments separate. Verify notices against the actual edit during the legal-risk and fact checks.
