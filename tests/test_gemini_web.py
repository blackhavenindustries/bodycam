"""Offline tests for the Gemini browser generation boundary."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gemini_web as web


CHAT = "https://gemini.google.com/app/1234567890abcdef"
OLD = "old-image"
NEW = {"src": "new-image", "size": [1024, 768]}


def state(*, url=CHAT, latest=NEW, busy=False, limited=False, turn="Gemini (turn 4)"):
    return {
        "url": url, "latest": latest, "busy": busy, "approved": True,
        "limited": limited, "alertLimited": False, "turn": turn, "settled": not busy,
    }


class GeminiWebTests(unittest.TestCase):
    def test_wait_rejects_stale_image_and_records_chat_before_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            record = Path(directory) / web.CHAT_FILE
            frames = [
                state(latest={"src": OLD}, busy=True),
                state(latest={"src": OLD}),
                state(turn="Gemini (turn 3)"),
                state(),
            ]
            with patch.object(web, "_js", side_effect=frames) as script, patch.object(web.time, "sleep"):
                before = {"images": [OLD], "turn": "Gemini (turn 3)"}
                self.assertEqual(web._wait_for_image(4, before, None, record), (CHAT, NEW))
            self.assertEqual(script.call_count, 4)
            self.assertEqual(json.loads(record.read_text(encoding="utf-8")), {"url": CHAT})

    def test_wait_rejects_limit_even_if_an_image_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            record = Path(directory) / web.CHAT_FILE
            with patch.object(web, "_js", return_value=state(limited=True)):
                with self.assertRaisesRegex(RuntimeError, "generation limit"):
                    web._wait_for_image(4, {"images": [OLD], "turn": ""}, None, record)
            self.assertTrue(record.is_file())

    def test_wait_fails_if_saved_chat_changes(self):
        with patch.object(web, "_js", return_value=state(url=web.HOME)):
            with self.assertRaisesRegex(RuntimeError, "chat changed"):
                web._wait_for_image(4, {"images": [OLD]}, CHAT, Path("unused"))

    def test_upload_uses_picker_id_from_nested_cli_json(self):
        tree = {
            "role": "RootWebArea",
            "children": [{"role": "menu", "children": [{
                "id": "8_12", "role": "menuitem", "name": "Upload files. Documents, data, code files",
            }]}],
        }
        path = Path("approved & reviewed.png")
        with patch.object(web, "_js", return_value=True), patch.object(
            web, "_run", side_effect=[{"snapshot": tree}, {}]
        ) as cli:
            web._upload(4, [path], None)
        cli.assert_called_with("upload_file", 4, "8_12", path)

    def test_unverified_account_blocks_submission(self):
        fake = {"url": CHAT, "composer": True, "approved": False}
        with patch.object(web, "_js", return_value=fake):
            with self.assertRaisesRegex(RuntimeError, "Blackhaven Media"):
                web._ready(4, CHAT)

    def test_old_clipboard_image_is_never_read(self):
        with (
            patch.object(web, "_run"), patch.object(web, "_js", return_value=True),
            patch.object(web, "_clipboard_sequence", return_value=123),
            patch.object(web.ImageGrab, "grabclipboard") as grab,
            patch.object(web.time, "monotonic", side_effect=[0, 1, 20]),
            patch.object(web.time, "sleep"),
        ):
            with self.assertRaisesRegex(RuntimeError, "fresh clipboard"):
                web._copy_image(4, CHAT, NEW)
        grab.assert_not_called()

    def test_generate_uses_saved_chat_and_writes_artwork(self):
        with tempfile.TemporaryDirectory() as directory:
            case = Path(directory)
            output = case / "Artwork" / "candidate.png"
            (case / web.CHAT_FILE).write_text(json.dumps({"url": CHAT}), encoding="utf-8")
            with (
                patch.object(web, "_verify_profile"),
                patch.object(web, "_browser_lock", side_effect=nullcontext),
                patch.object(web, "_new_page", return_value=4),
                patch.object(web, "_run") as cli,
                patch.object(web, "_ready", return_value={"images": []}),
                patch.object(web, "_upload"),
                patch.object(web, "_submit") as submit,
                patch.object(web, "_wait_for_image", return_value=(CHAT, NEW)),
                patch.object(web, "_copy_image", return_value=Image.new("RGB", (1024, 768), "red")),
            ):
                self.assertEqual(web.generate(case, "One new image", [], output), CHAT)
            cli.assert_any_call("navigate_page", 4, "--url", CHAT, "--timeout", 15000)
            submit.assert_called_once_with(4, "One new image", [], CHAT)
            with Image.open(output) as artwork:
                self.assertEqual(artwork.size, (1024, 768))


if __name__ == "__main__":
    unittest.main()
