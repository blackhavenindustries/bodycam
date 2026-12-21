"""Private workflow tracker. Audit events are separate from playback and release decisions."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs

OPEN = {1,2,3,4,5,7,10,11,12,13,15,16,17,18,20,21,23,24,26,27,30,32,33,34,35,
        38,39,40,41,42,43,44,52,58,59,62,66,67,71,72,74,75,77,78,80,81}
OWNERS = {
    "Production Coordinator": [1,2,3,4,5,6,45,46,47,48,49,50,51,52,53,54,55,56,64,65,68,70,73,74,76,79],
    "Footage Analyst": [7,8,20], "Story Director": [9,10,11,12,13],
    "Sound Designer": [14,15,16,19,21,22], "Narration Director": [17,23,26],
    "Retention Critic": [18,36,37,38,39,40,41,42], "Independent Investigator": [24,25,27,28,29],
    "Privacy Investigator": [30,31,32,33,34,35], "Shorts Editor": [43], "Subtitle Editor": [44],
    "Thumbnail Designer": [57,58,59,60,61,62,63], "Packaging Strategist": [66,69],
    "Performance Analyst": [67,80], "Legal Risk Analyst": [71,72,75],
    "Technical QA Engineer": [77,78], "Playbook Curator": [81],
}
OWNER = {n: role for role, numbers in OWNERS.items() for n in numbers}
TITLES = """Case worker assignment|Coordinator handoff|First watch before feedback|Review every export|Independent fix replay|Lessons log|Unique coverage|Camera overlaps|Substantive runtime|Story transitions|Trigger for officer action|Aftermath|Complete exchanges|Silence scan|Classify quiet intervals|Natural voice speed|Narration and picture timing|Repetitive sequences|Dialogue edges|Playback diagnostics|Full headphone review|Narration mutes|Claim register|Evidence categories|Independent fact challenge|Attribution|Individual outcomes|Protected dialogue|Studio evidence panel|Selective masks|Privacy passes|Mask rationale|Moving identifiers|Exact export privacy|Competing overlays|Spoken opening|Independent retention review|Hook and payoff|Standalone context|Repeated dialogue|Ending|Call to action|Vertical framing|Caption checks|Queue order|Status groups|Focus mode|Suggestions layout|Inline editing|Carry-forward|Correction evidence|Separate new requests|History order|Speed details|Source tools|Cut approval|Artwork workflow|Artwork accuracy|Option count|Generated gallery|Selection sync|Platform crops|Artwork history|Publishing workspace|Platform overview|Metadata review|Timing evidence|Schedule separation|Citation import|Release authorization|Commercial use|Jurisdiction|Agency tracker|Delivery and replies|Usage basis|Readiness|Revision differences|Regression replay|Quality scorecard|Performance learning|Recurring defects""".split("|")


FIELDS = {
    2: ("Playback coverage", "Outstanding decisions"), 3: ("First impressions", "Unprompted timecodes"),
    4: ("Export handoff", "Playback coverage"), 5: ("Issue ID", "Replay and neighboring transitions"),
    10: ("Trigger", "Action", "Consequence"), 11: ("Observation time", "Attributed source", "Response"),
    12: ("Available aftermath", "Ending decision"), 13: ("Question", "Answer and reaction"),
    15: ("Cause or no intervals", "Treatment"), 21: ("Listening device", "Coverage and interruptions"),
    27: ("Person or role", "Stage", "Source or uncertainty"), 32: ("Source interval", "Mask purpose and treatment"),
    38: ("Promise", "Payoff time"), 52: ("Original issue", "Separate follow-up or none"),
    58: ("Artwork option", "Comparison to source"), 66: ("Platform and format", "Copy and attribution checks"),
    72: ("Jurisdiction", "Authority and date checked", "Next review"),
    74: ("Contact or thread", "Delivery state", "Follow-up owner and date"),
    78: ("Prior issue", "Changed interval and replay result"),
    81: ("Category", "Stage", "Cause", "Owner", "Fix and recurrence count"),
}


def standards():
    rows = []
    for line in (Path(__file__).resolve().parents[1] / "docs/production-changes.md").read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("## "):
            group = line[3:]
        if re.match(r"^\| \d+ \|", line):
            num, before, after = (x.strip() for x in line.strip("|").split("|"))
            i = int(num)
            rows.append(dict(id=i, group=group, title=TITLES[i-1], before=before, action=after, owner=OWNER[i],fields=FIELDS.get(i,())))
    if [r["id"] for r in rows] != list(range(1,82)):
        raise ValueError("Incomplete standards register")
    return rows


def crosswalk():
    """Map retrospective recommendations onto existing standards."""
    path = Path(__file__).resolve().parents[1] / "docs/standards-crosswalk.md"
    mapped = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if not re.match(r"^\| R\d+ \|", line):
                continue
            ref, numbers, kind, rule, evidence = (x.strip() for x in line.strip("|").split("|", 4))
            for number in re.findall(r"\d+", numbers):
                mapped.setdefault(int(number), []).append(dict(ref=ref, kind=kind, rule=rule,
                                                                evidence=evidence))
    return mapped


def identity(cut):
    return [cut["id"], cut["revision"], cut["sha256"]]


def scope(cut, n):
    if n == 1:
        return json.dumps(["project", cut["project"]])
    key = identity(cut)
    if n in (34,58,59,62):
        key.append(hashlib.sha256(json.dumps(cut.get("thumbnailOptions", []), sort_keys=True).encode()).hexdigest())
    return json.dumps(key)


def reports(home, cut, stale=None):
    result = {}
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", cut["id"]):
        return result
    for source in ("media", "audience", "evidence", "coordination"):
        path = home / ("workflow-" + source) / (cut["id"] + ".json")
        if not path.is_file() or path.resolve() != path.absolute():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if [data.get(k) for k in ("cut","revision","sha256")] != identity(cut):
                if stale is not None:
                    stale.add(source)
                continue
            for k, v in data["findings"].items():
                if int(k) in (34,58,59,62) and data.get("artworkSignature") != json.loads(scope(cut,58))[-1]:
                    if stale is not None:
                        stale.add(source + " artwork")
                    continue
                if int(k) in OPEN and isinstance(v,dict):
                    result[int(k)] = dict(summary=str(v.get("summary",""))[:2500],
                                          evidence=str(v.get("evidence",""))[:2500],
                                          status=v.get("status"))
            if source == "audience":
                if 67 in result and result[67]["summary"].startswith("No comparable"):
                    result[67]["status"] = "blocked"
                if 80 in result and not (home / "performance-review.json").is_file():
                    result[80]["status"] = "blocked"
                for n, key in ((40,"captionAudit"),(44,"captionAudit"),(66,"publishingFieldsPresent")):
                    if n in result and key in data:
                        result[n]["details"] = data[key]
            if source == "media":
                story = data.get("story_review", {})
                for n,key in ((10,"transitions"),(11,"transitions"),(12,"closing_coverage"),(13,"exchange_candidates")):
                    if n in result and key in story:
                        result[n]["details"] = story[key]
                for n in (16,17,18):
                    if n in result and "pacing" in data:
                        result[n]["details"] = data["pacing"].get("extended_spans_for_editorial_review" if n==18 else "wav_takes",[])
                for n, key in ((7,"source_coverage"),(15,"current_silences"),(77,"comparison"),(78,"comparison")):
                    if n in result and key in data:
                        result[n]["details"] = data[key]
        except (ValueError, AttributeError, TypeError, KeyError, OSError):
            continue
    ledger = home / "workflow-evidence-ledgers" / (hashlib.sha256(scope(cut,23).encode()).hexdigest()+".json")
    if ledger.is_file() and ledger.resolve() == ledger.absolute():
        data = json.loads(ledger.read_text(encoding="utf-8-sig"))
        if [data.get(k) for k in ("cut","revision","sha256")] == identity(cut):
            for n,field in ((23,"claims"),(24,"claims"),(26,"claims"),(27,"outcomes"),(32,"privacy"),(33,"privacy"),(75,"rights")):
                if field in data:
                    result.setdefault(n,{"summary":"Imported private evidence ledger"})["details"] = data[field]
    return result


def connect(home):
    path = home / "workflow-tracker.sqlite"
    if path.resolve() != path.absolute():
        raise ValueError("Invalid tracker location")
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY, scope TEXT, item INTEGER, state TEXT, actor TEXT,
        note TEXT, stamp TEXT, worker TEXT, verifier TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS by_scope ON events(scope,item,id)")
    db.execute("CREATE TABLE IF NOT EXISTS requested_decisions (event INTEGER PRIMARY KEY, decision TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS style_reviews (
        scope TEXT, assignment INTEGER, watch INTEGER, listening INTEGER,
        reviewer TEXT, evidence TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)""")
    return db


def style_ready(db, cut, history, actor):
    ids = [history.get(i,[{}])[0].get("id") for i in (1,3,21)]
    return db.execute("""SELECT 1 FROM style_reviews WHERE scope=? AND assignment=?
        AND watch=? AND listening=? AND reviewer=?""",
        (scope(cut,2), *ids, actor.casefold())).fetchone() is not None


def events(db, cut):
    keys = [scope(cut,n) for n in (1,2,58)]
    out = {}
    for row in db.execute("SELECT events.*, d.decision FROM events LEFT JOIN requested_decisions d ON d.event=events.id WHERE scope IN (?,?,?) ORDER BY id DESC", keys):
        if row["scope"] == scope(cut, row["item"]):
            out.setdefault(row["item"], []).append(dict(row))
    return out


def save(db, cut, body):
    n = body["item"]
    if type(n) is not int or n not in OWNER:
        raise ValueError("Invalid standard")
    state = body["state"]
    if state not in ("verified","blocked","pending","excluded"):
        raise ValueError("Choose a valid review state")
    def field(key):
        v = body.get(key, "")
        if not isinstance(v, str) or len(v) > (4000 if key == "note" else 150):
            raise ValueError("Invalid review field")
        return v.strip()
    actor, note, worker, verifier = map(field, ("actor","note","worker","verifier"))
    if not actor or not note:
        raise ValueError("Name the reviewer and provide evidence or a reason")
    details = []
    for label in FIELDS.get(n,()):
        value = field(label)
        if state == "verified" and not value:
            raise ValueError("Complete the review field " + label)
        if value:
            details.append(label + " — " + value)
    note = "\n".join([note,*details])
    history = events(db,cut)
    prior = history.get(n,[{}])[0]
    if prior.get("id",0) != body.get("last"):
        raise ValueError("This record changed. Reload the tracker.")
    if n in (34,58,59,62) and body.get("artworkSignature") != json.loads(scope(cut,58))[-1]:
        raise ValueError("Artwork changed. Reload the tracker.")
    if state == "verified" and n in (2,3,4,5,21,52,78) and body.get("assignment") != history.get(1,[{}])[0].get("id"):
        raise ValueError("Case assignment changed. Reload the tracker.")
    if n == 1 and state == "verified" and not worker:
        raise ValueError("Assign a named case worker")
    if n in (2,3,4,5,21,52,78) and state == "verified":
        assignment = history.get(1,[{}])[0]
        if assignment.get("state") != "verified":
            raise ValueError("Record the case worker in #1 first")
        worker = assignment["worker"]
        if actor.casefold() == worker.casefold():
            raise ValueError("The case worker cannot independently verify this review")
        if n in (2,4) and history.get(3,[{}])[0].get("state") != "verified":
            raise ValueError("Record the first watch in #3 before handoff")
        if n in (2,4) and history.get(21,[{}])[0].get("state") != "verified":
            raise ValueError("Record the complete listening review in #21 first")
        if n in (2,4) and not style_ready(db,cut,history,actor):
            raise ValueError("Complete the independent style worksheet and run scripts/validate_style.py before handoff")
        verifier = actor
    decision = field("decision")
    if decision and state not in ("pending", "blocked"):
        raise ValueError("Request a decision only on an open review")
    event = db.execute("INSERT INTO events(scope,item,state,actor,note,stamp,worker,verifier) VALUES(?,?,?,?,?,?,?,?)",
               (scope(cut,n),n,state,actor,note,datetime.now(timezone.utc).isoformat(),worker,verifier))


    if decision:
        db.execute("INSERT INTO requested_decisions VALUES (?,?)", (event.lastrowid, decision))


def snapshot(db, home, cut, related=()):
    history = events(db,cut)
    stale = set()
    audit = reports(home,cut,stale)
    mapped = crosswalk()
    rows = standards()
    for r in rows:
        n = r["id"]
        log = history.get(n,[])
        finding = audit.get(n,{})
        status = "implemented" if n not in OPEN else "pending"
        if finding.get("status") == "blocked":
            status = "blocked"
        if n in (39,43) and cut["id"].endswith("-long-form"):
            status = "excluded"
        if log:
            status = log[0]["state"]
            if status == "verified" and n in (2,4):
                if any(history.get(i,[{}])[0].get("state")!="verified" or
                       history[i][0]["id"] > log[0]["id"] for i in (3,21)):
                    status = "pending"
        if finding.get("status") == "blocked":
            status = "blocked"
        decision = (log[0].get("decision") if log else None) if status in ("pending", "blocked") else None
        r.update(state=status, log=log, finding=finding, baseline=n in OPEN,
                 decision=decision, recommendations=mapped.get(n, []))
    case_rows = [rows] + [snapshot(db, home, other)["rows"] for other in related]
    blockers = [row["id"] for cut_rows in case_rows for row in cut_rows if row["state"] == "blocked"]
    return dict(cut=cut["id"], artworkSignature=json.loads(scope(cut,58))[-1], revision=cut["revision"],
                sha256=cut["sha256"], rows=rows, staleEvidence=sorted(stale),
                caseBlockers=dict(standards=len(set(blockers)), instances=len(blockers),
                                  cutsWithBlockers=sum(any(r["state"] == "blocked" for r in cr) for cr in case_rows)))


def handle(h, post=False):
    import human_review as review
    try:
        if post:
            if h.headers.get_content_type() != "application/json":
                return h.send_error(403)
            size = int(h.headers.get("Content-Length",0))
            if not 0 < size <= 32768:
                raise ValueError("Invalid size")
            body = json.loads(h.rfile.read(size))
            if not isinstance(body,dict):
                raise ValueError("Expected an object")
            key = body["cut"]
        else:
            key = parse_qs(h.path.partition("?")[2]).get("cut",[""])[0]
        with closing(connect(review.HOME)) as db, db:
            if post:
                db.execute("BEGIN IMMEDIATE")
            cuts, assets = review.catalog()
            cut = cuts[key]
            if not post and "preview" in parse_qs(h.path.partition("?")[2]):
                q = parse_qs(h.path.partition("?")[2])
                if (q["preview"] != [cut["sha256"]] or not re.fullmatch(r"[a-zA-Z0-9_-]+",key)
                        or not re.fullmatch(r"[a-f0-9]{64}",cut["sha256"])):
                    return h.send_error(404)
                art = q.get("art") == ["1"]
                if art and 62 not in reports(review.HOME,cut):
                    return h.send_error(404)
                path = review.HOME / "workflow-audience" / (key + "-" + cut["sha256"] + ("-artwork.jpg" if art else ".jpg"))
                if not path.is_file() or path.absolute() != path.resolve():
                    return h.send_error(404)
                review.check_revision(cut,assets)
                return h.send_data(path.read_bytes(),"image/jpeg")
            review.check_revision(cut,assets)
            if post:
                if identity(cut) != [body.get(k) for k in ("cut","revision","sha256")]:
                    return h.send_data({"error":"Revision changed. Reload Studio."}, status=409)
                save(db,cut,body)
            related = [other for other in cuts.values()
                       if other["project"] == cut["project"] and other["id"] != key]
            result = snapshot(db, review.HOME, cut, related)
            publication = review.publishing(review.HOME, cut, assets)
            result["publication"] = dict(approved=publication["approved"], platforms={
                name: bool(record["confirmed"]) for name, record in publication["platforms"].items()
            })
            result["overrides"] = [
                dict(id=row["id"], stamp=row.get("created", ""))
                for row in review.records({key: cut})
                if row["cut"] == key and row.get("issue") == "__cut__" and row.get("action") == "approve"
                and row.get("text", "").startswith("[studio-playback-v1 override ")
            ]
        return h.send_data(result)
    except (ValueError,KeyError,TypeError,sqlite3.Error) as exc:
        return h.send_data({"error":str(exc)},status=400)
