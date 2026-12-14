---
name: bodycam-narration
description: Write and produce factual narration and graphics for a Bodycam Studio edit.
---

# Bodycam Narration

Follow [Bodycam adaptive routing](../../../docs/adaptive-routing.md) for stage assignments, reasoning effort and approval gates. Apply only the stages relevant to this task.

Use docs/motion.md and templates/documentary-motion.json for consistent map, document, timestamp, lower-third, chapter, timeline and summary graphics. Use verified text, source attribution and cleared imagery. Check readability, highlight position and overlay collisions in motion.

Read the case brief and approved edit structure. Write concise narration that attributes reported claims, identifies unknowns, and leaves space for original audio. Use concise factual overlays on moving footage for context and consequential time gaps. Record narration over relevant moving footage, muting original audio only during the voiceover treatment and leaving meaningful exchanges audible. Check names, dates and source labels against evidence; avoid implying that a citation or arrest establishes guilt.

## Take E narration preset

Use the approved Take E voice for new English narration unless the case specifies a different voice. Take E uses Supertonic 3, built-in voice M3, English, speed 1.02 and 18 synthesis steps. Write for speech and use short paragraphs at natural transitions. Listen to the generated voice in context and check pronunciation, pacing and duration against the available footage. Verify overlay text fits the intended aspect ratio and remains readable over the moving shot.

Run from the project root with a UTF-8 script and a separate WAV destination.

```powershell
tools/supertonic-env/Scripts/python.exe scripts/narrate_take_e.py narration.txt narration-take-e.wav
```

The renderer uses the cached model offline and produces mono 44.1 kHz PCM audio using the audition's loudness filter of −17 LUFS, −2 dBTP and LRA 8. FFmpeg is discovered in the existing tools folder or through PATH. Supply `--ffmpeg` to choose a different executable.

For a new workstation, install the same package version in a dedicated Python 3.12 environment and populate the model cache once.

```powershell
py -3.12 -m venv tools/supertonic-env
tools/supertonic-env/Scripts/python.exe -m pip install supertonic==1.3.1
tools/supertonic-env/Scripts/python.exe -c "from supertonic import TTS; TTS(model='supertonic-3', intra_op_num_threads=4)"
```

To reuse an existing approved Kokoro voice, run `tools/venv/Scripts/python.exe scripts/narrate.py <text-file> <output-wav> [--voice <name>]`.

## Viewer notices

Both formats open on moving incident footage. Place the existing 12-second disclaimer at the documentary end as the sole slide. Shorts omit it. Use scene-specific warnings, privacy labels or factual qualifications as needed. Place a warning over suitable moving footage before the relevant material and put factual attribution or an unverified outcome next to the claim it qualifies. Keep public descriptions concise. Lead with the story, credit the agency, attribute reported claims and retain relevant outcome uncertainty. Keep case, report and request numbers and routine notes about playback speed, narration and thumbnail processing in private production records. Handle any required disclosures separately. For long-form videos, follow the summary with chapters and relevant hashtags. For Shorts, use a brief standalone story beat and relevant hashtags. Keep pinned comments separate. Verify notices against the actual edit during the legal-risk and fact checks.
