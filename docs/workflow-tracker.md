# Workflow Improvement Tracker

Open **Workflow Improvement Tracker** above the queue. The current cut is selected. The video selector switches assessment records without moving the player. To link to a specific cut, use the local Studio address followed by `/#cut=CASE-long-form&workflow=1`. The dialog starts on Still pending, including blockers. Search by number, task, owner or finding. Open a row to compare the prior practice, current instruction, local evidence and review history.

## Read the counts

The [81 standards](production-changes.md) include 35 established workflow capabilities and the original 46 review targets. Implemented describes a capability, never an approval of a particular video. Verified describes an evidence-backed tracker entry. Pending and Blocked are outstanding. Does not apply requires a reason when selected manually. Standalone Short context and vertical framing are excluded by default on documentaries. The original 46 filter keeps the original list even after decisions change.

The coordinator records the case worker in #1. Read it before assigning revisions. It persists across the project. Other entries are scoped to cut ID, revision and video hash. Artwork-dependent reviews (#34, #58, #59 and #62) also follow the gallery signature. Rerun the audit after gallery, draft, evidence or analytics changes. Do not rely on an older snapshot of a mutable input. Save one review at a time. A changed record requires a reload before overwriting. A reviewer can reopen a decision with Pending and a reason. New blockers remain visible over previous decisions.

The assigned worker cannot sign their own independent playback or fix checks. Watch with sound before reading existing suggestions. Log the first pass in #3 and the listening device, coverage and interruptions in #21. Both must be verified for the handoffs in #2 and #4. These are named attestations, not identity authentication or proof of playback. The tracker cannot grant any Studio approval, privacy override or permission to publish.

## Run local checks

Run from the workspace root using the registered case prefix and an installed FFmpeg. Keep reports, records, media, reference files and preview images private.

```powershell
python scripts/workflow_media.py CASE
python scripts/workflow_audience.py --case CASE --ffmpeg PATH_TO_FFMPEG
python scripts/workflow_evidence_import.py PRIVATE_BUNDLE.json
python scripts/workflow_evidence_import.py PRIVATE_BUNDLE.json --write
```

- **Media** checks current bytes, decodes the export and its registered predecessor, probes referenced source audio and merges coverage per source. Cross-camera overlap requires an event map. The scanner flags intervals at or below −50 dB lasting at least 0.8 seconds. Inspect in context. The comparison uses one downscaled frame per second and one-second audio fingerprints. Insertions can shift every following sample. Changes within a second may be missed. Use #10–13 for transitions, dialogue and ending candidates, #16–18 for WAV timing and long spans, and #77–78 to replay changed ranges and recheck prior fixes. Use --supplement only to refresh timing and story data on matching existing reports.
- **Audience** reads the gallery and creates local crop samples from existing artwork. It never generates new artwork. Check hook and payoff, adjacent caption candidates, final cues, speaker accuracy, CTA and framing in playback. Optionally supply --review-input with a private JSON object indexed by cut ID. Each entry binds revision and sha256 to hookSeconds, payoff, handoff, cta and the independent payoffReviewed decision. A measured duration alone cannot establish editorial quality. Check platform fields, then read each draft. Historical timing and retention require an authorized performance export.
- **Evidence** uses the schema in the importer help. Include timed claims, attribution, individual outcomes, privacy intervals and rights records. Unknown details remain pending. Validate first. Writing preserves the private ledger and fills missing Studio records without replacing existing entries. Review citations, source restrictions, legal uncertainties and mail delivery evidence separately.
- **Coordination** records first-watch and issue-specific evidence. For new AI resolutions run studio_resolve_ai.py with cut, revision, SHA-256, issue and reason plus --editor, --verifier, --suggestion, --verification and --correction-time in seconds. Separate new requests and preserve prior records. Review recurring defects in #81 using category, stage, cause, owner, repair and frequency.

Private tracker events live in analysis/human-review/workflow-tracker.sqlite. The four optional workflow-media, workflow-audience, workflow-evidence and workflow-coordination folders hold CUT_ID.json reports containing cut, revision, sha256 and findings keyed by standard number. Each finding has summary, evidence and status. A matching finding informs a reviewer. It does not automatically close work. Never commit these local inputs or outputs.

Search for a recommendation such as R19 or an original standard number using the [crosswalk](standards-crosswalk.md). Use **Requires your decision** for open items with an explicit decision request and **Production team work** for the remainder. Record the question only when worker investigation is exhausted. Count distinct standards separately from per-cut checks. Preserve stale evidence and distinguish historic overrides from current verification.
