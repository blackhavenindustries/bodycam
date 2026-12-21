# Run bodycam discovery

Open Codex in the Bodycam workspace and say **Run bodycam discovery**. The [bodycam-discovery skill](../.agents/skills/bodycam-discovery/SKILL.md) ranks new U.S. cases, saves a private dated run under discovery/runs/, and presents any verified drafts together for approval before sending.

Search for escalation during arrests and transport. Rank verified incidents with the 100-point score below and report the underlying YouTube counts. Verify availability of agency originals separately. For a reference-only search, stop after saving ranking and matched uploads.

## Full incident request template

Use this wording for new emails and portal requests. Include verified location and case details when available. Use the dedicated requester signature and any identification the agency requires. If the portal has no subject field, include the date and location in the body.

> Subject: Public records request — [date] — [location] — [case number if known]
>
> Hello,
>
> I’m requesting public records for [incident and lookup identifiers].
>
> If any requested records are already available, please send the existing links first and avoid processing those records again.
>
> Please provide the complete incident recordings, including body-worn camera video with original audio from all relevant responding officers, dashcam and in-car recordings, and any applicable incident and arrest reports.
>
> Please apply required redactions and omit unrelated personal information.
>
> Please confirm whether any restrictions apply to editing, redistribution, publication or commercial monetization, and identify any applicable statutory provisions, licensing requirements or release conditions.
>
> Electronic delivery only, with a $0 limit. I do not authorize fees, deposits or billable work. If costs may apply, please send a free itemized estimate only and wait for my written approval.
>
> Thank you.

Request full coverage from initial contact through the end of the response, including transport and intake when applicable. A public edit or timestamps used for scoring do not narrow a request. No proof of a missing camera interval is required. Ask for links to existing releases before requesting new processing.

Leave `request_scope` absent or blank for the default. Use a specific override only for a user-directed limit, agency requirement, privacy restriction, or to avoid duplicating records already held or requested. For partial holdings, seek all outstanding coverage. Route complete accessible releases to intake. Preserve prior filings and review any material change to a pending draft before seeking fresh approval.

## Commercial use and release conditions

Keep the restriction question and the request for its legal or licensing basis together in every draft. Request a free estimate only. If preparing it could cost money, stop before any work. Never accept fees or deposits without separate written approval.

Record the agency's response and supporting references in `Reuse terms or restrictions`. Keep unanswered questions marked unconfirmed, even after delivery.

## Track commercial-use replies

1. At confirmed email or portal filing, register each inquiry in the **Commercial Use** tab of the Video Request Tracker. Record the exact Case ID, agency, reference, destination, local sent date, actual Sent or portal receipt ID, verified thread ID when available, and source. Keep separate requests and replacement sends distinguishable. Preserve previous failures. Never create a second inquiry merely because the footage arrives. For unmatched deliveries use a stable release key and link to Details pending reconciliation.
2. During each requested mail check and intake, Terra low checks Gmail including Spam and archived mail. Read all pages of new mail since the last successful check with a date overlap, plus open threads, agency domains, subject variants, references, delivery failures and portal notices. Check authenticated portal messages when needed. Verify the sender and scope. Inspect fresh text and relevant attachments separately from quoted requests. Classify only what the agency actually says. Escalate unclear or conflicting restrictions to Astra medium with the disputed excerpt and source. Preserve any existing restriction until resolved.
3. Sol low runs the [local reconciliation helper](reuse-tracking.md) on private snapshots. Inspect every unmatched event and reconcile by Case ID and release reference before writing. Retain dated evidence in the private log. Write the exact reply ID, response date and summary, applicable conditions and next action. Preserve existing evidence and formulas. Mirror the result in **Commercial-use basis** beside **Triage decision** on Candidates or the corresponding Details entry. Resolve columns by header and rows by stable identifiers. Verify readback. Keep a local handoff for any failed update.
4. Store dates as ISO text. Copy the **Follow-up** formula from the preceding row with relative references for new entries. Set **Follow-up date** seven calendar days after sending for unanswered and automated replies. Flag due inquiries separately from the response status. Failed deliveries need contact verification immediately. Never resend or follow up without approval. A fresh reply can arrive after the due date or after release. Recheck previously resolved rows for new evidence too.
5. Report confirmed answers, restrictions, failures, unclear replies and due items. Silence, release, payment, acknowledgments and automatic replies confer no clearance. Explicit absence of agency restrictions addresses only that agency's conditions. Keep copyright, third-party rights, privacy, legal review and human release decisions separate.

## Execution audit

For every discovery run, copy the [audit template](routing-audit-template.csv) to the private run folder as `routing-audit.csv`. Resume the same file after approval. Use the [stage assignments](../.agents/skills/bodycam-discovery/SKILL.md#model-routing-by-stage) and [exact model settings](../.agents/skills/bodycam-discovery/routing.csv) before launch.

Record one row per stage and worker, batching Case IDs with a space or using `batch` for shared work. Use a stable worker or context ID in `assignment` across stages so the reviewer can be distinguished from the drafter. Record the actual profile, model and effort from the launch record. For local tools use `tool,none,none` and identify the command in the evidence. Cite a private run artifact or research-notes.md entry with the outcome. Never include secrets or access links.

Use `completed`, `blocked` or `unverified`. Include a reason for holds and for every escalation. Preserve earlier findings in research-notes.md when correcting a row. Never fill unknown settings from the expected policy. Run the following check before presenting drafts, filing or reporting.

```powershell
python discovery/routing_audit.py "discovery/runs/<run>/routing-audit.csv"
```

Resolve findings or hold affected cases and report the gap. Check the stage list against work actually required for the current phase, including an independent review of every proposed draft. The validator checks recorded rows, so a partial audit can pass without covering later stages. It cannot launch models, independently observe the runtime or establish that an omitted check happened. Keep human approval separate.

## Subject screening

Before collecting metrics, check the identity and public role of each central subject using the incident source and credible reporting. Exclude celebrities and public figures, including locally prominent figures, even when they are one of several central subjects. Ordinary responding officials and incidental mentions do not disqualify a case. A viral arrest alone does not make someone a public figure for this editorial screen.

Record `subject_status` as `private`, `celebrity`, `public-figure` or `uncertain` in the case review. Cite the basis in research notes. Only explicitly screened `private` cases can rank or enter the draft queue. Missing or unclear status stays on hold, including older runs. Replace excluded leads before building the top ten and reserves. Recheck before filing.

## Parallel discovery and request drafting

1. Check the tracker, receipts, agency releases, local files and [prior run history](runs/) before investing in a lead. Use an official case number and canonical agency name when available. Record uncertain identities and known duplicates as holds.
2. Research audience, observable footage and official incident/custodian details in independent assignments while the coordinator scouts and reconciles cases. Save dated sources as they arrive. Reuse public agency destinations from prior evidence and verify that they still handle the requested scope. Refresh view counts for the current run.
3. Recompute the shortlist whenever new evidence changes a case. Keep the top ten and five reserves for research. Draft only verified cases scoring at least 50/100.
4. Review the exact drafts and destinations independently before batch approval. Put door and window kicking first, followed by divider and seat kicking. Recheck duplicate requests and coverage before approved submission. Use the [full incident request template](#full-incident-request-template) with its $0 limit.

The offline helper uses Python's standard library. Run it on snapshots at any point, using a new output directory for each pass. It processes independent cases concurrently and writes the ranking, ranked draft queue and draft blockers. Track external checks and submit approved requests through the existing workflow.

```powershell
$batch = 'discovery/runs/2026-12-16-us-bodycam-batch-4'
py discovery/discovery_pipeline.py --cases "$batch/ranked-cases.csv" --uploads "$batch/matched-uploads.csv" --output discovery/runs/2026-12-16-batch-4-replay
py discovery/discovery_pipeline.py --lookup 'Troy Police Department'
```

Each pass stores a research snapshot in private local SQLite memory under `discovery/runs/`. Use `--memory` to select an isolated database for testing. Search by agency or Case ID before starting research. Prior destination, scope, observation date, evidence and hold reasons support reuse. Verify current tracker, sent history and local holdings before clearing a request. Keep real runs, research memory, credentials and private links out of Git.

For current runs, supply `--review case-review.json` with a map keyed by Case ID. For draft generation, supply case date, agency, lookup identifiers, custody evidence, case evidence and official public destination in the cases CSV. Omit review fields that are unavailable. Example with fictional identifiers follows.

```json
{
  "EXAMPLE-ID": {
    "official_case_number": "2026-00123",
    "subject_status": "private",
    "incident_verified": true,
    "behavior_evidence": "Verified focal footage at 1:14",
    "destination_evidence": "Agency records page checked on 2026-12-16",
    "duplicate_check": "Tracker, receipts, sent history, releases and local inventory checked on 2026-12-16",
    "disposition": "eligible",
    "editorial": {
      "kicking": {"level": 2, "evidence": "Repeated door kicking at 1:14"}
    }
  }
}
```

Use a disposition such as `existing-request`, `complete-originals`, or `hold` with a `hold_reason` when a case should stay out of the filing queue. Use `duplicate` or `identity-hold` to exclude a case from both ranking and filing. Draft generation requires a documented current check and eligible disposition. The historical replay example without a review file holds every case for subject screening. Supply a reviewed file with `--review` to generate rankings. Generated drafts need exact draft approval. A rerun preserves the original inputs and creates a new snapshot.

### Score out of 100

**Minimum for new requests: 50/100.** Use the reported Viral score, including only points supported by evidence. Recheck before filing, including resumed drafts. Keep lower scores and unranked cases in research until they qualify. Cruiser kicking affects priority only among eligible cases. Continue tracking existing filings regardless of score.

| Factor | Points | Calculation or evidence |
| --- | ---: | --- |
| Mean views | 25 | Log scale, capped at one million |
| Median views | 15 | Log scale, capped at one million |
| Views per day | 10 | Median of observed views divided by days since upload, log scale capped at ten thousand |
| Cruiser kicking | 15 | Brief verified kicking earns half. Repeated, sustained or materially consequential kicking earns full points. |
| Resistance and escalation | 10 | A distinct escalation earns half. Sustained resistance or multiple distinct escalations earns full points. |
| Yelling and dialogue | 10 | A brief verified exchange earns half. Sustained or especially consequential dialogue earns full points. |
| Story progression | 5 | One supported turn earns half. A clear sequence of meaningful turns earns full points. |
| Thumbnail and opening | 5 | One usable, truthful visual or opening earns half. Evidence for both earns full points. |
| Performance across channels | 5 | Each distinct matched channel after the first earns 1.25 points, up to five channels. |

Log-scale points equal the factor weight times the ratio of `log(1 + value)` to `log(1 + cap)`, limited to the weight. Use at least one day for views per day and show count coverage for that metric. Review editorial factors at levels 0, 1 or 2 with a citation or timestamp for each, where 0 records a reviewed absence. Blank means unreviewed. The score shows known points out of 100 and provisional results show missing factors and evidence coverage. Compare close cases after completing outstanding reviews. Ties favor better coverage, then higher mean views, then stable Case ID. One upload qualifies with a single-upload label. Cases with no verified public view counts stay unranked. Original availability and acquisition difficulty stay outside the score.

# OPRAmachine bodycam discovery

Run from the Bodycam workspace with Python 3.12 or newer. No third-party dependencies are required.

```powershell
py scripts/discover-bodycam.py --check-links --output discovery/live.csv
py scripts/discover-bodycam.py --offline --reviewed discovery/bodycam-candidates.csv --output discovery/ranked.csv
```

OPRAmachine's [API help](https://www.opramachine.com/help/api) documents search Atom feeds and JSON metadata. No numerical quota was published in the indexed help. The script waits two seconds before each sequential call, examines up to 12 unique requests by default, stops discovery on HTTP errors, and reports Retry-After when supplied. It uses public GETs and bounded reads. On December 4, 2026, the live Atom endpoint returned HTTP 403. The separately advertised requests subdomain failed TLS validation. The starter CSV comes from indexed agency replies.

Automated matches are leads for review. The parser checks inbound correspondence for media and release signals. Scores are editorial estimates based on subject and reported sequence. Sort order gives precedence to reachable media, a confirmed zero fee and a known duration of 20 minutes or more, then score. Exact request paths and known agency/case pairs are deduplicated. Enter a reviewed duration as a number of minutes followed by “min.” Use distinct source intervals for editorial coverage when cameras overlap. Eight minutes of documentary material needs a scene review. A successful byte probe establishes only that a server returned media or archive bytes. Axon invitations with recipient restrictions require a fresh, authorized release. Empty download URLs in the starter CSV reflect links unavailable in full or gated in the indexed source.

Agency release, previous fees, and reuse permission are separate facts. Unknown fees do not establish a free release. Mount Laurel's GO-17-01 describes release controls, with third-party commercial reuse unconfirmed. The other listed agencies also lack a verified grant for these releases. NJ OPRA's statutory commercial-purpose certification and exceptions are separate from rights to publish a particular recording. [Mount Laurel policy](https://assets.opspolice.network/resources/agency/115/community/document/agency-115-document-jlQXO4hCCVXZhxM6.pdf#page=19) · [NJ OPRA statute](https://nj.gov/grc/laws/act/) · [NJ request forms](https://www.nj.gov/grc/public/complaints/forms.html)

Manual availability check on December 4, 2026: the South Orange request stalled at Cloudflare browser verification. Direct checks of all seven request pages returned HTTP 403. Indexed copies expose only partial Drive and SharePoint URLs. Zero candidates were verified by an actual footage download. Keep these records as research leads until a download succeeds.

Browser retry: South Orange and Morris County request pages loaded. SharePoint directly confirmed expiry. All three South Orange Drive URLs reached a Google account verification prompt. No footage download succeeded.
