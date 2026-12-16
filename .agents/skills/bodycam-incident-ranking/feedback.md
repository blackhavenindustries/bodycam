# Learn from channel performance

Use authorized owner analytics only. Keep the raw export private. With no owner snapshots, leave the two outcome tabs at headers only, and preserve existing Sheet history. Never infer CTR or retention from public views.

Before publication, freeze the case ID, expected format, version, audience score and optional view estimates for the first 24 hours, seven days and 30 days in a dated local forecast. A score of 80 is not a prediction of 80,000 views. Once the video ID is known, join to that original forecast. Never backfill a forecast using actual results.

Supply one JSON object per line in local `research/ranking-outcomes.jsonl`. This example is fictional.

```json
{"case_id":"demo","video_id":"example0001","format":"long","version":"2.0","forecast_at":"2026-01-01T12:00:00Z","published":"2026-01-02T12:00:00Z","window":"7d","observed":"2026-01-10T12:00:00Z","audience":78,"expected_views":5000,"views":6100,"ctr_pct":5.2,"retention_30s_pct":72,"average_viewed_pct":46,"subscribers_gained":34,"retention_notes":"Opening held. Dip at 02:16 during repeated questions. Spike at 04:05 on the angle change."}
```

Use `long` or `short`, a UTC timestamp and the exact first `24h`, `7d` or `30d` window from analytics. Observed is the export time. Never substitute a later lifetime total. Omit unavailable metrics. Enter percentages in points. Replays can push average viewed over 100. Record timecoded spikes and dips, distinguish actual measured retention from predicted interest and identify cuts to test. Do not include private viewer data.

The export selects the latest correction per video and window. Channel outcomes compares the frozen prediction against the result. Forecast checks groups paired errors by format, version and window. Positive error means actual views exceeded the prediction. Compare each Short independently and aggregate by case before comparing formats.

Once ten paired videos exist in a group, investigate the largest misses and the median absolute error. This is a review trigger, not proof of a causal effect. Separate unusually large channels, changing traffic sources and topic seasonality. Test a proposed weight change against held-out incidents and compare rank order and forecast error against the existing version. Document sample size and exceptions. Retain the old version unless the comparison supports a change. Never silently retune weights or rewrite past scores.
