from types import SimpleNamespace
import ast
import unittest
from pathlib import Path

class CalendarConfigurationTests(unittest.TestCase):
    def setUp(self):
        source=Path(__file__).resolve().parents[1]/'studio_calendar_sync.py'
        tree=ast.parse(source.read_text(encoding='utf-8'))
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='google_calendar_enabled']
        self.assertEqual(len(nodes),1)
        self.env=dict(PUBLIC=True,CORE_LAUNCH=True,DEMO=True,STAGING=False,REVIEW_MODE=False,
                      GOOGLE_CALENDAR_ID='calendar',GOOGLE_CLIENT_ID='client',
                      GOOGLE_CLIENT_SECRET='secret',GOOGLE_REFRESH_TOKEN='token',review_request=lambda:False)
        self.env['settings'] = SimpleNamespace(**self.env)
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),'exec'),self.env)

    def enabled(self):
        return self.env['google_calendar_enabled']()

    def test_launch_mode_and_bank_only_do_not_block_calendar(self):
        self.assertTrue(self.enabled())

    def test_missing_credentials_disable_sync(self):
        for key in ('GOOGLE_CALENDAR_ID','GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET','GOOGLE_REFRESH_TOKEN'):
            old=self.env[key]
            self.env[key]=''
            self.assertFalse(self.enabled())
            self.env[key]=old

    def test_nonproduction_and_review_are_excluded(self):
        for key,value in [('PUBLIC',False),('STAGING',True),('REVIEW_MODE',True)]:
            old=getattr(self.env['settings'], key)
            setattr(self.env['settings'], key, value)
            self.assertFalse(self.enabled())
            setattr(self.env['settings'], key, old)
        self.env['review_request']=lambda:True
        self.assertFalse(self.enabled())

    def test_authorization_failure_retry_and_reason(self):
        from urllib.error import HTTPError, URLError
        source=Path(__file__).resolve().parents[1]/'studio_calendar_sync.py'
        tree=ast.parse(source.read_text(encoding='utf-8'))
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='google_authorization_failure']
        env={'HTTPError':HTTPError}
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),'exec'),env)
        failure=env['google_authorization_failure']
        self.assertIn('reconnect Google Calendar',failure(HTTPError('',400,'',{},None))[0])
        self.assertEqual(failure(HTTPError('',401,'',{},None))[1],300)
        self.assertEqual(failure(HTTPError('',503,'',{},None))[1],60)
        self.assertEqual(failure(URLError('offline'))[1],60)

if __name__=='__main__':
    unittest.main()
