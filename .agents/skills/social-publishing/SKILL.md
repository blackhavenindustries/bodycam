---
name: social-publishing
description: Prepare, rehearse, schedule, or audit finished videos and vertical clips on YouTube, TikTok, Instagram Reels, and Rumble. Use for publishing metadata, scheduled-post verification, title and thumbnail experiments, and monetization status. Works independently from any media creation workflow.
---

# Publish finished media

Start directly from completed files or existing platform post IDs. Never invoke a production skill, render, or trigger publishing from a render event. For an audit, skip preparation and go straight to live verification. For a copy edit, scope it to the requested posts and fields.

## Establish scope

- Identify the account, platforms, intended action, media or existing IDs, and approved copy. Separate long-form and clip calendars. Resolve relative dates once in the requested time zone and store each local date, UTC offset and instant. Preserve gaps and platform-specific times. Flag past slots instead of silently shifting them.
- Apply workspace restrictions. Preparation, testing, and verification are read-only toward platforms. An upload sends media even if private. Require authorization covering the exact live action and batch. Never reuse a previous exception. Scheduling does not authorize immediate release.
- Use the standalone [publishing runbook](../../../n8n/release-preparation/README.md) from the checkout root. Follow its platform sections for prerequisites and supported commands. Existing adapters have account and batch constraints. Verify the approved browser profile and signed-in account before reading posts. Stop on an account mismatch. Keep credentials, media and receipts out of Git.

## Prepare and rehearse

1. Map each platform and part to its file, title, description, hashtags, cover, captions, comment and schedule where applicable. Check file identity, duration, orientation, cover and subtitle timing. Use file paths and resumable or native transfers for large files. Keep media out of n8n JSON.
2. Use approved long-form copy and validate chapter order against runtime. Keep short captions specific to each clip. Preserve approved source credits and qualifiers. Do not carry over full-video chapters, internal report IDs or production notes by default. Handle platform disclosure settings separately from caption text.
3. Check existing receipts and the live queue before any authorized submission. Match account, ID, part and slot. If a submission timed out, reconcile it before retrying. Never recreate a scheduled post to fix copy without authorization.
4. Run the relevant offline rehearsal from the runbook. For YouTube use the publishing environment with:

       python n8n/release-preparation/run-podman.py CONFIG --check-adapters --rehearse-youtube

   Replace CONFIG with the approved configuration path. Review all issues and verify no live submission occurred. For browser checks avoid file selection during dry runs because it can start a transfer.

## Platform decisions

- **YouTube** — Check channel eligibility for long uploads and custom thumbnails. Verify audience, captions, playlist, end screen and each Short's related video separately. Use the approved lead pair. For a combined experiment preserve the three ordered title/image pairs and verify them in Studio after saving. A private scheduled video may be waiting for public visibility. Never publish early. Verify the test again after release. Distinguish a prepared comment, posted comment and confirmed pin.
- **TikTok** — Check the native scheduler's available dates and times. Verify the actual Studio row and caption after scheduling. A browser uploader is a browser integration. Record the method accurately.
- **Instagram** — For local files use Meta Business Suite with the correct professional Instagram asset and destination. Check for unintended Facebook cross-posting. A Facebook draft is insufficient proof of an Instagram Reel. Confirm the scheduled row, caption and cover separately.
- **Rumble** — Verify channel, selected license, scheduled visibility, timezone and date in Studio. Avoid Publish Now. Account verification, license selection and per-video monetization approval are separate. For requested monitoring use the read-only status workflow without a model. Stop when every expected ID is explicitly approved. Missing rows and login failures are inconclusive.

## Verify actual posts

Read back each post from its platform after saving or on an audit request. Use the signed-in dashboard or authenticated read API. Check published posts too when a slot has passed. Expand truncated captions. Compare complete text and hashtags to the approved submission copy, allowing only demonstrated display whitespace changes. Compare newer local drafts separately. Never treat a manifest or old receipt as proof of current platform state.

Record account, platform, part, post ID, observation time, actual state, schedule with zone, exact caption and discrepancies in a private local receipt. Check requested phrases, credits, report numbers, disclosures and chapters individually. Distinguish generic attribution from a report identifier. Never infer AI settings from a caption. Mark unavailable fields unverified. Report counts per platform, differences, and any changes made. Preserve schedules and unrelated fields during edits, then reload and verify again.
