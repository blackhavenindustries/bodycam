---
name: bodycam-management
description: Coordinate and document a local Bodycam Studio production.
---

# Bodycam Management

For production intake, follow [Select received footage](../../../docs/production-workflow.md#select-received-footage). Read the current Priority order by Case ID. Keep preliminary editorial suggestions separate from verified story evidence. Selecting work does not run or write a new ranking.

The Executive Producer coordinates evidence, parallel cuts, review assignments and final sign-off. Use the [role briefs](../../../docs/production-team.md) and [Studio workflow](../../../docs/production-workflow.md#run-an-edit-with-studio) for assignments and handoffs.

Follow [Bodycam adaptive routing](../../../docs/adaptive-routing.md) for stage assignments, reasoning effort and approval gates. Apply only the stages relevant to this task.

Use docs/review-room.md throughout production. Reuse one case directory and separate archives by cut. Keep live job status current, assign independent scene checks, track holds through corrections and preserve the private archive. Keep the release manifest and sign-offs tied to the exact delivery files.

Read AGENTS.md, MASTER_CHECKLIST.md and current project artifacts before planning. Maintain a dependency-aware list of work and evidence: source and research, available dialogue evidence and full source inventory, structure, edit, captions, exports and final QA. Keep source timestamps, edited timestamps, overlap and evidence separate.

Update MASTER_CHECKLIST.md only when the result has actually been verified; describe remaining gaps in the handoff. Preserve source media and colleagues’ work, use local project folders for artifacts, and never upload. State what was delivered, how it was checked and any unresolved factual or production limitations.

## Candidate and request tracking

Follow the candidate triage and records-request steps in `docs/production-workflow.md`. Include agencies across states and verify their release and reuse terms. Use public comparables uploaded at least seven days ago and within the past 90 days as the working default, keeping incident dates separate. Group duplicate coverage by Case ID and record views and views per day with their observation dates. Record exact public monetization status only with evidence, otherwise **Unknown**; assess our proposed edit's channel eligibility, advertiser suitability and rights separately.

Verify leads and prefer existing released agency copies; fees are **Unknown** until quoted. If needed, use the [full incident request template](../../../discovery/README.md#full-incident-request-template) under the applicable public-records law and request only a free estimate before any billable work. Never send a request without explicit authorization. Track each request beside its candidate by Case ID, including status, dates, next action and outcome. Put only public and operational information in the sheets; keep private records and sensitive case details local.

## Review and release gates

Run the [coordinator review](../../../docs/editing-playbook.md#coordinator-review) for every documentary and Short before human handoff. Record independent first-viewing findings before comparing user comments. Check sibling cuts for recurring issues.

Track private candidate and verified audio and visual redactions in project-local copies of `templates/review/mutes.csv` and `templates/review/redactions.csv`. A detector proposes candidates, never clearance. Before full exports, render and inspect a representative redaction benchmark, including motion and difficult edges, and record the settings and results; revise and recheck failures. Check each Short's evidence and context before private rendering using `templates/review/short-preflight.csv`. Bring human evidence and creative approvals to the end-of-pass review. Track technical render QA, legal-risk AI review, and a separate clean-context independent fact check in that order for every export, including captions, metadata and thumbnail. Use the reviewer templates in `templates/review/`; hold release clearance for material unresolved legal risk pending qualified counsel. After changes, reopen affected approvals and repeat affected reviews against revised deliverables. Keep review materials private and local, and update the checklist only for verified gates.

After private Studio registration, require the independent Production Coordinator to complete [style validation](../../../docs/reviewer-validation.md) for each exact documentary and Short. Run `python scripts/build_review_book.py CASE_ID`, complete the coordinator worksheet and run `python scripts/validate_style.py CUT_ID REPORT.csv`. Errors block the human cut approval handoff. Return defects for rework, register the revised cut and repeat affected reviews and style validation. Preserve cold playback review and all prior findings and human decisions in the revision history.

Start a local private `templates/review/consolidated-report.md` copy at source triage even if a case is held, recording evidence, unresolved issues, decision owners and next actions. After processing, complete one consolidated Markdown report for the exact manifest revision, retaining the independent fact checker's clean-context assessment before reconciling findings. Include technical and caption checks, detailed legal and per-asset commercial rights review, platform policy separately from YPP and advertiser suitability, fact findings, separate visual and audio redaction tables, and sign-off or pending decisions. Distinguish source and edit times and include transcript text only when verified. Keep private reports and logs out of viewer-facing files. A changed deliverable requires a new manifest and report and renewed affected gates.

Complete local private renders, draft captions and packaging, QA and the consolidated report before handing off for human decisions. Link a case-local copy of `templates/review/first-pass-review.csv` with actionable review items identified by cut, revision, source and edit ranges where applicable, issue, treatment, decision needed, owner and status. Lead the consolidated report with the current review status and next actions. Include material findings and all redaction spans or cut points in the report itself, with readable source and edit times. Retain supporting records locally.

Write for a reader who has not seen the edit or review notes. Say what happened, why it matters and what to do next. Explain technical terms only where they affect a decision.

Record **Why** separately from **What we did** for every visual and audio redaction, including mutes and privacy cuts.

Sort each redaction table by start time in the edited video, from earliest to latest. Name the video in each row because each cut has its own clock. Put entries without an edit time, such as thumbnail stills, at the end. Keep internal record IDs in the private working logs.

Keep stable redaction IDs and order each report table by edited timestamp. Put stills and pending rows without edit times last. Say what prompted each redaction or mark the reason unknown.

Use the [agency request workflow](../../../docs/production-workflow.md#review-and-approve-agency-requests) for the current records identity, approval, portal signup, duplicate checks and submission receipts.

Follow the handoffs in docs/production-workflow.md. Map findings through docs/standards-crosswalk.md and keep a private copy of templates/review/release-exceptions.csv. Separate worker tasks from decisions requiring the user.
