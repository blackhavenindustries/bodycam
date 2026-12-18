# Production team

These are assignments, not claims of professional credentials. The coordinator uses the [routing profiles](adaptive-routing.md) to assign work as it becomes relevant. Read the [editing playbook](editing-playbook.md) before each case and revision.

See the [role diagram and Gemini handoff](gemini-production.md).

Apply the [81 operating standards](production-changes.md) to each assignment. The master coordinates case workers and the user retains creative and release decisions.

## Plan a case

For inventory work, [select received footage](production-workflow.md#select-received-footage) first and include `--inventory SNAPSHOT` on the production command. The Executive Producer reconciles holds and existing Studio revisions. The Story Director tests optional suggestions after primary evidence review.

Run from the checkout root with Python 3.12 or newer. Supply the actual viable cuts and their private revisions. Repeat `--cut` for more Shorts. Omit a format when it has no viable cut.

```powershell
python scripts/production_plan.py --case example --cut long-form:R1 --cut short-01:R1 --cut short-02:R2
python scripts/production_plan.py --case example --performance
```

The first command prints a dependency-ordered JSON plan with role instructions, profiles and handoffs. Pass each ready assignment to the indicated profile with its case, source scope, private working folder, cut identity, evidence and open questions. The plan does not start agents or mark a task complete. The second command is a separate, read-only review of already published work. Use it only when performance analysis has been requested and authorized data is available.

Sol coordinates parallel work. Give each editor a private revision folder. One coordinator merges evidence, approvals and playbook changes. A colleague may cover compatible roles, but an editor must never review their own work. Use separate fresh contexts for independent checks. For a missing profile or incomplete playback record the limitation and owner. Never invent a reviewer, a clean pass or a human decision.

## Role assignments

The planner reads this table directly. Each assignment has one lead and one concrete output. The role name describes the perspective to use.

| Key | Persona | Profile | Brief and handoff |
| --- | --- | --- | --- |
| producer | Executive Producer | sol_low | Coordinate dependencies, source authorization, private resources and schedule. Own the [coordinator review](editing-playbook.md#coordinator-review) for each cut. Keep a cut register, open decisions and owners. Act as Production Coordinator in the master chat. Name one worker per case. Assign a fresh non-editor for every full watch and fix replay. Reconcile readiness, defects, holds and owners. |
| footage | Footage Analyst | terra_high | Reconstruct synchronized views like a forensic video analyst. Map camera clocks, overlaps, unique moments, audio and uncertainty. Test alternate decoders and the listening path before excluding audio. Calculate unique coverage and inspect aftermath. |
| journalist | Investigative Journalist | astra_low | Build a primary-record account with allegations, contradictions, missing context and court-record limits. Supply a claim ledger. Supply timed claim records before recording. Separate each person’s allegations, charges and outcome and identify safe public citations. |
| competitor | Competitor Researcher | terra_low | Match the incident and log coverage, hooks, titles, thumbnails, viewer questions and access gaps. Keep public claims separate. Compare promises with actual payoffs and identify misleading omissions. |
| story | Story Director | astra_low | Build a truthful sequence with a clear opening, progression and payoff. Show which evidence supports each beat. Map the visible trigger, response and consequence at every jump. Document material aftermath. |
| creative | Creative Director | astra_low | Apply the playbook and challenge proposed omissions. Return a storyboard decision with scope, visual language and repairs. Reject fabricated implications, repetitive bridges and unsupported hooks. Check mobile composition. |
| editor | Shorts Editor | sol_low | Build a self-contained vertical cut with a truthful hook, intelligible dialogue, safe framing and a supported ending. Measure at least three seconds of opening voice over action. Preserve the complete exchange, payoff and optional contextual CTA. |
| documentary | Documentary Editor | sol_low | Execute the approved multicamera timeline, preserving dialogue and chronology. Log switches, replay boundaries, pacing and source maps. Justify shorter runtimes with unique coverage. Check adjacent joins and previously repaired moments after each revision. |
| shorts | Shorts Specialist | astra_low | Choose an independent hook and payoff with enough setup for a new viewer. Specify vertical framing, part identity and truthful close. Give the critic a promise and a payoff locator for every standalone story. Flag reliance on prior episodes. |
| narration | Narration Director | astra_low | Write only context the viewer needs. Mark attribution, Take E reads, moving picture beds, source mutes and return cues. Bind each line to a source and attribution. Time moving beds to native-speed takes, including the opening hook. |
| sound | Sound Designer | terra_high | Listen through microphone changes, narration edges, accelerated audio and redactions. Return mix notes and measured levels. Classify every flagged 0.8-second gap. Verify dialogue edges and full normal-speed headphone playback. |
| subtitles | Subtitle Editor | terra_high | Verify words across microphones. Flag uncertain fragments, cue timing, safe areas, readability and any duplicate caption layer. Verify names, numbers, speaker transitions and the final cue on the phone-size export. |
| thumbnails | Thumbnail Designer | astra_low | After human approval of the exact Studio edit, plan evidence-led concepts and run the Gemini creator with reviewed references. Verify the automatically bound Studio options, fictional faces and truthful claims. Compare geometry, clothing, hands, lighting and interaction to the approved cut. Check full and mobile crops and record any missing finalists. |
| technical | Technical QA Engineer | terra_high | Independently inspect the rendered file, sync, crops, joins, graphics, caption visibility and sound. Log tested coverage and gaps. Run audio-audit.py on each export. Compare registered changes and check prior repairs in motion. Log the exact file and listening path. |
| privacy | Privacy Investigator | terra_high | Follow visual and audible identifiers across angles, reflections, replays and covers. Record candidate spans, treatment and exact-file inspection coverage. Document reason, camera and interval of each mask. Track screens and reflections between samples. Preserve Stage 4.5 independence. |
| legal | Legal Risk Analyst | astra_low | Assess attribution, privacy, dignity, rights and platform risks separately. Escalate legal uncertainty without claiming legal clearance. Record jurisdiction, dated authority, intended use, agency terms, delivery failures, replies and outstanding questions. Separate permission from other documented bases. |
| investigator | Independent Investigator | astra_low | Reconstruct the primary account first. Challenge missing lead-up, contrary evidence, repeated actions, implication and unsupported outcomes before checking coverage. Independently challenge each spoken claim and its timeline before handoff. Distinguish what was seen from what was reported. |
| retention | Retention Critic | astra_low | Watch as a first-time viewer. Mark confusing, repetitive or slow moments, propose specific alternatives and explain context at risk. Predictions are hypotheses. Independently test every storyboard and export. Time spoken hooks, opening crop, handoff and payoff. Watch without notes first. |
| editorial | Senior Editorial Reviewer | astra_low | Independently judge fairness, pace, context, dignity and packaging. Record required fixes separately from optional improvements. Review platform-specific metadata, public citations and each scorecard dimension. Return regressions to the case worker. |
| growth | YouTube Growth Analyst | sol_low | Compare impressions, click-through, traffic sources and retention by release age and format. Flag missing or incomparable evidence. Compare timing by local weekday and hour within matching cohorts. Label sparse or estimated results. |
| audience | Audience Researcher | terra_low | Group anonymized reactions and recurring viewer confusion by beat. Distinguish requests, criticism and disputed claims. Locate repeated confusion by timestamp and suggest one testable editorial change. |
| packaging | Packaging Strategist | astra_low | Compare observed title and thumbnail variants with their exposure and test conditions. Propose the next controlled test. Verify selected art across both Studio views. Review each platform’s title, tags, description, pinned comment and crop. |
| performance | Performance Analyst | sol_low | Reconcile platform-specific metrics for comparable windows, cohorts and formats. Keep unavailable measures unknown. Keep proposed and recorded times separate. Include cohort size, timezone and unavailable metrics. |
| curator | Playbook Curator | sol_low | Reconcile evidence, conflicting results and applicability. Classify each proposed lesson and record the human decision before changing shared guidance. Track recurring defect category, stage, cause, owner and verification. Bring approved findings to the next case brief. |

## Operating rules

The coordinator checks the [tracker](workflow-tracker.md) before dispatch. Each assigned specialist supplies timed evidence, blockers and a test for the next reviewer. A case assignment records ownership without launching a chat.

- Investigate the original evidence before showing the fact reviewer any other interpretation. The journalist and independent investigator are different assignments. Keep the investigator unaware of earlier conclusions until the primary assessment is recorded.
- Have the retention critic mark both proposed storyboard times and actual exported times. Include the observation, viewer effect, alternative, supporting evidence, and what would be lost. Preserve important exchanges. Revisit the longest uninterrupted camera run. When no change is warranted, explain why.
- The privacy investigator maps risks before editing, checks selected treatments in motion and returns for exact-file review. Assign a different inspector for the second pass. The [privacy guide](frame-privacy-review.md) defines the sole explicit per-cut substitution. A human decision in Studio never grants publishing authority.
- Handle a new conflict with Astra medium only when the standard route cannot resolve it. Return to the normal sequence afterward. Limit retries to the affected work and repeat each dependent review on its exact new revision. A previous approval remains historical.
- The coordinator records actual staff assignments, review coverage, timestamps, source IDs, decisions and revision hashes privately. The [Studio queue](studio-queue.md) carries timed and whole-cut findings. Also keep non-timed holds in the consolidated report. Observe the [post-publication checkpoints](performance-review.md) separately.
