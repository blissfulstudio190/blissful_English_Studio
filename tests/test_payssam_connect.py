"""Signing in to Payssam from the website, against a made-up provider."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_payssam_browser as provider
import studio_payssam_connect as connect

CHILD = [sys.executable, str(Path(__file__).with_name('payssam_sign_in_rehearsal.py'))]


class PayssamConnectTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.seed, self.saved = Path(folder.name) / 'seed.json', Path(folder.name) / 'session.json'
        self.seed.write_text(json.dumps(dict(cookies=[dict(name='s', value='old', domain='manager.payssam.kr')], origins=[])))
        # The child reads the same secret; only its identity matters here.
        for item in (patch.object(provider, 'STATE_FILE', self.seed),
                     patch.dict(os.environ, PAYSSAM_SESSION_FILE=str(self.saved), PAYSSAM_PLAYWRIGHT_ENABLED='1',
                                PAYSSAM_TEST_SEED=str(self.seed)),
                     patch.object(connect, '_ENV', connect._ENV + ('PAYSSAM_TEST_SEED',))):
            item.start()
            self.addCleanup(item.stop)
        self.addCleanup(connect.close)

    def begin(self):
        first = connect.start(CHILD)
        self.assertEqual(first['step'], 'login', first)
        self.assertNotIn('image', first)
        return first['token']

    def ask(self, token, **data):
        return connect.ask(token, connect.command_from(data))

    def test_teacher_signs_in_with_a_code_and_only_the_session_is_kept(self):
        token = self.begin()
        wrong = self.ask(token, action='login', name='teacher', password='wrong')
        self.assertEqual((wrong['step'], wrong['notice']), ('login', '비밀번호가 올바르지 않습니다.'))
        screen = self.ask(token, action='login', name='teacher', password='right')
        self.assertEqual(screen['step'], 'screen')
        self.assertTrue(screen['image'])
        self.assertFalse(self.saved.exists())
        self.assertEqual(self.ask(token, action='type', text='123456')['step'], 'screen')
        point = dict(x=780 / connect.WIDTH, y=300 / connect.HEIGHT)
        done = None
        for y in range(260, 460, 25):
            done = self.ask(token, action='tap', **dict(point, y=y / connect.HEIGHT))
            if done['step'] == 'connected':
                break
        self.assertEqual(done['step'], 'connected', done.get('notice'))
        self.assertEqual(self.saved.stat().st_mode & 0o077, 0)
        kept = provider._saved_state()
        self.assertEqual([c['value'] for c in kept['cookies']], ['signed-in'])
        for secret in ('right', '123456', 'teacher'):
            self.assertNotIn(secret, self.saved.read_text())
        with self.assertRaises(connect.ConnectError):
            self.ask(token, action='look')

    def test_only_the_newest_sign_in_can_be_used_and_closing_ends_its_browser(self):
        old = self.begin()
        process = connect._current.process
        token = self.begin()
        self.assertIsNotNone(process.poll())
        for wrong in (old, '', 'x'):
            with self.assertRaises(connect.ConnectError):
                connect.ask(wrong, dict(action='look'))
        self.assertEqual(self.ask(token, action='look')['step'], 'login')
        process = connect._current.process
        connect.close()
        self.assertIsNotNone(process.poll())

    def test_only_simple_actions_are_accepted(self):
        for bad in ({}, dict(action='goto', url='https://example.test'), dict(action='tap', x=2, y=0),
                    dict(action='tap', x=True, y=0), dict(action='type', text=''), dict(action='type', text='x' * 101),
                    dict(action='key', key='F12'), dict(action='login', name=' ', password='x'),
                    dict(action='login', name='x', password=None), dict(action='scroll', down=1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                connect.command_from(bad)

    def test_a_late_failure_never_removes_the_new_session(self):
        provider.save_session(dict(cookies=[dict(name='s', value='new', domain='manager.payssam.kr')], origins=[]))
        provider._forget_session(dict(cookies=[dict(name='s', value='older', domain='manager.payssam.kr')], origins=[]))
        self.assertTrue(self.saved.exists())
        provider._forget_session(provider._saved_state())
        self.assertFalse(self.saved.exists())


if __name__ == '__main__':
    unittest.main()
