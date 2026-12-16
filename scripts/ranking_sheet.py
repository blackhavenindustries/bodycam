"""Export rectangular, UTF-8 JSON tab values for a private ranking spreadsheet."""

import argparse
import json
import math
import re
import sys
from pathlib import Path

import rank_incidents as ranking
import editorial_review
import ranking_feedback
import ranking_scores


def view_count(value):
    return "" if value is None else math.floor(value + 0.5)


def video_url(video):
    return f"https://www.youtube.com/watch?v={video['video_id']}" if video else ""


def status(case):
    return ("Hold. " if case["hold"] else "") + case["status"]


def rationale(case, metrics):
    trimmed = metrics["remaining"]
    reason = case["hook"]
    if trimmed is not None:
        reason += f" Without the leading channel, the other channels average {view_count(trimmed):,} views."
    if metrics["channels"] < 5:
        reason += " Small channel sample."
    if (metrics["peak_share"] or 0) >= 0.8:
        reason += " One upload accounts for at least 80% of sampled views."
    return reason.strip()


def make_tabs(cases, counts, unmatched, uploads, history, baseline):
    priority = [[
        "Priority", "Incident", "Why here", "Status", "Previous priority", "Score",
        "Equal-channel mean", "Mean without top channel", "Upload mean", "Upload median",
        "Peak views", "Peak share (%)", "Matched uploads", "Channels", "Local video files",
        "Editorial beats (of 3)", "Confidence", "Observed", "Peak upload URL", "Incident evidence URL", "Case ID",
    ]]
    provisional = [[
        "Incident or inventory group", "Reason", "Status", "Local video files", "Matched uploads",
        "Channels", "Peak views", "Peak upload URL", "Case or request ID",
    ]]
    upload_tab = [[
        "Case ID", "Incident", "Title", "Channel", "Channel ID", "Views", "Published",
        "Observed", "Duration", "Format", "YouTube URL", "Video ID", "Match evidence",
    ]]
    history_tab = [["Recorded (UTC)", "Priority", "Incident", "Case ID"]]
    evidence_tab = [["Case ID", "Incident", "Evidence", "Public URL or local path"]]
    previous = history[-1]["positions"] if history else {}
    ranked = []
    others = []

    for case_id, case in cases.items():
        matched = sorted(uploads.get(case_id, []), key=lambda row: (-row["views"], row["video_id"]))
        metrics = ranking.calculate(case, matched)
        entry = case, matched, metrics
        if counts.get(case_id, 0) and metrics["score"] is not None:
            ranked.append(entry)
        else:
            others.append(entry)
    ranked.sort(key=lambda item: (item[0]["hold"], -item[2]["score"], -item[2]["channel_mean"], item[0]["name"]))
    others.sort(key=lambda item: (not counts.get(item[0]["id"], 0), item[0]["name"]))

    for position, (case, matched, metrics) in enumerate(ranked, start=1):
        case_id = case["id"]
        old_position = "Baseline" if baseline or not previous else previous.get(case_id, "New")
        share = metrics["peak_share"]
        primary_evidence = next((item["url"] for item in case["evidence"] if item["url"].startswith("https://")), "")
        priority.append([
            position, case["name"], rationale(case, metrics), status(case), old_position,
            view_count(metrics["score"]), view_count(metrics["channel_mean"]), view_count(metrics["remaining"]),
            view_count(metrics["mean"]), view_count(metrics["median"]), metrics["peak"]["views"],
            "" if share is None else round(share * 100, 1), len(matched), metrics["channels"], counts[case_id],
            metrics["points"], metrics["confidence"], ranking.window(matched), video_url(metrics["peak"]),
            primary_evidence, case_id,
        ])

    for case, matched, metrics in others:
        case_id = case["id"]
        count = counts.get(case_id, 0)
        reason = "Fewer than two matched channels." if count else "No local video found for this case."
        if case["hook"]:
            reason += " " + case["hook"]
        peak = metrics["peak"]
        provisional.append([
            case["name"], reason, status(case), count, len(matched), metrics["channels"],
            peak["views"] if peak else "", video_url(peak), case_id,
        ])

    for number, (folder, count) in enumerate(sorted(unmatched.items()), start=1):
        identifiers = re.findall(r"(?:[A-Z]{2,}-)?\d{2,4}-\d{4,}", folder.as_posix())
        label = "Shared original, identity unassigned" if folder == Path("original.webm") else f"Unmapped source group {number}"
        provisional.append([label, "Case identity requires verification.", "Unmatched", count, 0, 0, "", "",
                            ", ".join(identifiers)])

    for case, matched, _ in ranked + others:
        for row in matched:
            upload_tab.append([
                case["id"], case["name"], row["observations"] or row["video_id"], row["channel"],
                row.get("channel_id") or "", row["views"], row["published"], row["date"], row["duration"],
                ranking.upload_format(row), video_url(row), row["video_id"],
                row.get("match_evidence") or "Historical incident match",
            ])
        for item in case["evidence"]:
            evidence_tab.append([case["id"], case["name"], item["label"], item["url"]])

    for snapshot in history:
        for case_id, position in sorted(snapshot["positions"].items(), key=lambda item: item[1]):
            history_tab.append([snapshot["at"], position, cases.get(case_id, {}).get("name", ""), case_id])

    return {
        "Priority": priority, "Provisional and unmatched": provisional, "Uploads": upload_tab,
        "History": history_tab, "Incident evidence": evidence_tab,
        "Method": [
            ["Field", "Meaning"],
            ["Priority", "Active cases first, then held cases, each sorted by score."],
            ["Audience potential", "Eight evidence-based components, 100 points available."],
            ["Editorial beats", "Distinct premise, clear progression, and documented arrest or custody escalation."],
            ["Peak share", "Share of total matched upload views from the most-viewed upload."],
            ["Sample", "Lifetime views from dated observations. Formats may be mixed. Local file counts may include duplicate recordings."],
            ["Coverage", "Audience signals and editorial scoring guide review. Scene coverage, sound, context and release gates require separate verification."],
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ranking.SOURCE)
    parser.add_argument("--cases", type=Path, default=ranking.RESEARCH / "ranking-cases.json")
    parser.add_argument("--uploads", type=Path, nargs="+", default=[
        ranking.RESEARCH / "received-uploads.csv", ranking.RESEARCH / "ranking-uploads.csv",
    ])
    parser.add_argument("--history", type=Path, default=ranking.RESEARCH / "ranking-history.jsonl")
    parser.add_argument("--editorial-plans", type=Path, default=editorial_review.PLAN_PATH)
    parser.add_argument("--outcomes", type=Path, default=ranking_feedback.DEFAULT)
    parser.add_argument("--baseline", action="store_true", help="Show Baseline in the previous-priority column")
    args = parser.parse_args()
    try:
        if not args.source.is_dir():
            raise ValueError(f"Source directory does not exist: {args.source}")
        cases = ranking.load_cases(args.cases)
        counts, unmatched = ranking.inventory(args.source, ranking.unique_index(cases, "folders"))
        uploads, _ = ranking.load_uploads(args.uploads, ranking.unique_index(cases, "comparison"))
        history = []
        if args.history.is_file():
            history = [json.loads(line) for line in args.history.read_text(encoding="utf-8-sig").splitlines()
                       if line.strip()]
        from format_eligibility import attach
        tabs = attach(make_tabs(cases, counts, unmatched, uploads, history, args.baseline))
        tabs = ranking_scores.apply(tabs, uploads, history, upload_paths=args.uploads)
        tabs = editorial_review.attach(tabs, plans_path=args.editorial_plans, cases=cases)
        tabs = ranking_feedback.attach(tabs, args.outcomes)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"ranking sheet error: {exc}\n")
    sys.stdout.buffer.write((json.dumps(tabs, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
