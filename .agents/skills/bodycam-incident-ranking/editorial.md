# Editorial review and reuse

Run after scoring. Use the scored Priority order to select the first ten active cases. An incident whose Status starts with `Hold.` stays on Priority and receives no editorial cells. The first five active cases receive a compact review in Priority column F and a structured package in **Top 5 Editorial**. **Top 10 Deep Review** holds the director and skeptic findings, challenged cases, and final decision. **Predicted Interest Timeline** lists the forecast as separate rows for completed reviews. These rows are editorial judgments about a proposed cut. They do not measure audience retention.

## Evidence and independent review

Work from footage authorization, verified timed evidence and accessible competitor playback. Keep public reach and the edit decision grounded in their respective evidence. Mark unavailable scenes or uploads, missing context and unresolved privacy concerns explicitly. Use the director and independent skeptic route in the project instructions. The skeptic checks each proposed top-five choice against an active challenger from positions six through ten when that cohort exists, challenges weak context or packaging, and identifies duplicate scenes or a weaker payoff. Record each reviewer's finding and the coordinator's decision and rationale. Give a reason when there are too few active cases to form a challenger cohort. The decision can call for rescoring or a new evidence pass. The editorial export itself does not change the scoring or move cases. An unresolved claim cannot become fact through review.

Recommend a cut length from supported, unique scenes. Explain cuts shorter than the twelve-minute target. Use an exact physical camera label and source elapsed range for each candidate opening, sequence beat and Short. Describe the angle choice, switch or hold in the cut note. Use a single source elapsed time for a thumbnail frame. Record overlap on the incident clock locally. Keep that clock, each camera's elapsed time, and proposed edit time distinct. Explain each forecast level from 1 (likely lull) to 10 (highest expected interest) using the verified moment and its role in the cut. Explain a competitor weakness from an inspected edit and identify the reviewed video ID in the notes. State playback or matching limits when evidence is missing.

Restrict exported text to disclosure-safe summaries, neutral camera labels, public video IDs and case IDs. Keep private source and case paths, transcripts, raw dialogue quotes, usernames, identities and private portal links out of the plan fields used by the workbook. Reviewer identifiers are local aliases and are used to check reviewer independence. Only their findings are exported.

## Saved plan

Save a JSON object keyed by Case ID at `research/editorial-plans.json`. Each value has these fields.

| Field | Content |
| --- | --- |
| `text` | Brief disclosure-safe review for Priority F, including the best verified opening and locator, sequence and payoff, thumbnail, viable Shorts and competitor opportunity or limit |
| `content` | Current capacity `content_fingerprint` of the distinct source set |
| `competitors` | Unique YouTube IDs actually reviewed, which may be a subset of the current matched sample |
| `reviewed` | ISO review date |
| `inputs_fingerprint` | Value returned by `review_fingerprint(case, matched_video_ids)` using the canonical case object and all currently matched IDs |
| `director`, `skeptic` | Objects with distinct `reviewer` aliases and an evidence-based `finding` each |
| `challengers`, `no_challenger_reason` | List of active positions six through ten as `case_id` and `reason` objects, or an empty list and a reason when there are fewer than six active cases |
| `resolution` | Final editorial decision with rationale |
| `timeline` | At least one point with `edit_at`, `camera`, source elapsed `at`, integer `interest` from 1 to 10, and `reason`. Edit positions must increase. |

Cases in active positions six through ten can complete the deep queue and forecast without reviewer or challenger fields. First-five plans require reviewer, challenger and resolution fields, plus the following package.

| Field | Content |
| --- | --- |
| `titles` | Three distinct titles supported by the evidence |
| `openings` | Three source clips with `camera`, `at`, `end`, `beat`, and `cut` |
| `runtime`, `runtime_reason` | Proposed documentary or shorter-format runtime and supporting rationale |
| `sequence` | Ordered documentary or shorter-format clips using the fields from `openings` |
| `thumbnails` | Three concepts with `camera`, exact source frame `at`, and `concept` |
| `shorts`, `no_shorts_reason` | Up to five clips with `camera`, `at`, `end`, `opening`, `context`, `payoff`, and `cut`. An empty list needs a reason. |
| `competitor_weaknesses` | Observed weaknesses by video ID and coverage or playback limitations |
| `failure_risk` | The main reason the proposed edit could fail |

Use `HH:MM:SS` timecodes, with optional three-digit milliseconds. Use simple labels such as `Camera B`. For example, a sequence clip could be `{"camera":"Camera B","at":"00:02:13.450","end":"00:02:32","beat":"A second account clarifies the event order.","cut":"Switch from Camera A to B after the question so the response is uninterrupted."}` A forecast point could be `{"edit_at":"00:01:08","camera":"Camera B","at":"00:02:13.450","interest":4,"reason":"The second account reframes the opening question."}`

## Cache and verification

Reuse a review only after checking current source authorization and comparing its saved source fingerprint and editorial inputs fingerprint. The latter includes stable case details and evidence rows, bytes of workspace-relative evidence files when present, and the complete matched YouTube video ID set. A changed source, case evidence or upload set reopens the review. Pure view or observation-date refreshes and rank movement alone preserve the review. A legacy plan with the old four fields appears as incomplete and needs a current fingerprint and structured review. Keep historical reviews and source timecues in a private local record before replacing entries. Reuse or reconsider plans keyed by Case ID when rankings change. A case newly entering the first five needs the complete package.

Keep transcript, scene, camera and audio analysis artifacts private under `work/`, keyed by SHA-256 of the authorized footage bytes. Reuse those artifacts for verified exact copies when source authorization and analysis settings still apply. Review scene alignment for new camera overlaps and regenerate affected artifacts for changed source bytes or analysis settings. Renew the creative review for changed case evidence or competitor coverage while reusing unchanged source analysis. Keep source cache entries and raw evidence out of workbook cells and Git.

Run `python scripts/ranking_sheet.py` and compare the data for all four tabs against the final ranked active IDs. Confirm Priority column F starts after Format eligibility, selection skips holds, stale cells are cleared, timestamps identify the correct clock, and only supported assets appear. For incomplete or invalidated plans the export shows the reason and leaves detailed creative cells empty. None of these outputs approves a cut for release.
