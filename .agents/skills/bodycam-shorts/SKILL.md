---
name: bodycam-shorts
description: Develop vertical shorts and thumbnail concepts from a Bodycam Studio edit.
---

# Bodycam Shorts

Choose self-contained evidence-backed moments with enough context to avoid misleading viewers. Record source ranges, edited duration, hook, caption text and relationship to the long edit. Do not invent dialogue, charges or outcomes. Review privacy and preserve the context of sensitive moments.

For `scripts/render.py`, vertical timelines use `vertical: true`; footage crops use `crop_x` in the 1920-wide source, with allowed values 0–1312. Inspect every crop for subject and relevant action, and check captions and platform safe areas. Design readable thumbnail alternatives using actual footage or clearly labeled graphics; do not depict events that did not occur. Export locally only.

Plan five to seven distinct standalone short stories when the evidence supports them. Each should have its own quick hook, essential context and a clear payoff, with source ranges, duration, caption text, claim-ledger IDs and privacy notes. Draft an evidence-aligned title, description and relevant hashtags for each. Do not fill a quota with unsupported or misleading material. Before rendering, perform an editorial evidence and context approval using a local copy of `templates/review/short-preflight.csv`; record decisions and resolve deficiencies. Changes affecting the approved story or context reopen approval.

Develop five evidence-aligned long-form titles and three distinct title/thumbnail pairs. Record the source still or labeled graphic origin, proposed text, supporting claim IDs, crop and privacy concerns; inspect at display size. Never imply an unsupported event or outcome. Research public YouTube search and Google Trends YouTube Search; optional YouTube Studio Trends requires authorized access. Record findings locally, and do not upload. Future performance analytics are a separate activity requiring authorization and access. For every long-form thumbnail, follow [Cinematic thumbnail production](../../../docs/production-workflow.md#cinematic-thumbnail-production) for frame scouting, local detail enhancement, film-poster composition, editable type, export and phone-size review.

When selecting an outfit-led thumbnail of a clearly adult subject, compare nearby frames at native size. Among equally clear, representative options, prefer a frame where the original clothing is more revealing while the subject remains clothed. Exclude nudity, accidental exposure and frames where coverage is ambiguous. Preserve the actual clothing and pose. When the original outfit is a visual draw, try a wider crop that shows it clearly while keeping the face readable. Place the editable headline in open background beside the person. Stack it on two lines when that keeps the face, torso and outfit unobstructed. Check at 320 x 180 with the lower-right corner reserved for the timestamp. See the approved Clermont layout in the local case deliverables (`15-red-top.png`).

Reuse the existing vertical opening notice at the start of every Short. Set the first timeline shot to `{"card_image":"templates/disclaimer-vertical.png","duration":12}`, include that time in the export runtime, and regenerate captions against the complete timeline.
