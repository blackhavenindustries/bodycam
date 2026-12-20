# Production changes and operating standards

December 17, 2026 · Use with the [workflow](production-workflow.md), [playbook](editing-playbook.md), [team](production-team.md) and [Studio](studio.md). Each row corresponds to the original retrospective number. The middle column describes the starting point, including features already present. The last column is the operating instruction. A reviewer performs the checks unless a Studio control or script is named. A saved note never grants approval.

## How to apply the retrospective

The [recommendation crosswalk](standards-crosswalk.md) extends these same 81 records. Keep existing identifiers when a recommendation spans several checks. Search for R01–R81 to find the new decision, operating rule and evidence. Stable standard numbers and retrospective numbers are separate. Treat completed historical checks as historical, never as proof about changed work.

## Coordination

| ID | Before | Current instruction |
|---|---|---|
| 1 | Case work sometimes returned to the master chat. | Keep one named worker per case through revisions. The master tracks ownership, dependencies, holds and handoff. |
| 2 | Issues reached the user before discovery. | Coordinator takes responsibility for the complete export and reports remaining gaps before user review. |
| 3 | Existing comments could bias a first watch. | Record first impressions and timecodes before opening previous feedback. Then reconcile all notes. |
| 4 | Shorts received uneven coverage. | Log a separate normal-speed, sound-on watch for every documentary and Short revision. |
| 5 | Editors sometimes verified their own work. | Assign a fresh reviewer to replay each repair and adjacent transitions on the new export. |
| 6 | Lessons accumulated informally. | After each cycle append the symptom, cause, fix, verification and scope to the local lessons log. Keep proposed policy changes distinct. |

## Source and story

| ID | Before | Current instruction |
|---|---|---|
| 7 | Playback problems could look like scarce material. | Inventory every authorized track and angle, verify playback and calculate usable unique coverage before setting a case aside. |
| 8 | Overlaps were recognized. | Map each event to clock, camera, source in/out, audio, overlap, unique detail and edit in/out. Count simultaneous time once. |
| 9 | Twelve minutes was the target. | Prefer about 12 substantive minutes. Cut low-value time even if the result is shorter. Document a shorter cut with the coverage calculation and reasons for exclusions. |
| 10 | A jump could hide why events changed. | At each transition identify the trigger, action and consequence. Bridge only with supported context. |
| 11 | An officer’s later explanation could be mistaken for a filmed event. | Trace the earliest observation, later account and response separately. Attribute what was reported. |
| 12 | Aftermath was sometimes missed. | Inspect available transport, booking, investigation and dispositions for relevance and privacy before choosing the close. |
| 13 | A trim could remove the meaning of an answer. | Preserve question, answer, reaction and necessary lead-in as an exchange. Review any omission against the original. |

## Sound and pacing

| ID | Before | Current instruction |
|---|---|---|
| 14 | The audio scanner defaulted to one second. | Run audio-audit.py on every export. Its default minimum is now 0.8 seconds. Inspect flagged intervals and listen for missed gaps. |
| 15 | A quiet interval had no consistent diagnosis. | Record intentional pause, source silence, agency protection, editing fault or dead time and its disposition. |
| 16 | Picture speed could affect speech. | Mix narration at native speed after retiming picture. Compare the delivered read with the original take. |
| 17 | Visual beds were sometimes timed first. | Measure the final voice take and fit relevant action to it, checking both ends. |
| 18 | Searches and walks sometimes dragged. | Keep meaningful action. Trim, accelerate with disclosure or narrate repetitive time only where justified. |
| 19 | Dialogue was protected in principle. | Listen through every cut for clipped syllables, lost responses and unnatural handoffs. |
| 20 | One decoder failure could end review. | Check tracks, alternate decoding, separate synchronized audio and the actual listening device. Record unresolved failures. |
| 21 | Sampling could miss an audio issue. | Listen end to end on headphones at normal speed. Log device, coverage and any interruptions. |
| 22 | Source mutes were already required under narration. | Check both mute edges, restore meaningful speech and retain underlying protections. |

## Claims

| ID | Before | Current instruction |
|---|---|---|
| 23 | Evidence could be assembled after a challenge. | Before rendering, log each factual line, edit time, source locator, type, status and reviewer. Reconcile final times after export. |
| 24 | Allegations and observations could blur. | Distinguish visible, audible, officially reported, alleged and unverified evidence. Record conflicting accounts. |
| 25 | Fabrication was prohibited. | Have an independent investigator challenge every explanatory line. Remove or qualify unsupported assertions. |
| 26 | Confidence could exceed the source. | Attribute conclusions to the reporting party in the spoken line and caption. |
| 27 | Outcomes were tracked unevenly. | For each person separate allegations, arrest, charges, convictions and disposition. Mark missing outcomes unknown. |
| 28 | Unclear speech was protected. | Preserve [unclear] and protected mutes. Do not infer missing words or intent. |
| 29 | Source material was spread across files. | Use the per-cut Studio evidence register for claim, time, locator, reviewer and optional verified public link. Keep private paths out of public copy. |

## Privacy

| ID | Before | Current instruction |
|---|---|---|
| 30 | Broad masks sometimes obscured useful footage. | Narrow a mask only when reliable tracking protects the full interval. Keep stronger protection if in doubt. |
| 31 | Stage 4.5 already existed. | Keep two consecutive independent clean passes or the eligible explicit override. Preserve the original review history. |
| 32 | A mask could lack a rationale. | Log protected category, source interval, camera, edit interval, treatment and reason without copying identifiers. |
| 33 | A screen could flash between samples. | Follow moving objects, reflections, replays and crop edges in motion through the entire interval. |
| 34 | Intermediate checks could go stale. | Bind the final review to the exported video and artwork hashes. A changed file requires fresh applicable checks. |
| 35 | Captions could compete with redaction banners. | Preserve the underlying mute and required notices. Avoid duplicate messaging over narration. |

## Retention

| ID | Before | Current instruction |
|---|---|---|
| 36 | Spoken hooks were introduced on Oceanside. | Start each Short with at least three seconds of actual narration over moving footage. Measure the rendered speech. |
| 37 | Retention review was available. | Require an independent Retention Critic at storyboard and export for every cut. |
| 38 | A hook could promise too much. | Link each promise to its payoff time. Rewrite unsupported promises. |
| 39 | Context sometimes depended on the documentary. | Test with a fresh viewer who can identify the situation, stakes and result from the Short alone. |
| 40 | Narration could repeat the next line. | Listen through the handoff. Use the hook to establish stakes or a question the exchange answers. |
| 41 | Some endings stopped mid-story. | Close with a supported reaction, answer, outcome or explicit remaining uncertainty. |
| 42 | Calls to action were inconsistent. | Use a short relevant invitation over moving action only when it fits. Keep the payoff clear. |
| 43 | Portrait crops could lose subjects. | Check the first two seconds, speaker changes, key actions and safe areas at phone size. |
| 44 | Captions could miss speaker or number errors. | Check names, numbers including 911, speaker identity, timing and final cue against the export. |

## Studio review

| ID | Before | Current instruction |
|---|---|---|
| 45 | The queue already sorted by format. | Keep the documentary first and Shorts in numerical order, followed by Publishing summary. |
| 46 | Collapsed status groups existed. | Preserve amber Archive, green Scheduled and Published, counters and individual archive choices on section changes. |
| 47 | Focus mode was optional. | Keep watching while scrolling. Test focus, exit and player controls after UI changes. |
| 48 | Suggestions were wider than Feedback. | Keep that layout, responsive wrapping and the full Manual review panel. |
| 49 | Inline editing existed. | Edit without seeking or resetting scroll. Check cancel, save and playback position. |
| 50 | Carry-forward and reopen existed. | Keep original version, linked descendants and verified time mapping. Never guess a jump. |
| 51 | AI resolutions described the fix. | Record change, suggestion, revision, correction time and independent verification. Use Play correction when a valid location exists. |
| 52 | New requests could be bundled with old fixes. | Split new scope, preserve unresolved work and reopen regressions. Never bulk-close by revision. |
| 53 | Version grouping and filters existed. | Check time order within groups, open-only filters and next-item navigation after imports. |
| 54 | Speed details could dominate the page. | Keep them collapsed, with readable labels and exact rates retained in the source map. |
| 55 | Raw footage had been moved lower. | Retain folder access, file paths, comparisons, source audio, captions and reference tools. |

## Artwork

| ID | Before | Current instruction |
|---|---|---|
| 56 | Approval was already per cut. | Wait for full playback with sound and Approve cut on this revision. Restart approval after edits. |
| 57 | A dedicated Gemini route existed. | Use the Thumbnail Designer and reviewed case chat. Only approved sanitized references may leave the workspace. |
| 58 | Generated details could contradict footage. | Compare geometry, lighting, clothes, hand positions, objects and actions against this edit. Reject false implications and real likenesses. |
| 59 | Output could stop at a quota. | Preserve existing concept counts. Shortlist three distinct documentary options and two per Short. Report shortages explicitly. |
| 60 | Generated and source choices coexisted. | Lead with generated illustrations in Studio. Keep source frames and mobile picker companions separate. |
| 61 | Selection was available in two places. | Verify the same selected option in the gallery and Publishing summary after save and reload. |
| 62 | Crop review varied. | Inspect full and phone-size 16:9, 9:16 and applicable 3:4 crops, safe areas and readability. |
| 63 | Private artwork history existed. | Retain chat link, prompt, reviewed references, source locators, downloaded originals and revision-specific selection history. |

## Publishing and rights

| ID | Before | Current instruction |
|---|---|---|
| 64 | Publishing summary opened as a tile. | Preserve the full project workspace with editable fields beneath each video. |
| 65 | Platform drafts were visible together. | Compare times, titles, copy, tags, pinned comments, artwork and citations across platforms in one view. |
| 66 | Platform copy could be reused uncritically. | Independently review each platform and format for factual wording, limits, audience fit, CTA and source credit. |
| 67 | Timing relied on schedules and estimates. | Check comparable performance by platform, format, weekday and hour. Label estimates and preserve sample size and timezone. |
| 68 | Draft and recorded times were separate. | Keep proposed time, copy approval, confirmed schedule and actual publication distinct. Require platform evidence for recorded events. |
| 69 | Public links were copied manually. | Use Studio’s citation import to append reviewer-verified public links from the current evidence register. Check each destination before saving. |
| 70 | Release approval was independent. | Keep local work private. Never infer permission to post or schedule from cut, artwork or copy approval. |
| 71 | Reuse review happened late. | At intake record intended commercial use, source terms, relevant rights and unresolved restrictions. Receipt alone cannot answer these questions. |
| 72 | Jurisdiction research was case-specific. | Maintain dated jurisdiction notes with official links, applicability, uncertainty and next review date. Recheck before relying on a prior conclusion. |
| 73 | Two agency inquiries were tracked. | Track case, agency, contact, thread, request, response, follow-up owner and date consistently in the authorized tracker. |
| 74 | Sender failure could masquerade as silence. | Distinguish attempted, sent, bounced, retried, acknowledged and answered. Preserve message evidence. |
| 75 | Clearance evidence was scattered. | Use case-wide Studio rights records for basis, terms, restrictions, correspondence and open questions. Distinguish a request from a grant or another documented basis. |

## Quality and learning

| ID | Before | Current instruction |
|---|---|---|
| 76 | Stage evidence was spread across tools. | Fill Studio readiness by stage with owner, evidence and blocker. Unknown stays unknown. Check authoritative decisions separately. |
| 77 | Comparison relied on visual playback. | Inspect duration, source-map differences, caption and narration fingerprints and fix counts in Previous comparison. Play the affected ranges. |
| 78 | Old fixes could regress. | For every new export compare baselines, replay all former fixes and neighboring joins, inspect unchanged sections and reopen failures. |
| 79 | Quality notes lacked a common format. | Record story, retention, audio, accuracy and privacy independently in Studio with evidence and remaining risk. Never average away a hold. |
| 80 | Performance review was separate. | When authorized, compare retention drops, click-through and anonymized reactions by cohort and age. Apply reviewed lessons to the next brief. |
| 81 | Recurrence lived in free text. | Use consistent Needs fix topics. Review cross-case counts in Publishing summary and log stage, cause, owner and recurrence after each cycle. |

## Implementation and verification notes

The planner reads the expanded briefs for all 24 roles. It assigns a fresh coordinator context to each preview and supplies explicit narration, audio and regression instructions. The plan describes work to execute. It cannot attest to a watch, a legal decision or an approval.

The Studio server and Hub now serve the production records and learning assets. Production records use local SQLite, check the current revision on save and reject stale edits. The latest AI resolution supplies its own timing and verification. Replacing a fix cannot inherit omitted evidence. Comparison baselines are captured on linked manifest replacements. Existing exports without those records stay available. Readiness and quality counts reflect reviewer entries.

The audio scanner changed from 1.0 to 0.8 seconds. A synthetic test checks 0.79, 0.80 and 0.90 seconds. The scanner, proof, review and reference utilities now prefer the installed release build when resolving bundled media tools. Windows application control blocked the development build of FFprobe during testing.

Validation covered 150 Python tests, three JavaScript tests and isolated browser interaction with fixture records. A read-only browser check on port 8787 found 25 cuts, four production panels, revision comparison and the publishing findings section. No production approval or video was changed. Historical timing recommendations require a separate comparable analytics export.
