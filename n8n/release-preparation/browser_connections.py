"""Read-only uploader checks in the already authenticated Blackhaven Chrome context."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'Rumble-Upload'))


def profile_name(user_data):
    state = json.loads((Path(user_data) / 'Local State').read_text(encoding='utf-8'))
    if ' '.join(state['profile']['info_cache']['Profile 1']['name'].split()) != 'Blackhaven Industries':
        raise ValueError('Profile 1 is not named Blackhaven Industries')


def page_url(url, host, path):
    parsed = urlparse(url)
    return parsed.scheme == 'https' and parsed.hostname == host and parsed.path.rstrip('/') == path.rstrip('/')


def unique(items, label):
    if len(items) != 1:
        raise ValueError(f'Expected exactly one {label} tab, found {len(items)}')
    return items[0]


class ReadOnlyElement:
    def __init__(self, locator):
        self.locator = locator

    def is_displayed(self):
        return self.locator.is_visible()


class SeleniumBridge:
    """Only the lookup API used by Rumble-Upload's dashboard check."""
    def __init__(self, page):
        self.page = page

    def find_elements(self, by, value):
        if by != 'xpath':
            raise ValueError('Only XPath inspection is supported')
        return [ReadOnlyElement(item) for item in self.page.locator('xpath=' + value).all()]


def inspect_context(context, platform=None):
    result = {'profile': 'Blackhaven Industries / Profile 1'}
    def tab(host, path):
        return unique([p for p in context.pages if page_url(p.url, host, path)], host + path)

    if platform not in (None, 'rumble', 'tiktok'):
        raise ValueError('Unknown platform')
    if platform in (None, 'rumble'):
        from app.services import rumble_service
        studio = tab('studio.rumble.com', '/home')
        if not studio.get_by_role('button', name='Open account menu, signed in as @DonutDispatch', exact=True).is_visible():
            raise ValueError('Rumble Studio account not confirmed')
        if rumble_service._find_upload_button(SeleniumBridge(studio), timeout=2) is None:
            raise ValueError('Rumble Studio upload button missing')
        result['rumble'] = 'Authenticated, Rumble-Upload dashboard check passed through Playwright bridge'
    if platform == 'rumble':
        return result
    from tiktok_uploader import config, TikTokUploader
    home = tab('www.tiktok.com', '/tiktokstudio')
    upload = tab('www.tiktok.com', '/tiktokstudio/upload')
    handles = {a.get_attribute('href').rstrip('/') for a in home.locator('a[href^="/@"]').all() if a.is_visible()}
    if handles != {'/@donut_dispatch'}:
        raise ValueError('TikTok Studio account not confirmed')

    class AttachedTikTok(TikTokUploader):
        # Use only the existing authenticated tab. The upstream constructor starts a separate auth flow.
        def __init__(self, page):
            self._page = page
            self.headless = False
            self._browser_context = None

        def close(self):
            pass  # Blackhaven owns this tab.

        def upload_videos(self, *args, **kwargs):
            raise RuntimeError('Media transfers are disabled during browser verification')

    client = AttachedTikTok(upload)
    inputs = client.page.locator('xpath=' + config.selectors.upload.upload_video)
    if inputs.count() != 1 or inputs.evaluate('(e) => e.files.length') != 0:
        raise ValueError('Expected one empty TikTok file selector')
    result['tiktok'] = 'Authenticated, empty upload control'
    return result


@contextmanager
def verified_context(user_data):
    from tiktok_uploader.browsers import sync_playwright
    root = Path(user_data).resolve(strict=True)
    profile_name(root)
    port, route = (root / 'DevToolsActivePort').read_text().splitlines()[:2]
    if not port.isdigit() or not route.startswith('/devtools/browser/'):
        raise ValueError('Chrome remote debugging endpoint unavailable')
    with sync_playwright() as runtime:
        browser = runtime.chromium.connect_over_cdp(f'ws://127.0.0.1:{port}{route}', no_defaults=True, timeout=90000)
        versions = [page for ctx in browser.contexts for page in ctx.pages
                    if page.url.rstrip('/') == 'chrome://version']
        matches = [page for page in versions if Path(page.locator('#profile_path').inner_text(timeout=4000)).resolve() == root / 'Profile 1']
        if not matches:
            raise ValueError('Open chrome://version in Blackhaven Chrome Profile 1')
        if len(matches) != 1:
            raise ValueError('Expected exactly one matching Chrome version tab')
        yield matches[0].context


def run(user_data, callback=None):
    with verified_context(user_data) as context:
        return callback(context) if callback is not None else inspect_context(context)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user-data-dir', required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.user_data_dir), indent=2))
    except ValueError as exc:
        parser.exit(1, f'Browser verification failed: {exc}\n')
    except Exception as exc:
        parser.exit(1, f'Browser connection failed: {type(exc).__name__}. Check debugging permission and the Studio tabs.\n')
