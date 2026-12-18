"""Local approval binding and durable Studio thumbnail work."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from threading import Thread
import time

import human_review


class ApprovalError(ValueError):
    pass


def playback_confirmed(text):
    return re.match(r"^\[studio-playback-v1 (confirm|override) ([a-f0-9]{64}|none)\](?: |$)", text or "") is not None


def binding(cut):
    return cut["id"], cut["revision"], cut["sha256"]


def decisions(db, cut):
    return db.execute(
        """SELECT id, json_extract(data, '$.action'), json_extract(data, '$.text') FROM feedback
           WHERE json_extract(data, '$.cut') = ? AND json_extract(data, '$.revision') = ?
             AND json_extract(data, '$.sha256') = ? AND json_extract(data, '$.issue') = '__cut__'
           ORDER BY id DESC""", binding(cut))


def approval(video, digest, expected=None):
    catalog = human_review.HOME / "catalog.json"
    if not catalog.is_file():
        raise ApprovalError("Thumbnail generation requires approval in Studio.")
    cuts = json.loads(catalog.read_text(encoding="utf-8-sig"))
    matches = [cut for cut in cuts if Path(cut["video"]).resolve() == video]
    if len(matches) != 1:
        raise ApprovalError("Thumbnail generation requires one current Studio cut.")
    cut = matches[0]
    if cut.get("withheld") or cut.get("deferred"):
        raise ApprovalError("Studio cut is held.")
    if (digest is not None and cut["sha256"] != digest) or str(video.stat().st_mtime_ns) != cut.get("videoStamp"):
        raise ApprovalError("Export changed. Review the new cut in Studio.")
    with closing(human_review.connect()) as db:
        decision = next(iter(decisions(db, cut)), None)
    if not decision or decision[1] != "approve" or not playback_confirmed(decision[2]):
        raise ApprovalError("Thumbnail generation requires approval of this exact cut in Studio.")
    token = (*binding(cut), decision[0])
    if expected is not None and token != expected:
        raise ApprovalError("Studio approval changed during thumbnail generation.")
    return token


def ensure_table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS thumbnail_jobs (
        id INTEGER PRIMARY KEY, video TEXT NOT NULL, status TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '', retry_at REAL NOT NULL DEFAULT 0)""")


def enqueue(db, cut, video, key):
    ensure_table(db)
    previous = iter(decisions(db, cut))
    next(previous)
    last = next(previous, None)
    prior = db.execute("SELECT status, detail FROM thumbnail_jobs WHERE id = ?", (last[0],)).fetchone() if last else None
    status, detail = prior if last and last[1] == "approve" and prior and prior[0] == "complete" else ("pending", "")
    db.execute("INSERT INTO thumbnail_jobs(id,video,status,detail) VALUES (?,?,?,?)",
               (key, str(video), status, detail))


def generation_status(cut):
    if cut.get("withheld") or cut.get("deferred"):
        return {"status": "blocked", "detail": "Cut is held."}
    with closing(human_review.connect()) as db:
        decision = next(iter(decisions(db, cut)), None)
        if not decision or decision[1] != "approve" or not playback_confirmed(decision[2]):
            return {"status": "awaiting_approval", "detail": ""}
        ensure_table(db)
        job = db.execute("SELECT status, detail FROM thumbnail_jobs WHERE id = ?", (decision[0],)).fetchone()
    status, detail = job or ("approved", "")
    return {"status": status, "detail": detail}


def work_once():
    from gemini_web import QuotaError
    from thumbnails import create

    with closing(human_review.connect()) as db, db:
        ensure_table(db)
        jobs = db.execute(
            """SELECT j.id, j.video, f.data FROM thumbnail_jobs j JOIN feedback f ON f.id = j.id
               WHERE j.status IN ('pending', 'running') AND j.retry_at <= ?
               ORDER BY j.id""", (time.time(),)).fetchall()
    for key, name, row in jobs:
        decision = json.loads(row)
        video = Path(name)
        token = (decision["cut"], decision["revision"], decision["sha256"], key)
        retry = 0
        try:
            approval(video, decision["sha256"], token)
            update(key, "running", "", 0)
            result = create(video, expected=decision["sha256"], approval_token=token)
            status = "complete" if " Gemini options for " in result else "pending"
            detail = result
        except ApprovalError as error:
            status, detail = "blocked", str(error)
        except QuotaError as error:
            reset = error.reset_at
            retry = reset.timestamp() + 15 if reset and reset.tzinfo else 0
            status, detail = ("pending", "Gemini quota paused.") if retry > time.time() else ("failed", str(error))
        except Exception as error:
            status, detail = "failed", str(error)
        update(key, status, detail, retry or (time.time() + 15 if status == "pending" else 0))


def update(key, status, detail, retry):
    with closing(human_review.connect()) as db, db:
        db.execute("UPDATE thumbnail_jobs SET status=?, detail=?, retry_at=? WHERE id=?",
                   (status, detail, retry, key))


def start_worker(stop):
    def poll():
        while not stop.is_set():
            try:
                with closing(sqlite3.connect(human_review.HOME / "thumbnail-worker.sqlite", timeout=0)) as lock, lock:
                    lock.execute("BEGIN EXCLUSIVE")
                    work_once()
            except sqlite3.Error as error:
                if "locked" not in str(error):
                    print(f"Studio thumbnail worker: {error}", flush=True)
            stop.wait(5)

    Thread(target=poll, name="studio-thumbnail-worker", daemon=True).start()
