---
name: bodycam-render-qa
description: Render and quality-check Bodycam Studio timelines and deliverables.
---

# Bodycam Render Qa

The Technical reviewer checks exact exports before private playback. Use the [role briefs](../../../docs/production-team.md) and [Studio workflow](../../../docs/production-workflow.md#run-an-edit-with-studio) for assignments and handoffs.

Follow [Bodycam adaptive routing](../../../docs/adaptive-routing.md) for stage assignments, reasoning effort and approval gates. Apply only the stages relevant to this task.

Follow docs/review-room.md to archive each cut and record independent scene findings. Compare changed frames at their respective edited times, verify joins and unchanged material, and reopen affected checks on restoration. Resolve notes only against the verified later cut. Keep final release checks separate.

From the project root run `tools/venv/Scripts/python.exe scripts/render.py <timeline.json> <output.mp4>`; add `--software` if NVENC is unavailable. The script expects `shots` with positive `duration`; footage shots have `start`, and the documentary’s final disclaimer shot uses `card_image`. It reads only `source/original.webm` for footage and creates intermediate segments under `renders/<output-stem>`.

Inspect the complete private first-pass export and each revised export: picture, crop, transitions, sync, audio, captions, privacy masks and factual labels. Probe runtime, dimensions and streams; compare edit timing with the timeline and distinguish overlap from unique source coverage. Confirm every cut opens immediately on moving incident footage and the only documentary slide is the existing 12-second disclaimer at the end. Verify that Shorts omit the standard notice and that the privacy treatments in all formats remain safe in motion. Review advance warnings, elapsed-time overlays and chronology. Check the narration against the picture and listen through voiceover boundaries for intact exchanges and prompt source audio return. Check masks in the rendered coordinate space and throughout motion. After retiming, regenerate and verify source-to-edit mapping, caption and chapter times, narration and overlay cues, and redaction boundaries. Record concrete findings and fixes. Queue human decisions against the exact cut and revision at first-pass handoff and record release clearance only after required reviews. Render locally only, never upload.

## Release review sequence

Use the [YouTube verification workflow](../bodycam-youtube-verification/SKILL.md) to compare written reporting, competitor playback and each edited revision. Record article findings and playback limitations separately, and resolve discrepancies against primary evidence.

After the independent primary-evidence assessment, complete the YouTube story comparison required by [the fact-check template](../../../templates/review/fact-checker.md) for each exact long-form and Shorts revision. Log coverage watched for each verified incident match, access limits and the separate YouTube, source and edit times. Resolve material discrepancies against primary evidence and record unresolved holds. Complete this step and clear material holds before the separate editorial review. Repeat the comparison on each revised cut and record the recheck.

After technical render QA, conduct a separate legal-risk AI review using `templates/review/legal-risk-reviewer.md`, then a clean-context independent fact check using `templates/review/fact-checker.md`. The legal-risk reviewer must identify the applicable jurisdiction and consult current primary sources, distinguish disclosure obligations from publication risks, and hold material unresolved issues for qualified counsel. AI review is not legal advice or a substitute for counsel. The independent checker must examine each final export and its captions, graphics, metadata and thumbnail against source evidence without relying on the prior review's conclusions. Record findings in the exact four-column format specified by the template. Review every export, not only a representative version. After any change, repeat affected technical, privacy, legal-risk and independent fact checks on the changed deliverables before delivery; preserve review records locally.

Pass a project-specific `--corrections` JSON map and `--narration-alignment` file to `scripts/subtitles.py` when available. Key corrections by source transcript segment start to two decimal places. A new case starts without prior-case corrections or alignment. For the renderer, set a shot's `label` or the timeline's `footage_label` when a camera identifier is helpful. Keep source offsets in the private cut list by default.
