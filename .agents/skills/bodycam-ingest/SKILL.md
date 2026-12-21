---
name: bodycam-ingest
description: Ingest and transcribe source footage for a Bodycam Studio project.
---

# Bodycam Ingest

Follow [Bodycam adaptive routing](../../../docs/adaptive-routing.md) for stage assignments, reasoning effort and approval gates. Apply only the stages relevant to this task.

Work from the project root and read AGENTS.md first. Preserve the original; use only `source/original.webm` for incident footage. Record provenance, hash, duration, streams and dimensions with available local tools. Do not overwrite source media.

Run `tools/venv/Scripts/python.exe scripts/transcribe.py source/original.webm analysis/transcript.jsonl` when needed. It uses CPU faster-whisper and writes timestamped segments and word estimates; treat all output as a draft. Listen against the source, mark inaudible or uncertain words rather than guessing, and preserve original source timestamps. Note tool failures and unreviewed spans. Do not call a transcript verified until it has been checked.

## Audio preflight

Before committing to a case, run `tools/venv/Scripts/python.exe scripts/audio-audit.py <approved-local-source>`. The scan fails if the file has no audio stream and reports sustained low-level intervals. Listen to each proposed anchor scene and confirm the key dialogue is intelligible. Favor a source with usable audio in those scenes. Room tone can pass the level test, so review intelligibility separately. Audit the finished edit when a silence is reported and compare its timeline position with source time and explicit mutes.
## Intake record

When sourcing the next case, search YouTube for independent bodycam documentaries across jurisdictions published 7–90 days ago. Favor edits where bodycam footage carries the story. Use original agency clips as footage leads and news coverage to verify case details. Compare public views with same-format uploads of similar age, record uncertainties, then follow the triage and records-request steps in `docs/production-workflow.md`: verify the lead, favor an existing released agency copy, and record fees as **Unknown** until quoted. If needed, use the [full incident request template](../../../discovery/README.md#full-incident-request-template) under the applicable public-records law and request only a free estimate before any billable work; never send it without explicit authorization. Link the local intake to the candidate and request by Case ID, and keep private records and sensitive case details local rather than in the public/operational tracker.

Record the source origin and the basis and scope of reuse rights, restrictions and attribution requirements; flag unresolved rights questions. Public availability alone is not proof of permission. Log picture and audio privacy concerns, including bystanders, private identifiers and medical details, in local case review files. Document whether each concern needs review or redaction; do not treat an unreviewed concern as cleared. Keep sensitive case details out of reusable templates. See `docs/production-workflow.md`.

Prepare agency drafts and handle submission using the [agency request workflow](../../../docs/production-workflow.md#review-and-approve-agency-requests). Use verified incident identifiers in the draft and keep comparable-video references in research.
