import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from privacy_gate import digest, validate


class StudioOverrideGateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest_path = self.root / "manifest.json"
        self.records_path = self.root / "records.json"
        self.manifest = {"revision": "r1", "assets": [], "privacy_review": {"artwork": {}}}
        self.records = {"revision": "r1", "reviews": []}
        self.decisions = {}
        self.mapping = {"one.mp4": "one", "two.mp4": "two"}
        for video, cut in self.mapping.items():
            cover = f"{cut}-cover.jpg"
            gallery = f"{cut}-gallery.jpg"
            self.manifest["privacy_review"]["artwork"][video] = {"cover": cover, "gallery": [gallery]}
            for name, kind in [(video, "video"), (cover, "artwork"), (gallery, "artwork")]:
                self.add_asset(name, kind)
        modules = patch.dict(sys.modules, {"studio_decisions": SimpleNamespace(
            cut_ids=lambda manifest: self.mapping, overrides=lambda path, manifest: self.decisions,
        )})
        self.addCleanup(modules.stop)
        modules.start()
        decoder = patch("privacy_gate.native_media", return_value=(32, 24, 1))
        self.addCleanup(decoder.stop)
        decoder.start()

    def add_asset(self, name, kind):
        path = self.root / name
        path.write_bytes(name.encode())
        self.manifest["assets"].append({"id": name, "kind": kind, "path": name, "sha256": digest(path)})

    def override(self, cut):
        self.decisions[f"{cut}.mp4"] = {"cut_id": cut, "note_id": 5, "created": "2026-12-15T12:00:00Z",
                                        "revision": "r1", "playback_confirmed": True, "override": True}

    def verify(self, *cut_ids):
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        self.records_path.write_text(json.dumps(self.records), encoding="utf-8")
        return validate(self.manifest_path, self.records_path, "ffprobe", cut_ids=cut_ids)

    def test_scope_uses_only_requested_video_and_its_artwork(self):
        self.override("one")
        self.add_asset("private-extra.jpg", "artwork")
        result = self.verify("one")
        self.assertEqual(result["studio_overrides"], self.decisions)
        self.assertFalse(result["privacy_records_verified"])
        self.assertEqual([asset["id"] for asset in result["assets"]],
                         ["one.mp4", "one-cover.jpg", "one-gallery.jpg"])
        self.assertFalse(any(asset["privacy_records_verified"] for asset in result["assets"]))

    def test_full_gate_still_requires_unbound_artwork_records(self):
        self.override("one")
        self.override("two")
        self.add_asset("private-extra.jpg", "artwork")
        with self.assertRaisesRegex(ValueError, "private-extra.jpg: The last two reviews"):
            self.verify()
        self.assertEqual(len(self.verify("one", "two")["assets"]), 6)

    def test_sibling_without_exception_is_held(self):
        self.override("one")
        with self.assertRaisesRegex(ValueError, "two.mp4: The last two reviews"):
            self.verify()

    def test_changed_artwork_is_held_even_when_its_cut_has_an_exception(self):
        self.override("one")
        (self.root / "one-cover.jpg").write_bytes(b"new cover")
        with self.assertRaisesRegex(ValueError, "one-cover.jpg: Release bytes differ"):
            self.verify("one")

    def test_exception_withdrawn_during_decode_is_held(self):
        self.override("one")

        def decode(*args):
            self.decisions.clear()
            return 32, 24, 1

        with patch("privacy_gate.native_media", side_effect=decode):
            with self.assertRaisesRegex(ValueError, "Studio exception changed during verification"):
                self.verify("one")

    def test_missing_bound_artwork_blocks(self):
        self.override("one")
        self.manifest["privacy_review"]["artwork"]["one.mp4"]["gallery"] = ["missing.jpg"]
        with self.assertRaisesRegex(ValueError, "bound artwork absent from manifest"):
            self.verify("one")

    def test_shared_artwork_requires_records_when_a_selected_owner_needs_them(self):
        self.override("one")
        self.manifest["privacy_review"]["artwork"]["two.mp4"]["cover"] = "one-cover.jpg"
        with self.assertRaisesRegex(ValueError, "one-cover.jpg: The last two reviews"):
            self.verify("one", "two")

    def test_unknown_cut_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "Requested Studio cut absent"):
            self.verify("untracked")


if __name__ == "__main__":
    unittest.main()
