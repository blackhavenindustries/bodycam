# Stage 4.5 — Frame-by-frame privacy review

Run after Stage 4 technical checks and before formal Stage 5 legal-risk review. Apply to the documentary, every Short, and each cover, thumbnail and test variant in the review package. Keep private previews available for timestamped feedback. Only an explicit Studio override can substitute for independent passes. Unresolved findings and prior records stay visible.

```mermaid
flowchart TD
  A[Stage 4 · technical QA] --> B[Freeze asset list and hashes]
  B --> O{Explicit current cut override?}
  O -->|Yes| V[Check decision and exact covered files]
  V -->|Valid| J
  V -->|Invalid| C
  O -->|No| C[Pass 1 · inspect all frames and artwork]
  C --> D{Complete and clean?}
  D -->|Yes| E[Pass 2 · independent reviewer repeats full inspection]
  E --> F{Both clean on identical assets?}
  D -->|No| G[Log gaps and investigate]
  F -->|No| G
  G --> H[Correct protection and rerender affected assets]
  H --> B
  F -->|Yes| I[Validate coverage, evidence and file identities]
  I -->|Missing or stale| G
  I -->|Verified| J[Stage 5 · legal-risk review]
```

## Studio playback and optional override

The default is two independent clean passes. In Studio, **Approve cut** confirms the reviewer watched the entire current cut at normal speed with sound. Individual issue decisions, older approvals without a playback confirmation and thumbnail choices do not qualify. The latest cut decision is authoritative. The live Studio record supersedes earlier playback CSV snapshots. No separate spreadsheet sign-off is needed.

Select **Override Stage 4.5 for this cut** in the approval dialog to accept responsibility for privacy review of the named video, companion cover and displayed gallery inventory. The option starts unchecked. Confirm with **Approve and override 4.5**. This authorizes the Stage 5 handoff without claiming independent passes. It does not resolve findings, authorize publication, clear rights or waive other review stages. Withheld cuts cannot be approved. Shared artwork must satisfy every included owner. Private extras outside a scoped handoff remain unapproved.

Approving again without the option removes the override. Returning or skipping the cut withdraws the approval. A different draft, video, revision or artwork invalidates the binding. Rerun the gate before relying on a saved handoff and discard obsolete reports. Keep the original records, including failed or partial passes. The local audit records the cut ID, timestamp, note ID, revision, video hash and draft fingerprint. Studio records a local reviewer decision without authenticating a person's identity.

New private drafts created by prepare-review.py register matching Studio cuts. For an existing draft run `tools/venv/Scripts/python.exe scripts/studio_decisions.py path/to/draft.json --register` from the project root and reload Studio. Omit `--register` to inspect current confirmations and overrides. Keep the draft unchanged. Run the gate command below with repeatable `--cut-id` arguments to evaluate only the selected cuts and bound images. Use the same selection in prepare-review.py for the checked handoff. Without a selection every manifest asset must qualify. A scoped result does not clear other assets.

## Freeze the review set

Use `--documentary` for a documentary, `--shorts` for one or more Shorts, or both for a combined package. Include a matching SRT for every supplied export. The manifest freezes incident footage from `source/original.webm`.

Sol inventories every MP4, actual gallery image, companion cover and alternate treatment. Compare the list against Studio and the case folder. Check the selected cover and the delivered companion byte for byte. Identify missing assets, mismatched choices and withheld material explicitly. Preserve all original decisions. Never drop a failed asset to obtain a pass. Use the [production manifest](production-workflow.md#reviewer-handoff) and store evidence outside viewer-facing files.

The manifest builder automatically adds the cover and gallery for each matching Studio video. For offline exports, pass `--artwork-inventory analysis/artwork.json`. Use one entry per video and project-relative paths. Include every variant. Check the inventory against the actual case folder, since the tool cannot discover an omitted offline variant by itself.

```json
{
  "deliverables/case/Long-form/cut.mp4": {
    "cover": "deliverables/case/Long-form/cover.jpg",
    "gallery": ["analysis/case/01.jpg", "analysis/case/02.jpg"]
  },
  "deliverables/case/Shorts/short.mp4": {
    "cover": "deliverables/case/Shorts/cover.jpg",
    "gallery": ["analysis/case/short-01.jpg"]
  }
}
```

Create a new draft after each restoration, even for identical bytes. Each draft gets a unique review ID. Never reuse an old draft for restored footage. Place the checked manifest beside its draft. A cut without a cover or gallery can still have a private draft but stays pending for formal review.

## Perform each pass

1. A Terra high reviewer independent of the editor inspects **every decoded frame of the exact export at native resolution**. Start at frame 0 and end at the decoded count minus one. Use presentation timestamps for variable frame rates. Check the full image, using full-resolution tiles if needed. Inspect the corresponding authorized source ranges and lead-ins through exits. Keep camera source time separate from edit time. Count every repeated use, including previews, replays, speed changes, crops and alternate cameras.
2. Locate faces, plates, reflections, screens, badges, identifying text and sensitive care details. Compare candidate regions with the intended protection and the **visible result** in each frame. Track individual people through doorways, mirrors, occlusion, fast pans, camera changes and re-entry. Inspect all four edges of each mask. An overlapping rectangle can still leave eyes, lettering or a profile exposed. Identify collateral coverage of important evidence too.
3. Use locally [benchmarked detectors](redaction-benchmark.md) where available. Record detector version, settings, unsupported categories, candidate boxes and misses. Independently inspect regions without detections. When tools are unavailable, perform the full manual review or leave it pending. Never infer identity or presume every visible person requires masking. Record the reason and decision for any intentionally visible person. Escalate uncertainty or possible minors to a human reviewer.
4. Review every full-size artwork file on its own, then at phone size. Check faces in the background, edges, glass and reflections even if the matching video frame passed. Compare artwork with the source frame, current edit and selection. A still has one frame, index 0. Check any alternate treatment separately.
5. Play each complete export at normal speed with sound to check drift, transitions, sensitive speech and surrounding context. Inspect identifiers on either side of every audio protection. Log any interruptions, skipped ranges or unavailable audio. Contact sheets, sampled playback and frame hashes help locate issues. They cannot prove visual coverage or listening.

## Document and repeat

Use a case-local copy of [the pass record](../templates/review/privacy-pass.json). Copy the manifest revision, asset IDs and hashes exactly. Append a record for each attempt in chronological order. For each pass, attach a separate private evidence file with reviewer identity, method, source and edit ranges, native dimensions, decoded count, inclusive frame ranges, candidate disposition, missed detections, tracking and edge checks, playback and audio coverage, and limitations. Explain any inapplicable checks. Use [the findings log](../templates/review/redactions.csv) for each defect with affected frames, evidence and proposed correction. Put unresolved items in the [human queue](../templates/review/first-pass-review.csv).

**Each asset outside a valid Studio override requires two consecutive clean passes.** Pass two uses a different Terra high reviewer in a fresh context. Supply the same media, treatment plan, primary evidence and objective checks. Withhold the first reviewer's findings until the second reviewer has recorded an independent result. Both must perform the entire inspection. A spot check of previously failed frames cannot serve as pass two.

If a frame is missed, the reviewers disagree, or any material issue remains, record a failed or incomplete attempt and keep the hold. Sol corrects confirmed defects, rerenders affected files and checks all related uses. For a coverage gap, complete the missing inspection without changing sound media unnecessarily. Restart the affected asset at pass one after a failure or file change. Preserve prior records. A restored file also needs fresh review. Carry forward evidence only after reconciling unchanged file identities, contexts and variants. Never count two reports derived from one inspection.

## Validate the handoff

The template contains one blank entry. Repeat it per asset and attempt. Use a timestamp with a time zone for `reviewed_at`, `clean` or `failed` for `status`, and `fresh_context: true` for the independent second pass. Record `clear` only for verified checks. Only tracking and alternate/replay checks may use `not_applicable`, with reasons in the evidence. For a clean pass, `open_findings` must be empty. Each reviewer's `evidence_path` points to a different UTF-8 note relative to the records file. Missing coverage stays pending.

From the project root, substitute the current case paths.

```powershell
tools/venv/Scripts/python.exe scripts/privacy_gate.py --manifest analysis/review-manifest-r1.json --records analysis/privacy-r1.json
```

The validator checks the submitted records and file identities. It cannot establish what the reviewers actually saw, detect every missed face, verify reviewer independence by itself or grant release approval. Sol reconciles the review set, checks the evidence and records the outcome in the consolidated report. Repeat the manifest command with the same inputs, a new output filename and `--privacy-draft analysis/review-manifest-r1.json --privacy-records analysis/privacy-r1.json` for formal handoff. A failed check keeps the package private. Stage 5–7 advisory work may continue with explicit holds. Retain all human approval requirements.
