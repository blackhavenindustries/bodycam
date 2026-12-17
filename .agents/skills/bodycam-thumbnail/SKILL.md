---
name: bodycam-thumbnail
description: Scout evidence-led concepts, create cinematic Bodycam Studio thumbnails and Shorts covers with Gemini web by default, and review local artwork and source-frame options.
---

# Bodycam thumbnail selection

Use this skill for private documentary and Shorts packaging. Follow [production workflow](../../../docs/production-workflow.md#cinematic-thumbnail-production), [adaptive routing](../../../docs/adaptive-routing.md), and [Shorts cover style](../../../docs/shorts-cover-style.md). Record the options in a private copy of the [thumbnail worksheet](../../../templates/review/thumbnail-options.csv).

## Find the moment

1. Review available thumbnails from uploads confirmed to cover the same incident. Record the URLs, publisher, focal subject, visible action, framing, use of text and what remains legible at phone size. Count multiple uploads from the same publisher separately from the number of publishers. If examples are missing or inaccessible, record the gap and continue with source-led scouting.
2. Scout nearby frames and authorized alternate camera angles at native resolution. Look for a readable gesture, expression, or interaction that captures the cut's story. Favor a clear subject and genuine action over spectacle. Check several frames around each candidate for motion blur, awkward expressions, and bystanders. Derive the treatment from observed visual choices and use the project's own footage.
3. Record the asset and camera, exact source elapsed time, and the edit timestamp when the cut contains that frame. Leave the edit time blank when the image comes from a packaging-only angle. If starting from a privacy-treated render, trace the frame back to its source and preserve its protections. Keep withheld imagery out of the gallery where the underlying image cannot be shown safely.

## Generate artwork in Gemini web

Use the [executable pipeline](../../../docs/gemini-production.md). Prepare the reviewed export sidecar and run `python scripts/thumbnails.py "path/to/edited.mp4"`. Studio ingest uses the same creator. Keep incomplete batches pending and retry after recovery.

1. Identify the cut's verified central tension. Prepare 6–9 photographic concepts per documentary and 3–4 per Short. Assign 3–5 reviewed interaction stills to each concept. Give each one a specific focal subject, one supporting visual cue, a clear composition and a short uppercase hook. Vary the story angle, framing, subject scale or headline. Use the same-incident comparison for general design observations.
2. Use [Gemini web](https://gemini.google.com/) in the authorized browser profile as the default generator. Start a fresh regular saved chat for each new case. Verify that it persists, save the link in the private case workspace and resume that chat for subsequent artwork for the same case. Send one standalone prompt per concept. Share the minimum verified, non-identifying case details needed, including the relevant generic roles and actual interaction. Keep agency originals, full recordings, transcripts, case records and private links local.
3. Export a few stills from the selected edit that show the relevant participants and their actual interaction when case restrictions and holds permit. Choose frames that convey how the participants relate to one another in the scene. Keep existing protections and apply further crop or masking only where needed to protect identifying or sensitive details. Strip embedded metadata and use neutral filenames. Review the exact exported files before attaching them. In the opening message, pair the verified brief with the stills and explain what each shows. Identify separate moments explicitly so the illustration does not imply that everyone appeared together. Use the images for verified composition, setting, objects or gestures, with any approved non-case style references clearly identified as style only. Keep a private record of each still's file path, cut revision, edit time, source mapping and privacy treatment.
4. Request a flat, full-bleed image in the delivery aspect ratio. Specify the lighting, subject placement, supporting detail, readable contrast and clear text space. Reserve the lower-right timestamp area on landscape versions. For headline variants, supply the exact two-to-five-word text and request only those words. Preserve the wording of verified quotes and the attribution of allegations. Use clearly fictional faces that are visibly distinct from the real people involved. Similar general builds and clothing are allowed when they support the scene. Exclude invented evidence, actions and outcomes.
5. Download the generated artwork to the private case workspace. Record Gemini web as its origin in the worksheet notes, with the saved chat link, local prompt path, evidence IDs and intended cut revision. Mark it as a generated illustration in the review materials. Leave the camera and frame-time fields for actual footage. Keep generated artwork out of footage timelines. Review each visible detail for implied claims, fabricated identifiers and resemblance to incident footage. Reject and regenerate artwork with a close facial likeness to anyone involved in the incident. When a depiction needs a disclosure, carry it into the approval record and viewer-facing treatment. If Gemini is unavailable or a concept would require disclosing restricted material, document the reason and retain a safe source-frame companion without invoking the archived creator.

Use this structure for each prompt and replace every bracketed field locally before submission.

```text
Create one original full-bleed [aspect ratio] photorealistic documentary thumbnail.
Show [generic participants] in [verified interaction] in [generic setting].
Use [attached selected-edit stills or written evidence description] to ground the participants' positions, gestures and interaction.
Give all people original fictional faces visibly distinct from anyone in the reference material. Similar general builds and clothing may inform the illustration.
Use [lighting and palette]. Place the focal subject [position] and keep [safe areas] clear.
Render only the exact headline "[headline]" in bold condensed high-contrast lettering.
Use natural lighting and realistic anatomy. Avoid cartoon or illustrated styling. Add no other words, identifying marks, or unlisted visual details.
```

Use 2–5 uppercase words in white and yellow with a black shadow. Place them lower left in landscape and inside the central 3:4 crop in portrait. Check the actual output for wording and clarity at phone size.

## Build and compare options

Include every variant and delivered companion in [Stage 4.5](../../../docs/frame-privacy-review.md). Inspect each independently of the video, including reflections and background people. Verify that the selected gallery image and the actual companion match. Hold mismatches and recheck replacements.

1. Prepare 6–9 photographic concepts per documentary and 3–4 per Short. Assign 3–5 reviewed interaction stills to each concept. Explain any shortfall. Compare generated and source-frame options using the same phone preview dimensions. Shortlist three visually distinct 16:9 documentary thumbnails for A/B testing, with meaningful differences in framing, focal subject or headline. For each viable Short, prepare two distinct 9:16 Gemini cover options by default. Retain the source-frame selection for the mobile picker and use the export sizes and crop checks in the cover guide. Record any shortfall in the finalists or generated covers.
2. For local source-frame options, use crop, selective contrast, color and background separation while retaining the actual expression, action and relevant context. Verify any claim or quoted wording against the evidence. Review all options for misleading associations. Preserve applicable masks and inspect faces, edges, badges and identifying details before delivery. Apply a safe alternate image, crop or mask where needed.
3. Inspect every option at full size and a common phone preview size. Check subject recognition, text and lower-right timestamp clearance, clipping, contrast, and retained privacy protections. Compare the options with their intended titles and record the preferred option and review status.
4. In Studio, bind options and reversible preferences to the exact cut revision. Verify the matching cut shows its own items, full-size preview, and local download. Check that each displayed frame matches its source label, especially after seeking. Keep release approval separate from gallery selection. If Studio cannot present the options, deliver the same local preview and worksheet alongside the private cut.
