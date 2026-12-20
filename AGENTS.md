# Bodycam Studio

For editing, follow the [production workflow](docs/production-workflow.md#run-an-edit-with-studio). Assign [personas](docs/production-team.md) and use [Studio](docs/studio.md) for private previews, timestamped findings, exact-cut decisions and final human review.
Work locally. Render only. Keep agency originals, full video and audio files, case records and production deliverables local. Use the selected case's verified local agency originals by default, including embedded audio and separate agency audio recordings. No case-by-case exception is needed. Identify the local original explicitly on each footage shot and verify synchronization before pairing separate recordings. Preserve the originals and honor all case-specific source restrictions and holds.
Wait for the user to choose **Approve cut** after full playback with sound in Studio. Apply this separately to each documentary and Short revision. Only then start the Thumbnail Designer and reviewed Gemini workflow. Return its generated options to the matching Studio gallery for selection. A new edit requires new approval. Artwork review and release approval remain separate.
Start a fresh regular saved Gemini web chat for each new case's [thumbnail artwork](docs/production-workflow.md#cinematic-thumbnail-production). Save the chat link privately and resume it for that case. Send minimal verified, non-identifying case details and attach a few privacy-reviewed stills from the selected edit showing the relevant participants and their actual interaction when case restrictions permit. Preserve existing protections and address any remaining sensitive details selectively. Use approved non-case references for style only. Save prompt copies, still provenance and downloaded artwork in the private local case workspace.
Keep source times, editorial time, footage overlap and evidence distinct. Never infer words or a court outcome. Review privacy and context before delivery. Update MASTER_CHECKLIST.md when a result has been verified.

Push Bodycam changes to GitHub only when explicitly instructed. Use dev unless the user names another branch.

Save each case under deliverables/<case number> - <location> - <short case description>/ with Long-form/ and Shorts/ subfolders. Reuse that folder for later versions and keep captions and companion files with their videos.

## Received footage ranking

For production selection, read the [ranked inventory](docs/production-workflow.md#select-received-footage) first. Use the current Priority tab and exact Case ID. Preserve holds and treat editorial suggestions as optional leads. Rerank only on request.

When asked to run incident ranking or choose source cases for likely views, follow [Bodycam incident ranking](.agents/skills/bodycam-incident-ranking/SKILL.md). Refresh public metrics, verify incident matches and compare the typical result with breakout uploads. Keep production holds visible. This on-demand research ends with a ranked report.

## Standalone discovery

When the user says “Run bodycam discovery” or asks for a new batch of high-view cases and records requests, follow [Bodycam discovery](.agents/skills/bodycam-discovery/SKILL.md). This on-demand workflow ends with records tracking. Keep it separate from production, scheduling and publishing. Reuse the latest batch when the user approves its requests.

## Bodycam production routing

After technical QA, apply [Stage 4.5 frame-by-frame privacy review](docs/frame-privacy-review.md) before formal legal-risk review. By default, require two consecutive clean passes per exact video and artwork file, with an independent second reviewer. Preserve private first passes and human approval gates. Studio cut approval confirms full playback with sound. An explicit [per-cut Stage 4.5 override](docs/frame-privacy-review.md#studio-playback-and-optional-override) substitutes for the two independent passes only for the exact eligible cut and bound artwork. Preserve inspection history and every later approval gate.

Apply these editing defaults to every case. Start on real moving incident footage. The only standalone slide is the existing 12-second disclaimer at the end of a documentary. Shorts have no standard disclaimer slide. Use concise overlays for attribution, time jumps, warnings and outcomes. Narrate over relevant moving footage with source audio muted during the voiceover. Preserve meaningful dialogue and its surrounding context. Select truthful, expressive thumbnail moments and verify any quoted wording. Review blackouts in motion and narrow them where privacy can be protected reliably. Keep necessary protections in place.

Produce the complete private first pass before asking for human verification. Use the named private preview route for the documentary and every viable Short. Preserve meaningful exchanges and synchronized original audio. Pending dialogue checks alone never justify a trim, mute, summary substitution or production stop. Keep specific privacy protections and record uncertain words as [unclear]. Use a private copy of `templates/review/first-pass-review.csv` for timestamped decisions at the end. Keep release approval separate.

Review all authorized recordings and distinguish overlapping cameras from unique material. Prefer about 12 minutes for documentaries. Never let that preference prevent trimming or speeding up low-value footage. Preserve meaningful exchanges, label the actual picture speed and keep narration at its natural pace. Explain shorter cuts and set aside genuinely source-poor cases without padding. Never overwrite, rename or repoint a source file to switch cases.

For long-form and Shorts production, follow [adaptive routing](docs/adaptive-routing.md). These project-specific assignments override general routing for the listed stages only. Use the matching project profile or its explicit model ID and effort in a fresh context. Preserve independent reviews and human sign-offs.
