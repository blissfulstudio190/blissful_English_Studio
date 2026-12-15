import os
import tempfile
import time
import unittest
from pathlib import Path
from studio_speech_cache import SpeechCache, TTL

class SpeechCacheTests(unittest.TestCase):
    def test_reuse_is_private_and_voice_specific(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=SpeechCache(Path(tmp)/'bookings.sqlite3','test-secret')
            key=cache.path('student-a','Hello',('female','adult','natural'))
            other=cache.path('student-b','Hello',('female','adult','natural'))
            changed=cache.path('student-a','Hello',('male','adult','natural'))
            self.assertNotEqual(key,other)
            self.assertNotEqual(key,changed)
            words=[{'time':0,'offset':0}]
            with cache.lock():
                self.assertTrue(cache.store(key,b'fake-mp3',words,'audio/mpeg'))
                self.assertEqual(cache.read(key),(b'fake-mp3',words,'audio/mpeg'))
                self.assertIsNone(cache.read(other))
                self.assertIsNone(cache.read(changed))
                cache.delete_owner('student-a')
                self.assertIsNone(cache.read(key))

    def test_expired_audio_is_pruned(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=SpeechCache(Path(tmp)/'bookings.sqlite3','test-secret')
            key=cache.path('student-a','Hello',('female','adult','natural'))
            with cache.lock():
                self.assertTrue(cache.store(key,b'audio',[],'audio/wav'))
                old=time.time()-TTL-10
                os.utime(key,(old,old))
                cache.prune()
                self.assertFalse(key.exists())

if __name__=='__main__':
    unittest.main()
