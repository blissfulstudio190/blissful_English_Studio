import json
import sqlite3
import unittest
from contextlib import contextmanager
from datetime import date, datetime
from flask import Flask, jsonify, request
from studio_diary_schema import ensure_diary_schema
from studio_learning_insights import init_learning_insights, register_learning_insights, teacher_insights, student_insights
from studio_learning_progress import continue_learning, journal_daily_state, journal_summary, monthly_progress, progress_periods, rolling_month_start
from studio_study_time import STUDY_AREAS
from studio_reader_library import reader_library_init, reader_library_store, reader_library_list, organize_reader_document

class LearningInsightsTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.c.row_factory=sqlite3.Row
        self.c.executescript("""
          CREATE TABLE students(id TEXT PRIMARY KEY);
          CREATE TABLE studio_items(id TEXT PRIMARY KEY, kind TEXT,owner TEXT,payload TEXT,created REAL);
          CREATE TABLE bookings(id TEXT PRIMARY KEY,student_id TEXT,date TEXT,start TEXT,end TEXT,duration INTEGER,status TEXT);
          CREATE TABLE learning_garden(owner TEXT,day TEXT,activity TEXT,item_hash TEXT,created REAL,PRIMARY KEY(owner,day,activity,item_hash));
          CREATE TABLE learning_garden_cycles(owner TEXT PRIMARY KEY,completed INTEGER NOT NULL DEFAULT 0);
          CREATE TABLE content_notification_events(id TEXT PRIMARY KEY,kind TEXT,student_id TEXT,object_id TEXT,created REAL);
          INSERT INTO students VALUES('a'),('b');
          INSERT INTO bookings VALUES('past','a','2026-12-16','12:00','12:50',50,'paid'),
          ('next','a','2026-12-18','12:00','12:50',50,'paid'),
          ('cancelled','a','2026-12-17','15:00','15:50',50,'cancelled'),
          ('other','b','2026-12-17','13:00','13:50',50,'paid');
          INSERT INTO learning_garden(owner,day,activity,item_hash) VALUES('a','2026-12-17','read','one'),('a','2026-12-17','listen','two'),('b','2026-12-17','read','three');
        """)
        ensure_diary_schema(self.c);reader_library_init(self.c);init_learning_insights(self.c)
        self.now=datetime.fromisoformat('2026-12-17T12:00:00+09:00')
        for ident,kind,owner,value in [
            ('a-vocab','vocab','a',{'expression':'hello','meaning':'greeting'}),
            ('b-vocab','vocab','b',{'expression':'hello other secret'}),
            ('a-mistake','mistake','a',{'before':'helo','after':'hello','explanation':'greeting'}),
            ('a-scrap','scrap','a',{'title':'hello saved post','text':'sample'}),
            ('b-mistake','mistake','b',{'after':'hello other secret'}),
            ('b-scrap','scrap','b',{'title':'hello other secret'}),
            ('a-note','note','a',{'title':'hello lesson','booking':'past','hw_today':'hello homework','teaching_materials':'book'}),
            ('a-material','lesson_material','a',{'title':'hello PDF','text':'content'}),
            ('private','private_note','a',{'text':'hello private teacher data'})]:
            self.c.execute('INSERT INTO studio_items VALUES(?,?,?,?,?)',(ident,kind,owner,json.dumps(value),1))
        for owner,key,text in [('a','2026-12-17~one','hello journal'),('a','2026-12-17~two','hello other journal'),('b','2026-12-17','hello secret journal')]:
            self.c.execute('INSERT INTO private_diary(owner,day,original,updated) VALUES(?,?,?,?)',(owner,key,text,'2026-12-17'))
        self.doc=reader_library_store(self.c,'a','hello.txt',b'hello',[{'page':1,'text':'hello'}],self.now.timestamp())
        self.c.commit()
        app=Flask(__name__)
        @contextmanager
        def db():
            try:yield self.c
            except BaseException:self.c.rollback();raise
        register_learning_insights(app,db=db,member_id=lambda:request.headers.get('Member'),body=lambda:request.get_json(),error=lambda msg,status: (jsonify(error=msg),status),now=lambda:self.now)
        self.client=app.test_client()
    def tearDown(self):self.c.close()
    def call(self,path,owner='a',data=None):
        return self.client.open('/api/learning/'+path,headers={'Member':owner},method='GET' if data is None else 'POST',json=data)
    def test_insights_goal_privacy_and_week(self):
        d=student_insights(self.c,'a',self.now)
        self.assertEqual(d['next_lesson']['id'],'next')
        self.assertEqual(d['today_counts'],{'read':1,'listen':1,'write':2,'shadow':0})
        self.assertEqual(d['week']['total']['minutes'],50)
        self.assertEqual(d['vocab_due'],1)
        self.assertEqual(self.call('goals','').status_code,403)
        self.assertEqual(self.call('goals',data={'read':False,'listen':1,'write':1}).status_code,400)
        self.assertEqual(self.call('goals',data={'read':2,'listen':0,'write':3}).status_code,200)
        self.assertEqual(self.call('goals','b').json['goals']['read'],1)
        self.assertEqual(self.call('goals').json['goals']['read'],2)
        self.assertEqual(self.call('goals').json['goals']['shadow'],1)
        self.assertEqual(self.call('goals',data={'read':2,'listen':0,'write':3,'shadow':4}).json['goals']['shadow'],4)
        self.assertEqual(self.call('goals',data={'read':2,'listen':0,'write':3}).json['goals']['shadow'],4)
        teacher=teacher_insights(self.c,'a',self.now)
        self.assertNotIn('write',teacher['week']['total'])
        self.assertNotIn('goals',teacher)
        self.assertEqual(teacher['last_note']['homework'],'hello homework')
    def test_study_time_is_owner_scoped_bounded_and_counted_by_period(self):
        from datetime import timedelta
        from studio_study_time import init_study_time, record_study_time
        init_study_time(self.c)
        def add(owner, area, seconds, minutes=0):
            return record_study_time(self.c, owner, area, seconds, self.now+timedelta(minutes=minutes))
        self.assertEqual(add('a', 'reader', 60, -20*1440), 60)
        self.assertEqual(add('a', 'reader', 100, -10), 100)
        # A second tab or a repeated request cannot claim time that has not passed.
        self.assertEqual(add('a', 'journal', 100, -10), 5)
        self.assertEqual(add('a', 'journal', 9999, -5), 120)
        self.assertEqual(add('b', 'notes', 30), 30)
        for area, seconds in (('other', 10), ('reader', 0), ('reader', True), ('reader', 1.5), (None, 10)):
            with self.assertRaises(ValueError):
                add('a', area, seconds)
        periods = progress_periods(self.c, 'a', self.now)
        self.assertEqual(periods['week']['study_minutes'], 3)
        self.assertEqual(periods['week']['study_areas']['reader'], 1)
        self.assertEqual(periods['week']['study_areas']['journal'], 2)
        self.assertEqual(periods['all']['study_minutes'], 4)
        self.assertEqual(periods['all']['days'], periods['months_1']['days'])
        # Under one minute is kept but does not make a study day.
        other = progress_periods(self.c, 'b', self.now)['today']
        self.assertEqual((other['study_minutes'], other['days']), (0, 1))
        self.c.execute("DELETE FROM students WHERE id='a'")
        self.assertEqual([r['owner'] for r in self.c.execute('SELECT owner FROM study_time')], ['b'])

    def test_ten_minute_day_merges_once_a_day_and_belongs_to_its_owner(self):
        from datetime import timedelta
        from studio_ten_minutes import init_ten_minutes, record_ten_minutes, ten_minute_day
        init_ten_minutes(self.c);init_ten_minutes(self.c)
        day=self.now.date().isoformat()
        step=lambda kind,count=1:dict(kind=kind,count=count)
        self.assertIsNone(ten_minute_day(self.c,'a',day))
        self.assertEqual(record_ten_minutes(self.c,'a',[step('words',3)],False,self.now),dict(finished=False,steps=[step('words',3)]))
        done=dict(finished=True,steps=[step('words',3),step('mistakes',2),step('speak')])
        self.assertEqual(record_ten_minutes(self.c,'a',[step('speak'),step('mistakes',2)],True,self.now),done)
        # A repeat, or a little more practice later, never reopens a finished day.
        self.assertEqual(record_ten_minutes(self.c,'a',[step('words',1)],False,self.now),done)
        self.assertIsNone(ten_minute_day(self.c,'b',day))
        self.assertIsNone(ten_minute_day(self.c,'a',(self.now+timedelta(days=1)).date().isoformat()))
        for steps,finished in (([],True),(None,True),([step('other')],True),([step('words',4)],True),([step('words',True)],True),
                               ([step(['words'])],True),(['words'],True),([step('words')],1),([step('words')]*5,True)):
            with self.assertRaises(ValueError):record_ten_minutes(self.c,'b',steps,finished,self.now)
        record_ten_minutes(self.c,'b',[step('homework')],True,self.now)
        self.c.execute("DELETE FROM students WHERE id='a'")
        self.assertEqual([r['owner'] for r in self.c.execute('SELECT owner FROM ten_minute_days')],['b'])

    def test_reviewed_today_needs_a_review_or_homework_from_that_day(self):
        from studio_ten_minutes import reviewed_on
        from studio_vocab_review import init_vocab_review
        init_vocab_review(self.c)
        day=self.now.date().isoformat()
        check=lambda owner='a',mistakes=(),homework=None:reviewed_on(self.c,owner,day,mistakes,homework)
        self.assertFalse(check())
        self.assertFalse(check(mistakes=[{'last_review':'2026-12-16'},{}],homework={'completed_at':'2026-12-16T23:59:00+09:00'}))
        self.assertTrue(check(mistakes=[{'last_review':day}]))
        self.assertTrue(check(homework={'completed_at':day+'T00:01:00+09:00'}))
        self.c.execute("INSERT INTO vocab_review_schedule VALUES('a-vocab',1,'2026-12-18',?)",(day,))
        self.assertTrue(check())
        self.assertFalse(check('b'))

    def test_accepted_homework_uses_teacher_date_then_next_lesson(self):
        from unittest.mock import patch
        from studio_learning_tasks import apply_task_change, learning_tasks
        with patch('studio_learning_tasks.now', return_value=self.now):
            apply_task_change(self.c, 'a', dict(action='accept_homework', note_id='a-note'))
            self.assertEqual(learning_tasks(self.c, 'a')[0]['deadline'], '2026-12-18')
            self.c.execute("DELETE FROM studio_items WHERE kind='learning_task'")
            self.c.execute("UPDATE studio_items SET payload=json_set(payload,'$.hw_deadline','2026-12-20') WHERE id='a-note'")
            apply_task_change(self.c, 'a', dict(action='accept_homework', note_id='a-note'))
            self.assertEqual(learning_tasks(self.c, 'a')[0]['deadline'], '2026-12-20')
            self.c.execute("DELETE FROM studio_items WHERE kind='learning_task'")
            self.c.execute("UPDATE studio_items SET payload=json_remove(payload,'$.hw_deadline') WHERE id='a-note'")
            self.c.execute("DELETE FROM bookings WHERE id='next'")
            apply_task_change(self.c, 'a', dict(action='accept_homework', note_id='a-note'))
            self.assertIsNone(learning_tasks(self.c, 'a')[0]['deadline'])

    def test_recurring_tasks_follow_only_owner_activity_and_reset(self):
        from studio_learning_tasks import apply_task_change, learning_tasks
        day='2026-12-17'
        def add(owner, text, **extra):
            apply_task_change(self.c, owner, dict(action='add', text=text, **extra), day)
            return next(r for r in learning_tasks(self.c, owner, day) if r['text']==text)
        # Practice never checks a task, including one saved with the retired automatic setting.
        a=add('a','Listening practice',category='listen',repeat_daily=True,auto_activity=True)
        self.c.execute("UPDATE studio_items SET payload=json_set(payload,'$.auto_activity',json('true')) WHERE id=?",(a['id'],))
        saved=next(r for r in learning_tasks(self.c,'a',day) if r['id']==a['id'])
        self.assertFalse(saved['done'])
        self.assertNotIn('auto_activity',saved)
        apply_task_change(self.c,'a',dict(action='check',id=a['id'],done=True),day)
        self.assertTrue(next(r for r in learning_tasks(self.c,'a',day) if r['id']==a['id'])['done'])
        with self.assertRaises(ValueError):
            add('a','Conflicting',category='shadow',repeat_daily=True,deadline=day)
        self.assertFalse(add('a','Read a particular article',category='read')['done'])
        apply_task_change(self.c,'a',dict(action='check',id=a['id'],done=False),day)
        self.assertFalse(next(r for r in learning_tasks(self.c,'a',day) if r['id']==a['id'])['done'])
        self.assertFalse(next(r for r in learning_tasks(self.c,'a','2026-12-18') if r['id']==a['id'])['done'])
        shadow=add('a','Practice shadowing',category='shadow',repeat_daily=True)
        apply_task_change(self.c,'a',dict(action='check',id=shadow['id'],done=True),day)
        self.assertTrue(next(r for r in learning_tasks(self.c,'a',day) if r['id']==shadow['id'])['done'])
        self.assertFalse(next(r for r in learning_tasks(self.c,'a','2026-12-18') if r['id']==shadow['id'])['done'])
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM learning_garden').fetchone()[0],3)
        with self.assertRaises(LookupError):
            apply_task_change(self.c,'b',dict(action='check',id=shadow['id'],done=True),day)

    def test_task_order_is_saved_for_its_owner_only(self):
        from studio_learning_tasks import apply_task_change, learning_tasks
        day='2026-12-17'
        for owner, text in (('a','One'),('a','Two'),('a','Three'),('b','Other')):
            apply_task_change(self.c, owner, dict(action='add', text=text), day)
        rows=lambda owner: {r['text']:r for r in learning_tasks(self.c, owner, day)}
        ids=[rows('a')[text]['id'] for text in ('Three','One','Two')]
        self.assertIsNone(rows('a')['One']['position'])
        apply_task_change(self.c,'a',dict(action='reorder',ids=ids),day)
        self.assertEqual([rows('a')[text]['position'] for text in ('Three','One','Two')],[0,1,2])
        apply_task_change(self.c,'a',dict(action='edit',id=ids[0],text='Third'),day)
        self.assertEqual(rows('a')['Third']['position'],0)
        with self.assertRaises(LookupError):
            apply_task_change(self.c,'b',dict(action='reorder',ids=[ids[0]]),day)
        for invalid in (None,[],[ids[0],ids[0]],[1],'x'):
            with self.assertRaises(ValueError):
                apply_task_change(self.c,'a',dict(action='reorder',ids=invalid),day)
        self.assertIsNone(rows('b')['Other']['position'])

    def test_journal_completion_is_owner_day_and_explicit_save_scoped(self):
        day='2026-12-17'
        self.assertEqual(journal_daily_state(self.c,'unknown',day),('',None))
        self.assertEqual(journal_daily_state(self.c,'a','2026-12-18'),('',None))
        self.assertEqual(journal_daily_state(self.c,'a',day)[0],'in_progress')
        self.assertNotEqual(journal_daily_state(self.c,'a',day)[0],'completed')
        self.c.execute("UPDATE private_diary SET completed_at='confirmed' WHERE owner='b'")
        self.assertEqual(journal_daily_state(self.c,'a',day)[0],'in_progress')
        self.c.execute("UPDATE private_diary SET completed_at='confirmed' WHERE owner='a' AND day=?", (day+'~one',))
        self.assertEqual(journal_daily_state(self.c,'a',day),('completed',day+'~one'))
        self.assertEqual(journal_daily_state(self.c,'a',day)[0],'completed')
        self.c.execute("DELETE FROM private_diary WHERE owner='a' AND day=?", (day+'~one',))
        self.assertEqual(journal_daily_state(self.c,'a',day),('in_progress',day+'~two'))
        self.assertNotEqual(journal_daily_state(self.c,'a',day)[0],'completed')
        self.c.execute("UPDATE private_diary SET original=? WHERE owner='a'", ('\n\t  ',))
        self.assertEqual(journal_daily_state(self.c,'a',day),('',None))

    def test_journal_completion_migration_preserves_private_and_public_entries(self):
        self.c.execute('ALTER TABLE private_diary DROP COLUMN completed_at')
        self.c.execute("INSERT INTO diary_sharing VALUES('a','2026-12-17~one','public','2026-12-17')")
        self.c.execute("INSERT INTO diary_sharing VALUES('b','2026-12-17','member_only','2026-12-17')")
        ensure_diary_schema(self.c)
        ensure_diary_schema(self.c)
        self.assertEqual(journal_daily_state(self.c,'a','2026-12-17'),('completed','2026-12-17~one'))
        self.assertEqual(journal_daily_state(self.c,'b','2026-12-17')[0],'in_progress')
        self.assertIsNone(self.c.execute("SELECT completed_at FROM private_diary WHERE day='2026-12-17~two'").fetchone()[0])
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM private_diary').fetchone()[0],3)

    def test_continue_learning_uses_only_own_unfinished_work(self):
        now=self.now.timestamp()
        resume=lambda:continue_learning(self.c,'a',now)
        self.assertIsNone(resume()['document'])  # Uploaded, not started.
        self.c.execute("UPDATE reader_library SET position_offset=2 WHERE id=?", (self.doc,))
        for owner, name in [('b','foreign'),('a','new'),('a','expired')]:
            ident=reader_library_store(self.c,owner,name+'.txt',name.encode(),[dict(page=1,text=name)],now+1)
            if name!='new':
                self.c.execute("UPDATE reader_library SET position_offset=1 WHERE id=?",(ident,))
            if name=='expired':
                self.c.execute("UPDATE reader_library SET expires=? WHERE id=?",(now,ident))
        self.c.execute("UPDATE private_diary SET completed_at=updated WHERE owner='a'")
        self.assertEqual(resume(),dict(document=dict(id=self.doc,name='hello.txt'),journal=None))
        self.c.executemany("INSERT INTO private_diary(owner,day,original,updated) VALUES('a',?,?,?)",[
            ('2026-12-15~older','old draft','2026-12-15'),
            ('2026-12-14~revised','unfinished text','2026-12-16'),
            ('2026-12-17~blank','\n\t','2026-12-17')])
        self.assertEqual(resume()['journal'],'2026-12-14~revised')
        self.c.execute("DELETE FROM reader_library WHERE id=?", (self.doc,))
        self.c.execute("DROP TABLE private_diary")
        self.assertEqual(resume(),dict(document=None,journal=None))

    def test_monthly_progress_excludes_other_students_and_unfinished_lessons(self):
        topic, journals, recent = journal_summary(self.c, 'a', '2026-12-17')
        self.assertIsNone(topic)
        self.assertEqual(journals, ['2026-12-17', '2026-12-17'])
        self.assertIn(recent['id'], ('2026-12-17~one', '2026-12-17~two'))
        self.assertEqual(monthly_progress(self.c, 'a', self.now, journals),
                         dict(lessons=1, minutes=50, journals=2, days=2, read=1, listen=1, shadow=0,
                              study_minutes=0, study_areas=dict.fromkeys(STUDY_AREAS, 0)))
        later = datetime.fromisoformat('2026-12-18T12:50:00+09:00')
        self.assertEqual(monthly_progress(self.c, 'a', later, journals)['minutes'], 100)
        self.c.execute('DROP TABLE private_diary')
        self.c.execute('DROP TABLE diary_topics')
        self.assertEqual(journal_summary(self.c, 'a', '2026-12-17'), (None, [], None))

    def test_progress_periods_are_owner_scoped_and_count_distinct_days(self):
        self.c.executescript("""
          INSERT INTO bookings VALUES('previous-year','a','2025-12-20','12:00','12:50',50,'paid'),
            ('previous-month','a','2026-11-10','12:00','12:50',50,'paid'),
            ('future','a','2027-01-01','12:00','12:50',50,'paid');
          INSERT INTO learning_garden(owner,day,activity,item_hash) VALUES('a','2026-11-10','shadow','same-day'),
            ('a','2027-01-01','read','future'),('b','2025-10-01','read','not-owner');
        """)
        values=progress_periods(self.c,'a',self.now)
        self.assertEqual((values['all']['days'],values['year']['days'],values['month']['days']),(4,3,2))
        self.assertEqual((values['all']['lessons'],values['year']['lessons'],values['month']['lessons']),(3,2,1))
        self.assertEqual(values['today'],dict(days=1,lessons=0,minutes=0,journals=2,read=1,listen=1,shadow=0,
            study_minutes=0,study_areas=dict.fromkeys(STUDY_AREAS,0)))
        self.assertEqual(values['all']['journals'],2)
        # Past months are listed one by one, without the current or future month.
        months={k:v for k,v in values.items() if k[:2]=='20'}
        self.assertEqual(sorted(months),['2025-12','2026-11'])
        self.assertEqual((months['2026-11']['days'],months['2026-11']['lessons'],months['2026-11']['shadow'],months['2026-11']['read']),(1,1,1,0))
        self.assertEqual(values['all']['shadow'],1)
        self.assertEqual(values['all']['read'],1)
        self.assertEqual([values[k]['days'] for k in ('week','months_1','months_3','months_6','months_12','all')],[2,2,3,3,4,4])
        self.assertEqual([values[k]['lessons'] for k in ('week','months_1','months_3','months_6','months_12','all')],[1,1,2,2,3,3])

    def test_rolling_month_boundaries_clamp_month_end_and_leap_year(self):
        self.assertEqual(rolling_month_start(date(2026,12,17),1),'2026-11-18')
        self.assertEqual(rolling_month_start(date(2026,3,31),1),'2026-03-01')
        self.assertEqual(rolling_month_start(date(2024,2,29),12),'2023-03-01')
        self.c.execute("INSERT INTO learning_garden(owner,day,activity,item_hash) VALUES('a','2026-12-10','read','before-week'),('a','2026-12-11','read','first-week'),('a','2026-11-17','read','before-month'),('a','2026-11-18','read','first-month')")
        values=progress_periods(self.c,'a',self.now)
        self.assertEqual(values['week']['read'],2)
        self.assertEqual(values['months_1']['read'],4)
        self.assertEqual(values['months_3']['read'],5)

    def test_search_is_private_and_bounded(self):
        result=self.call('search?q=hello')
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.headers['Cache-Control'],'private, no-store')
        ids={r['id'] for r in result.json['items']}
        self.assertEqual(ids,{'a-vocab','a-note','a-material','a-mistake','a-scrap','2026-12-17~one','2026-12-17~two',self.doc})
        self.assertEqual(self.call('search?q=h').status_code,400)
        self.assertEqual(self.call('search?q=hello','').status_code,403)
    def test_vocab_review_schedule_and_concurrency(self):
        path='vocab-review'; data={'id':'a-vocab','remembered':True,'stage':0}
        self.assertEqual(self.call(path,'b',data).status_code,404)
        self.assertEqual(self.call(path,data=data).json['due'],0)
        self.assertEqual(self.call(path,data=data).status_code,409)
        self.now=datetime.fromisoformat('2026-12-18T12:00:00+09:00')
        self.assertEqual(self.call(path).json['items'][0]['stage'],1)
        self.assertEqual(self.call(path,data={'id':'a-vocab','remembered':False,'stage':1}).json['due'],0)
        self.c.execute("DELETE FROM studio_items WHERE id='a-vocab'")
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM vocab_review_schedule').fetchone()[0],0)
    def test_vocab_5r_counts_and_stage_filter_preserve_existing_rounds(self):
        for index in range(6):
            self.c.execute('INSERT INTO studio_items VALUES(?,?,?,?,?)', (f'stage-{index}','vocab','a',json.dumps({'expression':f'Expression {index}'}),1))
            self.c.execute('INSERT INTO vocab_review_schedule VALUES(?,?,?,?)',(f'stage-{index}',index,'2099-01-01','2026-12-16'))
        self.c.commit()
        self.assertEqual(self.call('vocab-review').json['stages'],[2,1,1,2,1])
        recon=self.call('vocab-review?stage=3').json
        self.assertEqual(recon['total'],2)
        self.assertEqual([r['stage'] for r in recon['items']],[3,4])
        self.assertTrue(all(r['review_stage']==3 and not r['due'] for r in recon['items']))
        done=self.call('vocab-review?stage=4').json
        self.assertEqual(done['items'][0]['id'],'stage-5')
        self.assertEqual(self.call('vocab-review?stage=3','b').json['items'],[])
        self.assertEqual(self.call('vocab-review?stage=5').status_code,400)
        self.assertEqual(self.call('vocab-review?stage=3&offset=20').json['items'],[])
        # A newly successful Reconsolidate review reaches Remembered directly.
        self.c.execute("UPDATE vocab_review_schedule SET next_review='2026-12-17' WHERE item_id='stage-3'")
        self.c.commit()
        self.assertEqual(self.call('vocab-review?stage=4',data={'id':'stage-3','stage':3,'remembered':True}).status_code,200)
        self.assertEqual(self.c.execute("SELECT stage FROM vocab_review_schedule WHERE item_id='stage-3'").fetchone()[0],5)

    def test_vocab_month_cohort_counts_filter_and_review(self):
        nov=datetime.fromisoformat('2026-11-30T23:59:59+09:00').timestamp()
        dec=datetime.fromisoformat('2026-12-01T00:00:00+09:00').timestamp()
        for ident,owner,created,stage in [('nov-due','a',nov,0),('nov-wait','a',nov*1000,3),('dec-due','a',dec,1),('private-nov','b',nov,4)]:
            self.c.execute('INSERT INTO studio_items VALUES(?,?,?,?,?)',(ident,'vocab',owner,json.dumps({'expression':ident}),created))
            self.c.execute('INSERT INTO vocab_review_schedule VALUES(?,?,?,?)',(ident,stage,'2099-01-01' if stage>=3 else '2026-12-17','2026-12-16'))
        self.c.commit()
        path='vocab-review?month=2026-11'
        before=self.call(path).json
        self.assertEqual(before['stages'],[1,0,0,1,0])
        self.assertEqual(before['months'],['2026-12','2026-11','1970-01'])
        self.assertEqual(before['due'],1)
        self.assertEqual([r['id'] for r in before['items']],['nov-due'])
        self.assertEqual([r['id'] for r in self.call(path+'&stage=3').json['items']],['nov-wait'])
        self.assertEqual(self.call(path+'&stage=3&offset=20').json['items'],[])
        self.assertEqual(self.call(path,'b').json['stages'],[0,0,0,1,0])
        self.assertEqual(self.call('vocab-review?month=2025-11').json['stages'],[0]*5)
        self.assertEqual(self.call('vocab-review?month=2026-13').status_code,400)
        self.assertEqual(self.call('vocab-review?month=2026-12').json['stages'],[0,1,0,0,0])
        reviewed=self.call(path,data={'id':'nov-due','stage':0,'remembered':True}).json
        self.assertEqual(reviewed['stages'],[0,1,0,1,0])
        self.assertEqual(reviewed['due'],0)
        self.assertEqual(self.c.execute("SELECT created FROM studio_items WHERE id='nov-due'").fetchone()[0],nov)

    def test_first_visit_without_journal_schema(self):
        self.c.execute('DROP TABLE private_diary')
        self.c.execute('DROP TABLE diary_titles')
        self.assertEqual(student_insights(self.c,'a',self.now)['today_counts']['write'],0)
        result=self.call('search?q=hello')
        self.assertEqual(result.status_code,200)
        self.assertFalse(any(r['kind']=='journal' for r in result.json['items']))
    def test_reader_moves_are_all_or_nothing_and_progress_follows_pages(self):
        from studio_reader_library import create_reader_folder, move_reader_documents, reader_progress
        c=sqlite3.connect(':memory:'); self.addCleanup(c.close); c.row_factory=sqlite3.Row
        c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)'); c.execute("INSERT INTO students VALUES('a'),('b')")
        reader_library_init(c)
        pages=[dict(page=1,text='abcd'),dict(page=1,text='efgh'),dict(page=2,text='')]
        one,two=[reader_library_store(c,'a',n,n.encode(),pages,100) for n in ('one.txt','two.txt')]
        other=reader_library_store(c,'b','x.txt',b'x',pages,100)
        create_reader_folder(c,'a','BLP'); c.commit()
        where=lambda: {r['id']:r['folder'] for r in reader_library_list(c,'a')}
        item=lambda i,to,was='': dict(id=i,folder=to,previous_folder=was)
        for bad in ([item(one,'BLP'),item(other,'BLP')],[item(one,'BLP'),item(two,'BLP','Old')],[item(one,'Missing')]):
            with self.assertRaises(LookupError), c: move_reader_documents(c,'a',dict(items=bad))
            self.assertEqual(where(),{one:'',two:''})
        for bad in (None,[],[one],[dict(id=one,folder=1,previous_folder='')]):
            with self.assertRaises(ValueError): move_reader_documents(c,'a',dict(items=bad))
        move_reader_documents(c,'a',dict(items=[item(one,'BLP'),item(two,'New')],create_folder=True))
        self.assertEqual(where(),{one:'BLP',two:'New'})
        self.assertEqual([reader_progress(pages,*at) for at in ((0,2),(1,0),(2,0),(9,0))],[.125,.25,.5,.5])
        self.assertEqual(reader_progress([dict(page=1,text='abcd')],0,99),1)
        self.assertEqual({r['progress'] for r in reader_library_list(c,'a')},{None})
        c.execute('UPDATE reader_library SET position_page=2 WHERE id=?',(one,))
        self.assertEqual({r['id']:r['progress'] for r in reader_library_list(c,'a')},{one:.5,two:None})

    def test_organization_migration_and_snapshot(self):
        self.assertEqual(reader_library_list(self.c,'a')[0]['tags'],[])
        organize_reader_document(self.c,(self.doc,'b'),'Other',['secret'])
        self.assertEqual(reader_library_list(self.c,'a')[0]['folder'],'')
        organize_reader_document(self.c,(self.doc,'a'),' Law ',['study','study','English'])
        self.assertEqual(reader_library_list(self.c,'a')[0]['tags'],['study','English'])
        with self.assertRaises(ValueError):
            organize_reader_document(self.c,(self.doc,'a'),'x',[''] )
        self.call('goals',data={'read':3,'listen':1,'write':0})
        self.c.commit()
        dest=sqlite3.connect(':memory:');dest.row_factory=sqlite3.Row
        try:
            self.c.backup(dest)
            self.assertEqual(reader_library_list(dest,'a')[0]['folder'],'Law')
            self.assertEqual(student_insights(dest,'a',self.now)['goals']['read'],3)
        finally:dest.close()

if __name__=='__main__':unittest.main()
