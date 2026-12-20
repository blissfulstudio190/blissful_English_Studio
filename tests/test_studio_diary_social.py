"""No booking, payment, Reader or lesson tables are needed for journal identity."""
import sqlite3
import unittest
from unittest.mock import patch

from flask import Flask, session

import studio_request_context as context
from studio_journal_social import comment_item, feed_item


class JournalSocialTests(unittest.TestCase):
    def test_member_without_lessons_and_excluded_sessions(self):
        app = Flask(__name__)
        app.secret_key = 'test'
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE students(id TEXT, email TEXT, session_version INTEGER, verified INTEGER)')
        db.executemany('INSERT INTO students VALUES(?,?,1,?)', [
            ('member', 'a@example.org', 1), ('trialguest_1', 'b@example.org', 1),
            ('invite', 'c@invite.blissful.invalid', 1), ('pending', 'd@example.org', 0)])
        db.execute('CREATE TABLE student_remember_sessions(digest,student_id,version,expires)')
        with app.test_request_context(), patch.object(context, 'db', return_value=db), \
                patch.object(context.settings, 'PUBLIC', True):
            self.assertIsNone(context.learning_member_id())
            session['student_version'] = 1
            for user in ['trialguest_1', 'missing', 'invite', 'pending']:
                session['student_id'] = user
                self.assertIsNone(context.learning_member_id())
            session['student_id'] = 'member'
            self.assertEqual(context.learning_member_id(), 'member')
            for name, value in [('student_version', 0), ('review_scope', True), ('remember_token', 'revoked')]:
                with patch.dict(session, {name: value}):
                    self.assertIsNone(context.learning_member_id())

    def test_feed_and_comments_only_project_approved_fields(self):
        row = dict(day='2026-12-10:2', owner='a', corrected='Shared', visibility='public',
                   shared_at='time', topic_title='Title', original='private', phone='private',
                   feedback='private', booking='private', email='private', author='a',
                   id='comment', text='Hi', created='time', likes=2, liked=0)
        for viewer in (None, 'b', 'a'):
            item = feed_item(row, viewer, 'A')
            self.assertEqual(item.pop('edit_entry_id', None), row['day'] if viewer == 'a' else None)
            self.assertEqual(item['can_delete'], viewer == 'a')
            self.assertEqual(set(item), {'day','corrected','visibility','shared_at','topic_title',
                                         'display_name','can_delete','post_key'})
            comment = comment_item(row, viewer, 'A', moderator=False)
            self.assertEqual(comment['can_delete'], viewer == 'a')
            self.assertEqual(set(comment), {'id','display_name','text','created','likes','liked','can_delete'})
        self.assertTrue(comment_item(row, 'mod', 'A', moderator=True)['can_delete'])
