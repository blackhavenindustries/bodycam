import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from incident_source import source_asset, source_path


class IncidentSourceTests(unittest.TestCase):
    def test_shared_workspace_requires_an_explicit_source(self):
        with patch("incident_source.Path.cwd", return_value=ROOT):
            with self.assertRaisesRegex(ValueError, "explicit source"):
                source_path({})
            self.assertEqual(source_path({"source": "source/case/originals/camera A.MP4"}),
                             ROOT / "source/case/originals/camera A.MP4")
            self.assertEqual(source_path({"source": "work/case/source/original.webm"}),
                             ROOT / "work/case/source/original.webm")

    def test_isolated_workspace_uses_its_own_staged_original(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp).resolve()
            with patch("incident_source.Path.cwd", return_value=workspace):
                self.assertEqual(source_path({}), workspace / "source/original.webm")

    def test_unscoped_and_nonvideo_paths_are_rejected(self):
        for path in ("source/../camera.mp4", "/source/case/camera.mp4",
                     "C:source/case/camera.mp4", "source/camera.mp4",
                     "source/case/report.pdf", "exports/case/camera.mp4"):
            with self.subTest(path=path):
                self.assertIsNone(source_asset(path))
