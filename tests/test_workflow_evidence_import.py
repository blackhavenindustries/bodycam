import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workflow_evidence_import import save, validate
from studio_production_record import normalize


class WorkflowEvidenceImportTests(unittest.TestCase):
    def test_validation_and_idempotent_save(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "analysis/human-review"
            home.mkdir(parents=True)
            video = root / "clip.mp4"
            video.write_bytes(b"Fixture")
            digest = hashlib.sha256(video.read_bytes()).hexdigest()
            cut = dict(id="case-short-01", project="Fixture", revision="vA", sha256=digest, video=video.name)
            (home / "catalog.json").write_text(json.dumps([cut]))
            claim = dict(time="00:00", claim="A reported event", type="attributed statement", source="Report p. 1",
                         reviewer="Fact reviewer", status="verified", publicUrl="https://example.org/report")
            outcome = dict(subject="Individual A", stage="disposition", outcome="Unknown", source="Docket pending",
                           reviewer="Fact reviewer", status="pending")
            privacy = dict(editInterval="0–1", sourceInterval="2–3", protection="Mosaic",
                           verification="Pass pending", reviewer="Privacy reviewer", status="pending")
            rights = dict(status="under investigation", basis="Pending", terms="", restrictions="Hold",
                          correspondence="", questions="Review reuse")
            manifest = dict(cut=cut["id"], revision=cut["revision"], sha256=digest, claims=[claim],
                            outcomes=[outcome], privacy=[privacy], rights=rights)
            validated = validate(root, manifest)
            ledger = save(root, *validated)
            self.assertEqual(json.loads(ledger.read_text(encoding="utf-8"))["privacy"], [privacy])
            self.assertEqual(save(root, *validated), ledger)
            with self.assertRaisesRegex(ValueError, "ledger differs"):
                save(root, validated[0], validated[1] | {"outcomes": []})
            for field, row in {
                "claims": claim | {"reviewer": ""},
                "outcomes": outcome | {"stage": "merged"},
                "privacy": privacy | {"sourceInterval": ""},
            }.items():
                with self.assertRaises(ValueError):
                    validate(root, manifest | {field: [row]})
            with self.assertRaisesRegex(ValueError, "Rights record"):
                validate(root, manifest | {"rights": {"status": "under investigation"}})
            for field, row in {
                "claims": claim | {"source": "Report pending"},
                "outcomes": outcome | {"status": "verified"},
                "privacy": privacy | {"status": "verified", "sourceInterval": "unknown"},
            }.items():
                with self.assertRaisesRegex(ValueError, "Verified"):
                    validate(root, manifest | {field: [row]})
            for url in ("https://user@agency.gov", "https://[::1]", "http://10.0.0.1",
                        "https://agency.local", "https://agency.gov:", "https://a b.gov",
                        "https://127.1", "https://[8.8.8.8]", "https://"):
                with self.subTest(url=url), self.assertRaises(ValueError):
                    normalize("evidence", [claim | {"publicUrl": url}])
            validate(root, manifest | {"privacy": [
                privacy | {"status": "verified", "verification": "Reviewed in motion"},
            ]})
            video.write_bytes(b"Changed")
            with self.assertRaisesRegex(ValueError, "does not match video bytes"):
                validate(root, manifest)


if __name__ == "__main__":
    unittest.main()
