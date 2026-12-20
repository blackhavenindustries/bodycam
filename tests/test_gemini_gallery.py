import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gemini_gallery
import human_review


class GeminiGalleryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        self.video = self.asset("deliverables/cut.mp4", b"edited video")
        self.cover = self.asset("deliverables/cover.jpg", b"existing cover")
        self.first = self.asset("analysis/gemini/a.png", b"first artwork")
        self.second = self.asset("analysis/gemini/b.png", b"second artwork")
        self.sha = hashlib.sha256(self.video.read_bytes()).hexdigest()
        self.entry = dict(id="100-long-form", revision="R1", sha256=self.sha,
                          video=self.video.as_posix(), cover=self.cover.as_posix(), spans=[],
                          playbackBinding={"gallery": 1, "token": "previous"})
        self.catalog = human_review.HOME / "catalog.json"

    def asset(self, name, data):
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def load(self):
        cuts, assets = human_review.catalog()
        return cuts[self.entry["id"]], assets

    def test_new_approved_batch_replaces_only_after_guard_and_invalidates_equal_count_binding(self):
        self.asset(str(self.catalog), json.dumps([self.entry]).encode())
        gemini_gallery.register(self.video, [self.first], self.sha, guard=lambda: None)
        self.catalog.write_text(json.dumps([self.entry]), encoding="utf-8")
        def revoked():
            raise ValueError("revoked")
        with self.assertRaisesRegex(ValueError, "revoked"):
            gemini_gallery.register(self.video, [self.second], self.sha, guard=revoked)
        self.assertIn("playbackBinding", self.load()[0])
        paths = [self.catalog, human_review.HOME / human_review.GEMINI_GALLERY]
        stamps = {path: path.stat().st_mtime_ns for path in paths}
        gemini_gallery.register(self.video, [self.second], self.sha, guard=lambda: None)
        for path, stamp in stamps.items():
            os.utime(path, ns=(stamp, stamp))
        cut, assets = self.load()
        self.assertNotIn("playbackBinding", cut)
        self.assertEqual([assets[o["url"]] for o in cut["thumbnailOptions"]], [self.second.resolve()])
        index = json.loads((human_review.HOME / human_review.GEMINI_GALLERY).read_text(encoding="utf-8"))
        self.assertIn(self.first.as_posix(), index[self.video.as_posix()][self.sha]["history"][0])
        self.assertTrue(self.first.exists())

    def test_pending_batch_merges_with_existing_gallery_and_keeps_catalog_approval(self):
        index = Path("analysis/100 - Case/review/take-e/R1/long-form/gallery/gallery.json")
        legacy = self.asset(str(index.with_name("legacy.jpg")), b"legacy")
        self.asset(str(index), json.dumps({
            "movies": {"long-form": {"sha256": self.sha, "movie": self.video.name}},
            "options": [{"cut_id": "long-form", "revision": "R1", "preview_path": legacy.name,
                         "option_id": "long-form-01"}],
        }).encode())
        self.assertIsNone(gemini_gallery.register(self.video, [self.first, self.second], self.sha))
        self.catalog.write_text(json.dumps([self.entry]))
        original_catalog = self.catalog.read_bytes()
        self.assertEqual(gemini_gallery.register(self.video, [self.first, self.second], self.sha),
                         self.entry["id"])
        cut, assets = self.load()
        self.assertEqual([assets[row["url"]] for row in cut["thumbnailOptions"]],
                         [legacy.resolve(), self.first.resolve(), self.second.resolve()])
        self.assertEqual(assets[cut["cover"]], self.cover.resolve())
        self.assertEqual(self.catalog.read_bytes(), original_catalog)
        self.assertNotEqual(cut["playbackBinding"]["gallery"], len(cut["thumbnailOptions"]))

    def test_failed_batch_and_changed_export_do_not_add_options(self):
        self.asset(str(self.catalog), json.dumps([self.entry]).encode())
        with self.assertRaises(FileNotFoundError):
            gemini_gallery.register(self.video, [self.first, Path("missing.png")], self.sha)
        self.assertEqual(self.load()[0]["thumbnailOptions"], [])
        gemini_gallery.register(self.video, [self.first], self.sha)
        self.video.write_bytes(b"new edit")
        self.assertEqual(self.load()[0]["thumbnailOptions"], [])
        with self.assertRaisesRegex(ValueError, "Video SHA-256"):
            gemini_gallery.register(self.video, [self.second], self.sha)

    def test_changed_artwork_is_not_served(self):
        self.asset(str(self.catalog), json.dumps([self.entry]).encode())
        gemini_gallery.register(self.video, [self.first], self.sha)
        old_url = self.load()[0]["thumbnailOptions"][0]["url"]
        self.first.write_bytes(b"changed")
        cut, assets = self.load()
        self.assertEqual(cut["thumbnailOptions"], [])
        self.assertNotIn(old_url, assets)
        with self.assertRaisesRegex(ValueError, "new filename"):
            gemini_gallery.register(self.video, [self.first], self.sha)


if __name__ == "__main__":
    unittest.main()
