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
        self.assertIn("Pending", t.create(v, generate=self.fake))
        self.assertFalse(self.calls)
        spec.update(approved_for_gemini=True, brief="An officer speaks to a worker.",
                    concepts=["counter", "door", "officer"][:len(spec["concepts"])])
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
                  (len(self.calls)*40,0,0)).save(raw)
        return "https://gemini.google.com/app/0000000000000000"

    def test_ingest_runs_default_and_retries_without_regeneration(self):
        v=self.setup_cut()
        manifest = Path("cut.json")
        t.write(manifest,dict(id="123-long-form",title="Test",project="Example",revision="E1",
                              duration=10,video=v.as_posix(),sha256=t.sha(v)))
        with patch.object(sys,"argv",["studio_server.py","ingest",str(manifest)]), patch("gemini_web.generate",self.fake):
            studio_server.main()
            studio_server.main()
        self.assertEqual(len(self.calls),3)
        cuts,media=human_review.catalog()
        options=cuts["123-long-form"]["thumbnailOptions"]
        self.assertEqual(len(options),3)
        for item in options:
            with Image.open(media[item["url"]]) as im:
                self.assertEqual(im.size,(1280,720))

    def test_limit_then_resume(self):
        v=self.setup_cut("Shorts")
        def limited(*args):
            if self.calls:raise RuntimeError("limit")
            return self.fake(*args)
        with self.assertRaisesRegex(RuntimeError,"limit"):t.create(v,generate=limited)
        self.assertFalse((human_review.HOME/human_review.GEMINI_GALLERY).exists())
        self.assertIn("pending Studio",t.create(v,generate=self.fake))
        self.assertEqual(len(self.calls),2)
        with Image.open(next(v.parent.rglob("A.jpg"))) as im:
            self.assertEqual(im.size,(1080,1920))

    def test_changed_reference_and_export_block_submission(self):
        v=self.setup_cut()
        (v.parent/"reviewed0.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"reference"):t.create(v,generate=self.fake)
        v.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"Export changed"):t.create(v,generate=self.fake)
        self.assertFalse(self.calls)

    def test_held_cut(self):
        v=self.setup_cut()
        human_review.HOME.mkdir(parents=True)
        t.write(human_review.HOME/"catalog.json",[dict(video=str(v),sha256=t.sha(v),withheld=True)])
        with self.assertRaisesRegex(ValueError,"held"):t.create(v,generate=self.fake)
        self.assertFalse(self.calls)

    def test_extraction_is_scoped_to_video_bytes(self):
        from types import SimpleNamespace
        v = Path("deliverables/123 - Example/Long-form/test.mp4")
        v.parent.mkdir(parents=True)
        plan = v.with_suffix(".thumbnails.json")
        def export(command, check):
            Path(command[-1]).write_bytes(v.read_bytes())
        with patch.dict(sys.modules, render=SimpleNamespace(FFMPEG="ffmpeg")), patch("subprocess.run", export):
            v.write_bytes(b"first")
            t.extract(v,[1,2])
            first = t.read(plan)["references"][0]
            plan.rename(plan.with_suffix(".previous"))
            v.write_bytes(b"second")
            t.extract(v,[1,2])
            second = t.read(plan)["references"][0]
            self.assertNotEqual(first["file"], second["file"])
            self.assertNotEqual(first["sha256"], second["sha256"])
