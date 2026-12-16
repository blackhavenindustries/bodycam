# Offline post-publication performance review

Review only publications that already exist. Assemble a private local JSON manifest from authorized analytics exports or dashboard observations and run the report locally.

## Collect each checkpoint

1. Register each actual publication separately using a stable local ID, its platform, format, asset revision, package revision, comparison cohort and actual publication timestamp with time zone. Use distinct IDs for separate uploads. Group genuinely comparable uploads by channel/account, format subtype, and audience or distribution conditions. Use a unique cohort where those conditions cannot be checked.
2. Use the schedule to collect analytics as of 24 hours, 72 hours, 7 days and 28 days after actual publication. The schedule uses elapsed time in UTC. Record the observation time and the analytics coverage end separately. Use the platform's lifetime-since-publication view or a range starting at the actual publication instant. Use an interval the export can establish. A late export with exact historical coverage can satisfy the checkpoint. A later cumulative total remains visible as extended coverage and stays out of exact-window comparisons.
3. Record metric definitions, units and local evidence references. Keep omitted metrics absent. Record a numeric zero only where observed. Use percentage points, so enter 5.2 for 5.2%. Retention can exceed 100% when the provider's definition counts replays. If a checkpoint has only qualitative evidence, record its sample and limits.
4. Copy the [fictional manifest](../templates/review/performance-review.example.json) into the private case workspace. Replace its values with case data. Keep the inputs, raw evidence and reports outside version control.

```powershell
python scripts/performance_review.py 'D:\private-case\performance.json'
python scripts/performance_review.py 'D:\private-case\performance.json' --as-of '2026-12-05T12:00:00Z'
python scripts/performance_review.py 'D:\private-case\performance.json' > 'D:\private-case\performance-review.json'
```

Supported platform names are `YouTube`, `TikTok`, `Instagram` and `Rumble`. Formats are `long-form` and `short-form`. Metric names are `views`, `impressions`, `ctr`, `reach`, `hook`, `retention`, `watch_time`, `average_view_duration`, `comments` and `packaging_test`. Units are `count`, `percent`, `seconds`, `minutes` and `hours`. Write the precise denominator, view/engagement definition, retention timestamp or hook threshold, and scope in `definition` wherever they affect interpretation. Match the definition string verbatim only across measurements collected the same way. Collect one snapshot per publication and checkpoint, consolidating relevant exports in its source reference. Each observation has a `kind`, `sample` and `summary`. Use `audience_context` for audience composition, `distribution_context` for placement and promotion, `comment_theme` for sampled responses, `hook` and `retention` for timed viewer behavior, and `packaging_test` or `package_change` for variant evidence and revision history.

## Review the evidence

| Owner | Check |
| --- | --- |
| Growth Analyst | Confirm calendar coverage, platform and cohort. Read distribution, impressions, reach and CTR within the same provider definitions and comparable windows. Log traffic source or paid promotion differences. |
| Audience Researcher | Summarize comment themes with sample size and method. Avoid retaining handles and personal details. Treat comments as qualitative evidence and record contradictory responses. |
| Packaging Strategist | Record test ID, exact title/thumbnail or cover revisions, hypothesis, assignment method, dates, objective, exposure by variant and provider result or inconclusive status. Use `packaging_test` observations with the test details in `sample` and `summary`. If packaging changes during a window, record the revisions and time of the change, and account for the mixed exposure when setting the cohort or interpretation. |
| Performance Analyst | Review hook and retention at defined edit timestamps and correlate them with cuts, captions, or story beats. Keep retention and audience response separate from a causal claim. Document obvious confounders and any checkpoints where export coverage was incomplete. |
| Playbook Curator | Review evidence, classification, limitations and exact target in the [editing playbook](editing-playbook.md) or [long-form production playbook](long-form-production-playbook.md). Prepare an evidence-bound proposal for human review. |

The report groups numerical measurements only when platform, format, cohort, elapsed window, metric definition and unit match. Platform view counts, plays, impressions, reach and watch percentages may have distinct populations. Keep each platform's signals in its own context even when looking at the same underlying cut. If multiple metrics move together, record plausible explanations and test them separately. A before/after packaging change can reflect timing, distribution and audience changes. Where available, use the platform's concurrent test evidence and keep the platform's decision criteria.

## Classify a playbook proposal

- **Established rule** records an existing approved rule or an explicitly approved durable policy, with the playbook reference.
- **Validated learning** records a supported pattern from multiple comparable observations or a sound controlled test, with measured limitations.
- **Experiment** records a hypothesis, proposed change and success measure for later testing.
- **Rejected approach** records the tested or reviewed approach, evidence for rejecting it and the scope of the decision.
- **Case-specific** records a choice attributable to the case, revision or audience context.

1. Add a recommendation with a stable `id`, `classification`, `finding`, `action`, `playbook_target`, `limitations` and `snapshot_ids`. Use the source and sample fields in its cited snapshots to make the evidence traceable. For an experiment, use `follow_up` to record the success measure and next review point.
2. Review the proposal against its cited evidence and playbook target. Consider traffic source, audience, format, exposure, package changes and conflicting observations. Use each provider's reported result for its own test. When the evidence remains mixed, retain the limitations and defer the decision or record the experiment.
3. Record the human disposition under `review` with `decision` (`approved`, `deferred` or `rejected`), `reviewer`, `reviewed_at` with a UTC offset, and `rationale`. The `classification` describes the learning. The `decision` records the disposition of the proposed action. Reports with an earlier `--as-of` omit later review decisions.
4. For an approved change, record the supporting evidence and decision in the authorized playbook update. Preserve private report versions and return to deferred decisions at the next applicable checkpoint. Use a fresh proposal ID when a later review supersedes an earlier proposal.
