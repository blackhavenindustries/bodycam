"""Refresh approved YouTube IDs or stage new candidates for manual matching."""
import argparse, csv, json, sys
from datetime import datetime, timezone
from pathlib import Path
from rank_incidents import youtube_id, timestamp
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path.home()/".codex/skills/scout/scripts"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", help="Public incident terms to search. No automatic approval.")
    args = parser.parse_args()
    import scout
    key, quota = scout.load_api_key(), scout.Quota()
    now = datetime.now(timezone.utc)
    if args.query:
        ids = scout.search_ids(args.query, 40, "all", "any", key, quota)
        data = scout.fetch_videos(ids, key, quota)
        dest = ROOT/"work/incident-ranking"/now.strftime("search-%Y%m%dT%H%M%S%fZ.json")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(dict(query=args.query, candidates=data), indent=2), encoding="utf8")
        print(len(data), "unreviewed candidates in", dest)
        return
    dest = ROOT/"research/ranking-uploads.csv"
    latest = {}
    for path in [ROOT/"research/received-uploads.csv", dest]:
        if not path.is_file():
            continue
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fields = reader.fieldnames
            for row in reader:
                if row["platform"].casefold() != "youtube":
                    continue
                vid = youtube_id(row["source_url"])
                if not vid:
                    raise ValueError("Invalid YouTube URL in " + path.name)
                if vid in latest and row["comparison"] != latest[vid]["comparison"]:
                    raise ValueError("Conflicting match for " + vid)
                if vid not in latest or timestamp(row["date"]) >= timestamp(latest[vid]["date"]):
                    latest[vid] = row
    approved = [v for v,r in latest.items() if r["notes"].strip().lower() != "exclude"]
    if not approved:
        print("No approved IDs yet. Search with --query first.")
        return
    fresh = scout.fetch_videos(approved, key, quota)
    updated = []
    for v in fresh:
        s = v["snippet"]
        count = v["statistics"].get("viewCount")
        if count is None:
            continue
        row = latest[v["id"]].copy()
        row.update(date=now.isoformat(timespec="seconds"), views=count, channel_id=s["channelId"],
                   channel=s["channelTitle"], observations=s["title"], published=s["publishedAt"][:10],
                   duration=v["contentDetails"]["duration"])
        updated.append(row)
    fields=list(dict.fromkeys([*fields,"channel_id","format","match_evidence"]))
    with dest.open("a", encoding="utf8", newline="") as f:
        writer=csv.DictWriter(f,fieldnames=fields)
        if f.tell()==0:
            writer.writeheader()
        writer.writerows(updated)
    print(len(updated), "refreshed. Retained historical IDs:", sorted(set(approved)-{v["id"] for v in fresh if "viewCount" in v["statistics"]}))


if __name__ == "__main__":
    main()
