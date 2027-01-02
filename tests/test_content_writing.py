import json
import unittest
from studio_content_writing import content_answer_input, content_answer_payload, parse_content_answer


class ContentWritingTest(unittest.TestCase):
    def setUp(self):
        self.answer = dict(kind='comprehension', original='There is nine judges.',
                           source='Nine judges sit at the table.', question='How many judges sit?')

    def test_shared_payload_and_privacy(self):
        answer = content_answer_input(dict(self.answer, owner='private', consent=True))
        self.assertEqual(answer, self.answer)
        payload = content_answer_payload(answer, 'configured-model')
        self.assertEqual(payload['model'], 'configured-model')
        self.assertFalse(payload['store'])
        self.assertEqual(json.loads(payload['input']), self.answer)
        self.assertIn('content_feedback', payload['text']['format']['schema']['required'])
        self.assertIn('never grade the opinion itself', payload['instructions'])

    def test_invalid_inputs(self):
        for changes in ({'kind':'unknown'}, {'original':' '}, {'source':'a'*3001},
                        {'question':False}, {'original':'a'*1501}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                content_answer_input(dict(self.answer, **changes))

    def test_personalized_writing_kinds_require_level(self):
        for kind in ('translation','question','personal'):
            with self.assertRaises(ValueError):
                content_answer_input(dict(self.answer,kind=kind))
            answer=content_answer_input(dict(self.answer,kind=kind,level='hard'))
            self.assertEqual(answer['level'],'hard')
            self.assertIn('never invent or judge personal events',content_answer_payload(answer,'m')['instructions'])

    def test_parse_separate_feedback(self):
        data = dict(corrected='There are nine judges.', feedback='[필수 교정] is → are\n복수 주어에 맞춰요.',
                    content_feedback='아홉 명이라는 핵심 내용이 맞아요.')
        def envelope(d):
            return {'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':json.dumps(d)}]}]}
        self.assertEqual(parse_content_answer(envelope(data)), data)
        for invalid in (None, '', 7, 'a'*1001):
            with self.assertRaises(ValueError):
                parse_content_answer(envelope(dict(data, content_feedback=invalid)))
        with self.assertRaises(ValueError):
            parse_content_answer({'status':'incomplete'})

    def test_route_consent_membership_budget_and_provider(self):
        # Offline route contract; no Flask installation, network or production DB required.
        import sqlite3
        import sys
        from contextlib import contextmanager
        from datetime import datetime
        from types import SimpleNamespace
        from unittest.mock import patch
        from studio_content_writing import register_content_writing
        conn = sqlite3.connect(':memory:')
        conn.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
        conn.execute("INSERT INTO students VALUES('member')")
        conn.execute('CREATE TABLE diary_correction_requests(owner, day, token)')
        conn.commit()
        state = dict(owner='member', data=dict(self.answer, consent=True), enabled=True, limited=False, fail=False)
        app = SimpleNamespace(route=lambda *args, **kwargs: lambda fn: setattr(app, 'routefn', fn) or fn)
        request = SimpleNamespace(get_json=lambda **kwargs: state['data'])
        @contextmanager
        def db():
            yield conn
        calls = []
        def reserve(c, owner, key, today):
            if state['limited']:
                return None, (429, {})
            c.execute('INSERT INTO diary_correction_requests VALUES(?,?,?)', (owner,key,'token'))
            c.commit()
            return 'token', None
        def provider(build, today):
            calls.append(build('existing-model'))
            if state['fail']:
                raise OSError('provider unavailable')
            return {'status':'completed','output':[{'type':'message','content':[{'type':'output_text',
                'text':json.dumps(dict(corrected='There are nine judges.',feedback='문법',content_feedback='내용'))}]}]}
        def failed(owner, key, today, token, exc):
            conn.execute('DELETE FROM diary_correction_requests WHERE owner=? AND day=? AND token=?',(owner,key,token))
            conn.commit()
            return 502, {}
        with patch.dict(sys.modules, {'flask':SimpleNamespace(request=request),
                                      'studio_vocab_practice':SimpleNamespace(enabled=lambda:state['enabled'])}):
            register_content_writing(app, db, lambda:state['owner'], lambda:datetime(2027,1,2),
                lambda code=200, **data:(code,data), lambda c:None, reserve, provider, failed)
        for change, expected in (({'owner':None},403),({'owner':'member','data':dict(self.answer)},403),
                                  ({'data':dict(self.answer,consent=True),'enabled':False},503),
                                  ({'enabled':True,'limited':True},429)):
            state.update(change)
            self.assertEqual(app.routefn()[0],expected)
        self.assertEqual(calls,[])
        state['limited']=False
        self.assertEqual(app.routefn()[0],200)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM diary_correction_requests').fetchone()[0],0)
        self.assertEqual(len(calls),1)
        state['fail']=True
        self.assertEqual(app.routefn()[0],502)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM diary_correction_requests').fetchone()[0],0)
        conn.close()
