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

    def test_corrupt_entries_and_symlinks_do_not_escape_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=SpeechCache(Path(tmp)/'synthetic.sqlite3','test-secret')
            key=cache.path('student-a','Hello',('female','adult','natural'))
            outside=Path(tmp)/'outside.audio'
            outside.write_bytes(b'private fixture')
            with cache.lock():
                key.write_bytes(b'bad')
                self.assertIsNone(cache.read(key))
                self.assertFalse(key.exists())
                key.symlink_to(outside)
                self.assertIsNone(cache.read(key))
                cache.prune()
                self.assertEqual(outside.read_bytes(),b'private fixture')
                key.unlink()
                self.assertFalse(cache.store(key,b'',[],'audio/wav'))
                self.assertFalse(key.exists())

if __name__=='__main__':
    unittest.main()
