"""Offline mapping from Bodycam Rumble manifest entries to upstream queue data.

Only the upstream VideoMetadata dataclass is loaded. The uploader service, GUI,
Chrome, credential stores and network code are never imported or called.
"""
import argparse
from dataclasses import asdict
from datetime import datetime
import importlib.util
import contextlib
import io
import types
import json
from pathlib import Path
import sys
import tempfile

from visible_hashtags import append_missing_hashtags, validate_visible_hashtags

ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = ROOT / 'tools' / 'Rumble-Upload' / 'app' / 'models' / 'video_metadata.py'
MODEL_NAME = '_bodycam_rumble_upload_video_metadata'


def upstream_model():
    module = sys.modules.get(MODEL_NAME)
    if module is None:
        spec = importlib.util.spec_from_file_location(MODEL_NAME, MODEL_PATH)
        if spec is None or spec.loader is None:
            raise RuntimeError('Cannot load upstream VideoMetadata model')
        module = importlib.util.module_from_spec(spec)
        sys.modules[MODEL_NAME] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            del sys.modules[MODEL_NAME]
            raise
    return module.VideoMetadata


def require_file(item, key):
    value = item.get(key, {}).get('path')
    if not isinstance(value, str) or not Path(value).is_absolute() or not Path(value).is_file():
        raise ValueError(f'{key} must be an existing absolute local file')
    if Path(value).stat().st_size <= 0:
        raise ValueError(f'{key} must not be empty')
    return value


def visible_description(description, hashtags, exception=None):
    if not isinstance(description, str) or not description.strip():
        raise ValueError('Description must be 1–5000 characters')
    if not isinstance(hashtags, list) or len(hashtags) > 10 or any(
            not isinstance(tag, str) for tag in hashtags):
        raise ValueError('Rumble requires an explicit list of at most 10 visible hashtags')
    copy = append_missing_hashtags(description, hashtags)
    validate_visible_hashtags(copy, hashtags, exception)
    if len(copy) > 5000:
        raise ValueError('Description including visible hashtags must be 1–5000 characters')
    return copy


def prepare(row):
    if row.get('destination') != 'rumble':
        raise ValueError('Expected a Rumble manifest entry')
    if type(row.get('part')) is not int or row['part'] <= 0:
        raise ValueError('part must be a positive integer')
    title, description = row.get('title'), row.get('description')
    if not isinstance(title, str) or not title.strip() or len(title) > 100:
        raise ValueError('Title must be 1–100 characters')
    tags = row.get('hashtags')
    description = visible_description(description, tags, row.get('hashtag_exception'))
    schedule = datetime.fromisoformat(row['scheduled_at'].replace('Z', '+00:00'))
    if schedule.utcoffset() is None:
        raise ValueError('Schedule must contain an explicit UTC offset')
    if schedule.minute % 5 or schedule.second or schedule.microsecond:
        raise ValueError('Upstream rounds to a five-minute grid; refusing to alter the requested time')
    metadata = upstream_model()(local_file_path=require_file(row, 'video'), title=title, description=description,
                                tags=list(tags), thumbnail_local_path=require_file(row, 'cover'), scheduled_date=schedule)
    result = asdict(metadata)
    result['scheduled_date'] = metadata.scheduled_date.isoformat()
    return result


def verify_roundtrip(queue):
    """Exercise upstream queue persistence against a disposable file only."""
    upstream_model()
    names = ('app', 'app.models', 'app.models.video_metadata', 'app.utils', 'app.utils.config')
    original = {name: sys.modules.get(name) for name in names}
    try:
        with tempfile.TemporaryDirectory(prefix='bodycam-rumble-queue-') as folder:
            app = types.ModuleType('app'); app.__path__ = []
            models = types.ModuleType('app.models'); models.__path__ = []
            utils = types.ModuleType('app.utils'); utils.__path__ = []
            config = types.ModuleType('app.utils.config')
            config.DEFAULT_CATEGORY = 'News'; config.PROJECT_ROOT = folder
            sys.modules.update({'app': app, 'app.models': models, 'app.models.video_metadata': sys.modules[MODEL_NAME],
                                'app.utils': utils, 'app.utils.config': config})
            store_path = ROOT / 'tools' / 'Rumble-Upload' / 'app' / 'services' / 'data_store.py'
            spec = importlib.util.spec_from_file_location('_bodycam_rumble_temp_store', store_path)
            store = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(store)
            store.DATA_FILE = str(Path(folder) / 'queue_data.json')
            objects = [upstream_model()(**{**item, 'scheduled_date':
                       datetime.fromisoformat(item['scheduled_date']) if item['scheduled_date'] else None}) for item in queue]
            with contextlib.redirect_stdout(io.StringIO()):
                store.save_queue(objects)
                loaded = store.load_queue()
            restored = []
            for obj in loaded:
                item = asdict(obj)
                item['scheduled_date'] = obj.scheduled_date.isoformat() if obj.scheduled_date else None
                restored.append(item)
            if restored != queue:
                raise ValueError('Upstream queue round-trip changed the prepared data')
            return True
    finally:
        for name, module in original.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def self_test():
    with tempfile.TemporaryDirectory(prefix='bodycam-rumble-adapter-') as folder:
        root = Path(folder)
        (root/'video.mp4').write_bytes(b'test')
        (root/'cover.jpg').write_bytes(b'test')
        row = {'destination':'rumble', 'part':1, 'video':{'path':str(root/'video.mp4')},
               'cover':{'path':str(root/'cover.jpg')}, 'title':'Title', 'description':'Description',
               'hashtags':['#Tag'], 'scheduled_at':'2026-12-14T19:00:00-06:00'}
        item = prepare(row)
        assert item['scheduled_date'] == row['scheduled_at'] and item['tags'] == ['#Tag']
        assert item['thumbnail_local_path'] == str(root/'cover.jpg')
        assert item['description'] == 'Description\n\n#Tag'
        assert json.loads(json.dumps(item)) == item
        assert prepare({**row, 'scheduled_at':'2026-12-13T19:00:00-06:00'})['scheduled_date'].startswith('2026-12-13')
        assert verify_roundtrip([item])
        for updates in ({'scheduled_at':'2026-12-14T19:01:00-06:00'}, {'destination':'tiktok'}):
            try:
                prepare({**row, **updates})
            except ValueError:
                pass
            else:
                raise AssertionError(f'Invalid input accepted: {updates}')
        try:
            prepare({**row, 'cover':{'path':str(root/'missing.jpg')}})
        except ValueError:
            pass
        else:
            raise AssertionError('Missing cover accepted')
    print('Offline fixture checks passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', help='Read local Rumble entries and print the mapped queue as JSON')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    try:
        if args.self_test:
            self_test()
        elif args.manifest:
            data = json.loads(Path(args.manifest).read_text(encoding='utf-8-sig'))
            entries = sorted((r for r in data['destinations'] if r.get('destination') == 'rumble'), key=lambda r:r['part'])
            if not entries or len({r['part'] for r in entries}) != len(entries):
                raise ValueError('Missing Rumble entries or duplicate part numbers')
            queue = [prepare(entry) for entry in entries]
            verify_roundtrip(queue)
            print(json.dumps(queue, ensure_ascii=False, indent=2))
        else:
            parser.error('Choose --self-test or --manifest')
    except (ValueError, KeyError, OSError, TypeError, RuntimeError) as exc:
        parser.exit(1, f'Offline Rumble adapter failed: {exc}\n')
