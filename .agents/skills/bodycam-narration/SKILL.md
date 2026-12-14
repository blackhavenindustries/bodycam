---
name: bodycam-narration
description: Write and produce factual narration and graphics for a Bodycam Studio edit.
---

# Bodycam Narration

Follow [Bodycam adaptive routing](../../../docs/adaptive-routing.md) for stage assignments, reasoning effort and approval gates. Apply only the stages relevant to this task.

Use docs/motion.md and templates/documentary-motion.json for consistent map, document, timestamp, lower-third, chapter, timeline and summary graphics. Use verified text, source attribution and cleared imagery. Check readability, highlight position and overlay collisions in motion.

Read the case brief and approved edit structure. Write concise narration that attributes reported claims, identifies unknowns, and leaves space for original audio. Use concise factual overlays on moving footage for context and consequential time gaps. Record narration over relevant moving footage, muting original audio only during the voiceover treatment and leaving meaningful exchanges audible. Check names, dates and source labels against evidence; avoid implying that a citation or arrest establishes guilt.

For local voice generation, run `tools/venv/Scripts/python.exe scripts/narrate.py <text-file> <output-wav> [--voice <name>]` from the project root. Listen to pronunciation, pacing and duration. Verify overlay text fits the intended aspect ratio and remains readable over the moving shot.

## Viewer notices

Both formats open on moving incident footage. Place the existing 12-second disclaimer at the documentary end as the sole slide. Shorts omit it. Use scene-specific warnings, privacy labels or factual qualifications as needed. Place a warning over suitable moving footage before the relevant material and put factual attribution or an unverified outcome next to the claim it qualifies. Keep public descriptions concise. Lead with the story, credit the agency, attribute reported claims and retain relevant outcome uncertainty. Keep case, report and request numbers and routine notes about playback speed, narration and thumbnail processing in private production records. Handle any required disclosures separately. For long-form videos, follow the summary with chapters and relevant hashtags. For Shorts, use a brief standalone story beat and relevant hashtags. Keep pinned comments separate. Verify notices against the actual edit during the legal-risk and fact checks.
