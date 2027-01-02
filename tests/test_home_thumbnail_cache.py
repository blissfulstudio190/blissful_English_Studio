"""Public home derivative cache: verified visibility, restart reuse and bounded storage."""
from pathlib import Path
import tempfile
from unittest.mock import patch

import test_home_sections as fixtures
import unittest


class HomeThumbnailCacheTests(unittest.TestCase):
    setUpClass = classmethod(fixtures.HomeSectionTests.setUpClass.__func__)
    setUp = fixtures.HomeSectionTests.setUp
    post = fixtures.HomeSectionTests.post
    slide = fixtures.HomeSectionTests.slide
    def test_persisted_home_thumbnail_survives_memory_clear_and_respects_visibility(self):
        import studio_home_feed as feed
        import studio_home_thumbnail_cache as cache
        from PIL import Image
        from io import BytesIO
        red = self.slide('f' * 32, fixtures.picture('red'))
        self.post('cache-test', slides=[red])
        client = self.app.test_client()
        path = '/api/post-thumbnail/cache-test'
        with tempfile.TemporaryDirectory() as directory, patch.object(cache, 'cache_directory', return_value=Path(directory)):
            first = client.get(path)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.headers['Cache-Control'], 'private, no-cache')
            tag = first.headers['ETag']
            unchanged = client.get(path, headers={'If-None-Match': tag})
            self.assertEqual((unchanged.status_code, unchanged.data), (304, b''))
            self.assertEqual(unchanged.headers['Cache-Control'], 'private, no-cache')
            self.assertEqual(len(list(Path(directory).glob('*.webp'))), 1)
            feed._thumbnails.clear()
            with patch.object(feed.Image, 'open', side_effect=AssertionError('should not decode warm thumbnail')):
                again = client.get(path)
            self.assertEqual(again.data, first.data)
            self.assertEqual(client.get(path + '?large=1').status_code, 200)
            self.assertEqual(len(list(Path(directory).glob('*.webp'))), 2)
            blue = self.slide('e' * 32, fixtures.picture('blue'))
            self.post('cache-test', slides=[blue])
            changed = client.get(path, headers={'If-None-Match': tag})
            self.assertEqual(changed.status_code, 200)
            self.assertNotEqual(changed.headers['ETag'], tag)
            self.assertNotEqual(changed.data, first.data)
            with Image.open(BytesIO(changed.data)) as image:
                self.assertGreater(image.getpixel((20, 20))[2], 200)
            self.post('cache-test', slides=[blue], published=False)
            hidden = client.get(path, headers={'If-None-Match': changed.headers['ETag']})
            self.assertEqual(hidden.status_code, 404)
            self.assertEqual(hidden.headers['Cache-Control'], 'no-store')

    def test_cache_eviction_and_write_failure_are_best_effort(self):
        import studio_home_thumbnail_cache as cache
        with tempfile.TemporaryDirectory() as directory, patch.object(cache, 'MAX_ITEMS', 2), patch.object(cache, 'MAX_BYTES', 40):
            root = Path(directory)
            result = b'RIFF0000WEBP' + b'0' * 8
            for i in range(3):
                cache.store_cached(root / f'{i}.webp', result)
            self.assertLessEqual(len(list(root.glob('*.webp'))), 2)
            self.assertLessEqual(sum(p.stat().st_size for p in root.glob('*.webp')), 40)
            cache.store_cached(root / 'too-big.webp', b'x' * 41)
            self.assertFalse((root / 'too-big.webp').exists())
            blocked = root / 'not-a-directory'
            blocked.write_bytes(b'x')
            with patch.object(cache, 'cache_directory', return_value=blocked):
                self.assertEqual(cache.persistent_thumbnail(lambda raw: result)(b'x'), result)
