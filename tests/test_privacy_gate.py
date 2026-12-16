import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from privacy_gate import CHECKS, digest, find_ffprobe, validate


class PrivacyGateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.ffprobe = find_ffprobe()
        self.video = self.directory / "test.mp4"
        ffmpeg = Path(self.ffprobe).with_name(Path(self.ffprobe).name.replace("ffprobe", "ffmpeg"))
        subprocess.run(
            [str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "color=c=green:s=32x24:r=5:d=1",
             "-c:v", "mpeg4", str(self.video)],
            check=True, capture_output=True,
        )
        self.artwork = self.directory / "thumbnail.png"
        Image.new("RGB", (12, 10), "blue").save(self.artwork)
        self.manifest_path = self.directory / "manifest.json"
        self.records_path = self.directory / "records.json"
        self.manifest = {"revision": "test-r1", "assets": []}
        self.records = {"revision": "test-r1", "reviews": []}
        for asset, kind, width, height, frames in [
            (self.video, "video", 32, 24, 5),
            (self.artwork, "artwork", 12, 10, 1),
        ]:
            asset_id, sha = asset.stem, digest(asset)
            self.manifest["assets"].append({"id": asset_id, "path": asset.name, "kind": kind, "sha256": sha})
            for reviewer in range(2):
                evidence = self.directory / f"{asset_id}-notes-{reviewer}.md"
                evidence.write_text(f"Reviewed {frames} native frames of {asset_id} in pass {reviewer}.")
                self.records["reviews"].append({
                    "asset_id": asset_id,
                    "sha256": sha,
                    "reviewer": f"Reviewer {reviewer}",
                    "reviewed_at": f"2026-12-15T12:0{reviewer}:00Z",
                    "status": "clean",
                    "fresh_context": bool(reviewer),
                    "evidence_path": evidence.name,
                    "width": width,
                    "height": height,
                    "coverage": [{"first_frame": 0, "last_frame": frames - 1}],
                    "checks": dict.fromkeys(CHECKS, "clear"),
                    "open_findings": [],
                })

    def verify(self):
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        self.records_path.write_text(json.dumps(self.records), encoding="utf-8")
        return validate(self.manifest_path, self.records_path, self.ffprobe)

    def test_two_clean_full_native_reviews_for_video_and_artwork(self):
        report = self.verify()
        self.assertTrue(report["privacy_records_verified"])
        self.assertEqual([asset["decoded_frames"] for asset in report["assets"]], [5, 1])

    def test_contiguous_native_frame_ranges(self):
        self.records["reviews"][1]["coverage"] = [
            {"first_frame": 0, "last_frame": 2}, {"first_frame": 3, "last_frame": 4},
        ]
        self.assertTrue(self.verify()["privacy_records_verified"])

    def test_one_native_frame_gap_blocks(self):
        self.records["reviews"][1]["coverage"] = [
            {"first_frame": 0, "last_frame": 1}, {"first_frame": 3, "last_frame": 4},
        ]
        with self.assertRaisesRegex(ValueError, "native frame 2"):
            self.verify()

    def test_wrong_native_dimensions_block(self):
        self.records["reviews"][0]["width"] = 31
        with self.assertRaisesRegex(ValueError, "native dimensions 32x24"):
            self.verify()

    def test_omitted_artwork_blocks(self):
        del self.records["reviews"][2:]
        with self.assertRaisesRegex(ValueError, "thumbnail: The last two reviews"):
            self.verify()

    def test_latest_failure_invalidates_previous_passes(self):
        failed = copy.deepcopy(self.records["reviews"][1])
        failed.update(status="failed", reviewed_at="2026-12-15T12:02:00Z", open_findings=["One exposed frame"])
        self.records["reviews"].append(failed)
        with self.assertRaisesRegex(ValueError, "last two reviews"):
            self.verify()

    def test_replaced_artwork_blocks_stale_bytes(self):
        Image.new("RGB", (12, 10), "red").save(self.artwork)
        with self.assertRaisesRegex(ValueError, "Release bytes differ"):
            self.verify()

    def test_changed_manifest_sha_requires_fresh_records_for_new_bytes(self):
        Image.new("RGB", (12, 10), "red").save(self.artwork)
        self.manifest["assets"][1]["sha256"] = digest(self.artwork)
        with self.assertRaisesRegex(ValueError, "Both reviews must match"):
            self.verify()

    def test_open_finding_blocks_even_on_clean_record(self):
        self.records["reviews"][0]["open_findings"] = ["One-frame plate exposure"]
        with self.assertRaisesRegex(ValueError, "open or undocumented findings"):
            self.verify()

    def test_same_reviewer_blocks(self):
        self.records["reviews"][1]["reviewer"] = "  REVIEWER  0 "
        with self.assertRaisesRegex(ValueError, "distinct identities"):
            self.verify()

    def test_second_review_requires_fresh_context(self):
        self.records["reviews"][1]["fresh_context"] = False
        with self.assertRaisesRegex(ValueError, "fresh context"):
            self.verify()

    def test_cloned_evidence_note_blocks(self):
        first, second = self.records["reviews"][:2]
        note = (self.directory / first["evidence_path"]).read_bytes()
        (self.directory / second["evidence_path"]).write_bytes(note)
        with self.assertRaisesRegex(ValueError, "distinct evidence note"):
            self.verify()

    def test_reflections_require_explicit_check(self):
        self.records["reviews"][1]["checks"]["reflections"] = "not_applicable"
        with self.assertRaisesRegex(ValueError, "reflections did not clear"):
            self.verify()

    def test_private_manifest_and_checked_stage_five_handoff(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "prepare-review.py"
        root = self.directory
        (root / "source").mkdir()
        (root / "analysis").mkdir()
        for name in ("source/original.webm", "test.srt", "short.srt", "notes"):
            (root / name).write_text("fixture")
        (root / "short.mp4").write_bytes(self.video.read_bytes())
        for name in ["long-cover.png", "short-cover.png", "extra.png"]:
            (root / name).write_bytes(self.artwork.read_bytes())
        inventory = {"test.mp4": {"cover": "long-cover.png", "gallery": ["thumbnail.png"]},
                     "short.mp4": {"cover": "short-cover.png", "gallery": ["extra.png"]}}
        (root / "inventory.json").write_text(json.dumps(inventory))
        args = [sys.executable, str(script), "--documentary", "test.mp4", "--shorts", "short.mp4",
                "--brief", "notes", "--claims", "notes", "--rights", "notes", "--mutes", "notes",
                "--redactions", "notes", "--packaging", "notes", "--artwork-inventory", "inventory.json"]
        draft = root / "analysis/draft.json"
        final = root / "analysis/checked.json"
        subprocess.run(args + ["--output", str(draft)], cwd=root, check=True, capture_output=True)
        manifest = json.loads(draft.read_text())
        self.assertEqual(manifest["privacy_review"]["status"], "pending")
        self.assertEqual(len(manifest["assets"]), 6)
        checked = args + ["--privacy-records", str(self.records_path), "--output", str(final),
                          "--privacy-draft", str(draft)]
        reviews = []
        for asset in manifest["assets"]:
            start = 2 if asset["kind"] == "artwork" else 0
            for row in copy.deepcopy(self.records["reviews"][start:start+2]):
                row["asset_id"] = asset["id"]
                reviews.append(row)
        def submit():
            self.records_path.write_text(json.dumps({"revision": manifest["revision"], "reviews": reviews}))
            return subprocess.run(checked, cwd=root, capture_output=True, text=True)
        last = reviews.pop()
        self.assertNotEqual(submit().returncode, 0)
        self.assertFalse(final.exists())
        reviews.append(last)
        restored = root / "analysis/restored.json"
        subprocess.run(args + ["--output", str(restored)], cwd=root, check=True, capture_output=True)
        self.assertNotEqual(manifest["revision"], json.loads(restored.read_text())["revision"])
        checked[-1] = str(restored)
        self.assertNotEqual(submit().returncode, 0)
        checked[-1] = str(draft)
        (root / "inventory.json").write_text(json.dumps({"test.mp4": inventory["test.mp4"]}))
        self.assertNotEqual(submit().returncode, 0)
        (root / "inventory.json").write_text(json.dumps(inventory))
        result = submit()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(final.read_text())["privacy_review"]["status"], "records verified")


if __name__ == "__main__":
    unittest.main()
