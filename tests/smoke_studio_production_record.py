"""Run with python tests/smoke_studio_production_record.py and Playwright Chromium."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

SERVER = Path(__file__).resolve().parents[1] / "scripts" / "studio_server.py"


def run(workspace):
    home = workspace / "analysis" / "human-review"
    home.mkdir(parents=True)
    media = workspace / "deliverables"
    media.mkdir()
    cuts = []
    for number, kind, title in ((1, "long-form", "Test documentary"), (2, "short-01", "Test short")):
        filename = f"deliverables/{kind}.mp4"
        (workspace / filename).write_bytes(b"isolated browser fixture")
        cuts.append(dict(id=f"987654-{kind}", revision="R1", title=title, project="Test case",
                         sha256=str(number) * 64, duration=20, video=filename, issues=[], spans=[]))
    (home / "catalog.json").write_text(json.dumps(cuts), encoding="utf-8")
    with subprocess.Popen([sys.executable, str(SERVER), "--workspace", str(workspace), "serve", "--port", "0"],
                          stdout=subprocess.PIPE, text=True) as server:
        try:
            url = server.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:"), url
            verify_browser(url, cuts)
        finally:
            server.terminate()


def verify_browser(url, cuts):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + "#cut=" + cuts[0]["id"])
        panel = page.locator(".production-record")
        readiness = panel.locator("details").filter(has_text="Production readiness")
        readiness.locator("summary").click()
        intake = readiness.locator("fieldset").filter(has_text="Inventory and rights assessment")
        intake.get_by_label("Status").select_option("verified")
        intake.get_by_label("Finding or evidence reference").fill("Fixture evidence")
        readiness.get_by_role("button", name="Save production readiness").click()
        expect(readiness.get_by_role("status")).to_have_text("Saved locally.")
        expect(readiness.locator("summary")).to_contain_text("1 verified")

        evidence = panel.locator("details").filter(has_text="Narration evidence")
        evidence.locator("summary").click()
        evidence.get_by_role("button", name="Add claim").click()
        evidence.get_by_label("Narration claim").fill("Fixture narration")
        evidence.get_by_label("Verified public citation URL").fill("invalid")
        evidence.get_by_role("button", name="Save narration evidence").click()
        expect(evidence.locator("form > span")).to_contain_text("HTTP or HTTPS")
        evidence.get_by_label("Verified public citation URL").fill("https://example.org/agency")
        evidence.get_by_label("Claim status").select_option("verified")
        evidence.get_by_role("button", name="Save narration evidence").click()
        expect(evidence.locator("form > span")).to_have_text("Saved locally.")

        rights = panel.locator("details").filter(has_text="Rights and agency correspondence")
        rights.locator("summary").click()
        rights.get_by_label("Assessment status").select_option("permission requested")
        rights.get_by_role("button", name="Save rights and agency correspondence").click()
        expect(rights.get_by_role("status")).to_have_text("Saved locally.")

        quality = panel.locator("details").filter(has_text="Production quality")
        quality.locator("summary").click()
        quality.locator("fieldset").filter(has_text="Audio").get_by_label("Status").select_option("blocked")
        quality.get_by_role("button", name="Save production quality").click()
        expect(quality.locator("summary")).to_contain_text("1 blocked")

        page.get_by_role("button", name="Publishing summary", exact=True).click()
        expect(page.locator("#publishing-workspace")).to_be_visible()
        expect(panel).to_be_hidden()

        page.locator("#queue").get_by_role("button", name="Test short").click()
        expect(readiness.locator("summary")).to_contain_text("0 verified")
        expect(rights.locator("summary")).to_contain_text("permission requested")
        expect(evidence.locator("summary")).to_contain_text("No claims recorded")
        page.locator("#queue").get_by_role("button", name="Test documentary").click()
        page.reload()
        expect(readiness.locator("summary")).to_contain_text("1 verified")
        expect(evidence.locator("summary")).to_have_text("Narration evidence · 1 claim")
        expect(quality.locator("summary")).to_contain_text("1 blocked")
        page.locator("#workflow-open").click()
        expect(page.locator("#wf-counts")).to_contain_text("35 Implemented")
        page.locator("#wf-filter").select_option("all")
        expect(page.locator("#wf-list details")).to_have_count(81)
        page.locator("#wf-filter").select_option("remaining")
        expect(page.locator("#wf-list details")).to_have_count(46)
        page.locator("#wf-search").fill("1")
        page.locator("#wf-list summary").click()
        row = page.locator("#wf-list details")
        row.get_by_label("Reviewer").fill("Coordinator")
        row.get_by_label("Assigned case worker").fill("Editor")
        row.get_by_label("Evidence, time range or reason").fill("Fixture assignment")
        row.get_by_label("Review state").select_option("verified")
        row.get_by_role("button", name="Save review").click()
        expect(page.locator("#wf-status")).to_contain_text("Saved #1")
        page.locator("#wf-cut").select_option(cuts[1]["id"])
        expect(page.locator("#wf-status")).to_contain_text("Worker: Editor")
        page.locator("#wf-close").click()
        expect(page.locator("#workflow-dialog")).to_be_hidden()
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        run(Path(directory))
    print("Integrated Studio production record browser smoke test passed.")
