# Reusable production workflow

Work locally and render only; never upload. Incident footage comes only from `source/original.webm`. Project-specific evidence and sensitive information belong in the local case files, not this reusable guide or its blank templates.

## Intake and preflight

Record provenance, source URL or local origin, hash, duration, streams, dimensions, and the basis and scope of rights to use the footage. Record any restrictions, attribution requirements and unresolved rights questions; do not assume public availability grants reuse rights. Preserve the original. Run the audio preflight described in `.agents/skills/bodycam-ingest/SKILL.md` and listen to proposed anchor scenes for intelligibility. Log inaudible passages, damaged media and missing streams before committing to a story. Identify privacy concerns in picture and sound, including bystanders, private information and medical details; log review and redaction needs locally. An unresolved concern is not clearance.

Start a private local copy of `templates/review/consolidated-report.md` during source triage, including when the case is held. Record provenance, rights, source status, audio, quality, privacy and context, with evidence, unresolved issues, decision owners and next actions. Keep this interim record current as processing proceeds.

## Evidence and story

Use `analysis/scene-inventory.md` for source-time observations and `research/case-brief.md` for sourced context. Copy `templates/review/claims.csv` into the case review area as the **single claim ledger**. Assign stable claim IDs and link each narration, graphic, caption, title, description or thumbnail assertion to its ledger entry. Record source links or local record paths and precise footage ranges or document page references, access date, attribution, verification status and conflicts. Separate an observed event, an attributed allegation, a formal charge and a verified disposition into distinct entries; an arrest or charge does not establish guilt or disposition. Mark unavailable or unresolved facts unknown and omit unsupported assertions. Recheck material claims and retain their uncertainty through the final wording.

Build the opening from a compelling original-footage moment, with enough immediate context to understand it accurately; let the scene play before narration supplies only needed context. Keep narration footage-led throughout: use it to bridge or clarify what viewers need, not to repeat or overrule the scene. Log the source range, placement, preview overlap, omitted context and narration purpose. Develop a chronological documentary from the scene inventory and case brief, keeping original source time, editorial runtime and repeated footage distinct. Avoid invented words, motives or outcomes.

## Packaging and shorts

Research packaging with public YouTube search and Google Trends set to YouTube Search. Record query, date, region, comparison and observations in a local copy of `templates/review/packaging-research.csv`; treat relative interest and search results as signals, not proof of future performance. YouTube Studio Trends may supplement this only with authorized account access. Do not upload or change account data. Develop five distinct evidence-aligned long-form titles and three distinct title/thumbnail pairs using source stills or clearly labeled graphics. Record each source frame or graphic origin, proposed text, claim IDs, crop and privacy concerns. Inspect all three at actual display size; do not depict events or imply outcomes the evidence does not establish.

Plan five to seven standalone short stories, subject to having enough suitable evidence. Each needs its own quick hook, essential context and payoff supported by its footage and claims, plus source ranges, duration, captions, privacy notes and relationship to the long edit. Draft an evidence-aligned title, description and relevant hashtags for each. Do not manufacture a quota from weak or misleading material. Before rendering Shorts, perform an editorial evidence and context approval using a local copy of `templates/review/short-preflight.csv`; record the decision and resolve deficiencies. Inspect portrait crops, captions and safe areas, then render passing versions locally.

## Review and follow-up

Before adopting a detector, compare candidate boxes against independently marked sample frames with the local benchmark in `docs/redaction-benchmark.md`. Record misses, false flags and active correction time. Separately render and check a representative redaction treatment across motion and boundaries before applying it across an edit. Record the settings and result locally, revise failed treatments, and recheck before applying them across the edit. Before rendering or re-rendering, run `scripts/check-protected-audio.py` on the approved source-audio mute table and every timeline. Record required source spans in the table and any added safety margins in the treatment field. Check the burned captions and finished audio separately. Review picture and audio continuously for privacy and context, verify captions against source, reconcile source and edit times, and run render QA before delivery. Changes to footage, redaction, captions or packaging reopen the affected approval and review gates; re-render where needed and verify the revised files. Record evidence and outstanding checks in the appropriate project review files and update `MASTER_CHECKLIST.md` only when a result is verified. Any later performance analytics are a separate activity requiring authorization and access; do not upload or collect analytics as part of this workflow.

## Reviewer handoff

After technical render QA and continuous privacy playback, prepare one manifest per revision. Run from the project root. Substitute the current case paths and pass all final packaging variants intended for review.

```powershell
$shorts = @(Get-ChildItem deliverables/shorts -File -Filter '*.mp4' | ForEach-Object FullName)
$thumbnails = @(Get-ChildItem deliverables/thumbnails -File -Filter '*.jpg' | ForEach-Object FullName)
python scripts/prepare-review.py --documentary deliverables/documentary.mp4 --shorts $shorts `
  --brief research/case-brief.md --claims analysis/claims.csv --rights analysis/rights.md `
  --mutes analysis/mutes.csv --redactions analysis/redactions.csv `
  --packaging editorial/long-platform-copy.md editorial/short-platform-copy.md $thumbnails `
  --output analysis/review-manifest-r1.json
```

The manifest lists relative paths and SHA-256 fingerprints for the original, factual evidence, private logs, MP4 exports, SRT transcripts and packaging. Keep it local. A manifest confirms that files were present and fingerprinted. Review sign-off requires the actual findings and playback checks.

1. Open a separate reviewer context with `templates/review/legal-risk-reviewer.md` and the manifest. Resolve issues or hold them for counsel.
2. Open a fresh context with `templates/review/fact-checker.md` and the latest manifest. Keep the reviewer independent of the edit and the previous reviewer.
3. Consolidate the independently produced findings into one private Markdown report using `templates/review/consolidated-report.md` for the exact processed revision and manifest. Include technical and caption checks, legal and per-asset commercial rights, platform policy separately from YPP and advertiser suitability, the independent fact findings, separate visual and audio redaction tables, and sign-off or pending decisions. Preserve source and edit times separately and include audio transcript text only when verified. Keep the report and private logs out of viewer-facing files.
4. For any correction, generate a new manifest and report for the revised files, recheck changed files and affected variants, and record the human decision. Deliver locally only after required gates pass.

## Standard viewer notice

Open each future documentary and Short with the full-screen viewer notice in [graphics presets](../templates/graphics.json). Reuse the saved PNG as the first timeline shot with `card_image` and a 12-second duration. Use `templates/disclaimer.png` for landscape or `templates/disclaimer-vertical.png` for portrait. Generate captions and chapter times against the full timeline. The wording stays the same across cases. Use an in-scene warning or qualification when the material requires specific context, and verify it in the finished edit. [YouTube documentary context guidance](https://support.google.com/youtube/answer/6345162) · [Pre-publication review guide](https://www.rcfp.org/resources/pre-publication-review-guide/)

Keep the consolidated report self-contained: put material findings, next decisions, and every audio and visual treatment directly in its tables with readable source and edit timestamps. Keep raw evidence in local files and use citations for verification.

Use everyday language in the consolidated report. Start with whether the current cut is ready to post, what is holding it and who owns the next action. Write findings as short statements and explain any technical term needed for a decision. Keep the complete redaction tables in this file. Label the original-footage time and the edited-video time separately.

Give every visual and audio redaction a separate **Why** column, including mutes and privacy cuts. Use a plain-language reason for the specific redaction, with the action in **What we did**.

Sort each redaction table by start time in the edited video, from earliest to latest. Name the video in each row because each cut has its own clock. Put entries without an edit time, such as thumbnail stills, at the end. Keep internal record IDs in the private working logs.

Keep a separate, stable redaction ID. Sort by edit start time or cut point. Put untimed rows last. Explain the specific reason for each treatment and mark undocumented reasons as unknown.
