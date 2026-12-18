import os
from pathlib import Path
import sys
from datetime import datetime, timedelta, timezone
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gemini_gallery
import human_review as h
import thumbnail_preferences as prefs
import thumbnail_recovery
import thumbnails as t
from gemini_web import QuotaError


class ThumbnailDefaults(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        self.video = Path("deliverables/100 - Case/Shorts/video.mp4")
        self.video.parent.mkdir(parents=True)
        self.video.write_bytes(b"test")
        self.plan = self.video.with_suffix(".thumbnails.json")
        t.prepare(self.video)

    def test_studio_choice_changes_and_clear(self):
        images = [self.video.with_name(x) for x in ("first.jpg", "second.jpg")]
        for image in images:
            image.write_bytes(image.name.encode())
        digest = t.sha(self.video)
        gemini_gallery.register(self.video, images, digest)
        prefs.record(self.video, digest, images, [["movement"], ["reaction"]])
        t.write(h.HOME / "catalog.json", [dict(id="test", revision="R1", sha256=digest,
                video=self.video.as_posix(), project="Test", title="Test", spans=[], issues=[], duration=10)])
        cuts, assets = h.catalog()
        first, second = cuts["test"]["thumbnailOptions"]

        def vote(option):
            h.save(cuts, dict(cut="test", revision="R1", sha256=digest, time=None,
                              issue=None, action="flag", text="[thumbnail-choice:v3] test R1 " + option))

        self.assertGreater(prefs.bonus(["movement"]), prefs.bonus(["reaction"]))
        vote(first["id"])
        vote(second["id"])
        self.assertEqual(prefs.choices(), [{"reaction"}])
        self.assertLess(prefs.bonus(["movement"]), prefs.bonus(["reaction"]))
        vote("-")
        self.assertEqual(prefs.choices(), [])

    def test_long_form_test_set_counts_only_primary_and_rejects_invalid_choices(self):
        video = self.video.parent.parent / "Long-form" / "movie.mp4"
        video.parent.mkdir()
        video.write_bytes(b"documentary")
        images = [video.with_name(f"{n}.jpg") for n in range(4)]
        for image in images:
            image.write_bytes(image.name.encode())
        digest = t.sha(video)
        gemini_gallery.register(video, images, digest)
        prefs.record(video, digest, images, [["action"], ["reaction"], ["wide"], ["detail"]])
        key = "100-long-form"
        t.write(h.HOME / "catalog.json", [dict(id=key, revision="R1", sha256=digest,
                video=video.as_posix(), project="Test", title="Test", spans=[], issues=[], duration=10)])
        cuts, _ = h.catalog()
        a, b, c, d = [o["id"] for o in cuts[key]["thumbnailOptions"]]

        def save(*ids):
            h.save(cuts, dict(cut=key, revision="R1", sha256=digest, time=None,
                              issue=None, action="flag",
                              text=f"[thumbnail-choice:v3] {key} R1 " + "|".join(ids)))

        save(a, b, c)
        self.assertEqual(prefs.choices(), [{"action"}])
        save(b, a, c)
        self.assertEqual(prefs.choices(), [{"reaction"}])
        for invalid in [(a, b, c, d), (a, a), (a, "missing"), ("", b)]:
            with self.assertRaises(ValueError):
                save(*invalid)
        save("-")
        self.assertEqual(prefs.choices(), [])

    def test_reset_resume(self):
        reset = datetime.now(timezone.utc) + timedelta(hours=2)
        token = ("cut", "R1", "bound", 1)
        with (patch("thumbnail_jobs.approval", return_value=token),
              patch("thumbnails.create", side_effect=[QuotaError(reset), "done"]) as create,
              patch("thumbnail_recovery.time.sleep") as sleep):
            self.assertEqual(thumbnail_recovery.run(self.video, expected="bound"), "done")
            self.assertEqual(create.call_count, 2)
            self.assertAlmostEqual(sleep.call_args.args[0], 7215, delta=5)
            create.assert_called_with(self.video, expected="bound", approval_token=token)

    def test_changed_plan_and_unknown_quota_stop(self):
        gate = patch("thumbnail_jobs.approval", return_value=("cut", "R1", "bound", 1))
        gate.start()
        self.addCleanup(gate.stop)
        reset = datetime.now(timezone.utc) + timedelta(minutes=30)
        with patch("thumbnails.create", side_effect=QuotaError(reset)) as create,                 patch("thumbnail_recovery.time.sleep", side_effect=lambda _: self.plan.write_bytes(b"changed")):
            with self.assertRaisesRegex(ValueError, "plan changed"):
                thumbnail_recovery.run(self.video)
            create.assert_called_once()
        with patch("thumbnails.create", side_effect=QuotaError()), patch("thumbnail_recovery.time.sleep") as sleep:
            with self.assertRaises(QuotaError):
                thumbnail_recovery.run(self.video)
            sleep.assert_not_called()
