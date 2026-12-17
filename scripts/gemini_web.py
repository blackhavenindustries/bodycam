"""Generate artwork in the approved Gemini web account through Chrome DevTools."""
import ctypes
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from PIL import Image, ImageGrab


HOME = "https://gemini.google.com/app"
CHAT_URL = re.compile(r"https://gemini\.google\.com/(?:u/\d+/)?app/[a-f0-9]{16}")
CHAT_FILE = ".gemini-thumbnail-chat.json"
READY_SECONDS = 35
GENERATION_SECONDS = 210

# Edit image distinguishes a Gemini response from images attached to the prompt.
BROWSER_HELPERS = r"""
const composer = () => document.querySelector(
    '[contenteditable=true][aria-label="Ask Gemini"], [contenteditable=true][aria-label="Describe your image"]');
const button = label => [...document.querySelectorAll('button')]
    .find(b => b.getAttribute('aria-label') === label && b.getClientRects().length);
const images = () => [...document.images].filter(i =>
    i.parentElement?.parentElement?.querySelector('button[aria-label="Edit image"]'));
const source = i => i.currentSrc || i.src;
const responseTurn = () => [...document.querySelectorAll('section[data-test-id="model-response"]')].at(-1);
const approved = () => location.origin === 'https://gemini.google.com' &&
    [...document.querySelectorAll('[aria-label^="Google Account:"]')].some(e =>
        e.getAttribute('aria-label').replace(/\s+/g, ' ').trim() ===
            `Google Account: Blackhaven Media (${profileAccount})`);
const pathOK = expected => expected ?
    location.href === expected : /^(?:\/u\/\d+)?\/app\/?$/.test(location.pathname) &&
    !!button('Turn on temporary chat');
"""

STATE = r"""
const response = responseTurn();
const latest = response ? images().filter(i => response.contains(i)).at(-1) : null;
const alerts = [...document.querySelectorAll('[role="alert"]')].map(e => e.innerText);
const messages = [response?.innerText || '', ...alerts].join('\n');
return {
    approved: approved(),
    regular: pathOK(null),
    url: location.href,
    composer: !!composer(),
    draft: composer()?.innerText.trim() || '',
    busy: !![...document.querySelectorAll('button[aria-label*="Stop"]')]
        .find(b => b.getClientRects().length),
    images: images().map(source),
    turn: response?.getAttribute('aria-label') || '',
    settled: response?.getAttribute('data-turn-status') === 'settled',
    latest: latest && Math.max(latest.naturalWidth, latest.naturalHeight) >= 650 ?
        {src: source(latest), size: [latest.naturalWidth, latest.naturalHeight]} : null,
    limited: /(?:image generation limit|limit reached|limit resets|reached (?:your|the).*limit|out of image|try again (?:later|tomorrow)|too many requests|quota exceeded)/i.test(messages),
    alertLimited: alerts.some(text => /(?:limit|quota|too many requests)/i.test(text))
};
"""


def _cli():
    node = shutil.which("node.exe")
    shim = shutil.which("chrome-devtools.cmd")
    if not node or not shim:
        raise RuntimeError("The installed Windows Chrome DevTools CLI is required.")
    # Run its JavaScript entry point directly so prompt/file paths never go through cmd.exe.
    entry = Path(shim).parent / "node_modules/chrome-devtools-mcp/out/Default/gen/src/bin/chrome-devtools.js"
    if not entry.is_file():
        raise RuntimeError("Could not locate the Chrome DevTools CLI JavaScript entry point.")
    return [node, str(entry)]


def _run(*args):
    result = subprocess.run(
        [*_cli(), *map(str, args), "--output-format=json"],
        capture_output=True, encoding="utf-8", timeout=95, check=False,
    )
    try:
        payload = json.loads(result.stdout)
    except ValueError:
        payload = None
    if result.returncode or not isinstance(payload, dict) or payload.get("isError"):
        raise RuntimeError(f"Chrome DevTools failed during {args[0]}.")
    return payload


def _js(page, body):
    account = json.dumps(_profile_info()["user_name"])
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory) / "gemini.js"
        script.write_text(
            f"() => {{\nconst profileAccount = {account};\n{BROWSER_HELPERS}\n{body}\n}}",
            encoding="utf-8",
        )
        result = _run("evaluate_script", "--pageId", page, "--sourcePath", script,
                      "--waitForStableDom", "false")
    match = re.search(r"```json\n(.*?)\n```", result.get("message", ""), re.S)
    if not match:
        raise RuntimeError("Chrome DevTools returned an unexpected script response.")
    return json.loads(match.group(1))


def _profile_info():
    if os.name != "nt":
        raise RuntimeError("Gemini Web requires the approved Windows Chrome profile.")
    local = Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data/Local State"
    try:
        return json.loads(local.read_text(encoding="utf-8"))["profile"]["info_cache"]["Profile 1"]
    except (OSError, ValueError, KeyError) as error:
        raise RuntimeError("Could not read the approved Chrome profile.") from error


def _verify_profile():
    profile = _profile_info()
    if (
        " ".join(profile.get("name", "").split()) != "Blackhaven Industries"
        or profile.get("gaia_name") != "Blackhaven Media"
        or not profile.get("user_name")
    ):
        raise RuntimeError("Chrome Profile 1 is not the approved Blackhaven Industries profile.")
    check = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", r"""
        $profiles = @(Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" |
          Where-Object { $_.CommandLine -and $_.CommandLine -notmatch '--type=|--user-data-dir=' })
        if (@($profiles | Where-Object {
          $_.CommandLine -match '--profile-directory=(?:"Profile 1"|Profile 1)(?:\s|$)'
        }).Count -eq 1) { exit 0 }; exit 1
        """], capture_output=True, timeout=20, check=False,
    )
    if check.returncode:
        raise RuntimeError("Could not verify that Chrome is running the approved Profile 1.")
    status = subprocess.run(
        [*_cli(), "status"],
        capture_output=True, encoding="utf-8", timeout=15, check=False,
    )
    if status.returncode or "daemon is running" not in status.stdout or '"--auto-connect"' not in status.stdout:
        raise RuntimeError("Start Chrome DevTools in auto-connect mode on the approved Chrome first.")


@contextmanager
def _browser_lock():
    # Serialize chat creation and the cross-process clipboard operation.
    import msvcrt
    with (Path(tempfile.gettempdir()) / "bodycam-gemini-web.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise RuntimeError("A Bodycam Gemini generation is already running.") from None
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def _chat_url(value):
    return isinstance(value, str) and bool(CHAT_URL.fullmatch(value))


def _save_chat(chat_file, url):
    with tempfile.NamedTemporaryFile(dir=chat_file.parent, delete=False, mode="w", encoding="utf-8") as file:
        pending = Path(file.name)
        json.dump({"url": url}, file)
    try:
        pending.replace(chat_file)
    finally:
        pending.unlink(missing_ok=True)


def _new_page():
    existing = {p["id"] for p in _run("list_pages")["pages"]}
    pages = _run("new_page", "about:blank").get("pages", [])
    created = [p["id"] for p in pages if p["id"] not in existing and p["url"] == "about:blank"]
    if len(created) != 1:
        raise RuntimeError("Could not identify the new Gemini browser tab.")
    return created[0]


def _ready(page, url):
    until = time.monotonic() + READY_SECONDS
    while time.monotonic() < until:
        state = _js(page, STATE)
        expected = state["url"] == url if url != HOME else state["regular"]
        if expected and state["composer"]:
            if not state["approved"]:
                raise RuntimeError("The active Gemini account could not be verified as Blackhaven Media.")
            if state["draft"] or state["busy"]:
                raise RuntimeError("Gemini already has a draft or a response in progress.")
            return state
        time.sleep(1)
    raise RuntimeError("The regular Gemini chat did not load in the approved account.")


def _upload_uid(node):
    if not isinstance(node, dict):
        return None
    if node.get("role") in {"menuitem", "button"} and re.match(
        r"Upload files\b", node.get("name", ""), re.I
    ):
        return node["id"]
    return next((uid for child in node.get("children", []) if (uid := _upload_uid(child))), None)


def _upload(page, references, expected):
    if not references:
        return
    if not _js(page, f"""
        const inputMenu = button('Open input menu to select tools and upload types');
        if (!approved() || !pathOK({json.dumps(expected)}) || !inputMenu) return false;
        inputMenu.click();
        return true;
    """):
        raise RuntimeError("Gemini's attachment menu was not available in the approved chat.")
    uid = _upload_uid(_run("take_snapshot", page).get("snapshot"))
    if not uid:
        raise RuntimeError("Gemini's Upload files action was not available.")
    _run("upload_file", page, uid, *references)


def _submit(page, prompt, references, expected):
    args = json.dumps({"prompt": prompt, "names": [path.name for path in references], "url": expected})
    until = time.monotonic() + READY_SECONDS
    while time.monotonic() < until:
        if _js(page, rf"""
            const data = {args};
            if (!approved() || !pathOK(data.url)) throw Error('Gemini account or chat changed');
            const field = composer();
            if (!field || !data.names.every(name => [...document.querySelectorAll(
                '[aria-label], [title], [alt]')].some(e =>
                ['aria-label', 'title', 'alt'].some(attr =>
                    (e.getAttribute(attr) || '').includes(name) && e.getClientRects().length
                )))) return false;
            if (!field.innerText.trim()) {{
                field.focus();
                document.execCommand('insertText', false, data.prompt);
            }}
            const normalize = text => text.replace(/\r\n?/g, '\n').trim();
            if (normalize(field.innerText) !== normalize(data.prompt))
                throw Error('Gemini composer contents differ from the verified prompt');
            const send = button('Send message');
            if (!send || send.disabled || send.getAttribute('aria-disabled') === 'true') return false;
            send.click();
            return true;
        """):
            return
        time.sleep(1)
    raise RuntimeError("Gemini did not confirm the attached filenames and enable Send.")


def _wait_for_image(page, before, expected, chat_file):
    until = time.monotonic() + GENERATION_SECONDS
    saved = expected
    while time.monotonic() < until:
        state = _js(page, STATE)
        url = state["url"]
        if not state["approved"] or (saved and url != saved):
            raise RuntimeError("The approved Gemini account or chat changed during generation.")
        if not saved and _chat_url(url):
            _save_chat(chat_file, url)
            saved = url
        new_turn = state["turn"] and state["turn"] != before["turn"]
        if state["limited"] and (state["alertLimited"] or new_turn):
            raise RuntimeError("Gemini reported a generation limit or temporary service failure.")
        latest = state["latest"]
        if (
            saved and new_turn and state["settled"] and not state["busy"]
            and latest and latest["src"] not in before["images"]
        ):
            return saved, latest
        time.sleep(3)
    raise RuntimeError("Gemini did not return a new generated image before the timeout.")


def _clipboard_sequence():
    return ctypes.windll.user32.GetClipboardSequenceNumber()


def _copy_image(page, url, latest):
    _run("select_page", page)
    sequence = _clipboard_sequence()
    args = json.dumps({"url": url, "src": latest["src"]})
    if not _js(page, f"""
        const data = {args};
        if (!approved() || !pathOK(data.url)) return false;
        const image = images().find(i => source(i) === data.src);
        const menu = image?.parentElement.parentElement.querySelector('button[aria-label="More options"]');
        if (!menu) return false;
        menu.click();
        return true;
    """):
        raise RuntimeError("Gemini's new image options could not be verified.")
    if not _js(page, rf"""
        if (!approved() || !pathOK({json.dumps(url)})) return false;
        const copy = [...document.querySelectorAll('[role=menuitem]')].find(e =>
            e.getClientRects().length && /\bcopy\b/i.test(e.innerText) && !/\blink\b/i.test(e.innerText));
        if (!copy) return false;
        copy.click();
        return true;
    """):
        raise RuntimeError("Gemini did not offer Copy image.")
    until = time.monotonic() + 12
    while time.monotonic() < until:
        if _clipboard_sequence() != sequence:
            result = ImageGrab.grabclipboard()
            if isinstance(result, Image.Image) and list(result.size) == latest["size"]:
                return result.convert("RGB")
        time.sleep(0.25)
    raise RuntimeError("A fresh clipboard image matching Gemini's generated dimensions was not available.")


def generate(case_dir: Path, prompt: str, references: list[Path], output: Path) -> str:
    """Submit verified artwork inputs and save a new image, returning its private chat URL."""
    case_dir = case_dir.resolve(strict=True)
    references = [path.resolve(strict=True) for path in references]
    suffix = output.suffix.lower()
    if not prompt.strip() or suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise ValueError("A nonempty prompt and PNG, JPEG or WebP output are required.")
    if not case_dir.is_dir() or not output.resolve().is_relative_to(case_dir):
        raise ValueError("Gemini artwork must be saved within the private case directory.")
    if any(not path.is_file() for path in references):
        raise ValueError("Gemini reference paths must be files.")
    chat_file = case_dir / CHAT_FILE
    _verify_profile()
    with _browser_lock():
        expected = json.loads(chat_file.read_text(encoding="utf-8"))["url"] if chat_file.exists() else None
        if expected is not None and not _chat_url(expected):
            raise ValueError("The private case chat record does not contain a valid Gemini chat URL.")
        page = _new_page()
        url = expected or HOME
        try:
            # The SPA can finish loading even if Chrome reports a network-idle timeout.
            try:
                _run("navigate_page", page, "--url", url, "--timeout", 15000)
            except RuntimeError:
                pass
            before = _ready(page, url)
            # A previous prompt in the same chat can still display its attachment names.
            with tempfile.TemporaryDirectory() as staging:
                nonce = os.urandom(8).hex()
                attachments = []
                for index, reference in enumerate(references, 1):
                    unique = Path(staging) / f"frame-{index}-{nonce}{reference.suffix}"
                    shutil.copyfile(reference, unique)
                    attachments.append(unique)
                _upload(page, attachments, expected)
                _submit(page, prompt, attachments, expected)
            saved, latest = _wait_for_image(page, before, expected, chat_file)
            image = _copy_image(page, saved, latest)
            for reference in references:
                with Image.open(reference) as attached:
                    if attached.size == image.size and attached.convert("RGB").tobytes() == image.tobytes():
                        raise RuntimeError("Gemini returned a copy of an attached reference.")
            output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=output.parent, suffix=suffix, delete=False) as temp:
                pending = Path(temp.name)
            try:
                image.save(pending)
                pending.replace(output)
            finally:
                pending.unlink(missing_ok=True)
            return saved
        finally:
            try:
                _run("close_page", page)
            except RuntimeError:
                pass
