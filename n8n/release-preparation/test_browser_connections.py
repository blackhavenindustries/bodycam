import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

spec = importlib.util.spec_from_file_location('browser_connections', Path(__file__).with_name('browser_connections.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class BrowserConnectionsTests(unittest.TestCase):
    def test_rumble_without_tiktok(self):
        from unittest.mock import patch
        page = Mock(url='https://studio.rumble.com/home')
        with patch('app.services.rumble_service._find_upload_button', return_value=Mock()):
            result = module.inspect_context(Mock(pages=[page]), 'rumble')
        self.assertIn('rumble', result)
        self.assertNotIn('tiktok', result)

    def test_profile_name(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / 'Local State'
            state.write_text(json.dumps({'profile': {'info_cache': {'Profile 1': {'name': 'Blackhaven Industries'}}}}))
            module.profile_name(folder)
            state.write_text(json.dumps({'profile': {'info_cache': {'Profile 1': {'name': 'Other'}}}}))
            with self.assertRaises(ValueError):
                module.profile_name(folder)

    def test_exact_tab_selection(self):
        self.assertTrue(module.page_url('https://www.tiktok.com/tiktokstudio/', 'www.tiktok.com', '/tiktokstudio'))
        self.assertFalse(module.page_url('https://www.tiktok.com/tiktokstudio/upload', 'www.tiktok.com', '/tiktokstudio'))
        self.assertFalse(module.page_url('https://www.tiktok.com.evil.test/tiktokstudio', 'www.tiktok.com', '/tiktokstudio'))
        with self.assertRaises(ValueError):
            module.unique([1, 2], 'test')

    def test_bridge_counts_and_rejects_other_queries(self):
        page = Mock()
        page.locator.return_value.all.return_value = [Mock(), Mock()]
        elements = module.SeleniumBridge(page).find_elements('xpath', '//button')
        self.assertEqual(len(elements), 2)
        page.locator.assert_called_once_with('xpath=//button')
        self.assertTrue(all(x.is_displayed() for x in elements))
        with self.assertRaises(ValueError):
            module.SeleniumBridge('1').find_elements('css selector', 'button')


if __name__ == '__main__':
    unittest.main()
