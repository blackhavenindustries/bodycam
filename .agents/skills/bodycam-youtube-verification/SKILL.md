---
name: bodycam-youtube-verification
description: Independently compare Bodycam exports and packaging with verified same-incident YouTube coverage using authorized private local analysis.
---

# Bodycam YouTube verification

Use this workflow in the independent [fact check](../../../templates/review/fact-checker.md) after recording the primary-evidence assessment and before editorial review. Apply the [review assignments](../../../docs/adaptive-routing.md) and keep all work private and local.

1. Search YouTube using the agency, jurisdiction, incident date, case or report number, and distinctive events. Verify each incident match against the authorized original or official records. Start with the leading match and seek independent accounts. Identify reposts or edits drawn from the same material. Record searches, date, URLs, match evidence, and availability in a case-local copy of [story-comparison.csv](../../../templates/review/story-comparison.csv).
2. Watch the relevant coverage and record the actual intervals reviewed. Use a supplied authorized file when available. For a download, document the permission basis and permitted platform access before running the yt-dlp helper. Public playback alone does not grant download permission. If playback or downloading is restricted, record the gap and use permitted playback or request an authorized copy. Never download to bypass playback restrictions. Never use cookies, credentials or access evasion to acquire a reference.

   Run one of these commands from the project root. Use a fresh directory under `analysis/<case>/` for each reference. The helper saves the media path, provenance JSON, timestamped frames sampled every 10 seconds and a mono WAV when audio is available.

   ```powershell
   python scripts/prepare-youtube-reference.py <watch-url> <new-private-directory> --local <authorized-file> --permission <basis>
   python scripts/prepare-youtube-reference.py <watch-url> <new-private-directory> --download --permission <basis>
   ```

3. Review the prepared frames and audio. If `scripts/reference-analysis.py` is available in your checkout, it can generate additional local frame sheets and audio leads. When available, run the local English transcription tool with an installed model to generate draft segment and word timestamps. Inspect full playback across each relevant interval, including context around the cut points, then listen and confirm quotations and timestamps. Record uncertain speech as `[unclear]` and log missing streams, language limitations or unreviewed intervals. Titles, thumbnails, descriptions, sampled frames and machine transcripts can guide playback.

   ```powershell
   tools/venv/Scripts/python.exe scripts/transcribe.py <local-reference-video> <private-transcript.jsonl>
   ```

4. Compare each exact long-form and Shorts export and its captions, graphics, title, description, thumbnail and other reviewed metadata. Check chronology, context-changing omissions, quotations, depictions, unsupported claims and outcomes. Record the revision and manifest, the YouTube playback range, authorized original-footage range and edited export range or untimed packaging asset in their respective CSV fields. Record coverage gaps and any uncertain alignment. YouTube coverage serves as a comparison and research lead. Resolve differences using the authorized original and reliable primary records. Document the supporting range or record location and disposition. Log each unresolved material issue with an owner and next action.
5. Summarize verified coverage, discrepancies, access gaps, holds and dispositions in the private consolidated report. Repeat the comparison for each revised export against its current packaging before editorial review, and record the recheck. Keep downloaded media, stills, audio and transcripts in the private reference area. Render incident footage only from the case's authorized production original. Never upload reference media or review artifacts.
