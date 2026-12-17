"""Tests use fake responses only: no scheduler secret or live network access."""
import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo
from studio_scheduled_jobs import BACKUP_PATH, ScheduledClient, run_backup

spec = importlib.util.spec_from_file_location('notification_cron', Path(__file__).resolve().parents[1]/'notification-cron.py')
cron = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cron)

KEY = 'disposable-test-key-with-32-characters'
ENV = {'BACKUP_KEY': KEY, 'NOTIFICATION_KEY': KEY}
KST = ZoneInfo('Asia/Seoul')


class SchedulerTests(unittest.TestCase):
    def test_five_bounded_windows_cover_seoul_time(self):
        windows = [(h,m) for h in range(24) for m in range(0,60,5)
                   if cron.backup_due(datetime(2026,12,18,h,m,tzinfo=KST))]
        self.assertEqual(windows,[(3,0),(3,15),(4,0),(12,0),(20,0)])
        self.assertTrue(cron.backup_due(datetime(2026,12,17,18,3,tzinfo=timezone.utc)))
        self.assertFalse(cron.backup_due(datetime(2026,12,18,17,25,tzinfo=KST)))

    def test_ready_snapshot_is_not_requested_again(self):
        client = Mock()
        client.request.return_value = {'state':'ready','date':'2026-12-18'}
        run_backup(client,KEY)
        client.request.assert_called_once_with(BACKUP_PATH,key=KEY)

    def test_first_backup_is_created_then_restore_verified(self):
        client = Mock()
        client.request.side_effect = [{'state':'pending'}, {'state':'created'}, {'state':'ready'}]
        run_backup(client,KEY)
        self.assertEqual([call.kwargs.get('method','GET') for call in client.request.call_args_list],
                         ['GET','POST','GET'])

    def test_pending_restore_fails_task_so_next_slot_can_retry(self):
        client = Mock()
        client.request.side_effect = [{'state':'pending'}, {'state':'created'}, {'state':'pending'}]
        with self.assertRaises(RuntimeError):
            run_backup(client,KEY)

    def test_old_post_only_server_remains_compatible_during_rollout(self):
        client = Mock()
        client.request.side_effect = [HTTPError('https://example.invalid',405,'',{},None),{'state':'created'}]
        run_backup(client,KEY)
        self.assertEqual(client.request.call_count,2)

    def test_backup_independent_of_notification_flags_and_failure(self):
        scheduled = datetime(2026,12,18,3,0,tzinfo=KST)
        for config in ({'notificationsEnabled':False,'pushEnabled':False},OSError('unavailable')):
            client = Mock()
            client.request.side_effect = [config,{'state':'ready'}]
            self.assertEqual(cron.main([],ENV,scheduled,client),int(isinstance(config,Exception)))
            self.assertEqual(client.request.call_args_list[-1].args,(BACKUP_PATH,))

    def test_manual_backup_only_works_outside_schedule(self):
        client = Mock()
        client.request.return_value = {'state':'ready'}
        self.assertEqual(cron.main(['--backup-only'],ENV,datetime(2026,12,18,0,0,tzinfo=KST),client),0)
        client.request.assert_called_once_with(BACKUP_PATH,key=KEY)

    def test_missing_key_is_visible_and_no_backup_request_sent(self):
        client = Mock()
        self.assertEqual(cron.main(['--backup-only'],{},datetime(2026,12,18,0,0,tzinfo=KST),client),1)
        client.request.assert_not_called()

    def test_readiness_checks_do_not_follow_redirects(self):
        from studio_scheduled_jobs import RejectRedirect
        self.assertIsNone(RejectRedirect().redirect_request(None,None,302,'',{},'https://other.example'))
        with self.assertRaises(ValueError):
            ScheduledClient('http://example.invalid')
        with self.assertRaises(ValueError):
            ScheduledClient('https://example.invalid/path')
