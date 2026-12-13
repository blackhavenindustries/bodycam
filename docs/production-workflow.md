# Reusable production workflow

Use [Bodycam adaptive routing](adaptive-routing.md) for long-form and Shorts production, including reviewer independence and revision checks.

For long-form edits and release packaging, use the [long-form production playbook](long-form-production-playbook.md).

Work locally and render only; never upload. Incident footage comes only from `source/original.webm`. Project-specific evidence and sensitive information belong in the local case files, not this reusable guide or its blank templates.

## Candidate triage and records requests

1. Search YouTube for recent police bodycam documentaries across states. Search by agency, city or county plus "police bodycam full case." Prioritize independent, edited case stories in which original bodycam footage drives the narrative. Use news clips and press briefings to corroborate details. Keep raw uploads as source leads when useful. For comparable documentaries, default to uploads at least seven days old and within the past 90 days; record the upload date separately from the incident date. Adjust the window when there is a documented reason.
2. Record each comparable's public views, observation date, and views per day, with its URL and upload date. Compare view pace with similar documentary uploads on that channel at a comparable age. If the evidence is thin, mark breakout status unverified. Group duplicate coverage of the same incident under one Case ID so it is not counted as multiple cases. These are interest signals, not forecasts.
3. Record a comparable's exact public monetization status only when supported by evidence; otherwise use **Unknown**. Separately assess whether our proposed edit could be monetized, including channel eligibility, advertiser suitability, and footage and other asset rights. None establishes the others or guarantees monetization.
4. Verify case leads against reliable sources and seek existing released agency copies first. Record availability and provenance; fees remain **Unknown** until the agency provides a quote. Public availability does not establish reuse rights.
5. If records are needed, draft a narrow request under the custodian’s applicable public-records law identifying the verified incident and specific records sought, and ask for an itemized estimate before fulfillment. Never send a request without explicit authorization.
6. Track requests alongside candidates by Case ID. Record the incident jurisdiction and state, agency, exact draft, official request destination, status, dates, response, fees and next action in the project's Video Request Tracker. Keep private records and sensitive case details in local case files.

Run the [competitor reach review](../.agents/skills/bodycam-competitor-reach/SKILL.md) during triage. Run YouTube Scout, direct YouTube checks and optional vidIQ research in parallel where available. Use only the included free allowance. Compare the actual uploads with similar videos from their own channels. Inspect titles, thumbnails, runtimes, story beats and earlier coverage. Record **Pursue**, **Hold** or **Pass** with the evidence and next action.

## Intake and preflight

Record provenance, source URL or local origin, hash, duration, streams, dimensions, and the basis and scope of rights to use the footage. Record any restrictions, attribution requirements and unresolved rights questions; do not assume public availability grants reuse rights. Preserve the original. Run the audio preflight described in `.agents/skills/bodycam-ingest/SKILL.md` and listen to proposed anchor scenes for intelligibility. Log inaudible passages, damaged media and missing streams before committing to a story. Identify privacy concerns in picture and sound, including bystanders, private information and medical details; log review and redaction needs locally. An unresolved concern is not clearance.

Start a private local copy of `templates/review/consolidated-report.md` during source triage, including when the case is held. Record provenance, rights, source status, audio, quality, privacy and context, with evidence, unresolved issues, decision owners and next actions. Keep this interim record current as processing proceeds.

Rerun the [competitor reach review](../.agents/skills/bodycam-competitor-reach/SKILL.md) at initial footage intake and check the proposed angle against the original footage. Before committing to the edit, record **Proceed with a rough cut**, **Hold** or **Pass** in the case review. If proceeding, specify what our edit adds, its title and thumbnail promise, the opening beat and source timestamp, and what the rough cut needs to prove.

## Evidence and story

Use `analysis/scene-inventory.md` for source-time observations and `research/case-brief.md` for sourced context. Copy `templates/review/claims.csv` into the case review area as the **single claim ledger**. Assign stable claim IDs and link each narration, graphic, caption, title, description or thumbnail assertion to its ledger entry. Record source links or local record paths and precise footage ranges or document page references, access date, attribution, verification status and conflicts. Separate an observed event, an attributed allegation, a formal charge and a verified disposition into distinct entries; an arrest or charge does not establish guilt or disposition. Mark unavailable or unresolved facts unknown and omit unsupported assertions. Recheck material claims and retain their uncertainty through the final wording.

Build the opening from a compelling original-footage moment, with enough immediate context to understand it accurately; let the scene play before narration supplies only needed context. Keep narration footage-led throughout: use it to bridge or clarify what viewers need, not to repeat or overrule the scene. Log the source range, placement, preview overlap, omitted context and narration purpose. Develop a chronological documentary from the scene inventory and case brief, keeping original source time, editorial runtime and repeated footage distinct. Avoid invented words, motives or outcomes.

## Packaging and shorts

Keep public descriptions concise. Lead with the story, credit the agency, attribute reported claims and retain relevant outcome uncertainty. Keep case, report and request numbers and routine notes about playback speed, narration and thumbnail processing in private production records. Handle any required disclosures separately. For long-form videos, follow the summary with chapters and relevant hashtags. For Shorts, use a brief standalone story beat and relevant hashtags. Keep pinned comments separate.

For a long-form **Like & subscribe** prompt, place the [transparent cue with its synced alert](../templates/cues/like-and-subscribe.mov) on an overlay track at a chosen editorial time. At 1280 × 720, position its 244 × 53 graphic 30 pixels from the top and left. It fades in over 0.3 seconds and fades out from 2.5 to 2.9 seconds. Check the cue audio level in the finished mix. Keep the original soundtrack at unity gain. Choose cue times based on the edit.

```powershell
python scripts/add-subscribe-cue.py documentary.mp4 documentary-with-cues.mp4 --at <editorial-time>
```

Research packaging with public YouTube search and Google Trends set to YouTube Search. Record query, date, region, comparison and observations in a local copy of `templates/review/packaging-research.csv`; treat relative interest and search results as signals, not proof of future performance. YouTube Studio Trends may supplement this only with authorized account access. Do not upload or change account data. Develop distinct evidence-aligned long-form titles and title/thumbnail pairs using source stills or clearly labeled graphics. Record each source frame or graphic origin, proposed text, claim IDs, crop and privacy concerns. Inspect each at actual display size; do not depict events or imply outcomes the evidence does not establish.

### Cinematic thumbnail production

Use a gritty, photorealistic film-poster treatment for the documentary thumbnail variants.

1. Scout several camera angles and nearby frames at native size. Favor a genuinely detailed close-up with clear eyes, a readable expression or gesture, and usable highlights. Compare the face at its intended crop before enlarging it.
2. Place one dominant, tightly cropped subject on the left or right. Use the remaining space for one verified person, object or setting that explains the hook. Simplify the background and match light direction, shadows and color between elements. Preserve actual expressions and actions. Record each source and offset, including separate moments used in a composite.
3. Grade for deep shadows, crisp highlights with a gentle roll-off, and a cool, slightly desaturated background. Reserve one vivid accent for emphasis. For a soft portrait, try local AI detail enhancement blended with the original. Compare at equal size, check eyes, glasses, skin texture and cutout edges, and record any model-inferred detail. Choose the blend for the frame.
4. Add a subtle black bottom gradient. Set a factual two-to-four-word uppercase headline in Impact, Anton or similar condensed type. Use white for most words and red for the emphasis word. Keep the headline on its own editable text layer and the lower-right timestamp area clear.
5. Export a local 16:9 PNG or JPEG at 1280 × 720, an editable layered source, and a 320 × 180 phone preview. Inspect each variant at full and phone size. The subject and headline should read at a glance, with the secondary element recognizable. Compare variants at the same width and retain the existing evidence and privacy review.

### Standalone shorts

Plan a flexible number of standalone Shorts, each 20–40 seconds, with independently selected story beats that together tell a complete chronological story. Combine short related beats where supported rather than padding footage. Open each directly on its strongest suitable moving bodycam moment with synchronized original audio, preserving chronology, essential context and payoff. Do not add opening narration or replay the opening moment. Retain a brief spoken ending after incident dialogue, never over it, using approved Voice A (`am_michael`, en-us). Generate the complete ending with `scripts/shorts-voice.py --text "Complete phrase" --output path.wav` at 0.91 speed. Add a deliberate beat only between distinct clauses; never insert an artificial pause within a continuous phrase. Keep synchronized camera audio clear. Preserve heated exchanges and responses in context. Only the final Short uses a silent keyed Follow and Subscribe stock overlay with ending voice. Remap the latest documentary edit times to original source before review; inspect privacy at native portrait crop in motion. Distinguish participant roles and attribute reported claims. Use compact one- or two-line captions at 26 px on 720 × 1280 output (39 px at 1080 × 1920); split and retime long cues and check readability on a phone. Record source ranges, duration, captions, privacy notes and relationship to the long edit. Draft an evidence-aligned title, description and relevant hashtags for each. Use [Shorts cover style](shorts-cover-style.md) for source-led color and composition directions. Before rendering Shorts, perform an editorial evidence and context approval using a local copy of `templates/review/short-preflight.csv`; record the decision and resolve deficiencies. Fill the portrait frame with moving footage by default; avoid accidental letterboxing and freeze padding. Use a verified privacy mask, safe crop or editorial cut where needed. Inspect crops, mask coverage in motion, captions and safe areas, then render passing versions locally.

For `scripts/build-shorts.py`, put the chronological camera exchange in `shots`. Supply a separate `ending` object with a source `start`, positive `duration`, voice WAV path in `audio`, and the appropriate portrait crop and masks. Label repeated closing footage `REPLAY`. The 20–40 second limit includes the ending. Plans without an ending produce a footage-only draft. The optional `hook` field is a publishing heading.

## Review and follow-up

Before adopting a detector, compare candidate boxes against independently marked sample frames with the local benchmark in `docs/redaction-benchmark.md`. Record misses, false flags and active correction time. Separately render and check a representative redaction treatment across motion and boundaries before applying it across an edit. Record the settings and result locally, revise failed treatments, and recheck before applying them across the edit. Before rendering or re-rendering, run `scripts/check-protected-audio.py` on the approved source-audio mute table and every timeline. Record required source spans in the table and any added safety margins in the treatment field. Check the burned captions and finished audio separately. Review picture and audio continuously for privacy and context, verify captions against source, reconcile source and edit times, and run render QA before delivery. Changes to footage, redaction, captions or packaging reopen the affected approval and review gates; re-render where needed and verify the revised files. Record evidence and outstanding checks in the appropriate project review files and update `MASTER_CHECKLIST.md` only when a result is verified. Any later performance analytics are a separate activity requiring authorization and access; do not upload or collect analytics as part of this workflow.

## Reviewer handoff

After technical render QA and continuous privacy playback, prepare one manifest per revision. Run from the project root. Substitute the current case paths and pass all final packaging variants intended for review.

```powershell
$shorts = @(Get-ChildItem deliverables/shorts -File -Filter '*.mp4' | ForEach-Object FullName)
$thumbnails = @(Get-ChildItem deliverables/thumbnails -File | Where-Object { $_.Extension -in '.jpg', '.jpeg', '.png' -and $_.BaseName -notmatch '(-phone|-preview|-160|-320)$' } | ForEach-Object FullName)
python scripts/prepare-review.py --documentary deliverables/documentary.mp4 --shorts $shorts `
  --brief research/case-brief.md --claims analysis/claims.csv --rights analysis/rights.md `
  --mutes analysis/mutes.csv --redactions analysis/redactions.csv `
  --packaging editorial/long-platform-copy.md editorial/short-platform-copy.md $thumbnails `
  --output analysis/review-manifest-r1.json
```

The manifest lists relative paths and SHA-256 fingerprints for the original, factual evidence, private logs, MP4 exports, SRT transcripts and packaging. Keep it local. A manifest confirms that files were present and fingerprinted. Review sign-off requires the actual findings and playback checks.

Use the [YouTube verification workflow](../.agents/skills/bodycam-youtube-verification/SKILL.md) to compare each export and its packaging with both written reporting and competitor playback. Check whether editing, omitted context or the order of events changes the meaning. Log article evidence in [written-story-comparison.csv](../templates/review/written-story-comparison.csv). Report full, partial or unavailable playback separately from article coverage. Complete the [full-story review](../templates/review/fact-checker.md#full-story-review) before editorial sign-off. Repeat all three checks on each revision.

1. Open a separate reviewer context with `templates/review/legal-risk-reviewer.md` and the manifest. Resolve issues or hold them for counsel.
2. Open a fresh context with `templates/review/fact-checker.md` and the latest manifest. Keep the reviewer independent of the edit and the previous reviewer. After assessing primary evidence, have the reviewer compare each exact long-form and Shorts revision with actual YouTube coverage of the verified same incident. Log search and match evidence, playback ranges, access limits, and discrepancies in [story-comparison.csv](../templates/review/story-comparison.csv). Keep YouTube playback, original-footage and edited export timestamps distinct. Use primary evidence to resolve material omissions, contradictions and unsupported claims. Record unresolved material issues as holds with an owner and next action. Once the comparison is documented and material holds are resolved, open a fresh independent editorial review for the exact revision.
3. Consolidate the independently produced findings into one private Markdown report using `templates/review/consolidated-report.md` for the exact processed revision and manifest. Include technical and caption checks, legal and per-asset commercial rights, platform policy separately from YPP and advertiser suitability, the independent fact findings, separate visual and audio redaction tables, and sign-off or pending decisions. Preserve source and edit times separately and include audio transcript text only when verified. Keep the report and private logs out of viewer-facing files.
4. Include the comparison outcome and any access limits, holds and rechecks in the consolidated report. For any correction, generate a new manifest and report for the revised files, recheck changed files and affected variants, repeat the comparison for each revised cut before editorial review, and record the human decision. Deliver locally only after required gates pass.

## Standard viewer notice

Open each future documentary with the full-screen viewer notice in [graphics presets](../templates/graphics.json). Reuse `templates/disclaimer.png` as the first timeline shot with `card_image` and a 12-second duration. Shorts instead start with a suitable moving bodycam moment and do not prepend the standard notice. Generate captions and chapter times against the full timeline. Use a specific advance warning or qualification when the material requires it, including before the opening hook, and verify it in the finished edit. [YouTube documentary context guidance](https://support.google.com/youtube/answer/6345162) · [Pre-publication review guide](https://www.rcfp.org/resources/pre-publication-review-guide/)

Keep the consolidated report self-contained: put material findings, next decisions, and every audio and visual treatment directly in its tables with readable source and edit timestamps. Keep raw evidence in local files and use citations for verification.

Use everyday language in the consolidated report. Start with whether the current cut is ready to post, what is holding it and who owns the next action. Write findings as short statements and explain any technical term needed for a decision. Keep the complete redaction tables in this file. Label the original-footage time and the edited-video time separately.

Give every visual and audio redaction a separate **Why** column, including mutes and privacy cuts. Use a plain-language reason for the specific redaction, with the action in **What we did**.

Sort each redaction table by start time in the edited video, from earliest to latest. Name the video in each row because each cut has its own clock. Put entries without an edit time, such as thumbnail stills, at the end. Keep internal record IDs in the private working logs.

Keep a separate, stable redaction ID. Sort by edit start time or cut point. Put untimed rows last. Explain the specific reason for each treatment and mark undocumented reasons as unknown.

## Review and approve agency requests

1. Put the direct official request form or records contact in **Where to Request Footage** (Candidates column X) and the complete agency-facing text in **Full Request Draft** (column Y). Use the matching CSV template in `templates/review/records-request.csv` for local handoff. Research the incident date, location, agency and case or report number. Include the verified identifiers needed to locate the records and flag gaps in **Next action** (column W). Keep YouTube links, channel names and upload references in the research fields.
2. Wait for explicit user approval before sending. Return material changes to the draft or recipient for review. Check the submission tracker, agency receipts and available account history for duplicates. Prefer the official agency portal and use the agency's listed records email as a fallback. Request an itemized estimate before any billable work.
3. Use the dedicated media records email configured in the tracker's **Details** tab for new requests and accounts. Reuse an account registered to that address when available. When the agency offers account creation, set up an account even if guest submission is available. If a request was already submitted as a guest, use the portal's account setup or linking process without filing a duplicate. Use older accounts registered to the former info address only to track requests already filed under them. Follow the portal and browser tool's requirements for credential entry and verification. Keep passwords, verification codes and private request keys out of the repository and submission notes.
4. Track portal signup in **Triage decision**. Use **Portal signup required** when creating an account blocks an approved request. After verifying a submission, select **Already requested** and log the method, date and agency reference in **Next action**. When email bounces or a portal fails to confirm submission, record the blocker and keep the request open. Track approval and agency responses separately from submission.
