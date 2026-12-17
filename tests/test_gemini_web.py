"""Offline tests for the Gemini browser generation boundary."""
from contextlib import nullcontext
import json
from datetime import datetime, timezone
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

    def test_download_selects_new_exact_url_among_requests(self):
        src = "https://lh3.googleusercontent.com/new"
        listing = [
            {"requestId": request_id, "method": "GET", "url": url, "status": 200}
            for request_id, url in [(2, src), (3, "https://lh3.googleusercontent.com/other"), (4, src)]
        ]

        def download(*args):
            self.assertEqual(args[:5], ("get_network_request", 4, "--reqid", "4", "--responseFilePath"))
            self.assertEqual(args[5].suffix, ".network-response")
            Image.new("RGB", (1024, 768)).save(args[5], format="PNG")

        with patch.object(web, "_network_requests", return_value=listing), patch.object(web, "_run", side_effect=download):
            self.assertEqual(web._download_image(4, {**NEW, "src": src}, {"2"}).size, (1024, 768))
            self.assertEqual(web._download_image(4, {**NEW, "src": "https://lh3.google.com/new"}, {"2"}).size,
                             (1024, 768))
            with self.assertRaisesRegex(RuntimeError, "uniquely"):
                web._download_image(4, NEW, {"2"})
            with self.assertRaisesRegex(RuntimeError, "uniquely"):
                web._download_image(4, {**NEW, "src": src}, {"2", "4"})

    def test_quota_ignores_stale_alert_and_accepts_new_turn_with_ui_reset(self):
        old = {"alerts": ["Generation limit reached"]}
        observed = {**state(limited=True), **old, "quotaReset": ["Resets 8:15 AM"]}
        web._check_quota(observed, old, False)
        with self.assertRaises(web.QuotaError) as caught:
            web._check_quota(observed, old, True)
        self.assertEqual(caught.exception.reset_at.minute, 15)
        self.assertIsNotNone(caught.exception.reset_at.utcoffset())

    def test_reset_parsing(self):
        now = datetime(2026, 12, 17, 10, tzinfo=timezone.utc)
        reset = web._reset_at("Try again tomorrow at 9:38 AM", now)
        self.assertEqual(reset.astimezone(timezone.utc), datetime(2026, 12, 18, 9, 38, tzinfo=timezone.utc))
        self.assertIsNone(web._reset_at("Generation limit reached", now))

    def test_review_output_requires_exact_schema(self):
        self.assertEqual(web._review_result('```json\n{"score": 83, "issues": ["Visible extra text"]}\n```'),
                         {"score": 83, "issues": ["Visible extra text"]})
        with_toolbar = '{"score": 70, "issues": ["Unverified detail"]}\n\nthumb_up\nthumb_down\nrefresh\ncontent_copy\nmore_horiz'
        self.assertEqual(web._review_result(with_toolbar)["score"], 70)
        for bad in ['{"score": true, "issues": []}', '{"score": 101, "issues": []}',
                    '{"score": 10, "issues": [""]}', 'extra {"score": 99, "issues": []}']:
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                web._review_result(bad)

    def test_review_wait_ignores_old_turn_and_requires_settled_text(self):
        before = {"turn": "Gemini (turn 1)"}
        observed = [
            state(turn=before["turn"]),
            state(latest=None, busy=True),
            {**state(latest=None), "responseText": '{"score": 75, "issues": ["Unsafe crop"]}'},
        ]
        with patch.object(web, "_js", side_effect=observed), patch.object(web.time, "sleep"):
            self.assertEqual(web._wait_for_review(4, before)["score"], 75)

    def test_review_verifies_regular_text_chat_and_attaches_candidate_first(self):
        with tempfile.TemporaryDirectory() as directory:
            case = Path(directory)
            candidate = case / "candidate.png"
            reference = case / "reference.png"
            for image in (candidate, reference):
                Image.new("RGB", (8, 8)).save(image)
            with (
                patch.object(web, "_verify_profile"),
                patch.object(web, "_browser_lock", side_effect=nullcontext),
                patch.object(web, "_new_page", return_value=4),
                patch.object(web, "_run") as cli,
                patch.object(web, "_ready", return_value={}),
                patch.object(web, "_js", return_value=True),
                patch.object(web, "_stage_and_submit") as submit,
                patch.object(web, "_wait_for_review", return_value={"score": 83, "issues": []}),
            ):
                self.assertEqual(web.review(case, "Verified scene brief", [reference], candidate, "HEAD", True),
                                 {"score": 83, "issues": []})
            cli.assert_any_call("navigate_page", 4, "--url", web.HOME, "--timeout", 15000)
            page, instruction, images, expected = submit.call_args.args
            self.assertEqual((page, images, expected), (4, [candidate, reference], None))
            for token in ("Verified scene brief", "HEAD", "9:16", "anatomy", "likeness"):
                self.assertIn(token, instruction)
            cli.assert_called_with("close_page", 4)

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
                patch.object(web, "_prefill") as prefill,
                patch.object(web, "_network_requests", return_value=[]),
                patch.object(web, "_submit") as submit,
                patch.object(web, "_wait_for_image", return_value=(CHAT, NEW)),
                patch.object(web, "_download_image", return_value=Image.new("RGB", (1024, 768), "red")),
            ):
                self.assertEqual(web.generate(case, "One new image", [], output), CHAT)
            cli.assert_any_call("navigate_page", 4, "--url", CHAT, "--timeout", 15000)
            prefill.assert_called_once_with(4, "One new image", CHAT)
            submit.assert_called_once_with(4, "One new image", [], CHAT)
            with Image.open(output) as artwork:
                self.assertEqual(artwork.size, (1024, 768))


if __name__ == "__main__":
    unittest.main()
