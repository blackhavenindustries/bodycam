---
name: bodycam-discovery
description: Run on-demand bodycam discovery, prepare records requests, check incoming agency mail and track commercial-use replies for downloaded or requested footage.
---

# Bodycam discovery

Exclude incidents centered on celebrities or public figures, including entertainers, professional athletes, prominent influencers, politicians and other publicly known subjects. Screen every central participant before deep research, ranking or drafting and recheck before filing, including resumed runs. Routine involvement of responding officials or attention generated solely by the incident does not establish public prominence. Use credible evidence to distinguish namesakes. Follow the [subject screening rules](../../../discovery/README.md#subject-screening), hold uncertainty and find replacements. No view count, cruiser behavior or reserve exception overrides this rule. Preserve existing filings and receipts.

Run in the Bodycam workspace. Keep artifacts private. This workflow covers discovery, approved records requests, and intake verification. It excludes editing, scheduling, uploads and Git operations.

1. Read the [discovery README](../../../discovery/README.md) and [official agency request workflow](../../../docs/production-workflow.md#review-and-approve-agency-requests). Locate the existing Candidates tracker and Details tab, available agency receipts and sent/account history, prior discovery runs and CSVs, and local source and intake inventories.
2. Check proposed leads against the tracker, receipts, agency releases, local inventory and prior runs before deep research. Use agency plus official case or report number where available. Compare date, place and other corroborated facts when a number is unavailable. Combine cameras and reposts of one incident. Hold unresolved identities and possible duplicates. Reuse dated research through the [local pipeline and memory](../../../discovery/README.md#parallel-discovery-and-request-drafting). Check current sources for new requests, releases or downloaded files.
3. Scout varied U.S. jurisdictions for sustained yelling, physical resistance, striking officers and kicking cruiser doors, windows, partitions or seats during arrest, handcuffing, placement, transport or intake. Start with uploads from 7–90 days before the run and widen as needed. As soon as a distinct candidate clears early dedupe, research verified YouTube metrics, observable footage and official case/custodian details in parallel. Use up to three independent research assignments alongside the coordinator. Scout by behavior, then search agency, date, location and names for alternate uploads. Keep earlier matched reposts in the sample and keep incident and upload dates distinct. Log the focal behavior and timestamp, original availability and potential for at least 12 substantive documentary minutes with camera overlap, privacy and context accounted for.
4. Score qualifying incidents out of 100 using the [published rubric](../../../discovery/README.md#score-out-of-100). Recompute a provisional shortlist as evidence arrives. Return ten distinct ranked incidents and up to five reserves. Rank one verified public view observation with its count as both mean and median and clearly label the single-upload sample. Leave cases with zero verified public counts unranked. Confirm unique uploads with frame, audio, scene or source evidence that they show the same focal footage. Leave unrelated coverage, recreations and compilations without attributable views out of the score. Separate Shorts and full edits as uploads, flag mixed formats, and save the channel, upload date, format, observation time, count and matching evidence. Report sample size, missing factors, mean, median, views per day, channel count and the highest-viewed upload. Injury and graphic imagery add no points.
5. Draft only cases with a Viral score of at least 50/100, verified identifiers, behavior evidence, official destination and a current duplicate and coverage check. Work on separate cases in parallel while discovery continues. Aim for ten complete drafts. Order by verified cruiser door and window kicking, then divider and seat kicking, then remaining ranked cases. Hold unranked and lower-scoring cases for research, including cruiser-kicking cases. Skip cases with complete local originals or an existing request for the same scope. Use the [full incident template](../../../discovery/README.md#full-incident-request-template) for bodycams with original audio, dashcam and in-car footage, and applicable incident and arrest reports. Ask for existing links first. Route complete accessible releases to intake. A public edit alone never requires a timestamp gap or narrows the request. For partial holdings, request all outstanding coverage. Broaden scouting as needed. Have a reviewer who did not draft the request check the incident and identifiers, official destination, scope, duplicate status, and exact no-fee language. Report any shortfall and specific blockers. Use the [local request template](../../../templates/review/records-request.csv) and the tracker fields specified by the official workflow. Keep YouTube references in research fields.
6. Present the exact drafts and recipients together for a single explicit batch approval. Before filing any new or resumed request, recheck the 50/100 minimum. Upon approval, recheck duplicates and submit every approved request that clears the account, eligibility and fee checks, in priority order. Follow the official workflow for the dedicated media records identity, account signup, and portal or official email submission. Request a free itemized estimate only and require the agency to pause before any billable work. Stop at payment, deposit or terms authorizing fees. Return material draft or recipient changes for approval.
7. Verify each sent request with a portal confirmation and agency reference or email Sent evidence. Record method, date, evidence and acknowledgment status. Keep approval, sending, agency acknowledgment and footage availability distinct. Check existing portal or mail history before retrying any unclear submission. Record the next follow-up date using the agency's stated estimate or deadline when available. Refresh it on a material response. Record whether the request is awaiting acknowledgment, awaiting release, partially released, or blocked, with the reason and next action.

### Commercial use

On every confirmed request, authorized agency inbox check and release intake, follow [reply tracking](../../../discovery/README.md#track-commercial-use-replies). Apply it to the entire open queue, including older releases and replies in new threads. For a mail-only check, skip scouting and drafting. Use the Video Request Tracker's Commercial Use tab. Resolve columns by header on every read and write. Commercial-use basis is beside Triage decision on Candidates. Preserve the separate Details entries for releases without a confirmed candidate.

Include the [commercial-use questions](../../../discovery/README.md#commercial-use-and-release-conditions) in every new request. Check the restrictions, their legal or licensing basis and the no-fee language during independent review. Record replies in the request log and update the tracker's commercial-use basis with the source. Leave unanswered terms unconfirmed.

### Manage filing tabs

Track the tabs opened for each case and each separate video or report form. As soon as a submission is confirmed, save its reference or Sent evidence, update and read back the tracker, then close its confirmation and any finished setup or duplicate tabs. Keep shared account pages until all dependent checks are complete. Preserve unsent work, uncertain submissions and unrelated tabs.

Keep all filing tabs requiring human action together in one expanded Chrome group named **Bodycam - Needs attention** in the verified Blackhaven profile. Reuse that group across runs. Keep the filled form intact for each outstanding action, including CAPTCHA, verification or a fee decision. Never accept fees. Identify each case, form and required action in the handoff. After the user acts, recheck receipts before retrying, close resolved tabs promptly and verify the remaining group membership. If grouping is unavailable, preserve the tabs and report the limitation.

## Model routing by stage

Before each assignment, select the exact project profile, model ID and reasoning effort in [routing.csv](routing.csv). Verify the active settings against the project profile. If the coordinator differs, delegate coordination to Sol low. Launch delegated work in isolated contexts. Keep the independent reviewer separate from every drafter. The coordinator owns the shared queue and can batch related cases within a role. Run independent checks concurrently, then reuse available slots for drafting and review.

| Stage | Required profile | Assignment |
| --- | --- | --- |
| `planning` | bodycam_sol_low | Coordinate the run, check tracker, history, receipts and local holdings, and resolve duplicates. |
| `scouting` | bodycam_terra_low | Find leads by behavior. Collect agency, date and location clues for screening. |
| `subject-screening` | bodycam_terra_low | Check central subjects for celebrity or public roles before deep research and again before filing. |
| `identity-review` | bodycam_sol_low | Resolve namesakes and uncertain identities with corroborating sources. Hold unresolved cases. |
| `audience` | bodycam_terra_low | Collect dated counts, channels, formats and alternate uploads in batches. |
| `footage` | bodycam_terra_high | Verify focal overlap, behavior, dialogue, timestamps and coverage in context. Mark playback gaps. |
| `agency` | bodycam_sol_low | Verify incident, custodian, current destination, releases, full incident coverage and eligibility. |
| `story` | bodycam_astra_low | Assess story turns, opening and thumbnail evidence for competitive cases. |
| `score-calculation` | Local tools only | Use discovery_pipeline.py for metrics, points, ties and reserve order. |
| `ranking` | bodycam_sol_low | Check outliers and incomplete contenders. Complete material reviews or mark the order provisional. |
| `draft-generation` | Local tools only | Generate standardized text from cleared inputs with the local pipeline. |
| `drafting` | bodycam_sol_low | Verify and refine scope, identifiers, recipient and no-fee wording for each draft. |
| `independent-review` | bodycam_astra_low | In a fresh context check exact drafts, evidence, destinations, duplicates and fee restrictions. Recheck changes. |
| `approval` | bodycam_sol_low | Present exact requests together. Record the user's decision and return material changes for approval. |
| `accounts` | bodycam_sol_low | Verify the designated identity, register or sign in and check prior portal history. |
| `fee-review` | bodycam_astra_low | Interpret fee notices and terms before acceptance. Identify deposits, pre-estimate charges and payment obligations. Never authorize charges. |
| `filing` | bodycam_sol_low | Recheck screening, approval and fee gates. Submit centrally and verify receipts before retrying. |
| `tabs` | bodycam_sol_low | Close confirmed tabs and maintain the single attention group. |
| `mail` | bodycam_terra_low | Classify incoming receipts, correspondence, costs and releases during authorized checks. Flag ambiguous matches. |
| `follow-up` | bodycam_sol_low | Reconcile references and dates, identify pending actions and handle approved follow-ups. |
| `download-queue` | bodycam_sol_low | Match releases to cases and supervise the local queue, retries and access holds. |
| `transfer` | Local tools only | Use local transfer tools for authorized downloads and resumable transfers. |
| `integrity` | Local tools only | Check inventories, bytes, SHA-256, archives, documents and media using local tools including FFprobe. |
| `intake` | bodycam_sol_low | Reconcile verification results, missing files, coverage and reuse restrictions. |
| `tracker` | bodycam_sol_low | Write and read back by Case ID, preserve controls and document pending handoffs. |
| `memory` | Local tools only | Use the Python pipeline to maintain local SQLite research history. |
| `report` | bodycam_sol_low | Reconcile the audit, summarize evidence and gaps, save run artifacts and update the checklist. |
| `escalation` | bodycam_astra_medium | Review only the unresolved identity, sensitivity, evidence, fee or legal question. Document remaining uncertainty. |

Use the [execution audit](../../../discovery/README.md#execution-audit) from the first assignment through each resumed run. Check routing before presenting drafts, filing and reporting. Keep user approval, CAPTCHA completion and fee decisions with the user. An audit result never grants permission to send or pay.

Send concise handoffs with Case IDs, source links, timestamps, findings and open questions. Reuse verified observations and refresh changed evidence. For an unresolved decision, send only the disputed evidence and question to the escalation profile. Record the reason, finding and remaining holds, then return to the original stage. Never substitute escalation for missing evidence, independent review or user approval. If the required profile or effort cannot be selected or verified, report the gap, preserve the handoff and continue unaffected work.

## Download and verify releases

1. Match a release to its case and request. Build the download queue from the agency's visible file list or archive listing. Record the request reference, stable file identifiers or names, and published byte counts when available. Keep tokenized links and access keys out of the queue and tracker.
2. Save files in the case's local source folder. Reuse entries already verified against the current inventory and resume partial transfers where the server supports it. Retry transient failures with a bounded retry limit. Preserve accurate counts for partial releases. Put expired or missing links, access blocks, fees, and unresolved file mismatches on the review list with their next action.
3. Before marking a release downloaded, match local files to the inventory, compare available byte counts, test archive integrity, check media or document readability, and record SHA-256 hashes. Keep a release pending verification if any expected item is missing or fails a check. Update and read back the tracker by Case ID. Record complete downloads separately from unresolved coverage or reuse rights.

## Save the run

Use a private local directory under discovery/runs/<date>-<run>/ with a YYYY-MM-DD date and unique run identifier. Resume it after approval. Save ranked-cases.csv with case identities, source links, metrics, ranking and runtime rationale, availability and next actions. Save research-notes.md for searches, duplicate checks, holds and exclusions, request-drafts.csv for exact texts and recipients, and submission-log.md for approval and verified request outcomes. Keep credentials, verification codes and private request keys out of artifacts.

Read back tracker updates by Case ID and preserve native controls. If tracker access or write verification fails, record pending updates in tracker-handoff.csv with Case ID, field, proposed value and evidence. Record unavailable checks and hold affected submissions when duplicate status remains unverified. Update MASTER_CHECKLIST.md after verification with a summary that omits private request details. Return links to the local results, the ranked count and ready drafts or submission outcomes.
