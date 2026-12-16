import ast
import hashlib
import hmac
import re
import sqlite3
import time
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from flask import Flask, Response, abort, request
from studio_calendar_feed import render_calendar_feed

class StudentCalendarTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(':memory:')
        self.conn.row_factory=sqlite3.Row
        self.conn.executescript("""
          CREATE TABLE students(id TEXT PRIMARY KEY,verified INTEGER);
          CREATE TABLE student_calendar_subscriptions(owner TEXT PRIMARY KEY,nonce TEXT UNIQUE,last_fetched REAL);
          CREATE TABLE bookings(id TEXT,student_id TEXT,date TEXT,start TEXT,end TEXT,status TEXT,created REAL);
          CREATE TABLE booking_events(booking_id TEXT,student_id TEXT,created REAL);
          INSERT INTO students VALUES('a',1),('b',1);
        """)
        self.addCleanup(self.conn.close)
        self.nonce='a'*43
        self.conn.execute('INSERT INTO student_calendar_subscriptions(owner,nonce) VALUES(?,?)',('a',self.nonce))
        self.now=datetime(2026,12,15,12,tzinfo=ZoneInfo('Asia/Seoul'))
        self.conn.executemany('INSERT INTO bookings VALUES(?,?,?,?,?,?,?)',[
          ('lesson-a','a','2026-12-16','09:00','10:00','paid',1),
          ('lesson-b','b','2026-12-16','13:00','14:00','paid',1)])
        self.conn.executemany('INSERT INTO booking_events VALUES(?,?,?)',[
          ('lesson-a','a',1),('lesson-a','a',2)])
        @contextmanager
        def db(*args): yield self.conn
        app=Flask(__name__)
        env=dict(app=app,db=db,DB='test',PUBLIC=True,STAGING=False,REVIEW_MODE=False,SESSION_KEY='secret',
            hashlib=hashlib,hmac=hmac,re=re,datetime=datetime,timedelta=timedelta,timezone=timezone,
            KST=ZoneInfo('Asia/Seoul'),now=lambda:self.now,Response=Response,abort=abort,request=request,time=time,render_calendar_feed=render_calendar_feed)
        path=Path(__file__).resolve().parents[1]/'app.py'
        tree=ast.parse(path.read_text(encoding='utf-8'))
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('calendar_subscription_signature','student_calendar_feed')]
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
        self.url='/calendar/subscription/'+self.nonce+'.'+env['calendar_subscription_signature'](self.nonce)+'.ics'
        self.client=app.test_client()

    def test_calendar_serializer_empty_and_invalid_rows(self):
        row=dict(id='invalid',date='not-a-date',start='09:00',end='10:00',created=1,modified=1,revision=0,status='paid')
        empty=render_calendar_feed([])
        self.assertEqual(render_calendar_feed([row]),empty)
        self.assertTrue(empty.startswith('BEGIN:VCALENDAR\r\n'))
        self.assertTrue(empty.endswith('END:VCALENDAR\r\n'))
        self.assertNotIn('BEGIN:VEVENT',empty)

    def test_private_feed_and_revision(self):
        r=self.client.get(self.url)
        self.assertEqual(r.status_code,200)
        self.assertIn('text/calendar',r.content_type)
        self.assertIn('SEQUENCE:2',r.get_data(as_text=True))
        self.assertIn('DTSTART;TZID=Asia/Seoul:20261216T090000',r.get_data(as_text=True))
        self.assertIn('DTEND;TZID=Asia/Seoul:20261216T100000',r.get_data(as_text=True))
        self.assertIn('TZID:Asia/Seoul',r.get_data(as_text=True))
        self.assertIn('TZOFFSETTO:+0900',r.get_data(as_text=True))
        self.assertNotIn('DTSTART;TZID=Asia/Seoul:20261216T130000',r.get_data(as_text=True))
        self.assertIsNotNone(self.conn.execute('SELECT last_fetched FROM student_calendar_subscriptions').fetchone()[0])

    def test_cancellation_and_revoke(self):
        self.conn.execute("UPDATE bookings SET status='cancelled' WHERE id='lesson-a'")
        self.conn.execute("INSERT INTO booking_events VALUES('lesson-a','a',3)")
        r=self.client.get(self.url)
        self.assertIn('STATUS:CANCELLED',r.get_data(as_text=True))
        self.assertIn('SEQUENCE:3',r.get_data(as_text=True))
        self.conn.execute('DELETE FROM student_calendar_subscriptions')
        self.assertEqual(self.client.get(self.url).status_code,404)

if __name__=='__main__':
    unittest.main()
