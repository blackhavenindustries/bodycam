"""Optional local smoke test. Requires FFmpeg on PATH and Playwright Chromium."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from studio_queue import digest


def smoke(root):
    def cli(script, *args, **kwargs):
        return subprocess.run([sys.executable, str(SCRIPTS / script), *args], cwd=root, check=True, **kwargs)

    video = root / "deliverables" / "sample.mp4"
    video.parent.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x96:r=15:d=12",
                    "-c:v", "libx264", "-movflags", "+faststart", str(video)], check=True)
    cut = dict(id="sample-long-form", video="deliverables/sample.mp4", duration=12,
               project="Synthetic case", title="Sample cut", revision="R1", sha256=digest(video))
    (root / "cut.json").write_text(json.dumps(cut), encoding="utf-8")
    cli("studio_server.py", "ingest", "cut.json")
    finding = dict(id="question", text="Review the exchange", topic="Dialogue finding",
                   persona="Evidence reviewer", evidence=["Synthetic evidence"],
                   correction="Replay the exchange", status="Needs human attention", time=7, end=8)

    def import_queue():
        payload = dict(cut_id=cut["id"], revision=cut["revision"], sha256=cut["sha256"], issues=[
            finding, dict(finding, id="check", topic="Verified finding", status="Verified", time=1, end=2)
        ])
        (root / "queue.json").write_text(json.dumps(payload), encoding="utf-8")
        cli("studio_queue.py", "import", "queue.json")

    import_queue()
    with subprocess.Popen([sys.executable, str(SCRIPTS / "studio_server.py"), "serve", "--port", "0"],
                          cwd=root, stdout=subprocess.PIPE, text=True) as server:
        try:
            url = server.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:"), url
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url, wait_until="networkidle")
                expect(page.locator("#review-kind")).to_have_value("Attention")
                expect(page.locator("#issues button.issue")).to_have_count(1)
                page.wait_for_function("document.querySelector('#edit').readyState >= 2")
                page.locator("#issues button.issue").click()
                page.wait_for_function("Math.abs(document.querySelector('#edit').currentTime - 5) < .1")
                for phrase in ("Evidence reviewer", "Synthetic evidence", "Replay the exchange"):
                    expect(page.locator("#manual-focus")).to_contain_text(phrase)

                page.locator("#feedback").fill("Checked the synthetic cue")
                with page.expect_response(lambda response: response.request.method == "POST"
                                          and response.url.endswith("/human/notes")) as saved:
                    page.locator('[data-action="resolve"]').click()
                assert saved.value.ok, saved.value.text()
                expect(page.locator("#issues button.issue")).to_have_count(0)
                page.reload(wait_until="networkidle")
                expect(page.locator("#issues button.issue")).to_have_count(0)
                page.locator("#review-kind").select_option("agent:Human override")
                expect(page.locator("#issues button.issue")).to_have_count(1)
                expect(page.locator("#issues button.issue")).to_contain_text("Resolved")

                finding["topic"] = "Updated dialogue finding"
                import_queue()
                page.reload(wait_until="networkidle")
                expect(page.locator("#issues button.issue")).to_have_count(1)
                expect(page.locator("#issues button.issue")).to_contain_text("Updated dialogue finding")
                page.locator("#agent-archive summary").click()
                expect(page.locator("#agent-history")).to_contain_text("Superseded")
                expect(page.locator("#agent-history").get_by_text("Dialogue finding", exact=True)).to_be_visible()
                expect(page.locator("#agent-history button, #agent-history a")).to_have_count(0)
                payload = json.loads((root / "queue.json").read_text(encoding="utf-8"))
                payload["issues"] = []
                payload["untimed_issues"] = [dict(finding, id="hold", topic="Case hold",
                                                  time=None, end=None, status="Blocked")]
                (root / "queue.json").write_text(json.dumps(payload), encoding="utf-8")
                cli("studio_queue.py", "import", "queue.json")
                page.reload(wait_until="networkidle")
                card = page.locator("#issues button.issue")
                expect(card).to_have_count(1)
                expect(card).to_contain_text("Whole cut")
                page.locator("#edit").evaluate("(v) => v.currentTime = 3")
                page.wait_for_function("Math.abs(document.querySelector('#edit').currentTime - 3) < .1")
                card.click()
                assert abs(page.locator("#edit").evaluate("(v) => v.currentTime") - 3) < .1
                expect(page.locator("#manual-focus")).to_contain_text("Synthetic evidence")
                assert not errors, errors
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        smoke(Path(tmp))
    print("Studio browser smoke passed")
