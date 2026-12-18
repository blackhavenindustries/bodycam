"""Wait through a Gemini quota reset without holding the browser or case lock."""
from datetime import datetime, timezone
import time
from pathlib import Path


def run(video, *, expected=None, approval_token=None):
    from gemini_web import QuotaError
    from thumbnail_jobs import approval
    from thumbnails import create, sha

    approval_token = approval(Path(video).resolve(strict=True), expected, approval_token)
    plan = Path(video).with_suffix(".thumbnails.json")
    original = sha(plan) if plan.is_file() else None
    for attempt in range(4):
        if attempt and (not original or sha(plan) != original):
            raise ValueError("Thumbnail plan changed during quota wait. Review before resuming.")
        try:
            return create(video, expected=expected, approval_token=approval_token)
        except QuotaError as error:
            reset = error.reset_at
            if attempt == 3 or not reset or reset.tzinfo is None:
                raise
            delay = (reset - datetime.now(timezone.utc)).total_seconds()
            if not 0 < delay <= 26 * 3600:
                raise
            print(f"Gemini quota paused. Resuming after {reset.isoformat()} ({attempt+1}/3).", flush=True)
            time.sleep(delay + 15)
