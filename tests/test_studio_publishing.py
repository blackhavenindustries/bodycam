import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from studio_publishing import FIELDS, publishing


class PublishingCopyTests(unittest.TestCase):
    def test_approval_and_recall_preserve_copy_for_the_bound_video(self):
        with TemporaryDirectory() as folder:
            home = Path(folder)
            cut = dict(id="demo-long-form", revision="v1", sha256="digest", title="Review")
            initial = publishing(home, cut, {})
            self.assertFalse(initial["approved"])
            values = {name: {key: entry[key] for key in FIELDS}
                      for name, entry in initial["platforms"].items()}
            values["YouTube"]["description"] = "Body\n\nSource"
            values["Rumble"]["description"] = "Source\n\nBody"
            update = dict(revision=cut["revision"], sha256=cut["sha256"])
            with self.assertRaises(ValueError):
                publishing(home, cut, {}, dict(update, action="approve", platforms={}))
            publishing(home, cut, {}, dict(update, action="approve", platforms=values))
            self.assertTrue(publishing(home, cut, {})["approved"])
            self.assertFalse(publishing(home, dict(cut, sha256="different"), {})["approved"])
            recalled = publishing(home, cut, {}, dict(update, action="recall"))
            self.assertFalse(recalled["approved"])
            self.assertFalse(publishing(home, cut, {})["approved"])
            for name, entry in recalled["platforms"].items():
                self.assertEqual({key: entry[key] for key in FIELDS}, values[name])

    def test_chapters_and_internal_notes_across_platforms(self):
        with TemporaryDirectory() as folder:
            home = Path(folder)
            description = home / "copy.md"
            description.write_text(
                "# Private review\n\n## Draft title\n\nPublic title\n\n"
                "## Draft description\n\nThe arrest affidavit describes a reported disturbance. "
                "The body cameras show officers at the entrance.\n\nSource footage: Local Police.\n\n"
                "## Chapters\n\n- 00:00 Entrance\n\nThe thumbnail candidate uses a draft crop.",
                encoding="utf-8",
            )
            cut = dict(id="demo-long-form", revision="v1", sha256="digest", title="Review", description="copy")
            platforms = publishing(home, cut, {"copy": description})["platforms"]
            for name, copy in platforms.items():
                self.assertEqual(copy["title"], "Public title")
                self.assertIn("Source footage: Local Police.", copy["description"])
                self.assertNotIn("thumbnail candidate", copy["description"])
                self.assertEqual("00:00 Entrance" in copy["description"], name in ("YouTube", "Rumble"))
            self.assertLess(len(platforms["TikTok"]["description"]), len(platforms["Instagram"]["description"]))

    def test_saved_times_override_proposals_when_the_time_changes(self):
        with TemporaryDirectory() as folder:
            home = Path(folder)
            cut = dict(id="demo-short-01", revision="v1", sha256="digest", title="Review")
            proposed = "2026-12-18T16:00"
            defaults = {"YouTube": dict(time=proposed, proposed=True, planNote="Proposed slot")}
            (home / "publishing-defaults.json").write_text(json.dumps({cut["id"]: defaults}), encoding="utf-8")
            update = dict(cut=cut["id"], revision="v1", sha256="digest", platform="YouTube")
            same = publishing(home, cut, {}, dict(update, fields=dict(time=proposed, title="My title")))
            self.assertTrue(same["platforms"]["YouTube"]["proposed"])
            self.assertEqual(same["platforms"]["YouTube"]["planNote"], "Proposed slot")
            changed = publishing(home, cut, {}, dict(update, fields=dict(time="2026-12-18T17:00")))
            self.assertFalse(changed["platforms"]["YouTube"]["proposed"])
            self.assertEqual(changed["platforms"]["YouTube"]["title"], "My title")
