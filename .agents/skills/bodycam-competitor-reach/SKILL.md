---
name: bodycam-competitor-reach
description: Compare public YouTube bodycam uploads during case triage and footage intake, then decide whether to pursue the case or what editorial angle to test.
---

# Bodycam competitor reach

Follow [Bodycam adaptive routing](../../../docs/adaptive-routing.md) for stage assignments, reasoning effort and approval gates. Apply only the stages relevant to this task.

Use this at candidate triage and again during initial footage intake. At triage, work from public video URLs, candidate topics and known incident identifiers. At intake, reuse the case ID and triage findings, refresh the comparables, and check the proposed angle against the original agency footage and case evidence.

## Run free research in parallel

Give available tools the same public topic or video IDs and comparison window. Start the independent checks together, then inspect every result. Share public research inputs only.

- **YouTube Scout:** Collect public upload dates, durations, views, views per day and comparable uploads.
- **vidIQ MCP:** Optionally look for channel outliers and related demand within the included free-plan credits. Label provider estimates. Skip calls that exceed the free allowance.
- **Direct YouTube review:** Find competing edits and inspect titles, thumbnails and opening patterns using public data.

Log each tool's source, observation date and status. If a tool is unavailable, record the missing evidence and continue with the other tools and direct YouTube checks. Count a public metric repeated by multiple tools once. Save public comparables using `templates/review/packaging-research.csv`.

## Review the uploads directly

Match uploads to the incident and case ID. Compare each upload with similar long-form videos from its own channel at a comparable age. Record when the comparison is thin or the upload ages differ. Separate short news clips from long-form bodycam edits when comparing performance.

Inspect the actual title and thumbnail. Compare runtimes, the opening and the time when the distinctive event becomes clear. Use observed timestamps or clearly identify chapter markers used as a proxy. Check when other coverage appeared. Describe each plausible explanation for low views as a hypothesis, with evidence and any competing explanation. Competitor impressions, click-through rate, traffic sources and retention remain unknown without authorized owner data. Low views alone support neither a pass nor a claim of untapped demand.

## Make a decision

- **Triage:** Record **Pursue**, **Hold** or **Pass**, with the best audience signal, a potentially overlooked angle, and the next action. Check for an existing agency release before drafting a request.
- **Intake:** Record **Proceed with a rough cut**, **Hold** or **Pass**. For a rough cut, state the title and thumbnail promise, the opening beat and its source timestamp, what our edit adds, and what the rough cut needs to demonstrate. Verify that our footage and audio can deliver the promise and that required context, privacy and rights checks are accounted for. If the source cannot support the angle, revise it or hold the edit.

## Analyze a local reference edit

For an authorized local reference, follow `docs/reference-analysis.md` and run `scripts/reference-analysis.py`. Review the first 30 seconds, narration timing and coverage, candidate shot lengths, camera switches, cards, captions, sound/music, replays, ending, transitions, framing, color and pacing. Record timestamped observations and uncertainty in the generated annotations. Automated scene changes are candidates only; distinguish reference-edit timestamps from original footage and case evidence. Keep the reference local and never upload it.

Use the generated timestamped contact sheets, sampled visual-change and color values, possible static/repeat frames, and audio-level cues to guide review. These are approximate signals, not semantic findings; verify against the reference and annotate what actually appears or sounds.
