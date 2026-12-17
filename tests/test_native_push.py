"""Offline native push contracts. No network, real identities or credentials."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from flask import Flask, jsonify, session
from studio_native_push import (
    native_push_init, native_push_ready, native_push_devices, attach_native_push,
    detach_native_push, send_native_push, register_native_push_routes,
)

KEY='a'*64
TOKEN='ExpoPushToken[fictional_token_123]'
STAMP=1_800_000_000


class NativePushTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=os.path.join(self.temp.name,'test.sqlite3')
        with self.db() as c:
            c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
            c.executemany('INSERT INTO students VALUES(?)',[('alice',),('bob',)])
            native_push_init(c)

    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,isolation_level=None)
        c.row_factory=sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    def test_installation_is_owner_scoped_and_expires(self):
        with self.db() as c:
            digest=attach_native_push(c,'alice',KEY,TOKEN,STAMP)
            self.assertNotEqual(digest,KEY)
            self.assertEqual(len(native_push_devices(c,'alice',STAMP)),1)
            self.assertEqual(native_push_devices(c,'bob',STAMP),[])
            with self.assertRaises(ValueError):
                attach_native_push(c,'bob','b'*64,TOKEN,STAMP)
            self.assertEqual(native_push_devices(c,'alice',STAMP+31*86400),[])
            attach_native_push(c,'bob',KEY,TOKEN,STAMP)
            detach_native_push(c,'alice',digest)
            self.assertEqual(len(native_push_devices(c,'bob',STAMP)),1)
            c.execute("DELETE FROM students WHERE id='bob'")
            self.assertEqual(native_push_devices(c,'bob',STAMP),[])

    def test_provider_is_gated_privacy_preserving_and_nonredirecting(self):
        calls=[]
        class Response:
            status_code=200
            def json(self):
                return {'data':{'status':'ok'}}
        def transport(*args,**kwargs):
            calls.append((args,kwargs));return Response()
        with self.db() as c,patch.dict(os.environ,{'EXPO_PUSH_ENABLED':'1','EXPO_PUSH_ACCESS_TOKEN':'fictional-test-token'}):
            attach_native_push(c,'alice',KEY,TOKEN,STAMP)
            device=native_push_devices(c,'alice',STAMP)[0]
            self.assertFalse(native_push_ready(False))
            self.assertTrue(native_push_ready(True))
            self.assertFalse(send_native_push(c,device,ready=False,transport=transport))
            self.assertEqual(calls,[])
            self.assertTrue(send_native_push(c,device,ready=True,transport=transport))
            self.assertFalse(calls[0][1]['allow_redirects'])
            self.assertNotIn('alice',str(calls[0][1]['json']))
            self.assertNotIn(KEY,str(calls[0][1]['json']))

    def test_route_commits_authenticated_registration_and_capability_only_revoke(self):
        app=Flask(__name__);app.secret_key='fictional'
        register_native_push_routes(app,db=self.db,auth=lambda:session.get('teacher') is True,
            student=lambda c:{'id':session['student'],'guest_trial':False} if session.get('student') else None,
            review_request=lambda:False,ready=lambda:True,error=lambda msg,status: (jsonify(error=msg),status),
            throttled=lambda _:False,teacher_owner='__teacher_questions__')
        client=app.test_client()
        request={'action':'register','installation':KEY,'token':TOKEN,'owner':'bob'}
        self.assertEqual(client.post('/api/studio/native-push',json=request).status_code,403)
        with client.session_transaction() as s:s['student']='alice'
        self.assertEqual(client.post('/api/studio/native-push',json=request).status_code,200)
        with self.db() as c:
            row=c.execute('SELECT owner FROM native_push_devices').fetchone()
            self.assertEqual(row['owner'],'alice')
        with client.session_transaction() as s:s.clear()
        self.assertEqual(client.post('/api/studio/native-push',json={'action':'disconnect','installation':'wrong'}).status_code,400)
        self.assertEqual(client.post('/api/studio/native-push',json={'action':'disconnect','installation':KEY}).status_code,200)
        with self.db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM native_push_devices').fetchone()[0],0)

if __name__=='__main__':unittest.main()
