"""Compare frozen pre-publication forecasts with authorized owner snapshots."""
import json
import math
from collections import defaultdict
from statistics import median
from rank_incidents import RESEARCH, timestamp

DEFAULT = RESEARCH / "ranking-outcomes.jsonl"
WINDOWS = {"24h": 1, "7d": 7, "30d": 30}


def number(row, key, upper=None, integer=False):
    value = row.get(key)
    if value is None:
        return ""
    if (type(value) not in (float, int) or not math.isfinite(value)
            or value < 0 or (upper is not None and value > upper)
            or (integer and not isinstance(value, int))):
        raise ValueError(f"Invalid {key} for {row['video_id']}")
    return value


def attach(tabs, path=DEFAULT):
    results = [["Case ID", "Video ID", "Format", "Version", "Window", "Audience /100",
                "Expected views", "Actual views", "Actual minus expected", "CTR %",
                "At 30s %", "Average viewed %", "Subscribers gained", "Retention notes", "Observed UTC"]]
    groups = defaultdict(list)
    latest, forecasts = {}, {}
    for line in path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []:
        if not line.strip():
            continue
        row = json.loads(line)
        video, fmt, window = row["video_id"], row["format"], row["window"]
        if not video or fmt not in ("long", "short") or window not in WINDOWS:
            raise ValueError("Check video ID, format and outcome window")
        published, observed = timestamp(row["published"]), timestamp(row["observed"])
        if timestamp(row["forecast_at"]) >= published or (observed-published).total_seconds() < 86400*WINDOWS[window]:
            raise ValueError(f"Forecast or observation outside its allowed period for {video}")
        score = number(row, "audience", 100)
        expected = number(row, "expected_views", integer=True)
        identity = (row["case_id"], fmt, row["version"], published, score, row["forecast_at"])
        for key, value in [(video, identity), ((video, window), expected)]:
            if forecasts.setdefault(key, value) != value:
                raise ValueError(f"Conflicting frozen forecast for {video}")
        actual = number(row, "views", integer=True)
        delta = actual - expected if "" not in (actual, expected) else ""
        values = [row["case_id"], video, fmt, row["version"], window, score, expected, actual,
                  delta, number(row, "ctr_pct", 100), number(row, "retention_30s_pct"),
                  number(row, "average_viewed_pct"), number(row, "subscribers_gained", integer=True),
                  row.get("retention_notes", ""), observed.isoformat()]
        key = (video, window)
        if key not in latest or observed >= latest[key][0]:
            latest[key] = observed, values
    for _, values in latest.values():
        results.append(values)
        if values[8] != "":
            groups[tuple(values[2:5])].append(values[8])
    summary = [["Format", "Version", "Window", "Paired videos", "Median error (views)",
                "Median absolute error", "Next step"]]
    for key, errors in sorted(groups.items()):
        summary.append([*key, len(errors), median(errors), median(map(abs, errors)),
                        "Check on held-out cases" if len(errors) >= 10 else "Collect more observations"])
    tabs["Channel outcomes"] = results
    tabs["Forecast checks"] = summary
    return tabs
