# Run Studio locally

## Production records and comparison

The [Workflow Improvement Tracker](workflow-tracker.md) opens above the review queue. For new AI resolutions also provide --editor and --verifier with distinct names. The suggestion, correction time and verification evidence are required.

Open a cut and expand Production records. Save each section before switching cuts. Readiness and the five quality dimensions are reviewer-entered assessments. Record the owner and evidence in notes. A blank is unknown. Existing approvals, recorded schedules and holds remain authoritative. Rights are shared by project. Other records belong to the cut, revision and video hash. Data stays in analysis/human-review/production-records.sqlite.

Use Narration evidence to record a timed claim and jump to its edit time. Only enter a public URL when independently checked for public use. Publishing summary can append verified, named-reviewer links to an editable draft. Check and save the result. Never put a private record link in the public URL field.

For a replacement manifest set `previous` to the exact prior video path and supply separate `captions` and optional `narrationTranscript` (relative .txt or .md under an allowed media root). Previous comparison shows available duration, span changes and registered text fingerprints. A missing baseline stays unavailable. These comparisons cannot establish audiovisual correctness. Replay changes and former repairs. For verified AI fixes include `--suggestion`, `--correction-time` in current seconds and `--verification` with the reason in studio_resolve_ai.py. Check Play correction and reopen failures.

Publishing summary groups named Needs fix topics across cuts. For authorized performance reviews use the [example schema](../templates/review/performance-review.example.json) at analysis/human-review/performance-review.json. Compare seven-day views within the same platform and format. Timing suggestions need two distinct weekday/hour slots with at least two publications each. Check timezone, sample size and cohort before using any suggestion. Approved lessons remain advisory. No control here schedules or publishes.

Studio opens a private human review room for reviewed local export files. The room shows timestamped agent findings beside the cut, and saves human notes and decisions against the selected revision. Technical QA, private playback, privacy review, legal review and release approval remain in the [production playbook](long-form-production-playbook.md).

Wait for the user to choose **Approve cut** after full playback with sound in Studio. Apply this separately to each documentary and Short revision. Only then start the Thumbnail Designer and reviewed Gemini workflow. Return its generated options to the matching Studio gallery for selection. A new edit requires new approval. Artwork review and release approval remain separate.

[Gemini artwork](gemini-production.md) enters the exact-cut gallery automatically when a reviewed batch completes. Open **Thumbnails** to compare the generated options, enlarge one, save a local copy or select a preference. Older source frames stay available separately. Selection never publishes or schedules a post.

For a long video, choose a primary thumbnail and up to two alternatives for A/B testing. The primary appears in the packaging preview and counts toward future preference ranking. Alternatives stay with this revision for comparison. You can promote an alternative, remove it or clear the set. Shorts retain a single selection. Studio saves these decisions locally. Starting a platform experiment is a separate action.

## Register a cut and start Studio

Use Python 3.11 or later. Run these from the repository with its scripts and UI files. Use a private workspace with the case media under its own `deliverables/`, `source/` and `analysis/` folders. The current directory is the workspace when `--workspace` is omitted.

```powershell
python scripts/studio_server.py --workspace D:\private-studio ingest D:\private-studio\long-form.json
python scripts/studio_server.py --workspace D:\private-studio serve --port 8770
```

Open the printed `http://127.0.0.1:8770/human` URL. The server accepts requests on IPv4 loopback with the matching Host and Origin. Keep the case workspace private. The host streams registered playback files and supports seeking through byte-range requests. Selecting a reference can open its YouTube embed.

Create one private manifest per rendered cut. This example uses a fictional cut and a placeholder SHA-256. Calculate the export's hash with `(Get-FileHash -Algorithm SHA256 -LiteralPath 'D:\private-studio\deliverables\synthetic-v1.mp4').Hash.ToLowerInvariant()`.

```json
{
  "id": "2026-00000-long-form",
  "project": "Synthetic review case",
  "title": "Documentary",
  "revision": "v1",
  "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "video": "deliverables/synthetic-v1.mp4",
  "duration": 720,
  "spans": [
    {"start": 0, "end": 15, "camera": "Agency camera", "source": "source/2026-00000/camera-a.mp4", "offset": 28.5}
  ],
  "issues": [
    {"id": "context-1", "topic": "Context", "text": "Review the overlay at the transition.", "time": 14.5}
  ]
}
```

- `duration` and `time` are elapsed edit seconds. Keep spans ordered and disjoint. Each source span maps edit time to source elapsed time through its `offset` and optional `speed`, which defaults to 1. Gaps can represent material without a source mapping.
- Optional companions `previous`, `cover`, `description` and `captions` reference existing media under the workspace. `withheld` and `deferred` record case state. Optional `references` contains pairs of display label and 11-character YouTube video ID.
- Standard thumbnail galleries use `analysis/<case ID> - <description>/review/take-e/<run>/long-form/gallery/gallery.json` or the run's `shorts-gallery/gallery.json`. Use a cut ID of `<case ID>-long-form` or `<case ID>-short-<number>`. Studio matches the movie filename, SHA-256 and revision before listing the gallery options for that cut.
- Reingest an identical manifest to confirm it is already registered. For a new revision of an existing cut, use a new export path and revision with the same project and cut ID, then pass `--replace-sha256 <current-catalog-hash>`. Other cuts and existing feedback remain in place. Saved decisions stay attached to their original revision.

## Integrate the local review queue

In the production workflow, run catalog ingestion after the exact export passes technical QA. Once the reviewers' structured findings are available for that cut, run the queue import from the same private workspace. Pass the repository's absolute script path if the private workspace sits outside the repository.

```powershell
Push-Location D:\private-studio
python D:\Bodycam\scripts\studio_queue.py import D:\private-studio\findings.json
Pop-Location
```

Use the same cut ID, revision and video SHA-256 in the findings JSON. The importer verifies the export and appends the queue snapshot. Studio reads the private queue database when loading the catalog. Reload Studio after import to see the latest matching findings. Findings for previous revisions remain in history as superseded. Pause the workflow on a failed registration or queue import and use the error to correct the manifest, file location or findings before review.

Store the workspace's `analysis/human-review/catalog.json`, `feedback.sqlite` and `agent-queue.sqlite` with the private case data. Export feedback from Studio when the next review stage needs written decisions. Review the full rendition with sound when giving cut approval.

## Verify with synthetic data

```powershell
python -m unittest discover -s tests -p test_studio_server.py -v
```

The tests create temporary media stand-ins and exercise registration, local playback ranges, queue import, revision-bound feedback and history through the loopback server.

## Checking a revision and its release

Use Manual review to revisit deferred concerns and override coverage. Previous artwork shown for reference is read-only. Select eligible artwork on the current revision. Check title, assembled description, public links, hashtags, cover and proposed time for every destination in Publishing summary. Compare the observed post with the proposal using the [receipt procedure](../n8n/release-preparation/README.md). A local draft cannot establish a live schedule. Reopen the summary after importing an observation.

After a Studio change, test the gallery, publishing fields, saved approvals, timestamp jumps, focus mode and rollback history together. Check both a documentary and a Short. A missing panel or script error fails the check even if another panel still works.
