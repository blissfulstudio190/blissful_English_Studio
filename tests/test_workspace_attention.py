"""Verify the teacher badges against the real inbox projections on a disposable database."""
import secrets
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from flask import Flask

import studio_conversation_routes
import studio_pass_orders
import studio_request_context as context
import studio_workspace_view
import studio_workspace_actions
from studio_diary_schema import ensure_diary_schema
from studio_items import studio_save
from studio_schema import init_schema
from studio_workspace_schema import init_workspace


class WorkspaceAttention(unittest.TestCase):
    endpoint = '/api/admin/workspace-attention'

    def setUp(self):
        path = str(Path(self.enterContext(tempfile.TemporaryDirectory()))/'test.sqlite3')
        self.enterContext(patch.object(context.settings, 'DB', path))
        now = datetime.fromisoformat('2026-12-22T10:50:00+09:00')
        self.enterContext(patch.object(context, 'now', return_value=now))
        init_schema(path)
        init_workspace(path)
        self.db = self.enterContext(context.db())
        app = Flask(__name__)
        app.secret_key = secrets.token_bytes(32)
        app.testing = True
        studio_workspace_view.register_routes(app)
        studio_workspace_actions.register_routes(app)
        studio_conversation_routes.register_routes(app)
        studio_pass_orders.register_routes(app)
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session['teacher'] = True

    def test_directory_profile_and_pass_projections(self):
        for key in ('a','b'):
            self.db.execute("""INSERT INTO students(id,name,nickname,email,phone,password_hash,created)
                           VALUES(?,?,?,?,'1234','x',1)""", (key,'Private '+key,'nick_'+key,key+'@example.invalid'))
            self.db.execute("""INSERT INTO bookings(id,student_id,name,date,start,end,status)
                         VALUES(?,?,?,'2026-12-23','10:00','10:25','paid')""", (key,key,'Private '+key))
            self.db.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created)
                         VALUES(?,?,50,4,4,0,'paid',1)""",(key,key))
            studio_save(self.db,'teacher_level_history',key,dict(level='A1',text='Private '+key))
            studio_save(self.db,'teacher_profile_note',key,dict(text='Private '+key))
        path='/api/studio/workspace'
        headers={'X-Studio-Scope':'directory'}
        self.assertNotIn('Private', str(self.client.get(path).json['students']))
        for result in (self.client.get(path,headers=headers),self.client.get('/api/admin/student-roster')):
            self.assertEqual(result.status_code,200)
            self.assertIn('no-store',result.headers['Cache-Control'])
            self.assertNotIn('Private',str(result.json))
            self.assertNotIn('@example',str(result.json))
            self.assertEqual([r['student_alias'] for r in result.json['students']],['nick_a','nick_b'])
        ledger = self.client.get(path, headers={'X-Studio-Scope':'ledger'}).json
        self.assertEqual([r['name'] for r in ledger['students']], ['Private a','Private b'])
        self.assertNotIn('email', str(ledger))
        self.assertNotIn('items', ledger)
        balances=self.client.get('/api/admin/passes',headers={'X-Studio-Scope':'classroom'}).json['orders']
        self.assertEqual(len(balances),2)
        self.assertFalse(any({'email','name','bank_reference'} & row.keys() for row in balances))
        headers={'X-Studio-Scope':'profile','X-Studio-Owner':'a'}
        result=self.client.get(path,headers=headers).json
        self.assertEqual(result['students'][0]['name'],'Private a')
        self.assertNotIn('Private b',str(result))
        for url,field in (('records','records'),('passes','orders')):
            rows=self.client.get('/api/admin/'+url,headers=headers).json[field]
            self.assertEqual([r['student_id'] for r in rows],['a'])
        self.assertEqual(self.client.get(path,headers={'X-Studio-Scope':'profile'}).status_code,404)
        for role in ({},{'student_id':'a'},{'teacher':True,'student_id':'a'},{'teacher':True,'review_scope':True}):
            with self.client.session_transaction() as session:
                session.clear()
                session.update(role)
            for scope in ('directory','ledger','classroom'):
                self.assertEqual(self.client.get(path,headers={'X-Studio-Scope':scope}).status_code,403)
            for url in (path,'/api/admin/student-roster','/api/admin/records','/api/admin/passes'):
                self.assertIn(self.client.get(url,headers=headers).status_code,(401,403))

    def test_teacher_weekly_booking_is_atomic(self):
        self.db.execute("""INSERT INTO students(id,name,email,phone,password_hash,created)
                           VALUES('a','Private','a@example.invalid','1234','x',1)""")
        def post(**data):
            return self.client.post('/api/studio/action',json=dict(owner='a',**data))
        self.assertEqual(post(action='adjust',duration=50,delta=2).status_code,200)
        def book(n):
            return post(action='manual',date='2026-12-23',start='14:00',duration=50,
                        lesson_mode='online',repeat_count=n)
        def state():
            return ([r[0] for r in self.db.execute("SELECT date FROM bookings WHERE student_id='a' ORDER BY date")],
                    self.db.execute('SELECT SUM(remaining) FROM pass_orders').fetchone()[0])
        with patch.object(context,'slots',return_value=['14:00']):
            for count in (0,True,14,3,'2'):
                self.assertEqual(book(count).status_code,400)
                self.assertEqual(state(),([],2))
        with patch.object(context,'slots',side_effect=[['14:00'],[]]):
            self.assertEqual(book(2).status_code,400)
            self.assertEqual(state(),([],2))
        with patch.object(context,'slots',return_value=['14:00']):
            result=book(2)
            self.assertEqual(result.status_code,200,result.json)
            self.assertEqual(state(),(['2026-12-23','2026-12-30'],0))

    def test_only_unmixed_teacher_sessions_may_see_counts(self):
        for role in ({}, {'student_id':'a'}, {'teacher':True, 'student_id':'a'},
                     {'teacher':True, 'review_scope':True}):
            with self.client.session_transaction() as session:
                session.clear()
                session.update(role)
            with patch.object(context, 'db') as db:
                self.assertEqual(self.client.get(self.endpoint).status_code, 403)
                self.assertEqual(self.client.get('/api/admin/records?lesson_notes=1').status_code, 401)
                db.assert_not_called()

    def test_only_ended_confirmed_lessons_without_matching_notes(self):
        self.db.executemany("""INSERT INTO bookings(id,student_id,date,start,end,status)
            VALUES(?,?,'2026-12-22','10:00',?,?)""", [
            ('past','a','10:25','paid'), ('current','a','10:50','demo'),
            ('future','a','10:51','paid'), ('cancelled','a','10:25','cancelled'),
            ('absent','a','10:25','no_show'), ('anonymous',None,'10:25','demo')])
        studio_save(self.db,'note','b',{'booking':'past'})
        studio_save(self.db,'teacher_lesson_note','a',{'booking':'current'})
        response = self.client.get(self.endpoint)
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertEqual(response.json, dict(notes=2,messages=0,direct=0,questions=0,topics=0,next_pending=None))
        studio_save(self.db,'note','a',{'booking':'current'})
        self.assertEqual(self.client.get(self.endpoint).json['notes'], 1)

    def test_calendar_excludes_registered_identity(self):
        self.db.execute("INSERT INTO students(id,name,nickname,email,phone,password_hash,created) VALUES('a','Private Name','mango','a@example.invalid','1234','x',1)")
        self.db.execute("INSERT INTO bookings(id,student_id,date,start,end,status,name,email,phone) VALUES('l','a','2026-12-22','10:00','10:50','paid','Private Name','a@example.invalid','1234')")
        row = self.client.get('/api/admin/records?lesson_notes=1').json['records'][0]
        self.assertEqual((row['student_alias'],row['name'],row['phone'],row['email']),('mango','mango','',''))
        self.assertNotIn('Private Name',str(row))
        self.db.execute("UPDATE students SET nickname=NULL WHERE id='a'")
        row = self.client.get('/api/admin/records?lesson_notes=1').json['records'][0]
        self.assertEqual(row['student_alias'],context.board_public_id('a'))
        self.assertEqual(self.client.get('/api/admin/records').json['records'][0]['name'],'Private Name')

    def test_calendar_uses_badge_rules_without_retrieving_note_text(self):
        self.db.executemany("""INSERT INTO bookings(id,student_id,date,start,end,status)
            VALUES(?,?,'2026-12-22','10:00',?,?)""", [
            ('past','a','10:25','paid'), ('current','a','10:50','demo'),
            ('future','a','10:51','paid'), ('cancelled','a','10:25','cancelled'),
            ('absent','a','10:25','no_show'), ('anonymous',None,'10:25','demo')])
        studio_save(self.db, 'note', 'b', {'booking':'past'})
        studio_save(self.db, 'teacher_lesson_note', 'a', {'booking':'past'})
        for _ in range(2):
            studio_save(self.db, 'note', 'a', {'booking':'current','text':'Private lesson contents'})
        original = self.client.get('/api/admin/records').json['records']
        self.assertFalse(any('lesson_note_status' in row for row in original))

        def snapshot():
            response = self.client.get('/api/admin/records?lesson_notes=1')
            self.assertIn('no-store', response.headers['Cache-Control'])
            self.assertNotIn(b'Private lesson contents', response.data)
            rows = response.json['records']
            self.assertEqual(len(rows), len(original))
            flags = {row['id']: row['lesson_note_status'] for row in rows if row['status'] != 'blocked'}
            self.assertEqual(self.client.get(self.endpoint).json['notes'],
                             list(flags.values()).count('unwritten'))
            return flags

        self.assertEqual(snapshot(), dict(past='unwritten', current='written',
                                         future=None, cancelled=None, absent=None, anonymous=None))
        with patch.object(context,'now',return_value=datetime.fromisoformat('2026-12-22T10:51:00+09:00')):
            self.assertEqual(snapshot()['future'], 'unwritten')
        self.db.execute("UPDATE bookings SET status='no_show' WHERE id='past'")
        self.assertIsNone(snapshot()['past'])

    def test_pending_dates_prefer_today_then_future_then_recent_past(self):
        self.assertIsNone(self.client.get(self.endpoint).json['next_pending'])
        self.assertIsNone(self.db.execute("SELECT 1 FROM sqlite_master WHERE name='diary_topic_drafts'").fetchone())
        ensure_diary_schema(self.db)
        self.db.executemany("INSERT INTO diary_topic_drafts VALUES(?,'Private','','Example','')",
                            [(f'2026-12-{day:02d}',) for day in [5,21,22,23,28]])
        for count, day in [(5,22), (4,23), (3,28), (2,21)]:
            result = self.client.get(self.endpoint).json
            self.assertEqual(result['topics'],count)
            self.assertEqual(result['next_pending'],f'2026-12-{day:02d}')
            self.db.execute("DELETE FROM diary_topic_drafts WHERE day=?", (result['next_pending'],))

    def test_read_and_answered_are_distinct_and_inboxes_match(self):
        self.db.executemany("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
            VALUES(?,?,'sample-'||?||'@example.invalid','','unused',0,?,'test')""",
            [(s,s,s,int(s!='inactive')) for s in ('a','b','trialguest_x','inactive')])
        for note in ('open','closed'):
            studio_save(self.db,'note','a',{'title':'Example'},note)
        for owner in ('a','b','trialguest_x','inactive','deleted'):
            studio_save(self.db,'direct_message',owner,dict(sender='student',teacher_read=True))
        studio_save(self.db,'direct_message','b',dict(sender='teacher'))
        for owner,note,sender in [('a','open','student'),('a','open','student'),('a','closed','student'),
                                  ('a','closed','teacher'),('b','open','student'),('a','orphan','student')]:
            studio_save(self.db,'note_question',owner,dict(note_id=note,sender=sender,teacher_read=True))
        result = self.client.get(self.endpoint).json
        self.assertEqual((result['direct'],result['questions'],result['messages']), (1,1,2))
        directory = self.client.get('/api/studio/direct-messages').json['students']
        self.assertEqual({s['id']:s['needs_reply'] for s in directory}, {'a':True, 'b':False})
        inbox = self.client.get('/api/studio/note-inbox').json
        self.assertEqual(inbox['unread'], 0)
        self.assertEqual({t['note_id']:t['needs_reply'] for t in inbox['threads']}, {'open':True, 'closed':False})
        studio_save(self.db,'direct_message','a',dict(sender='teacher'))
        studio_save(self.db,'note_question','a',dict(note_id='open',sender='teacher'))
        self.assertEqual(self.client.get(self.endpoint).json['messages'], 0)
