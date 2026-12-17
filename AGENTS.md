# Bodycam Studio

For editing, follow the [production workflow](docs/production-workflow.md#run-an-edit-with-studio). Assign [personas](docs/production-team.md) and use [Studio](docs/studio.md) for private previews, timestamped findings, exact-cut decisions and final human review.

Work locally and render only. Keep incident material local except for the reviewed Gemini thumbnail inputs described below. Use only `source/original.webm` for incident footage.

Start a fresh regular saved Gemini web chat for each new case's [thumbnail artwork](docs/production-workflow.md#cinematic-thumbnail-production). Save the chat link privately and resume it for that case. Send minimal verified, non-identifying case details and attach a few privacy-reviewed stills from the selected edit showing the relevant participants and their actual interaction when case restrictions permit. Preserve existing protections and address any remaining sensitive details selectively. Use approved non-case references for style only. Save prompt copies, still provenance and downloaded artwork in the private local case workspace.

## Received footage ranking

For production selection, read the [ranked inventory](docs/production-workflow.md#select-received-footage) first. Use the current Priority tab and exact Case ID. Preserve holds and treat editorial suggestions as optional leads. Rerank only on request.

When asked to run incident ranking or choose source cases for likely views, follow [Bodycam incident ranking](.agents/skills/bodycam-incident-ranking/SKILL.md). Refresh public metrics, verify incident matches and compare the typical result with breakout uploads. Keep production holds visible. This on-demand research ends with a ranked report.

## Standalone discovery

When the user says “Run bodycam discovery” or asks for a new batch of high-view cases and records requests, follow [Bodycam discovery](.agents/skills/bodycam-discovery/SKILL.md). This on-demand workflow ends with records tracking. Keep it separate from production, scheduling and publishing. Reuse the latest batch when the user approves its requests.

## Bodycam production routing

Apply these editing defaults to every case. Start on real moving incident footage. The only standalone slide is the existing 12-second disclaimer at the end of a documentary. Shorts have no standard disclaimer slide. Use concise overlays for attribution, time jumps, warnings and outcomes. Narrate over relevant moving footage with source audio muted during the voiceover. Preserve meaningful dialogue and its surrounding context. Select truthful, expressive thumbnail moments and verify any quoted wording. Review blackouts in motion and narrow them where privacy can be protected reliably. Keep necessary protections in place.

For long-form and Shorts production, follow [adaptive routing](docs/adaptive-routing.md). These project-specific assignments override general routing for the listed stages only. Use the matching project profile or its explicit model ID and effort in a fresh context. Preserve independent reviews and human sign-offs.
