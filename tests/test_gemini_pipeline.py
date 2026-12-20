import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import thumbnails as t
import human_review
import studio_server
from thumbnail_jobs import ApprovalError, work_once


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.calls = []

    def setup_cut(self, kind="Long-form"):
        v = Path("deliverables/123 - Example") / kind / "test.mp4"
        v.parent.mkdir(parents=True)
        v.write_bytes(b"video")
        t.prepare(v)
        p = v.with_suffix(".thumbnails.json")
        spec = t.read(p)
        with self.assertRaises(ApprovalError):
            t.create(v, generate=self.fake, review=self.review)
        manifest = Path("cut.json").resolve()
        cut_id = "123-long-form" if kind == "Long-form" else "123-short"
        t.write(manifest, dict(id=cut_id, title="Test", project="Example", revision="E1",
                              duration=10, video=v.as_posix(), sha256=t.sha(v)))
        studio_server.ingest(manifest)
        cuts, _ = human_review.catalog()
        human_review.save(cuts, dict(cut=cut_id, revision="E1", sha256=t.sha(v), issue="__cut__",
                                     action="approve", text="[studio-playback-v1 confirm none]", time=0))
        self.assertIn("Pending", t.create(v, generate=self.fake,review=self.review))
        self.assertFalse(self.calls)
        spec.update(approved_for_gemini=True, brief="An officer speaks to a worker.",
                    concepts=[dict(headline=f"Moment {i}", scene=f"Scene {i}", refs=[1, 2, 3],
                                   tags=["interaction"]) for i in range(len(spec["concepts"]))])
        for i,r in enumerate(spec["references"]):
            f = v.parent / f"reviewed{i}.png"
            Image.new("RGB",(40,40),(i,0,0)).save(f)
            r.update(file=f.name, sha256=t.sha(f), source="camera", edit_seconds=i, shows="gesture")
        t.write(p,spec)
        return v

    def fake(self,case,prompt,refs,raw):
        self.calls.append(prompt)
        self.assertEqual([x.name for x in refs],["ref1.png","ref2.png","ref3.png"])
        self.assertIn("gesture", prompt)
        self.assertNotIn("123 - Example",prompt)
        Image.new("RGB",(90,160) if "portrait" in prompt else (160,90),
                  ((len(self.calls) * 53) % 256, (len(self.calls) * 93) % 256, 0)).save(raw)
        return "https://gemini.google.com/app/0000000000000000"

    def review(self, *args):
        return dict(score=90, issues=[])

    def test_ingest_runs_default_and_retries_without_regeneration(self):
        v=self.setup_cut()
        manifest = Path("cut.json")
        t.write(manifest,dict(id="123-long-form",title="Test",project="Example",revision="E1",
                              duration=10,video=v.as_posix(),sha256=t.sha(v)))
        with patch.object(sys,"argv",["studio_server.py","ingest",str(manifest)]), patch("gemini_web.generate",self.fake), patch("gemini_web.review",self.review):
            studio_server.main()
            studio_server.main()
            work_once()
            work_once()
        self.assertEqual(len(self.calls),6)
        cuts,media=human_review.catalog()
        options=cuts["123-long-form"]["thumbnailOptions"]
        self.assertEqual(len(options),3)
        for item in options:
            with Image.open(media[item["url"]]) as im:
                self.assertEqual(im.size,(1280,720))

    def test_studio_quota_during_review_resumes_saved_original(self):
        from datetime import datetime, timedelta, timezone
        from gemini_web import QuotaError
        v = self.setup_cut("Shorts")
        manifest = Path("cut.json")
        t.write(manifest, dict(id="123-short", title="Test", project="Example", revision="E1",
                               duration=10, video=v.as_posix(), sha256=t.sha(v)))
        reset = datetime.now(timezone.utc) + timedelta(minutes=10)
        reviews = [QuotaError(reset)] + [dict(score=90, issues=[]) for _ in range(3)]
        with (patch.object(sys, "argv", ["studio_server.py", "ingest", str(manifest)]),
              patch("gemini_web.generate", self.fake),
              patch("gemini_web.review", side_effect=reviews) as review,
              patch("thumbnail_jobs.time.time") as now):
            now.return_value = reset.timestamp() - 600
            studio_server.main()
            work_once()
            self.assertEqual(review.call_count, 1)
            work_once()
            self.assertEqual(review.call_count, 1)
            now.return_value = reset.timestamp() + 16
            work_once()
        self.assertEqual(review.call_count, 4)
        self.assertEqual(len(self.calls), 3)
        cuts, _ = human_review.catalog()
        self.assertEqual(len(cuts["123-short"]["thumbnailOptions"]), 2)

    def test_limit_then_resume(self):
        v=self.setup_cut("Shorts")
        def limited(*args):
            if self.calls:raise RuntimeError("limit")
            return self.fake(*args)
        with self.assertRaisesRegex(RuntimeError,"limit"):t.create(v,generate=limited,review=self.review)
        self.assertFalse((human_review.HOME/human_review.GEMINI_GALLERY).exists())
        self.assertIn("2 Gemini options for 123-short",t.create(v,generate=self.fake,review=self.review))
        self.assertEqual(len(self.calls),3)
        with Image.open(next(v.parent.rglob("A-1.jpg"))) as im:
            self.assertEqual(im.size,(1080,1920))

    def test_rejects_wrong_ratio_duplicate_and_semantic_failure(self):
        v = self.setup_cut("Shorts")
        def generate(case, prompt, refs, raw):
            self.fake(case, prompt, refs, raw)
            if raw.name == "A-1-original.png":
                Image.new("RGB", (160, 90)).save(raw)
            if raw.name == "B-1-original.png":
                raw.write_bytes(raw.with_name("A-2-original.png").read_bytes())
            return "chat"
        def review(case, prompt, refs, image, headline, vertical):
            if image.name == "C-1.jpg":
                return dict(score=60, issues=["Headline clips at the edge."])
            return dict(score=90, issues=[])
        t.create(v, generate=generate, review=review)
        self.assertEqual(len(self.calls), 6)
        self.assertIn("exact requested aspect ratio", self.calls[1])
        self.assertIn("visually distinct", self.calls[3])
        self.assertIn("Headline clips", self.calls[5])
        self.assertTrue(list(v.parent.rglob("*-crop.png")))

    def test_review_interruption_reuses_generated_raw_and_ranks(self):
        v = self.setup_cut()
        def interrupted(*args):
            raise RuntimeError("review interrupted")
        with self.assertRaisesRegex(RuntimeError, "review interrupted"):
            t.create(v, generate=self.fake, review=interrupted)
        self.assertEqual(len(self.calls), 1)
        with patch("gemini_gallery.register") as register:
            register.return_value = None
            def review(case, prompt, refs, image, headline, vertical):
                return dict(score=80 + int(headline.split()[-1]), issues=[])
            t.create(v, generate=self.fake, review=review)
        self.assertEqual(len(self.calls), 6)
        self.assertEqual([item.name for item in register.call_args.args[1]], ["F-1.jpg", "E-1.jpg", "D-1.jpg"])

    def test_unchanged_plan_keeps_finalists_when_preferences_change(self):
        v = self.setup_cut()
        with patch("gemini_gallery.register") as register:
            t.create(v, generate=self.fake, review=self.review)
            original = register.call_args.args[1]
            with patch("thumbnail_preferences.bonus", side_effect=AssertionError("Ranking changed")):
                t.create(v, generate=self.fake, review=self.review)
            self.assertEqual(original, register.call_args.args[1])
        self.assertEqual(len(self.calls), 6)

    def test_exhausted_review_never_registers_incomplete_gallery(self):
        v = self.setup_cut("Shorts")
        with patch("gemini_gallery.register") as register:
            with self.assertRaisesRegex(ValueError, "required Gemini finalists"):
                t.create(v, generate=self.fake, review=lambda *args: dict(score=30, issues=[]))
            register.assert_not_called()
        self.assertEqual(len(self.calls), 9)

    def test_legacy_plan_waits_for_re_review(self):
        v = self.setup_cut()
        plan = v.with_suffix(".thumbnails.json")
        spec = t.read(plan)
        spec["concepts"] = ["One", "Two", "Three"]
        t.write(plan, spec)
        self.assertIn("re-review", t.create(v, generate=self.fake, review=self.review))
        self.assertFalse(self.calls)

    def test_changed_reference_and_export_block_submission(self):
        v=self.setup_cut()
        (v.parent/"reviewed0.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"reference"):t.create(v,generate=self.fake)
        v.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"Export changed"):t.create(v,generate=self.fake)
        self.assertFalse(self.calls)

    def test_held_cut(self):
        v=self.setup_cut()
        catalog = human_review.HOME / "catalog.json"
        rows = t.read(catalog)
        rows[0]["withheld"] = True
        t.write(catalog, rows)
        with self.assertRaisesRegex(ValueError,"held"):t.create(v,generate=self.fake)
        self.assertFalse(self.calls)

    def test_extraction_is_scoped_to_video_bytes(self):
        v = Path("deliverables/123 - Example/Long-form/test.mp4")
        v.parent.mkdir(parents=True)
        plan = v.with_suffix(".thumbnails.json")
        def export(command, check):
            Path(command[-1]).write_bytes(v.read_bytes())
        with patch("shutil.which", return_value="ffmpeg"), patch("subprocess.run", export):
            v.write_bytes(b"first")
            t.extract(v,[1,2])
            first = t.read(plan)["references"][0]
            plan.rename(plan.with_suffix(".previous"))
            v.write_bytes(b"second")
            t.extract(v,[1,2])
            second = t.read(plan)["references"][0]
            self.assertNotEqual(first["file"], second["file"])
            self.assertNotEqual(first["sha256"], second["sha256"])
