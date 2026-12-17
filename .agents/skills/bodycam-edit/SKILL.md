---
name: bodycam-edit
description: Edit Bodycam Studio footage, audio and captions while preserving source context.
---

# Bodycam Edit

The Documentary Editor maintains the source map and treatment log. Use the [role briefs](../../../docs/production-team.md) and [Studio workflow](../../../docs/production-workflow.md#run-an-edit-with-studio) for assignments and handoffs.

Consult the [editing playbook](../../../docs/editing-playbook.md#start-here) before starting each new case and before each revision. After verified feedback or review, update the playbook with reusable lessons as work proceeds. Keep case-specific findings and untested experiments in the private case notes. Save changes locally and push to GitHub only when explicitly instructed.

Use [Take E](../bodycam-narration/SKILL.md) for new narration and the [thumbnail skill](../bodycam-thumbnail/SKILL.md) for Gemini web artwork and source-frame options, including text-free variants. Start a fresh saved Gemini chat for each case with a verified brief and reviewed frames showing the participants and their interaction when permitted. Keep the documentary and Shorts in that case chat.

Follow [Bodycam adaptive routing](../../../docs/adaptive-routing.md) for stage assignments, reasoning effort and approval gates. Apply only the stages relevant to this task.

Follow docs/review-room.md for storyboard approval, bounded scene rendering, timed notes, before/after comparisons and revision recovery. Use the approved motion profile from docs/motion.md. Minimize interruptions by carrying narration over moving footage. Review audio separately when narration replaces source sound.

Use the scene inventory and reviewed transcript to assemble an editable timeline; retain source start, duration and editorial placement for each shot. Use only `source/original.webm` for incident footage. Review cuts for continuity and context, and assess privacy before export.

Balance speech and original audio by listening through the edit, including transitions and quiet passages. Build captions from reviewed dialogue and narration, synchronize to the edited timeline, and mark unintelligible speech instead of inventing words. Check readability, safe areas, speaker changes and caption timing. The current renderer applies dynamic audio normalization but does not itself create captions; verify any separate caption deliverable against the finished render.

## Redaction review for every edit

Keep every approved source-audio protection in place. Before delivering any future edit, give the user a private local review table with one row for every intentional source-audio redaction, including dialogue removed by a cut. Use these columns: ID, original source in–out, edited in–out or cut point, reason, treatment, transcript of the affected interval, and decision. Record a shared cut point for excised material. Distinguish original silence and ordinary narration replacement from privacy redactions. Quote verified wording where available. Label automated transcript drafts and mark doubtful or inaudible words as [unclear]. Keep the review table out of viewer-facing files. Keep redactions in place pending the user's decision, and never restore text in captions independently of that decision.

For a short redaction, use a quiet 1 kHz sine bleep as the project default when an audible cue is wanted. For a longer mute, use one brief cue at the start and an [Audio redacted] label during the gap. Apply the cue only after the speech has been removed. Show the same label in available viewer-facing captions without the underlying words. This is a project convention. Guidance supports a visible or audible indicator without prescribing a tone frequency. [Body-worn video safeguarding guidance](https://assets.publishing.service.gov.uk/media/5bb769d1ed915d23a6b835c3/safeguarding-body-worn-video-data-01118o.pdf#page=40) [FFmpeg sine filter](https://ffmpeg.org/ffmpeg-filters.html#sine)

## Picture redaction

Maintain a private local visual redaction review table for each current edit. Give each applied mask, full blackout, or cut made for a visual privacy reason its own row with source in–out, edited in–out or cut point, sensitive item and screen location, reason, treatment, and verification and decision. Explicitly record zero verified visual privacy redactions when none are supported, and mark visual review pending rather than treating an absence of masks as clearance. Distinguish ordinary editorial cuts and audio-only redactions from visual redactions; do not infer a cut's purpose. Record proposed treatments separately from applied and verified ones. For a fixed region, use the renderer's `"masks": [[x, y, width, height]]` on the affected shot. The coordinates are output pixels after reframing. Split at the start and end of the affected frames if the mask only applies to part of a shot. Use a manually checked tracked or keyframed opaque mask for moving items, or split into short sections and position a fixed mask on each. The current renderer supports fixed rectangles only. Review existing and proposed full blackouts against the authorized source. Try a narrower tracked opaque mask or safe crop that restores meaningful action. Retain the privacy protection if safe coverage cannot be verified. Verify coverage frame-by-frame at edges, in motion and after portrait reframing. Separately check source audio, captions and any thumbnail drawn from the affected material. Preserve the original.

## Private candidate screening

Screen every edit for faces, license plates, sensitive text and identifying voices, including incidental background material, captions, graphics, and thumbnail frames. A detector can flag candidates only: a person must inspect the source and rendered result and decide the treatment. A missing detection is not clearance. Do not infer identity or age from appearance or voice; when a person may be a minor and age cannot be established, protect them pending review. Record candidate, applied and verified treatments separately in private local `templates/review/redactions.csv` and `templates/review/mutes.csv` copies. Include source and edited times, and cut points where applicable; keep sensitive transcripts private. Review every export and its metadata and thumbnail, and repeat review after changes that could affect privacy or context.

## Footage and viewer notices

Start every documentary and Short immediately on moving incident footage. The documentary ends with the existing disclaimer as its sole full-screen slide, using `{"card_image":"templates/disclaimer.png","duration":12}`. Import the same PNG directly in an NLE. Shorts omit the standard notice. Use concise factual overlays on moving footage for titles, transitions, elapsed time and any sourced court context. Make consequential time gaps clear. Place needed scene-specific advance warnings over suitable moving footage before the sensitive material and keep factual qualifications close to the relevant claims. Narrate over relevant moving footage and mute original audio only during the voiceover treatment. Choose spans clear of meaningful exchanges. Include source credits in the description. Privacy, rights, legal-risk and fact checks still apply.

For evaluating a candidate visual detector, follow the local reference comparison and timing procedure in `docs/redaction-benchmark.md`. Adoption remains conditional on reviewed results; the benchmark does not replace the privacy review above.

Before export, run `scripts/check-protected-audio.py <approved-mutes.csv> <documentary.json> <short-timeline.json> ...` across the documentary and every Short. Record required source spans separately from safety margins. Check finished audio, captions, and mute boundaries separately.
