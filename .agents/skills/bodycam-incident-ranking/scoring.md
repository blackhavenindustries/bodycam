# Incident scoring and competitor evidence

Use the audience and production scores as version 2.0 research signals. Preserve active cases and holds, prior priority snapshots, and the existing format and privacy judgments.

## Audience score out of 100

Score each editorial criterion against case-specific evidence. Record zero only after reviewing the criterion and finding no support. Leave unknown criteria blank. Anchor each criterion at zero for no support, approximately half for one credible but limited beat, and the maximum for clear, sustained support at its intended format. Use intermediate values where the evidence warrants them.

| Component | Points | What to verify |
| --- | ---: | --- |
| Demand | 20 | Require two matched channels. Compute the geometric mean of the mean across equally weighted channels and the mean after removing the largest channel. Convert typical views with `min(20, 20 × log10(typical views + 1) ÷ 6)`. Retain the underlying view counts. |
| Excitement | 20 | Source-backed turns, surprises or observable changes in the encounter. Severity of injury, graphic imagery and titles supply no points. |
| Hook | 15 | A first-time viewer can grasp a compelling verified action and question early without losing the cause or relevant context. |
| Retention | 15 | Distinct scenes sustain curiosity, change what the viewer knows and support a payoff. Repeated angles, idle time and duration totals supply no points by themselves. |
| Differentiation | 10 | Compare verified same-incident competitors by format, channel performance relative to comparable medians, available dates, and actual covered scenes. Identify an underserved source angle, context gap, or narrative treatment supported by distinct evidence. Use competitor IDs and source locators. Missing baselines or inaccessible playback remain unknown, and popularity alone supplies no differentiation points. |
| Quality | 10 | Review legible action, usable sync and dialogue, intelligible geography and practical privacy protection. File metadata alone supplies no coverage or usable sound claim. |
| Thumbnail | 5 | Identify an authentic, readable frame tied to the event's premise with fair framing and manageable privacy needs. |
| Shorts | 5 | Identify a standalone, contextual opening, turn and payoff from authorized footage. Log a source locator and account for the crop and audible context. |

An audience total requires all eight components. Keep partial evidence and individual scores visible without combining the partial points into a total. Per-category values accept integers or fractional points. The display rounds to one decimal and the ordering uses full precision.

## Production priority and ordering

Estimate total remaining editor and reviewer hours from concrete work. Include reviewing and synchronizing unique recordings and overlapping cameras, chronology, clip selection, sound and captions, motion privacy protections, artwork, rendering and independent reviews. Tie the estimate to known recordings, the current format and the actual prior cut stage. Identify unresolved coverage when it affects the estimate.

An active case with a full audience score, supported format and an evidence-backed estimate earns `audience × format factor ÷ (1 + hours ÷ 24)`. Use 1.0 for Full video • prior cut or Full video • likely, 0.8 for Shorts first or Shorts first • review, and 0.7 for Shorts only. Treat Shorts first • review as a Shorts production opportunity while its long-form decision remains open. Needs review, missing evidence and holds have no production score. A hold retains an independently supported audience score.

Sort active cases before held cases, then by production score, audience score and demand in descending order, with missing values last within each step. Break ties by incident name and Case ID. This yields a repeatable provisional order without substituting zeros for missing evidence. Preserve the most recently recorded previous positions, and keep Baseline on an initial conversion. Update the editorial top five from the resulting active order.

## Private score and baseline input

Use `research/ranking-score-inputs.json`. Keep review records local. Provide safe locators suitable for a private research sheet, such as recording labels and elapsed times, public report page or link, or a competitor video ID with a timestamp. Leave private report text, contact details and access links out of displayed evidence. Reassess the affected points and effort when footage, evidence, competitor comparisons or rights change. Bind case input to the current `content_fingerprint` from the private capacity output. The export withholds editorial and effort scores when the fingerprint is stale, missing or ambiguous.

Use these fields. The example is schema notation, not an assessment.

```text
cases[case_id]:
  content: current capacity content_fingerprint
  excitement, hook, retention, differentiation, quality, thumbnail, shorts: points or null
  effort_hours: finite nonnegative estimate or null
  evidence[criterion or effort_hours]: concise verified locator or estimate rationale

channel_baselines[]:
  channel_id: canonical YouTube channel ID
  format: same explicit format as the matched upload
  median_views: positive median from comparable uploads
  sample_size: integer of at least three, excluding the focal upload
  observed: ISO date or timestamp of the comparison
  evidence: source or reproducible cohort description
  min_age_days, max_age_days: optional nonnegative inclusive target-upload age bounds
```

Compare like formats and age ranges when selecting baseline cohorts. Document the cohort, period and exclusions. The Competitors tab uses the latest eligible baseline at or before the upload observation, and reports the focal lifetime views divided by that median. Unknown formats, missing canonical IDs and missing baselines leave the comparison blank.

Lifetime velocity is lifetime views divided by the age of the upload at observation, with a minimum denominator of one day. Recent velocity is the change between snapshots one to 30 days apart. Momentum is recent velocity minus the previous measured interval's velocity when both intervals meet that window. View regressions and withdrawn matches invalidate the affected trend. The format split, sample age and count of matched uploads published in the preceding 30 days are saturation indicators within the known search coverage. The upload counts do not establish total platform supply.
