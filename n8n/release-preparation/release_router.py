"""One manifest row at a time. CLI is offline validation only."""
import argparse
import json
from pathlib import Path
from datetime import datetime, timezone
import browser_upload
import instagram_reels
import youtube_adapter
from youtube_uploader import youtube_rows


def route(row, *, execute=False, ledger=None, user_data=None, instagram=None, video_url=None):
    platform = row['destination']
    live = execute is True
    if platform in ('youtube_full', 'youtube_shorts'):
        if live and not ledger:
            raise ValueError('A persistent YouTube receipt directory is required')
        return youtube_adapter.submit(row, ledger, execute=live)
    if platform in ('rumble', 'tiktok'):
        if platform == 'rumble':
            row = {'category': 'News', **row}
        browser_upload.validate(row)
        if live:
            if not user_data:
                raise ValueError('Blackhaven Chrome user data directory required')
            return browser_upload.run_row(user_data, row, execute=True)
        return {'scheduled_at': row['scheduled_at']}
    if platform == 'instagram_reels':
        item = instagram_reels.prepare(row)
        if datetime.fromisoformat(item['scheduled_at']) <= datetime.now(timezone.utc):
            raise ValueError('Instagram time has passed')
        if not live:
            return item
        if instagram is None or not video_url:
            raise ValueError('Instagram client and explicit HTTPS media URL required')
        return instagram.create(row, video_url)
    raise ValueError('Unsupported destination')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifests', type=Path, nargs='+')
    args = parser.parse_args()
    failed = False
    for path in args.manifests:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        rows = list(youtube_rows(data)) + [r for r in data['destinations'] if r.get('video') and r['destination'] in ('rumble','tiktok','instagram_reels')]
        if not rows:
            parser.error('Manifest contains no supported videos')
        for row in rows:
            try:
                result = route(row)
                status = 'offline OK ' + result['scheduled_at']
            except (ValueError, KeyError, TypeError, OSError) as error:
                failed = True
                status = 'BLOCKED ' + str(error)
            print(row['destination'], row.get('part', '-'), status)
    raise SystemExit(int(failed))
