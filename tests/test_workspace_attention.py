"""Verify the teacher badges against the real inbox projections on a disposable database."""
import secrets
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from flask import Flask

import studio_conversation_routes
import studio_request_context as context
import studio_workspace_view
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
        studio_conversation_routes.register_routes(app)
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session['teacher'] = True

    def test_only_unmixed_teacher_sessions_may_see_counts(self):
        for role in ({}, {'student_id':'a'}, {'teacher':True, 'student_id':'a'},
                     {'teacher':True, 'review_scope':True}):
            with self.client.session_transaction() as session:
                session.clear()
                session.update(role)
            with patch.object(context, 'db') as db:
                self.assertEqual(self.client.get(self.endpoint).status_code, 403)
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
