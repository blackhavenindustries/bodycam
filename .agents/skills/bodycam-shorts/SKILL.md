---
name: bodycam-shorts
description: Develop vertical shorts and thumbnail concepts from a Bodycam Studio edit.
---

# Bodycam Shorts

Choose self-contained evidence-backed moments with enough context to avoid misleading viewers. Record source ranges, edited duration, hook, caption text and relationship to the long edit. Do not invent dialogue, charges or outcomes. Review privacy and preserve the context of sensitive moments.

For `scripts/render.py`, vertical timelines use `vertical: true`; footage crops use `crop_x` in the 1920-wide source, with allowed values 0–1312. Inspect every crop for subject and relevant action, and check captions and platform safe areas. Design readable thumbnail alternatives using actual footage or clearly labeled graphics; do not depict events that did not occur. Export locally only.

Plan five to seven distinct standalone short stories when the evidence supports them. Each should have its own quick hook, essential context and a clear payoff, with source ranges, duration, caption text, claim-ledger IDs and privacy notes. Draft an evidence-aligned title, description and relevant hashtags for each. Do not fill a quota with unsupported or misleading material. Before rendering, perform an editorial evidence and context approval using a local copy of `templates/review/short-preflight.csv`; record decisions and resolve deficiencies. Changes affecting the approved story or context reopen approval.

Develop five evidence-aligned long-form titles and three distinct title/thumbnail pairs. Record the source still or labeled graphic origin, proposed text, supporting claim IDs, crop and privacy concerns; inspect at display size. Never imply an unsupported event or outcome. Research public YouTube search and Google Trends YouTube Search; optional YouTube Studio Trends requires authorized access. Record findings locally, and do not upload. Future performance analytics are a separate activity requiring authorization and access. See `docs/production-workflow.md`.

Reuse the existing vertical opening notice at the start of every Short. Set the first timeline shot to `{"card_image":"templates/disclaimer-vertical.png","duration":12}`, include that time in the export runtime, and regenerate captions against the complete timeline.
