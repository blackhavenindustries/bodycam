"""Local publishing copy and revision-bound drafts for Studio."""
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime

PLATFORMS = ("YouTube", "Rumble", "TikTok", "Instagram")
FIELDS = ("title", "description", "pinned", "references", "hashtags", "time", "timezone")
# Optional private caption overrides belong in the local review workspace.
from pathlib import Path
_caption_path = Path("analysis/human-review/short-captions.json")
SHORT_CAPTIONS = json.loads(_caption_path.read_text(encoding="utf-8-sig")) if _caption_path.is_file() else {}
CHAPTER = r"\d{1,2}:\d{2}(?::\d{2})?\s+"


def package(cut, assets):
    path = assets.get(cut.get("description"))
    source = path.read_text(encoding="utf-8-sig").strip() if path else ""
    sections = {}
    for heading, content in re.findall(r"(?m)^## +([^\n]+)\n([\s\S]*?)(?=^## +|\Z)", source):
        sections[heading.strip().lower()] = content.strip()
    first, _, rest = source.partition("\n")
    title = sections.get("draft title", first.lstrip("# ").strip() or cut["title"])
    description = sections.get("draft description", sections.get("description", rest.strip() if not sections else ""))
    if description and sections.get("chapters"):
        chapters = re.findall(rf"(?m)^(?:- )?({CHAPTER}[^\n]+)$", sections["chapters"])
        if chapters:
            description += "\n\n" + "\n".join(chapters)
    description = re.sub(r"(?m)^Private first pass\b[^\n]*\n?", "", description).strip()
    hashtags = dict.fromkeys(re.findall(r"(?<!\S)#[\w]+", description))
    description = re.sub(r"(?:\s+#\w+)+\s*$", "", description)
    if not hashtags:
        location = {}
        case = cut["id"].rsplit("-", 2)[0]
        if case in location:
            hashtags = dict.fromkeys((location[case], "#Bodycam"))
    return dict(title=title, description=description, hashtags=" ".join(hashtags),
                pinned=sections.get("pinned comment", sections.get("draft pinned comment", "")),
                references=sections.get("references", ""))


def platform_copy(cut, original, platform):
    copy = original.copy()
    documentary = cut["id"].endswith("-long-form")
    prose = re.split(rf"(?m)^(?:Chapters\s*$|{CHAPTER})", copy["description"], maxsplit=1)[0].strip()
    prose = prose.replace(" A private room detail is withheld.", "")
    credit_pattern = r"(?im)^(?:(?:Source footage|Footage source):[^\n]+|(?:Body-camera footage provided by|Footage(?: and [^\n]+)? (?:courtesy of|supplied by)) [^\n]+)$"
    credit = re.search(credit_pattern, prose)
    if not credit:
        credit = re.search(r"Footage courtesy of [^.]+\.", prose)
    source = credit.group().strip() if credit else ""
    body = prose.replace(credit.group(), "").strip() if credit else prose
    if platform == "TikTok":
        lead = body.partition("\n\n")[0]
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", lead)
        caption = SHORT_CAPTIONS.get(cut["id"], " ".join(sentences[:1 if documentary else 2]))
        copy["description"] = "\n\n".join(filter(None, (caption, source)))
    elif platform == "Instagram":
        copy["description"] = "\n\n".join(filter(None, (body, source)))
    elif platform == "Rumble" and credit:
        remainder = copy["description"].replace(credit.group(), "").strip()
        copy["description"] = "\n\n".join(filter(None, (source, re.sub(r"\n{3,}", "\n\n", remainder))))
    copy["description"] = copy["description"].replace(" A private room detail is withheld.", "")
    if not copy["references"]:
        copy["references"] = source
    if not copy["pinned"]:
        if not documentary and platform == "YouTube" and body:
            copy["pinned"] = "See the companion documentary for the longer sequence."
        else:
            copy["pinned"] = source
    return copy


def receipt_versions(record):
    """Yield the active record first, then earlier receipt sets, newest first."""
    pending = [record]
    while pending:
        version = pending.pop()
        if isinstance(version, dict):
            yield version
            prior = version.get("priorRevisions")
            if isinstance(prior, list):
                pending.extend(reversed(prior))


def release_evidence(home, cut):
    """Read optional destination evidence bound to the reviewed video."""
    path = home / "publishing-release-evidence.json"
    try:
        records = json.loads(path.read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    if not isinstance(records, dict):
        return {}
    record = next((v for v in receipt_versions(records.get(cut["id"]))
                   if (v.get("revision"), v.get("sha256")) == (cut["revision"], cut["sha256"])), {})
    platforms = record.get("platforms")
    if not isinstance(platforms, dict):
        return {}
    allowed = ("eligibility", "capability", "account", "checkedAt", "postId",
               "actualTime", "actualTimezone", "state", "evidence", "exception")
    return {
        name: {key: value for key, value in evidence.items()
               if key in allowed and isinstance(value, str)}
        for name, evidence in platforms.items()
        if name in PLATFORMS and isinstance(evidence, dict)
    }


def publishing(home, cut, assets, update=None):
    default_path = home / "publishing-defaults.json"
    try:
        defaults = json.loads(default_path.read_text(encoding="utf-8-sig")).get(cut["id"], {})
    except FileNotFoundError:
        defaults = {}
    if defaults.get("revision", cut["revision"]) != cut["revision"]:
        defaults = {}
    original = package(cut, assets)
    platforms = {}
    for name in PLATFORMS:
        info = dict.fromkeys(FIELDS, "") | platform_copy(cut, original, name)
        info["timezone"] = "America/Chicago"
        supplemental = defaults.get(name, {})
        if supplemental.get("revision", cut["revision"]) != cut["revision"]:
            supplemental = {}
        info.update({key: value for key, value in supplemental.items()
                     if key in FIELDS and isinstance(value, str)})
        info["confirmed"] = supplemental.get("confirmed") is True and bool(info["time"])
        info["proposed"] = supplemental.get("proposed") is True and bool(info["time"]) and not info["confirmed"]
        plan_note = supplemental.get("planNote")
        info["planNote"] = plan_note if isinstance(plan_note, str) else ""
        info["confirmedTime"] = info["time"] if info["confirmed"] else ""
        info["confirmedTimezone"] = info["timezone"] if info["confirmed"] else ""
        platforms[name] = info

    binding = (cut["id"], cut["revision"], cut["sha256"])
    action = None
    changes = {}
    if update is not None:
        if (update.get("revision"), update.get("sha256")) != (cut["revision"], cut["sha256"]):
            raise ValueError("Publishing draft requires the current revision and video hash")
        action = update.get("action", "edit")
        if action == "edit":
            platform = update.get("platform")
            if not isinstance(platform, str) or platform not in platforms:
                raise ValueError("Unknown publishing platform")
            changes = {platform: update.get("fields")}
        elif action == "approve":
            changes = update.get("platforms")
            if not isinstance(changes, dict) or changes.keys() != platforms.keys() or any(
                    not isinstance(fields, dict) or fields.keys() != set(FIELDS) for fields in changes.values()):
                raise ValueError("Approval requires all publishing fields and platforms")
        elif action != "recall":
            raise ValueError("Unknown publishing draft action")
        if any(not isinstance(fields, dict) or not fields or any(
                key not in FIELDS or not isinstance(value, str) for key, value in fields.items())
                for fields in changes.values()):
            raise ValueError("Invalid publishing fields")

    with closing(sqlite3.connect(home / "publishing.sqlite", timeout=5)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS drafts (
            cut TEXT NOT NULL, revision TEXT NOT NULL, sha256 TEXT NOT NULL,
            platform TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,
            PRIMARY KEY (cut, revision, sha256, platform, field)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS copy_approvals (
            cut TEXT NOT NULL, revision TEXT NOT NULL, sha256 TEXT NOT NULL,
            PRIMARY KEY (cut, revision, sha256)
        )""")
        if changes:
            db.executemany("""INSERT INTO drafts VALUES (?,?,?,?,?,?)
                ON CONFLICT (cut, revision, sha256, platform, field)
                DO UPDATE SET value=excluded.value""",
                           ((*binding, platform, key, value) for platform, fields in changes.items()
                            for key, value in fields.items()))
        if action == "approve":
            db.execute("INSERT OR IGNORE INTO copy_approvals VALUES (?,?,?)", binding)
        elif action in ("edit", "recall"):
            db.execute("DELETE FROM copy_approvals WHERE cut=? AND revision=? AND sha256=?", binding)
        approved = db.execute(
            "SELECT 1 FROM copy_approvals WHERE cut=? AND revision=? AND sha256=?", binding
        ).fetchone() is not None
        for name, key, value in db.execute(
                "SELECT platform, field, value FROM drafts WHERE cut=? AND revision=? AND sha256=?", binding):
            if name in platforms and key in FIELDS:
                info = platforms[name]
                if key in ("time", "timezone") and info[key] != value:
                    info["proposed"] = False
                    info["confirmed"] = False
                info[key] = value
    result = dict(revision=cut["revision"], platforms=platforms, approved=approved)
    if evidence := release_evidence(home, cut):
        result["releaseEvidence"] = evidence
        for name, observed in evidence.items():
            info = platforms[name]
            if observed.get("state") not in {"Scheduled", "Published"}:
                continue
            try:
                recorded = datetime.fromisoformat(observed["actualTime"])
            except (KeyError, ValueError):
                continue
            info.update(confirmed=False, confirmedTime="", confirmedTimezone="")
            if (approved and recorded.utcoffset() is not None
                    and recorded.isoformat(timespec="minutes")[:16] == info["time"]
                    and observed.get("actualTimezone") == info["timezone"]):
                info.update(confirmed=True, proposed=False, confirmedTime=info["time"],
                            confirmedTimezone=info["timezone"])
    return result
