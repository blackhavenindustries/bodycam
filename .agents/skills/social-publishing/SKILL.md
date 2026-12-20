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
   Before new scheduling, compare the exact approved visible description or caption with the intended hashtag list. Require each approved hashtag once and resolve missing, extra or duplicate tags before submitting. Backend tag fields are independent. For standalone Rumble documentaries, save the approved list in `upload-pack/rumble-hashtags.json` as described in the publishing runbook. Require an explicit approved reason for a hashtag-free post. Check the visible editor copy before submitting and expand the exact live post after saving to verify each hashtag and the schedule.
3. Check existing receipts and the live queue before any authorized submission. Match account, ID, part and slot. If a submission timed out, reconcile it before retrying. Never recreate a scheduled post to fix copy without authorization.
4. Run the relevant offline rehearsal from the runbook. For YouTube use the publishing environment with:

       python n8n/release-preparation/run-podman.py CONFIG --check-adapters --rehearse-youtube

   Replace CONFIG with the approved configuration path. Review all issues and verify no live submission occurred. For browser checks avoid file selection during dry runs because it can start a transfer.

Before scheduling a new post, use the [approved thumbnail checks](#update-approved-thumbnails-on-existing-posts) for the exact cut and destination. On Instagram and TikTok, select the approved JPEG in the new Reel or video composer before scheduling. Use a clean, hash-matched video copy and replace any filename prefill with the exact approved caption. Verify the image preview, caption, destination and slot before submission. If the selected image cannot be used, report the limitation before submitting that post. After processing, reload and compare the saved card with the selection. Verify one surviving post per intended slot and record the current ID alongside any superseded ID.

## Platform decisions

- **YouTube** — Check channel eligibility for long uploads and custom thumbnails. Verify audience, captions, playlist, end screen and each Short's related video separately. Use the approved lead pair. For a combined experiment preserve the three ordered title/image pairs and verify them in Studio after saving. A private scheduled video may be waiting for public visibility. Never publish early. Verify the test again after release. Distinguish a prepared comment, posted comment and confirmed pin.
- **TikTok** — Check the native scheduler's available dates and times. Verify the actual Studio row and caption after scheduling. A browser uploader is a browser integration. Record the method accurately.
- **Instagram** — For local files use Meta Business Suite with the correct professional Instagram asset and destination. Check for unintended Facebook cross-posting. A Facebook draft is insufficient proof of an Instagram Reel. Confirm the scheduled row, caption and cover separately.
- **Rumble** — Verify channel, selected license, scheduled visibility, timezone and date in Studio. Avoid Publish Now. Account verification, license selection and per-video monetization approval are separate. For requested monitoring use the read-only status workflow without a model. Stop when every expected ID is explicitly approved. Missing rows and login failures are inconclusive.

## Verify actual posts

Read back each post from its platform after saving or on an audit request. Use the signed-in dashboard or authenticated read API. Check published posts too when a slot has passed. Expand truncated captions. Compare complete text and hashtags to the approved submission copy, allowing only demonstrated display whitespace changes. Compare newer local drafts separately. Never treat a manifest or old receipt as proof of current platform state.

Record account, platform, part, post ID, observation time, actual state, schedule with zone, exact caption and discrepancies in a private local receipt. Check requested phrases, credits, report numbers, disclosures and chapters individually. Distinguish generic attribution from a report identifier. Never infer AI settings from a caption. Mark unavailable fields unverified. Report counts per platform, differences, and any changes made. Preserve schedules and unrelated fields during edits, then reload and verify again.

## Update approved thumbnails on existing posts

1. Bind each platform post and part to the exact approved Studio revision and the selected artwork's SHA-256. For an experiment, record the approved order and hash of each variant. Verify the local hashes and exact-revision privacy and artwork review, including any required AI reenactment review and disclosure. Stop affected edits on unresolved holds. Use a working copy with a clean filename, verify that the copy matches the selected hash, and keep the filename out of captions.
2. Require explicit authorization for the thumbnail or cover changes on the identified posts. Verify the signed-in account, exact post ID, current status, and scheduled date and time with zone before editing. Reconcile the queue and existing receipts, including published posts for elapsed slots. Flag duplicates or ambiguous matches and resolve them before mutating. Preserve the video, schedule, visibility, title, captions and unrelated settings.
3. Apply only the authorized operation supported on the matched post:
   - **YouTube** — Use a thumbnail-only experiment with the approved variants in order when available. On a single-thumbnail surface use the approved lead. For Shorts, use the native custom thumbnail Change control if it accepts the selected file. Report frame-only controls or unavailable changes without substituting a frame.
   - **Rumble** — Open the existing Studio item's edit controls and save the approved lead if only one thumbnail is supported. Keep the scheduled visibility and slot.
   - **Instagram** — Use the existing Reel in Meta Business Suite Content and match its schedule in Planner. Verify the saved cover in Content and Planner where visible. The playback frame does not establish the Reel cover.
   - **TikTok** — Use the native custom cover control if available for the matched post. Clear any newly introduced filename-derived prefill and confirm that the approved caption remains exact before saving. Report frame-only or unavailable controls.
4. Reload the live item and visually confirm the saved image or ordered variants in the platform's cover or experiment surface. Verify the exact post ID, status, schedule with timezone and unchanged copy. Record which checks the platform exposed and mark missing evidence unverified. After an uncertain save, reconcile the same ID and live queue before considering a retry. Never blindly retry, delete or recreate a post, or publish it early to enable a thumbnail feature.

Use the calendar, capability and readback procedure in n8n/release-preparation/README.md. Compare requested slots with live IDs before retries and after any change. Save only verified observations through scripts/import_publishing_receipt.py. Keep exceptions open until reconciled.
