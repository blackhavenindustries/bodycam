import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, Mock, MagicMock
import browser_upload as adapter


class Page:
    def __init__(self, url):
        self.url = url


class Context:
    pages = [Page('https://www.tiktok.com/tiktokstudio/upload'), Page('https://studio.rumble.com/home')]


class UploadAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        video = Path(self.temp.name) / 'video.mp4'
        cover = Path(self.temp.name) / 'cover.jpg'
        video.write_bytes(b'video')
        cover.write_bytes(b'image')
        self.now = datetime(2026, 12, 10, tzinfo=timezone.utc)
        self.row = {'destination': 'tiktok', 'status': 'ready_for_manual_review', 'issues': [],
                    'video': {'path': str(video), 'bytes': 5}, 'cover': {'path': str(cover), 'bytes': 5},
                    'scheduled_at': (self.now + timedelta(days=1)).isoformat(), 'description': 'caption',
                    'title': 'title', 'category': 'News', 'hashtags': []}

    def test_default_only_preflights(self):
        with patch.object(adapter, 'inspect_context') as inspect, patch.object(adapter, 'prepare_tiktok') as execute:
            result = adapter.prepare(Context(), self.row, now=self.now)
            self.assertEqual(result['status'], 'preflight_passed')
            inspect.assert_called_once()
            execute.assert_not_called()

    def test_explicit_execution_and_identity_gate(self):
        with patch.object(adapter, 'inspect_context', side_effect=ValueError('wrong account')), patch.object(adapter, 'prepare_tiktok') as execute:
            with self.assertRaises(ValueError):
                adapter.prepare(Context(), self.row, execute=True, now=self.now)
            execute.assert_not_called()
        with patch.object(adapter, 'inspect_context'), patch.object(adapter, 'prepare_tiktok') as execute:
            result = adapter.prepare(Context(), self.row, execute=True, now=self.now, posts=[], inventory_complete=True)
            self.assertEqual(result['status'], 'prepared_not_submitted')
            execute.assert_called_once()

    def test_rejects_wrong_time_changed_asset_and_missing_category(self):
        for value in ('2026-12-10T00:00:00+00:00', '2026-12-11T00:01:00+00:00', '2026-12-11T00:00:00'):
            with self.assertRaises(ValueError):
                adapter.validate({**self.row, 'scheduled_at': value}, self.now)
        with self.assertRaises(ValueError):
            adapter.validate({**self.row, 'video': {**self.row['video'], 'bytes': 99}}, self.now)
        with self.assertRaises(ValueError):
            adapter.validate({**self.row, 'destination': 'rumble', 'category': ''}, self.now)

    def test_run_row_uses_verified_context_callback_and_default(self):
        with patch.object(adapter, 'run', side_effect=lambda user_data, callback: callback(Context())) as run, \
             patch.object(adapter, 'inspect_context'), patch.object(adapter, 'prepare_tiktok') as execute:
            result = adapter.run_row('profile', self.row, now=self.now)
            self.assertEqual(result['status'], 'preflight_passed')
            run.assert_called_once()
            execute.assert_not_called()

    def test_tiktok_inventory_guard(self):
        with patch.object(adapter, 'inspect_context'), patch.object(adapter, 'prepare_tiktok') as execute:
            with self.assertRaisesRegex(ValueError, 'ambiguous'):
                adapter.prepare(Context(), self.row, execute=True, now=self.now)
            execute.assert_not_called()

    @patch.object(adapter, 'inspect_context')
    def test_studio_delayed_row_and_duplicate(self, inspect):
        page = MagicMock()
        page.url = 'https://www.tiktok.com/tiktokstudio/content'
        context = Mock(pages=[page])
        row = dict(self.row, part=1)
        saved = 'caption\nDec 10, 6:00\u202fPM (GMT-6) Chicago\nEveryone'
        page.locator.return_value.inner_text.side_effect = ['', saved, saved + '\n' + saved, '']
        self.assertEqual(adapter.verify_studio_posts(context, [row])[0]['status'], 'verified')
        page.reload.assert_called_once()
        for _ in range(2):
            self.assertEqual(adapter.verify_studio_posts(context, [row], 1)[0]['status'], 'hold_for_review')
        page.click.assert_not_called()

    def test_wrong_timezone_stops_before_file_selection(self):
        page = Mock()
        page.evaluate.return_value = 'UTC'
        with self.assertRaisesRegex(ValueError, 'Chicago'):
            adapter.prepare_tiktok(page, self.row, self.now + timedelta(days=1))
        page.locator.assert_not_called()

    def test_reconcile_requires_complete_inventory_and_exact_unique_match(self):
        good = {'caption': 'caption', 'scheduled_at': self.row['scheduled_at'], 'visibility': 'Everyone', 'id': '123'}
        reconcile = lambda posts, **kw: adapter.reconcile_tiktok(self.row, posts, account=kw.get('account', 'donut_dispatch'), inventory_complete=kw.get('complete', True))['status']
        self.assertEqual(reconcile([]), 'absent')
        self.assertEqual(reconcile([], complete=False), 'ambiguous')
        self.assertEqual(reconcile([], account='other'), 'ambiguous')
        self.assertEqual(reconcile([good]), 'verified')
        self.assertEqual(reconcile([good, good]), 'ambiguous')
        self.assertEqual(reconcile([{**good, 'visibility': 'Private'}]), 'conflict')
        self.assertEqual(reconcile([{**good, 'scheduled_at': '2026-12-12T00:00:00Z'}]), 'conflict')
        self.assertEqual(reconcile([{**good, 'scheduled_at': '2026-12-11T00:00:00'}]), 'ambiguous')
        self.assertEqual(reconcile([{}]), 'ambiguous')

    def test_string_false_does_not_enable_execution(self):
        with patch.object(adapter, 'inspect_context'), patch.object(adapter, 'prepare_tiktok') as execute:
            result = adapter.prepare(Context(), self.row, execute='false', now=self.now)
            self.assertEqual(result['status'], 'preflight_passed')
            execute.assert_not_called()

    def test_tiktok_prepares_and_never_clicks_final_schedule(self):
        page = MagicMock()
        page.evaluate.return_value = 'America/Chicago'
        video, editor, cover, radio, date, time = (Mock() for _ in range(6))
        video.count.return_value = 1
        video.evaluate.return_value = 0
        editor.count.return_value = 1
        editor.inner_text.return_value = 'caption'
        cover.count.return_value = 1
        radio.is_checked.return_value = True
        date.inner_text.return_value = 'Dec 10, 2026'
        time.inner_text.return_value = '18:00'
        time.get_attribute.return_value = 'false'
        elements = {'input[type=file][accept*="video"]': video, '[role=dialog]': Mock(count=Mock(return_value=0)), '[contenteditable=true]': editor,
                    'img.cover-image': cover, 'input[value=schedule]': radio}
        page.locator.side_effect = lambda selector: elements[selector]
        page.get_by_label.side_effect = lambda name, exact: {'Select date': date, 'Select time': time}[name]
        adapter.prepare_tiktok(page, self.row, self.now + timedelta(days=1))
        video.set_input_files.assert_called_once_with(self.row['video']['path'])
        editor.evaluate.assert_called_once()
        page.keyboard.press.assert_any_call('Control+A')
        page.keyboard.press.assert_any_call('Backspace')
        self.assertFalse(any(call.kwargs.get('name') == 'Schedule' for call in page.get_by_role.call_args_list))

    def test_tiktok_rejects_caption_mismatch_before_cover(self):
        page = MagicMock()
        page.evaluate.return_value = 'America/Chicago'
        video, editor = Mock(), Mock()
        video.count.return_value = editor.count.return_value = 1
        video.evaluate.return_value = 0
        editor.inner_text.return_value = 'wrong caption'
        page.locator.side_effect = lambda selector: {
            'input[type=file][accept*="video"]': video,
            '[role=dialog]': Mock(count=Mock(return_value=0)), '[contenteditable=true]': editor,
        }[selector]
        with self.assertRaisesRegex(ValueError, 'caption readback'):
            adapter.prepare_tiktok(page, self.row, self.now + timedelta(days=1))
        page.expect_file_chooser.assert_not_called()

    def test_rumble_successful_preparation_stops_before_terms_or_finish(self):
        page = Mock()
        page.evaluate.return_value = 'America/Chicago'
        dialog = Mock()
        hidden, button, other = Mock(), Mock(), Mock()
        hidden.is_visible.return_value = False
        page.get_by_role.return_value.all.return_value = [hidden, button, other, Mock()]
        button.is_visible.return_value = True
        dialog.count.return_value = 0
        video, title, description, status, thumbnail, preview = (Mock() for _ in range(6))
        category, tags, visibility, radio, field = (Mock() for _ in range(5))
        title.input_value.return_value = 'title'
        description.input_value.return_value = 'caption'
        category.first.inner_text.return_value = 'News'
        tags.input_value.return_value = 'one,two'
        visibility.get_attribute.return_value = 'false'
        radio.get_attribute.return_value = 'true'
        field.input_value.return_value = 'Friday, December 11, 2026 12:00AM'
        dialog_elements = {
            "input[type=file][accept^='video']": video,
            "input[placeholder^='Title']": title,
            "textarea[placeholder^='Description']": description,
            '[role=status][aria-live]': status,
            "input[type=file][accept^='image']": thumbnail,
            "img[alt='custom-thumbnail-preview']": preview,
            "xpath=.//button[img[@alt='Down arrow']]": category,
            "input[placeholder='Add tags']": tags,
            "xpath=.//button[@aria-expanded and starts-with(normalize-space(), 'Visibility')]": visibility,
            "button[role=radio][value='scheduled']": radio,
            "input[placeholder='Pick a time']": field,
        }
        dialog.locator.side_effect = lambda selector: dialog_elements[selector]
        month, day, calendar, slots = Mock(), Mock(), Mock(), Mock()
        month.inner_text.return_value = 'December 2026'
        day.get_attribute.return_value = 'false'
        calendar.count.return_value = 1
        slots.get_by_text.return_value.get_attribute.return_value = ''
        elements = {'[role=dialog]': dialog, '.react-datepicker__current-month': month,
                    '.react-datepicker__day--011:not(.react-datepicker__day--outside-month)': day,
                    '.react-datepicker': calendar, '.react-datepicker__time-list-item': slots}
        page.locator.side_effect = lambda selector: elements[selector]
        row = {**self.row, 'destination': 'rumble', 'hashtags': ['#one', '#two']}
        adapter.prepare_rumble(page, row, self.now + timedelta(days=1, hours=6))
        hidden.click.assert_not_called()
        button.click.assert_called_once()
        other.click.assert_not_called()
        video.set_input_files.assert_called_once_with(row['video']['path'])
        thumbnail.set_input_files.assert_called_once_with(row['cover']['path'])
        title.fill.assert_called_once_with('title')
        description.fill.assert_called_once_with('caption')
        tags.fill.assert_called_once_with('one,two')
        status.get_by_text.assert_called_once_with('Checks complete. No issues found.', exact=True)
        radio.click.assert_called_once()
        slots.get_by_text.assert_called_once_with('12:00 AM', exact=True)
        slots.get_by_text.return_value.click.assert_called_once()
        dialog.get_by_role.assert_called_once_with('button', name='Go to next step', exact=True)

    def test_ambiguous_local_time_is_rejected(self):
        page = type('Fake', (), {'evaluate': lambda self, script: 'America/Chicago'})()
        with self.assertRaises(ValueError):
            adapter.local_time(page, datetime(2026, 11, 1, 6, 30, tzinfo=timezone.utc))


if __name__ == '__main__':
    unittest.main()
