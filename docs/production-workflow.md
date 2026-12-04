# Reusable production workflow

Work locally and render only; never upload. Incident footage comes only from `source/original.webm`. Project-specific evidence and sensitive information belong in the local case files, not this reusable guide or its blank templates.

## Intake and preflight

Record provenance, source URL or local origin, hash, duration, streams, dimensions, and the basis and scope of rights to use the footage. Record any restrictions, attribution requirements and unresolved rights questions; do not assume public availability grants reuse rights. Preserve the original. Run the audio preflight described in `.agents/skills/bodycam-ingest/SKILL.md` and listen to proposed anchor scenes for intelligibility. Log inaudible passages, damaged media and missing streams before committing to a story. Identify privacy concerns in picture and sound, including bystanders, private information and medical details; log review and redaction needs locally. An unresolved concern is not clearance.

## Evidence and story

Use `analysis/scene-inventory.md` for source-time observations and `research/case-brief.md` for sourced context. Copy `templates/review/claims.csv` into the case review area as the **single claim ledger**. Assign stable claim IDs and link each narration, graphic, caption, title, description or thumbnail assertion to its ledger entry. Record source links or local record paths and precise footage ranges or document page references, access date, attribution, verification status and conflicts. Separate an observed event, an attributed allegation, a formal charge and a verified disposition into distinct entries; an arrest or charge does not establish guilt or disposition. Mark unavailable or unresolved facts unknown and omit unsupported assertions. Recheck material claims and retain their uncertainty through the final wording.

Build the opening from a compelling original-footage moment, with enough immediate context to understand it accurately; let the scene play before narration supplies only needed context. Log the source range, placement, preview overlap, omitted context and narration purpose. Develop a chronological documentary from the scene inventory and case brief, keeping original source time, editorial runtime and repeated footage distinct. Avoid invented words, motives or outcomes.

## Packaging and shorts

Develop three distinct truthful thumbnail options from source stills or clearly labeled graphics. Record each source frame or graphic origin, proposed text, claim IDs, crop and privacy concerns. Inspect all three at actual display size; do not depict events or imply outcomes the evidence does not establish.

Plan five to seven standalone short stories, subject to having enough suitable evidence. Each needs a quick hook, essential context and a payoff supported by its own footage and claims, plus source ranges, duration, captions, privacy notes and relationship to the long edit. Do not manufacture a quota from weak or misleading material. Inspect portrait crops, captions and safe areas, then render locally.

## Review and follow-up

Review picture and audio continuously for privacy and context, verify captions against source, reconcile source and edit times, and run render QA before delivery. Record evidence and outstanding checks in the appropriate project review files and update `MASTER_CHECKLIST.md` only when a result is verified. Existing examples include `docs/editorial-review.md`, `analysis/visual-redaction-review.md`, and `editorial/cutlist-v2.csv`; their case-specific findings are not reusable clearance. Any later performance analytics are a separate activity requiring authorization and access; do not upload or collect analytics as part of this workflow.

## Reviewer handoff

After technical render QA and continuous privacy playback, prepare one manifest per revision. Run from the project root. Substitute the current case paths and pass all final packaging variants intended for review.

```powershell
$shorts = @(Get-ChildItem deliverables/shorts -File -Filter '*.mp4' | ForEach-Object FullName)
$thumbnails = @(Get-ChildItem deliverables/thumbnails -File -Filter '*.jpg' | ForEach-Object FullName)
python scripts/prepare-review.py --documentary deliverables/documentary-v2.mp4 --shorts $shorts `
  --brief research/case-brief.md --claims analysis/claims.csv --rights analysis/rights.md `
  --mutes analysis/mutes.csv --redactions analysis/redactions.csv `
  --packaging editorial/long-platform-copy.md editorial/short-platform-copy.md $thumbnails `
  --output analysis/review-manifest-r1.json
```

The manifest lists relative paths and SHA-256 fingerprints for the original, factual evidence, private logs, MP4 exports, SRT transcripts and packaging. Keep it local. A manifest confirms that files were present and fingerprinted. Review sign-off requires the actual findings and playback checks.

1. Open a separate reviewer context with `templates/review/legal-risk-reviewer.md` and the manifest. Resolve issues or hold them for counsel.
2. Open a fresh context with `templates/review/fact-checker.md` and the latest manifest. Keep the reviewer independent of the edit and the previous reviewer.
3. For any correction, generate a new manifest, recheck the changed files and affected variants, and record the human decision. Deliver locally.

## Standard viewer notice

Open each future documentary and Short with the full-screen viewer notice in [graphics presets](../templates/graphics.json). Reuse the saved PNG as the first timeline shot with `card_image` and a 12-second duration. Use `templates/disclaimer.png` for landscape or `templates/disclaimer-vertical.png` for portrait. Generate captions and chapter times against the full timeline. The wording stays the same across cases. Use an in-scene warning or qualification when the material requires specific context, and verify it in the finished edit. [YouTube documentary context guidance](https://support.google.com/youtube/answer/6345162) · [Pre-publication review guide](https://www.rcfp.org/resources/pre-publication-review-guide/)
