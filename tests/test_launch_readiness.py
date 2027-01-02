"""Run against a disposable SQLite database only: python -m unittest discover -s tests -p test_launch_readiness.py."""
import base64
import json
import os
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

class LaunchReadiness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'),
            'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0', 'RENDER': 'false',
            'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234',
        }, clear=True)
        cls.env.start()
        import app as studio
        cls.studio = studio
        studio.app.config.update(TESTING=True)
        with studio.db() as c:
            for owner in ('student_a', 'student_b'):
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (owner, owner, owner+'@example.invalid', '', 'unused', time.time(), 1, studio.POLICY_VERSION))
                studio.studio_save(c, 'lesson_material', owner, {'title':owner+' material','text':owner+' secret'}, owner+'-material')
                studio.studio_save(c, 'note', owner, {'title':owner+' note','text':owner+' secret'}, owner+'-note')
                studio.studio_save(c, 'teacher_lesson_note', owner, {'text':'private teacher note'}, owner+'-private')
                studio.studio_save(c, 'direct_message', owner, {'text':owner+' message','sender':'teacher','teacher_read':True,'student_read':False}, owner+'-message')
                studio.studio_save(c, 'vocab', owner, {'expression':owner}, owner+'-vocab')
    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.temp.cleanup()

    def member(self, owner='student_a'):
        client = self.studio.app.test_client()
        with client.session_transaction() as sess:
            sess.update(student_id=owner, student_version=0, review_scope=False)
        return client

    def teacher(self):
        client = self.studio.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        return client

    def post(self, client, path, data):
        return client.post(path, json=data, headers={'X-Booking-Request':'1'})

    def test_malformed_object_requests_are_client_errors(self):
        client = self.studio.app.test_client()
        for path in ('/api/admin/login', '/api/student/login', '/api/student/register',
                     '/api/student/signup-email', '/api/student/signup-verify',
                     '/api/student/request-link', '/api/student/consume-link'):
            for body in ('[', '[]', 'null', '42'):
                with self.subTest(path=path, body=body):
                    response = client.post(path, data=body, content_type='application/json',
                                           headers={'X-Booking-Request':'1'})
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.json['error'], 'Invalid request.')

    def test_missing_page_is_korean_for_people_and_plain_for_programs(self):
        client = self.studio.app.test_client()
        browser = {'Accept': 'text/html,application/xhtml+xml'}
        page = client.get('/no-such-page', headers=browser)
        self.assertEqual((page.status_code, page.mimetype), (404, 'text/html'))
        self.assertIn('페이지를 찾을 수 없어요', page.get_data(as_text=True))
        self.assertIn('href="/"', page.get_data(as_text=True))
        for path, headers in (('/api/no-such-route', browser), ('/static/no-such-file.js', browser), ('/no-such-page', {'Accept': '*/*'})):
            reply = client.get(path, headers=headers)
            self.assertEqual(reply.status_code, 404)
            self.assertNotIn('페이지를', reply.get_data(as_text=True))

    def test_linking_a_member_email_merges_without_confirmation(self):
        s=self.studio
        path='/api/admin/private-student'
        with s.db() as c:
            for ident,verified in (('link-member',1),('link-unverified',0)):
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (ident,'Link Example',ident+'@example.com','','unused',time.time(),verified,s.POLICY_VERSION))
        teacher=self.teacher()
        source=self.post(teacher,path,dict(action='create',name='Private Example')).json['student_id']
        with s.db() as c:
            s.studio_save(c,'note',source,{'title':'Kept','text':'Kept'},'link-note')
        link=dict(action='link',student_id=source,email='link-member@example.com')
        def owner():
            with s.db() as c:
                return c.execute("SELECT owner FROM studio_items WHERE id='link-note'").fetchone()[0]
        self.assertEqual(self.post(self.member(),path,link).status_code,403)
        self.assertEqual(self.post(teacher,path,dict(link,email='link-unverified@example.com')).status_code,409)
        # A new profile's email is still confirmed, and an unknown email only waits for signup.
        self.assertEqual(self.post(teacher,path,dict(action='create',name='New',email='new@example.com')).status_code,400)
        waiting=self.post(teacher,path,dict(link,email='not-joined@example.com'))
        self.assertEqual((waiting.status_code,waiting.json.get('merged')),(200,None))
        with patch('studio_order_policy.has_pending_payment',return_value=True):
            blocked=self.post(teacher,path,link)
        self.assertEqual(blocked.status_code,409)
        self.assertIn('처리 중인 결제',blocked.json['error'])
        self.assertEqual(owner(),source)
        merged=self.post(teacher,path,link)
        self.assertEqual((merged.status_code,merged.json['merged'],merged.json['student_id'],merged.json['email']),
                         (200,True,'link-member','link-member@example.com'),merged.json)
        self.assertEqual(owner(),'link-member')
        with s.db() as c:
            self.assertIsNone(c.execute('SELECT 1 FROM students WHERE id=?',(source,)).fetchone())
            c.execute("DELETE FROM studio_items WHERE id='link-note'")
            c.execute("DELETE FROM students WHERE id IN ('link-member','link-unverified')")

    def test_withdrawal_name_requires_explicit_consent_and_is_admin_only(self):
        import studio_member_profile as profile
        s=self.studio
        password='Synthetic-withdraw-84!'
        records=(('named-withdraw','Named Example',True),
                 ('anonymous-withdraw','Anonymous Example',False),
                 ('invalid-consent-withdraw','Invalid Consent Example','true'))
        with s.db() as c:
            for ident,name,_ in records:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (ident,name,ident+'@example.invalid','',s.password_hash(password),time.time(),1,s.POLICY_VERSION))
            c.execute('INSERT INTO withdrawn_students(id,name,withdrawn_at,reason,detail) VALUES(?,?,?,?,?)',
                      ('legacy-name','Legacy Private Name',time.time(),'other','Old private detail'))
            c.execute('INSERT INTO withdrawn_students(id,name,withdrawn_at,reason,detail,name_consent_at) VALUES(?,?,?,?,?,?)',
                      ('expired-name','Expired Private Name',time.time()-profile.WITHDRAW_RETENTION_SECONDS-1,'schedule','',time.time()-profile.WITHDRAW_RETENTION_SECONDS-1))
        endpoint='/api/admin/withdrawn-students'
        teacher=self.teacher()
        self.assertEqual(self.member().get(endpoint).status_code,403)
        self.assertEqual(s.app.test_client().get(endpoint).status_code,403)
        invalid=self.post(self.member(records[0][0]),'/api/student/withdraw',
                          dict(password='wrong',confirm=True,retain_name_v1=True))
        self.assertEqual(invalid.status_code,403)
        for ident,name,consent in records:
            response=self.post(self.member(ident),'/api/student/withdraw',
                               dict(password=password,confirm=True,retain_name_v1=consent,
                                    withdraw_reason='schedule',withdraw_detail='Not retained',name='Client spoof'))
            self.assertEqual(response.status_code,200,response.json)
        result=teacher.get(endpoint)
        self.assertIn('no-store',result.headers['Cache-Control'])
        items=result.json['items']
        named=[r for r in items if r['name']=='Named Example']
        self.assertEqual(len(named),1)
        self.assertEqual(named[0]['reason'],'schedule')
        self.assertTrue(all(r['name'] in (None,'Named Example') for r in items))
        self.assertNotIn('detail',named[0])
        self.assertEqual(self.post(self.member(),endpoint+'/anonymize',{'id':named[0]['id']}).status_code,403)
        self.assertEqual(self.post(teacher,endpoint+'/anonymize',{'id':named[0]['id']}).status_code,200)
        self.assertTrue(all(r['name'] is None for r in teacher.get(endpoint).json['items']))
        with s.db() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM withdrawn_students WHERE id='expired-name'").fetchone())
            stored=c.execute('SELECT name,detail,name_consent_at FROM withdrawn_students').fetchall()
            self.assertTrue(all(tuple(r)==('Former student','',None) for r in stored))
            for ident,_,_ in records:
                self.assertIsNone(c.execute('SELECT 1 FROM students WHERE id=?',(ident,)).fetchone())

    def test_friends_garden_scope_water_and_private_thread(self):
        a,b,guest=self.member(),self.member('student_b'),self.studio.app.test_client()
        def call(client,action,code='',status=200,**extra):
            response=self.post(client,'/api/friends',dict(action=action,code=code,**extra))
            self.assertEqual(response.status_code,status,response.data)
            return response.json
        first=call(a,'list')
        self.assertEqual(first['audience'],'public')
        call(a,'account',private=True)
        self.assertEqual(call(a,'list')['audience'],'friends')
        call(a,'scope',audience='public',status=409);call(a,'scope',audience='public',open_account=1,status=409);call(a,'account',private=1,status=400)
        one=first['code']
        two=call(b,'list')['code']
        call(guest,'list',status=403)
        call(b,'visit',one,403)
        call(b,'water',one,403)
        # Following is one way. A private account answers first; an open one does not.
        self.assertEqual(call(a,'request',two)['state'],'following')
        call(a,'accept',two,409);call(a,'request',two,409)
        call(b,'visit',one,403)
        self.assertEqual(call(b,'request',one)['state'],'requested')
        call(b,'visit',one,403);call(b,'accept',one,409)
        call(a,'accept',two)
        shown=call(b,'list')['people'][0]
        self.assertEqual((shown['state'],shown['follower']),('following','following'))
        # Nobody learns how many followers someone else has.
        self.assertEqual(set(shown),{'name','code','state','follower','visit','message','unread'})
        call(a,'send',two,text='Hello')
        self.assertEqual(call(b,'list')['people'][0]['unread'],1)
        self.assertEqual(call(b,'chat',one)['items'][0]['text'],'Hello')
        call(guest,'chat',one,403)
        call(self.teacher(),'chat',one,403)
        for visitor,drops,added in [(b,1,True),(b,1,False),(a,2,True)]:
            result=call(visitor,'water',one)
            self.assertEqual(result['drops'],drops)
            self.assertIs(result['water_added'],added)
            self.assertTrue(result['watered'])
        call(a,'scope',audience='private')
        self.assertEqual(call(a,'list')['audience'],'private')
        call(b,'visit',one,403)
        call(b,'water',one,403)
        call(a,'remove',two)
        shown=call(b,'list')['people'][0]
        self.assertEqual((shown['state'],shown['follower']),('none','following'))
        call(a,'unfollow',two);call(a,'unfollow',two,409)
        call(a,'account',private=False)
        # Their conversation stays, and either side can still end it with a block.
        self.assertEqual(call(b,'chat',one)['items'][0]['text'],'Hello')
        call(a,'scope',audience='members')
        call(b,'water',one)
        call(guest,'visit',one,403)
        call(a,'scope',audience='public')
        public=call(guest,'visit',one)
        self.assertEqual(set(public),{'seed','name','phase','new_seed','variety_offset','wilt','drops','mine','watered','can_water','growing_place','pots','look'})
        self.assertFalse(public['can_water'])
        call(guest,'water',one,403)
        call(a,'block',two)
        call(b,'request',one,404)
        call(b,'water',one,404)
        call(a,'unblock',two)
        call(a,'scope',audience='private')
        call(guest,'visit',one,403)

    def test_only_a_closed_account_or_garden_makes_a_follow_wait(self):
        a,b=self.member(),self.member('student_b')
        call=lambda client,path='/api/friends',**data:self.post(client,path,data).json
        with self.studio.db() as c:
            for table in ('member_follows','friend_pairs','shared_notes'):c.execute('DELETE FROM '+table)
        code=call(a,action='list')['code'];call(a,action='scope',audience='public')
        call(a,path='/api/shared-notes',action='audience',kind='vocab',audience='friends')
        call(a,action='scope',audience='friends')
        # A garden kept from other members answers first. Opening it lets in whoever was waiting, and later follows at once.
        self.assertEqual(call(b,action='request',code=code)['state'],'requested')
        call(a,action='scope',audience='private');self.assertEqual(call(b,action='list')['people'][0]['state'],'requested')
        call(a,action='scope',audience='public');self.assertEqual(call(b,action='list')['people'][0]['state'],'following')
        call(b,action='unfollow',code=code)
        self.assertEqual(call(b,action='request',code=code)['state'],'following')
        call(b,action='unfollow',code=code)
        # Closing the account narrows what was wider, and nothing can be widened until it opens again.
        notes=lambda **data:self.post(a,'/api/shared-notes',data)
        notes(action='audience',kind='mistake',audience='public');call(a,action='scope',audience='members')
        self.post(a,'/api/stories',dict(action='post',kind='weather',weather='sunny',audience='members'))
        self.assertEqual(call(a,action='account',private=True),dict(private=True,audience='friends'))
        self.assertEqual(notes(action='settings').json,dict(mistake='friends',vocab='friends'))
        self.assertEqual(notes(action='audience',kind='vocab',audience='members').status_code,409)
        self.assertEqual(self.post(b,'/api/stories',dict(action='list')).json['groups'],[])
        self.assertEqual(call(b,action='request',code=code)['state'],'requested')
        # Opening it lets in whoever was waiting. What was kept to followers stays that way.
        self.assertEqual(call(a,action='account',private=False),dict(private=False,audience='friends'))
        self.assertEqual(call(b,action='list')['people'][0]['state'],'following')
        self.assertEqual(self.post(self.studio.app.test_client(),'/api/friends',dict(action='account',private=True)).status_code,403)
        with self.studio.db() as c:
            for table in ('member_follows','shared_notes','stories'):c.execute('DELETE FROM '+table)

    def test_members_who_answered_every_follow_become_private_accounts_once(self):
        import sqlite3
        from studio_friend_rules import account_schema
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        c.executescript("""CREATE TABLE friend_profiles(owner,code,audience);CREATE TABLE shared_notes(owner,kind,audience);
            INSERT INTO friend_profiles VALUES('a','1','private'),('b','2','friends'),('c','3','public'),('d','4','public');
            INSERT INTO shared_notes VALUES('d','vocab','friends'),('c','vocab','members');""")
        rows=lambda:[tuple(r) for r in c.execute('SELECT owner,audience,private FROM friend_profiles ORDER BY owner')]
        account_schema(c)
        self.assertEqual(rows(),[('a','private',1),('b','friends',1),('c','public',0),('d','friends',1)])
        c.execute('UPDATE friend_profiles SET private=0');account_schema(c)
        self.assertEqual({r[2] for r in rows()},{0})
        c.close()

    def test_former_neighbors_become_mutual_follows_once(self):
        import sqlite3
        from studio_friend_rules import follow_schema
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        c.executescript("""CREATE TABLE students(id TEXT);CREATE TABLE friend_pairs(a,b,sender,state,thread,changed);
            INSERT INTO friend_pairs VALUES('a','b','a','friends','1',5),('a','c','c','pending','2',6),
              ('b','c','b','blocked','3',7),('c','d','c','inactive','4',8);""")
        rows=lambda:{tuple(r) for r in c.execute('SELECT follower,followed,state,instant FROM member_follows')}
        follow_schema(c)
        self.assertEqual(rows(),{('a','b','following',0),('b','a','following',0),('c','a','requested',0)})
        c.execute("DELETE FROM member_follows WHERE follower='a'");follow_schema(c)
        self.assertEqual(rows(),{('b','a','following',0),('c','a','requested',0)})
        c.close()

    def test_received_water_adds_up_across_days(self):
        a,b=self.member(),self.member('student_b')
        call=lambda client,**data:self.post(client,'/api/friends',data).json
        call(a,action='scope',audience='public')
        code=call(a,action='list')['code']
        with self.studio.db() as c:
            c.execute("DELETE FROM garden_water WHERE owner='student_a'")
            c.execute('DELETE FROM friend_pairs');c.execute('DELETE FROM member_follows')
            c.execute("INSERT INTO garden_water VALUES('student_a','2020-01-01','student_b')")
        self.assertFalse(call(b,action='visit',code=code)['watered'])
        self.assertEqual(call(b,action='water',code=code)['drops'],2)
        self.assertEqual(call(a,action='water',code=code)['drops'],3)

    def test_plant_water_history_survives_new_seed_and_daily_limit(self):
        import studio_request_context as context
        from datetime import datetime, timedelta
        from studio_garden_water_history import record_water
        owner,visitor='plant_archive_owner','plant_archive_visitor'
        day=datetime.fromisoformat('2026-12-20T12:00:00+09:00')
        with self.studio.db() as c:
            for ident in (owner,visitor):
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (ident,ident,ident+'@example.invalid','','unused',time.time(),1,self.studio.POLICY_VERSION))
            c.executemany("INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,'2026-12-19','read',?,1)",
                          [(owner,format(i,'064x')) for i in range(99)])
            # A legacy receipt predating the rollout stays attached to the original plant.
            c.execute("INSERT INTO garden_water VALUES(?,'2026-12-19',?)",(owner,visitor))
        a,b=self.member(owner),self.member(visitor)
        def call(client, status=200, **data):
            response=self.post(client,'/api/friends',data)
            self.assertEqual(response.status_code,status,response.data)
            return response.json
        try:
            with patch.object(context,'now',return_value=day):
                call(a,action='scope',audience='public')
                code=call(a,action='list')['code']
                self.assertEqual(call(b,action='water',code=code,encouragement='First plant')['drops'],2)
                self.assertEqual(call(a,action='water',code=code)['drops'],3)
                with self.studio.db() as c:
                    c.execute("INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,'2026-12-20','read',?,2)",
                              (owner,format(99,'064x')))
                current=call(b,action='visit',code=code)
                self.assertEqual((current['drops'],current['encouragements'],current['watered']),(0,0,True))
                self.assertFalse(call(b,action='water',code=code)['water_added'])
                call(b,action='water',code=code,encouragement='Not twice',status=409)
                self.assertEqual(call(a,action='waterers')['people'],[])
                old=call(a,action='plant_history',cycle=0)
                self.assertEqual(old['drops'],3)
                self.assertEqual([i['text'] for i in old['encouragements']['items']],['First plant'])
                call(b,action='plant_history',cycle=0,code=code,status=404)
                call(a,action='plant_history',cycle=1,status=404)
            with patch.object(context,'now',return_value=day+timedelta(days=1)):
                self.assertEqual(call(b,action='water',code=code,encouragement='Second plant')['drops'],1)
                with self.studio.db() as c:
                    self.assertTrue(record_water(c,owner,'2026-12-21','~question'))
                self.assertEqual(call(a,action='water',code=code)['drops'],3)
                current=call(a,action='encouragements',code=code)
                self.assertEqual([i['text'] for i in current['items']],['Second plant'])
                old=call(a,action='plant_history',cycle=0)
                self.assertEqual(old['drops'],3)
                self.assertEqual([i['text'] for i in old['encouragements']['items']],['First plant'])
                with self.studio.db() as c:
                    self.assertEqual(c.execute('SELECT COUNT(*) FROM garden_water WHERE owner=?',(owner,)).fetchone()[0],6)
        finally:
            with self.studio.db() as c:
                c.execute('DELETE FROM learning_garden WHERE owner=?',(owner,))
                c.execute('DELETE FROM learning_garden_cycles WHERE owner=?',(owner,))
                c.execute('DELETE FROM students WHERE id IN (?,?)',(owner,visitor))

    def test_members_write_before_they_follow(self):
        from studio_friends import schema as friends_schema
        a,b=self.member(),self.member('student_b')
        def call(client,action,code='',status=200,**extra):
            response=self.post(client,'/api/friends',dict(action=action,code=code,**extra))
            self.assertEqual(response.status_code,status,response.data)
            return response.json
        one,two=call(a,'list')['code'],call(b,'list')['code']
        with self.studio.db() as c:
            for table in ('friend_messages','member_follows','friend_pairs'):c.execute('DELETE FROM '+table)
        # Someone who keeps the garden closed hears from followers only.
        for client in (a,b):call(client,'scope',audience='private')
        call(b,'send',one,403,text='Hi')
        call(a,'scope',audience='public')
        self.assertEqual(call(b,'chat',one)['items'],[])
        self.assertEqual(call(b,'list')['people'],[])
        for text in ('Hi 👋','🌱','Are you there?'):call(b,'send',one,text=text)
        call(b,'send',one,429,text='Hello??')
        row=call(a,'list')['people'][0]
        self.assertEqual((row['state'],row['unread'],row['last']['text'],row['last']['mine']),('none',3,'Are you there?',False))
        self.assertEqual(call(a,'count')['count'],3)
        # An answer opens the conversation, even toward a closed account.
        self.assertEqual(call(a,'send',two,text='❤️')['items'][-1]['text'],'❤️')
        call(b,'send',one,text='Great!')
        # Asking to follow and taking it back leaves the conversation as it was.
        call(a,'account',private=True)
        call(b,'request',one);call(b,'cancel',one)
        self.assertEqual(len(call(b,'chat',one)['items']),5)
        call(a,'account',private=False)
        # Each side reacts to what it received. Nothing becomes unread again.
        items=call(b,'chat',one)['items'];given,taken=items[0],items[3]
        self.assertEqual((given['mine'],taken['mine'],taken['reaction']),(True,False,''))
        call(a,'chat',two)
        for mark in ('heart','like'):
            call(a,'react',two,id=given['id'],reaction=mark)
            self.assertEqual(call(b,'chat',one)['items'][0],dict(given,reaction=mark))
        self.assertEqual((call(b,'count')['count'],call(a,'count')['count']),(0,0))
        for bad in (dict(id=given['id'],reaction='<b>'),dict(id=given['id']),dict(id=str(given['id']),reaction='heart'),dict(id=True,reaction='heart'),dict(id=2**70,reaction='heart')):
            call(a,'react',two,400,**bad)
        call(b,'react',one,404,id=given['id'],reaction='heart')
        call(self.studio.app.test_client(),'react',two,403,id=given['id'],reaction='heart')
        # A message from another conversation is out of reach.
        with self.studio.db() as c:
            other=c.execute("INSERT INTO friend_messages(thread,sender,body,created) VALUES('elsewhere','student_b','Private',1)").lastrowid;c.commit()
        call(a,'react',two,404,id=other,reaction='heart')
        with patch('studio_request_context.throttled',side_effect=lambda kind,limit=12:(kind,limit)==('message_reaction',60)):
            call(a,'react',two,429,id=given['id'],reaction='heart')
        # An older database gains the column and keeps its messages.
        with self.studio.db() as c:
            before=[tuple(r) for r in c.execute('SELECT id,thread,sender,body,created,seen FROM friend_messages')]
            c.execute('ALTER TABLE friend_messages DROP COLUMN reaction')
            for _ in range(2):friends_schema(c)
            self.assertEqual([tuple(r) for r in c.execute('SELECT id,thread,sender,body,created,seen FROM friend_messages')],before)
            self.assertEqual({r[0] for r in c.execute('SELECT reaction FROM friend_messages')},{''})
            c.execute('DELETE FROM friend_messages WHERE id=?',(other,));c.commit()
        call(a,'block',two)
        for client,code,status in ((a,two,403),(b,one,404)):call(client,'react',code,status,id=given['id'],reaction='heart')
        call(b,'send',one,404,text='Hi');call(a,'chat',two,403)
        self.assertEqual(call(a,'count')['count'],0)

    def test_greenhouse_replies_hang_under_one_comment_and_faces_stay_with_members(self):
        import base64
        import io
        from PIL import Image
        a,b,guest=self.member(),self.member('student_b'),self.studio.app.test_client()
        def call(client,action,code='',status=200,**extra):
            response=self.post(client,'/api/friends',dict(action=action,code=code,**extra));self.assertEqual(response.status_code,status,response.json);return response.json
        one=call(a,'list')['code'];two=call(b,'list')['code'];call(a,'scope',audience='public');call(b,'scope',audience='public')
        raw=io.BytesIO();Image.new('RGB',(256,256),'teal').save(raw,'JPEG')
        with self.studio.db() as c:
            for table in ('member_follows','friend_pairs','garden_comments'):c.execute('DELETE FROM '+table)
            before=c.execute("SELECT avatar FROM students WHERE id='student_a'").fetchone()[0]
            c.execute("UPDATE students SET avatar=? WHERE id='student_a'",('data:image/jpeg;base64,'+base64.b64encode(raw.getvalue()).decode(),))
        try:
            root=call(a,'comment',one,text='First')['comments'][0];self.assertIsNone(root['parent'])
            rows=call(b,'comment',one,text='An answer',parent=root['id'])['comments'];answer=rows[-1]
            self.assertEqual(answer['parent'],root['id'])
            # Replies stay one level deep, and only under a comment of the same Greenhouse.
            call(a,'comment',one,404,text='Too deep',parent=answer['id']);call(a,'comment',two,404,text='Elsewhere',parent=root['id'])
            for bad in ('x',5,[]):call(a,'comment',one,404,text='Bad',parent=bad)
            self.assertIsNone(answer['photo']);face=rows[0]['photo']
            seen=b.get(face);self.assertEqual((seen.status_code,seen.mimetype),(200,'image/jpeg'));self.assertIn('no-store',seen.headers['Cache-Control'])
            self.assertEqual(guest.get(face).status_code,404)
            call(a,'scope',audience='private');self.assertEqual(b.get(face).status_code,404);call(a,'scope',audience='public')
            # Removing the first comment keeps what others wrote under it.
            left=call(a,'uncomment',one,id=root['id'])['comments']
            self.assertEqual([(r['text'],r['parent']) for r in left],[('An answer',None)])
        finally:
            with self.studio.db() as c:c.execute("UPDATE students SET avatar=? WHERE id='student_a'",(before,));c.execute('DELETE FROM garden_comments')

    def test_owner_sees_who_watered_and_tags_reach_members(self):
        a,b,guest=self.member(),self.member('student_b'),self.studio.app.test_client()
        def call(client,action,code='',status=200,**extra):
            response=self.post(client,'/api/friends',dict(action=action,code=code,**extra))
            self.assertEqual(response.status_code,status,response.data)
            return response.json
        def notice(client,target):
            return next((r for r in client.get('/api/studio/notification-center').json['items'] if r['target']==target),None)
        one,two=call(a,'list')['code'],call(b,'list')['code']
        with self.studio.db() as c:
            for table in ('member_follows','friend_pairs','garden_water','garden_water_news','garden_comments'):c.execute('DELETE FROM '+table)
            c.execute("INSERT INTO garden_water VALUES('student_a','2026-01-02','student_b')")
            names={r['id']:r for r in c.execute("SELECT id FROM students WHERE id IN ('student_a','student_b')")}
            self.assertEqual(len(names),2)
        for client in (a,b):call(client,'scope',audience='public')
        call(b,'water',one,400,encouragement='x'*501)
        self.assertFalse(call(b,'visit',one)['watered'])
        call(guest,'water',one,403,encouragement='No access')
        call(a,'water',one,403,encouragement='Self')
        result=call(b,'water',one,encouragement='Keep growing!')
        self.assertTrue(result['water_added'])
        self.assertEqual(result['encouragement_page']['count'],1)
        again=call(b,'water',one,encouragement='Keep growing!')
        self.assertFalse(again['water_added'])
        self.assertEqual(again['encouragement_page']['count'],1)
        call(b,'water',one,409,encouragement='Different')
        call(a,'water',one)
        mine,other=call(a,'waterers')['people'] if call(a,'waterers')['people'][0].get('mine') else call(a,'waterers')['people'][::-1]
        self.assertTrue(mine['mine'])
        self.assertEqual((other['code'],other['times']),(two,2))
        self.assertEqual(call(b,'waterers')['people'],[])
        call(guest,'waterers',status=403)
        self.assertEqual(notice(a,'greenhouse')['detail'],other['name'])
        self.assertEqual(notice(a,'greenhouse')['note_id'],one)
        self.assertIsNone(notice(b,'greenhouse'))
        call(guest,'encouragements',one,403)
        call(a,'encourage',one,403,text='Self encouragement')
        sent=call(b,'encourage',one,text='Keep growing!')
        self.assertEqual(sent['items'][0]['text'],'Keep growing!')
        self.assertEqual(call(b,'encourage',one,text='Keep growing!')['count'],1)
        call(b,'encourage',one,409,text='Duplicate')
        self.assertEqual(call(a,'encouragements',one)['count'],1)
        self.assertEqual(call(a,'comments',one)['comments'],[])
        self.assertEqual(notice(a,'greenhouse')['title'],'내 정원에 물과 응원을 줬어요')
        # A tag counts only for someone who can be picked, by the name in the text.
        self.assertIn(two,[p['code'] for p in call(a,'tag',one,query=other['name'][:2])['people']])
        call(guest,'tag',one,403,query='')
        self.assertEqual(call(a,'comment',one,text='No name here',tags=[two])['comments'][-1]['tags'],[])
        self.assertEqual(call(a,'comment',one,text='@Nobody',tags=['f'*16,5,None])['comments'][-1]['tags'],[])
        said=call(a,'comment',one,text='@'+other['name']+' 고마워요!',tags=[two])['comments'][-1]
        self.assertEqual(said['tags'],[dict(name=other['name'],code=two)])
        self.assertEqual(notice(b,'greenhouse')['title'],'댓글에서 나를 태그했어요')
        call(a,'uncomment',one,id=said['id'])
        self.assertIsNone(notice(b,'greenhouse'))
        with self.studio.db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM garden_comment_tags').fetchone()[0],0)
        # A block takes the name off the list, and nobody can call the other.
        call(a,'block',two)
        self.assertEqual([p.get('mine') for p in call(a,'waterers')['people']],[True])
        self.assertNotIn(two,[p['code'] for p in call(a,'tag',one,query='')['people']])
        self.assertEqual(call(a,'encouragements',one)['count'],0)

    def test_notebooks_stay_private_until_their_owner_shares_them(self):
        from studio_items import studio_save
        a,b,guest,teacher=self.member(),self.member('student_b'),self.studio.app.test_client(),self.teacher()
        def call(client,action,status=200,**extra):
            response=self.post(client,'/api/shared-notes',dict(action=action,**extra))
            self.assertEqual(response.status_code,status,response.data)
            return response.json
        def seen(client,kind='mistake'):
            return [r['id'] for r in call(client,'feed',kind=kind)['items']]
        with self.studio.db() as c:
            for table in ('member_follows','friend_pairs','shared_notes'):c.execute('DELETE FROM '+table)
            c.execute("DELETE FROM studio_items WHERE owner IN ('student_a','student_b') AND kind IN ('mistake','vocab')")
            first=studio_save(c,'mistake','student_a',dict(before='I go yesterday.',after='I went yesterday.',explanation='과거형',
                source_kind='reader',source_id='secret-doc',source_prompt='Private prompt',source_day='2026-12-01',review_stage=2))
            for i in range(23):studio_save(c,'vocab','student_a',dict(expression=f'word {i}',meaning='뜻',folder='My folder'))
            c.commit()
        self.assertEqual(call(a,'settings'),dict(mistake='private',vocab='private'))
        for client in (a,b,guest,teacher):self.assertEqual(seen(client),[])
        call(guest,'settings',403);call(guest,'audience',403,kind='mistake',audience='public');call(teacher,'audience',403,kind='mistake',audience='public')
        for bad in (dict(kind='scrap',audience='public'),dict(kind='mistake',audience='all'),dict(kind=[],audience={})):
            call(a,'audience',400,**bad)
        # Each notebook opens on its own, to exactly the chosen readers.
        self.assertEqual(call(a,'audience',kind='mistake',audience='members'),dict(mistake='members',vocab='private'))
        self.assertEqual([seen(x) for x in (a,b,guest,teacher)],[[first],[first],[],[first]])
        self.assertEqual(seen(b,'vocab'),[])
        call(a,'audience',kind='mistake',audience='friends')
        self.assertEqual([seen(x) for x in (a,b,guest,teacher)],[[first],[],[],[]])
        with self.studio.db() as c:c.execute("INSERT INTO member_follows VALUES('student_a','student_b','following',0,0)")
        self.assertEqual(seen(b),[])  # Following someone opens nothing of mine to them.
        with self.studio.db() as c:c.execute("INSERT INTO member_follows VALUES('student_b','student_a','following',0,0)")
        self.assertEqual(seen(b),[first])
        call(a,'audience',kind='mistake',audience='public')
        item=call(guest,'feed',kind='mistake')['items'][0]
        self.assertEqual(set(item),{'id','name','mine','hidden','removed','before','after','explanation'})
        self.assertIsNone(item['name'])
        self.assertTrue(call(b,'feed',kind='mistake')['items'][0]['name'])
        with self.studio.db() as c:c.execute("INSERT INTO friend_pairs VALUES('student_a','student_b','student_a','blocked','notes-thread',0)")
        self.assertEqual((seen(b),seen(a)),([],[first]))
        with self.studio.db() as c:c.execute('DELETE FROM friend_pairs');c.execute('DELETE FROM member_follows')
        # One entry can stay off the board. Only the teacher puts back what the teacher took down.
        call(b,'hide',404,id=first,hidden=True);call(guest,'hide',403,id=first,hidden=True)
        call(a,'hide',id=first,hidden=True)
        self.assertEqual((seen(b),seen(a)),([],[first]))
        call(a,'hide',id=first,hidden=False)
        call(teacher,'hide',id=first,hidden=True)
        call(a,'hide',403,id=first,hidden=False)
        self.assertEqual(seen(b),[])
        call(teacher,'hide',id=first,hidden=False)
        # Pages neither skip nor repeat an entry.
        call(a,'audience',kind='vocab',audience='members')
        page=call(b,'feed',kind='vocab');rest=call(b,'feed',kind='vocab',after=page['after'])
        self.assertTrue(page['more']);self.assertFalse(rest['more'])
        self.assertEqual(len({r['id'] for r in page['items']+rest['items']}),23)
        self.assertNotIn('folder',page['items'][0])
        for bad in (['x','y'],[1,2],'1',['1']):call(b,'feed',400,kind='vocab',after=bad)
        call(a,'audience',kind='vocab',audience='private');call(a,'audience',kind='mistake',audience='private')
        self.assertEqual((seen(b),seen(b,'vocab')),([],[]))
        with self.studio.db() as c:c.execute("DELETE FROM studio_items WHERE owner='student_a' AND kind IN ('mistake','vocab')")

    def test_community_reports_reach_only_the_teacher_and_end_when_settled(self):
        from studio_items import studio_save
        a,b,guest,teacher=self.member(),self.member('student_b'),self.studio.app.test_client(),self.teacher()
        def call(client,action,code='',status=200,path='/api/friends',**extra):
            response=self.post(client,path,dict(action=action,code=code,**extra))
            self.assertEqual(response.status_code,status,response.data)
            return response.json
        one,two=call(a,'list')['code'],call(b,'list')['code']
        with self.studio.db() as c:
            for table in ('friend_messages','member_follows','friend_pairs','garden_comments','community_reports'):c.execute('DELETE FROM '+table)
        for client in (a,b):call(client,'scope',audience='public')
        rude=call(b,'comment',one,text='Rude words')['comments'][0]['id']
        call(a,'report',one,400,id=rude,reason='bad');call(a,'report',one,400,id=rude,reason=[])
        call(b,'report',one,400,id=rude,reason='abuse')
        call(guest,'report',one,403,id=rude,reason='abuse');call(a,'report',two,404,id=rude,reason='abuse')
        for _ in range(2):call(a,'report',one,id=rude,reason='abuse')
        call(a,'report_messages',two,404,reason='spam')
        for text in ('Buy this','And this'):call(b,'send',one,text=text)
        call(a,'send',two,text='My own private reply')
        call(a,'report_messages',two,reason='spam')
        with self.studio.db() as c:
            note=studio_save(c,'vocab','student_b',dict(expression='nasty',meaning='뜻'));c.commit()
        call(a,'report',status=404,path='/api/shared-notes',kind='vocab',id=note,reason='other')
        call(b,'audience',path='/api/shared-notes',kind='vocab',audience='members')
        call(a,'report',path='/api/shared-notes',kind='vocab',id=note,reason='other')
        for client in (a,b,guest):
            call(client,'reports',status=403);call(client,'decide',status=403,kind='comment',target=rude,remove=True)
        items={r['kind']:r for r in call(teacher,'reports')['items']}
        self.assertEqual((items['comment']['text'],items['comment']['count']),('Rude words',1))
        self.assertEqual(items['message']['text'],'Buy this\nAnd this')
        self.assertNotIn('student_a',str(items))
        bell=[r for r in teacher.get('/api/studio/notification-center').json['items'] if r['target']=='garden_reports']
        self.assertEqual(len(bell),3)
        call(teacher,'decide',status=400,kind='message',target=items['message']['target'],remove=True)
        for kind,remove in (('message',False),('comment',True),('note',True)):
            call(teacher,'decide',kind=kind,target=items[kind]['target'],remove=remove)
        self.assertEqual(call(teacher,'reports')['items'],[])
        self.assertEqual(call(a,'comments',one)['comments'],[])
        self.assertNotIn(note,[r['id'] for r in call(a,'feed',path='/api/shared-notes',kind='vocab')['items']])
        with self.studio.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM community_reports WHERE excerpt<>''").fetchone()[0],0)
            c.execute('DELETE FROM studio_items WHERE id=?',(note,));c.execute('DELETE FROM shared_notes')
            for table in ('friend_messages','member_follows','friend_pairs','community_reports'):c.execute('DELETE FROM '+table)

    def test_greenhouse_comments_and_follow_notices(self):
        a,b,guest=self.member(),self.member('student_b'),self.studio.app.test_client()
        def call(client,action,code='',status=200,**extra):
            response=self.post(client,'/api/friends',dict(action=action,code=code,**extra))
            self.assertEqual(response.status_code,status,response.data)
            return response.json
        def notices(client):
            return {r['target']:r for r in client.get('/api/studio/notification-center').json['items']
                    if r['target'] in ('followers','neighbor_message','greenhouse')}
        one,two=call(a,'list')['code'],call(b,'list')['code']
        with self.studio.db() as c:
            for table in ('friend_messages','member_follows','friend_pairs','garden_comments','garden_water'):c.execute('DELETE FROM '+table)
        call(a,'scope',audience='public')
        self.assertEqual(notices(a),{})
        # A request waits in the panel until it is answered.
        call(b,'request',one)
        self.assertEqual((notices(a)['followers']['title'],call(a,'count')['count']),('새 팔로워',0))
        call(b,'unfollow',one);self.assertEqual(notices(a),{})
        call(a,'account',private=True);call(b,'request',one)
        waiting=notices(a)['followers']
        self.assertEqual((waiting['title'],waiting['read'],call(a,'count')['count']),('새 팔로우 요청',False,1))
        self.assertEqual(notices(b),{})
        call(a,'accept',two)
        call(a,'account',private=False);call(a,'scope',audience='public')
        self.assertEqual(notices(a),{})
        # One notice per conversation, gone once it is read.
        call(b,'send',one,text='Hello');call(b,'send',one,text='Again')
        self.assertEqual(notices(a)['neighbor_message']['note_id'],two)
        self.assertNotIn('Again',str(notices(a)))
        call(a,'chat',two)
        self.assertEqual(notices(a),{})
        # Comments follow the audience of the garden.
        call(guest,'comments',one,403);call(guest,'comment',one,403,text='Hi')
        self.assertNotIn('comments',call(guest,'visit',one))
        for bad in ('','   ','x'*501,None,3):call(b,'comment',one,400,text=bad)
        first=call(b,'comment',one,text=' Lovely tree! ')['comments'][0]
        self.assertEqual((first['text'],first['mine'],first['can_delete']),('Lovely tree!',True,True))
        self.assertEqual(call(a,'visit',one)['comments'],1)
        self.assertEqual(notices(a)['greenhouse']['note_id'],one)
        call(a,'comment',one,text='Thank you')
        self.assertEqual(notices(b)['greenhouse']['title'],'정원 댓글에 답글')
        thanks=call(b,'comments',one)['comments'][1]
        self.assertFalse(thanks['can_delete'])
        call(b,'uncomment',one,404,id=thanks['id'])
        # A garden closed to this member closes its comments and its notices too.
        call(a,'scope',audience='private')
        call(b,'comments',one,403);call(b,'comment',one,403,text='Hi')
        self.assertEqual(notices(b),{})
        call(a,'scope',audience='public')
        # A block hides both sides' comments, also in the owner's own view.
        call(a,'block',two)
        call(b,'comments',one,404)
        self.assertEqual([r['text'] for r in call(a,'comments',one)['comments']],['Thank you'])
        call(a,'unblock',two)
        # The teacher can remove one but not write as a member. The owner can remove any.
        teacher=self.teacher()
        call(teacher,'comment',one,403,text='Hi')
        self.assertEqual(len(call(teacher,'uncomment',one,id=thanks['id'])['comments']),1)
        self.assertEqual(call(a,'uncomment',one,id=first['id'])['comments'],[])
        call(b,'comment',one,text='Bye')
        with self.studio.db() as c:
            # Leaving the studio takes a member's comments along. The fixture member stays for the other tests.
            c.execute('SAVEPOINT leaving')
            c.execute("DELETE FROM students WHERE id='student_b'")
            self.assertEqual(c.execute('SELECT COUNT(*) FROM garden_comments').fetchone()[0],0)
            c.execute('ROLLBACK TO leaving')

    def test_visitors_see_the_greenhouse_as_the_owner_arranged_and_decorated_it(self):
        from studio_garden_care import greenhouse, water_schema
        import json
        import sqlite3
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        water_schema(c)
        def seen(count,saved=None):
            c.execute('DELETE FROM garden_layouts')
            if saved:c.execute("INSERT INTO garden_layouts VALUES('a','phone',?)",(json.dumps(saved),))
            view=greenhouse(c,'a',dict(master_count=count),list(range(30)))
            return view['growing_place'],{pot['place']:pot['slot'] for pot in view['pots']}
        self.assertEqual(seen(0),(0,{}))
        self.assertEqual(seen(2),(0,{1:0,2:1}))
        # Only the pots on view are sent, not how many plants there are.
        self.assertEqual(seen(9),(0,{1:8,2:5,3:6,4:7}))
        growing,pots=seen(3,[1,-1,None,0,None])
        self.assertEqual((growing,pots[0],pots[3],sorted(pots.values())),(1,1,0,[0,1,2]))
        path='/api/studio/garden';client=self.member()
        def clean():
            with self.studio.db() as db:db.execute('DELETE FROM garden_looks')
        self.addCleanup(clean)
        self.assertEqual(client.get(path).json['look'],{})
        self.assertEqual(self.post(client,path,{'look':{'sky':'sunset-5'}}).json['look'],{'sky':'sunset-5'})
        for bad in ({},[],{'sky':'gold'},{'sky':['day-1']},{'wall':'pink'},{'sky':'../x'},{'pot':'gold'},{'pot':'soft'}):
            self.assertEqual(self.post(client,path,{'look':bad}).status_code,400,bad)
        self.assertEqual(self.member('student_b').get(path).json['look'],{})
        code=self.post(client,'/api/friends',dict(action='scope',audience='public')).json['code']
        seen=self.post(self.studio.app.test_client(),'/api/friends',dict(action='visit',code=code)).json
        self.assertEqual(seen['look'],{'sky':'sunset-5'})
        # A pot is one more part of the same choice; it never replaces the background.
        self.assertEqual(self.post(client,path,{'look':{'pot':'leaves'}}).json['look'],{'sky':'sunset-5','pot':'leaves'})
        # Material updates preserve the existing sky, pot and earlier choices.
        expected={'sky':'sunset-5','pot':'leaves'}
        for part,choice in [('bench','oak-plank'),('shelf','oak'),('lamp','green')]:
            expected[part]=choice
            self.assertEqual(self.post(client,path,{'look':{part:choice}}).json['look'],expected)
        for bad in ({'bench':'gold'},{'bench':['stone']},{'lamp':'../x'},{'shelf':'invalid'},{'frame':'none'}):
            self.assertEqual(self.post(client,path,{'look':bad}).status_code,400,bad)
        seen=self.post(self.studio.app.test_client(),'/api/friends',dict(action='visit',code=code)).json
        self.assertEqual(seen['look'],expected)
        self.assertEqual(self.member('student_b').get(path).json['look'],{})
        self.post(client,'/api/friends',dict(action='scope',audience='friends'))

    def test_garden_feed_follows_each_audience_choice(self):
        with self.studio.db() as c:
            for key in ('student_c','student_d'):
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES(?,?,?,?,?,?,1)',(key,key,key+'@example.invalid','','x',1))
            c.execute('UPDATE students SET verified=1')
            c.execute('DELETE FROM friend_profiles')
            # Diaries saved by other tests water their writers' plants.
            c.execute('DELETE FROM learning_garden')
        def clean():
            with self.studio.db() as c:
                c.execute("DELETE FROM students WHERE id IN ('student_c','student_d') OR id LIKE 'feed\\_%' ESCAPE '\\'")
                c.execute("DELETE FROM learning_garden WHERE owner LIKE 'feed\\_%' ESCAPE '\\'")
                c.execute("DELETE FROM friend_pairs");c.execute("DELETE FROM member_follows")
                c.execute("DELETE FROM friend_profiles")
        self.addCleanup(clean)
        clients={key:self.member(key) for key in ('student_a','student_b','student_c','student_d')}
        guest=self.studio.app.test_client()
        def call(client,action,status=200,**extra):
            response=self.post(client,'/api/friends',dict(action=action,**extra))
            self.assertEqual(response.status_code,status,response.data)
            return response.json
        def codes(client,seed=7):
            found,after=[],''
            while True:
                page=call(client,'feed',seed=seed,after=after)
                found+=[item['code'] for item in page['items']];after=page['after']
                if not page['more']:return found
        code={key:call(client,'list')['code'] for key,client in clients.items()}
        a,b=clients['student_a'],clients['student_b']
        # Everyone starts open. Closing a garden takes it out of the feed at once.
        self.assertEqual(set(codes(guest)),set(code.values()))
        for client in clients.values():call(client,'scope',audience='friends')
        # A member's own garden always leads what that member sees; nobody else's 팔로워만 garden shows.
        self.assertEqual((codes(guest),codes(a)),([],[code['student_a']]))
        call(clients['student_b'],'scope',audience='public')
        call(clients['student_c'],'scope',audience='members')
        self.assertEqual(codes(guest),[code['student_b']])
        self.assertEqual(codes(a)[0],code['student_a'])
        self.assertEqual(set(codes(a)),{code['student_a'],code['student_b'],code['student_c']})
        call(a,'scope',audience='private');self.assertNotIn(code['student_a'],codes(a));call(a,'scope',audience='friends')
        teacher=self.teacher()
        self.assertEqual(codes(teacher),[code['student_b']])
        guest_item=call(guest,'feed',seed=1)['items'][0]
        teacher_item=call(teacher,'feed',seed=1)['items'][0]
        member_item=next(g for g in call(a,'feed',seed=1)['items'] if g['code']==code['student_b'])
        self.assertIsNone(guest_item['name'])
        self.assertTrue(teacher_item['name'])
        self.assertEqual(teacher_item['name'],member_item['name'])
        self.assertFalse(teacher_item['can_water'])
        self.assertTrue(member_item['can_water'])
        self.assertEqual(call(teacher,'visit',code=code['student_b'])['name'],teacher_item['name'])
        self.assertIsNone(call(guest,'visit',code=code['student_b'])['name'])
        call(teacher,'visit',status=403,code=code['student_c'])
        call(guest,'visit',status=403,code=code['student_c'])
        # 팔로워만 needs an accepted request.
        call(clients['student_d'],'account',private=True)
        call(a,'request',code=code['student_d'])
        self.assertNotIn(code['student_d'],codes(a))
        call(clients['student_d'],'accept',code=code['student_a'])
        self.assertIn(code['student_d'],codes(a))
        self.assertNotIn(code['student_d'],codes(b))
        item=call(guest,'feed',seed=1)['items'][0]
        self.assertEqual(set(item),{'code','state','seed','name','phase','new_seed','variety_offset','wilt','drops','mine','watered','can_water','growing_place','pots','look'})
        self.assertFalse(item['can_water'])
        # A block hides the garden from both sides.
        call(a,'block',code=code['student_b'])
        self.assertNotIn(code['student_b'],codes(a))
        call(a,'scope',audience='public')
        self.assertNotIn(code['student_a'],codes(b))
        call(b,'scope',audience='private')
        self.assertNotIn(code['student_b'],codes(guest))
        for bad in (dict(),dict(seed=-1),dict(seed=True),dict(seed=1,after='x'),dict(seed=1,after=3)):
            call(guest,'feed',status=400,**bad)
        # Pages never repeat or skip a garden, and bare gardens come last.
        with self.studio.db() as c:
            for i in range(30):
                key=f'feed_{i}'
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES(?,?,?,?,?,?,1)',(key,key,key+'@example.invalid','','x',1))
                c.execute("INSERT INTO friend_profiles(owner,code,audience) VALUES(?,?,'public')",(key,format(i+1,'016x')))
                if i<15:c.execute('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',(key,'2026-12-20','read','a'*64,1))
        found=codes(guest)
        self.assertEqual((len(found),len(set(found))),(31,31))
        self.assertEqual(set(found[:15]),{format(i+1,'016x') for i in range(15)})
        self.assertEqual(found,codes(guest))
        self.assertNotEqual(found,codes(guest,seed=8))

    def test_garden_water_messages_require_admin_and_current_text(self):
        path = '/api/admin/garden/water-messages'
        admin, member = self.teacher(), self.member()
        guest, review, mixed = self.studio.app.test_client(), self.teacher(), self.teacher()
        with review.session_transaction() as session:
            session['review_scope'] = True
        with mixed.session_transaction() as session:
            session['student_id'] = 'student_a'
        phrase = dict(en='One leaf at a time.', ko='잎사귀 하나씩.')
        added = dict(action='add', **phrase)
        for client in (member, guest, review, mixed):
            self.assertEqual(client.get(path).status_code, 403)
            self.assertEqual(self.post(client, path, added).status_code, 403)
        self.assertEqual(admin.post(path, json=added).status_code, 403)
        self.assertEqual(self.post(admin, path, []).status_code, 400)
        for bad in ({'action':'wrong'}, {'en':None}, {'ko':[]}, {'ko':'  '}, {'en':'🌿'},
                    {'ko':'English'}, {'en':'<i>Hi</i>'}, {'en':'a'*161}, {'ko':'잎'*161}):
            self.assertEqual(self.post(admin, path, {**added, **bad}).status_code, 400)
        default = dict(added, en='  WHERE water   flows, learning grows. ')
        self.assertEqual(self.post(admin, path, default).status_code, 409)
        initial = admin.get(path).json['items']
        self.assertEqual(len(initial), 17)
        try:
            response = self.post(admin, path, dict(added, en=' One   leaf at a time. '))
            self.assertEqual(response.status_code, 200)
            self.assertIn('no-store', response.headers['Cache-Control'])
            *defaults, item = response.json['items']
            self.assertEqual(defaults, initial)
            ident = item['id']
            self.assertEqual(item, dict(phrase, id=ident, enabled=True, frequency=1))
            current = self.teacher().get(path)
            self.assertIn('no-store', current.headers['Cache-Control'])
            self.assertEqual(current.json['items'], [*initial, item])
            self.assertEqual(self.post(admin, path, dict(added, en=phrase['en'].upper())).status_code, 409)
            with patch('studio_garden_messages.MESSAGE_LIMIT', 1):
                self.assertEqual(self.post(admin, path, dict(added, en='A different leaf.')).status_code, 409)
            edit = dict(action='update', id=ident, previous=phrase, **phrase)
            self.assertEqual(self.post(admin, path, dict(edit, en=default['en'])).status_code, 409)
            changed = dict(edit, ko='잎사귀를 하나씩.')
            result = self.post(admin, path, changed)
            self.assertEqual(result.json['items'], [*initial, dict(item, ko=changed['ko'])])
            remove = dict(action='delete', id=ident, previous=phrase)
            for stale in (edit, remove, dict(remove, previous=None)):
                self.assertEqual(self.post(admin, path, stale).status_code, 409)
            remove['previous'] = dict(phrase, ko=changed['ko'])
            self.assertEqual(self.post(member, path, remove).status_code, 403)
            self.assertEqual(self.post(admin, path, remove).json['items'], initial)
            self.assertEqual(self.post(admin, path, edit).status_code, 404)
        finally:
            with self.studio.db() as c:
                c.execute('DELETE FROM garden_water_messages WHERE en=?', (phrase['en'],))

    def test_garden_water_messages_and_owner_only_seed_steps(self):
        owner = 'water-message-fixture'
        student, visitor = self.member(owner), self.member('student_b')
        admin, guest = self.teacher(), self.studio.app.test_client()
        path = '/api/admin/garden/water-messages'
        phrase = dict(en='A seed needs time.', ko='씨앗에는 시간이 필요해요.')
        with self.studio.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      (owner, owner, owner+'@example.invalid', '', 'unused', time.time(), 1, self.studio.POLICY_VERSION))
        try:
            *defaults, item = self.post(admin, path, dict(action='add', **phrase)).json['items']
            for default in defaults:
                self.post(admin, path, dict(action='enable', id=default['id'], enabled=False))
            code = self.post(student, '/api/friends', dict(action='scope', audience='public')).json['code']
            def visit(client, action='visit'):
                return self.post(client, '/api/friends', dict(action=action, code=code)).json
            for n in range(5):
                if n:
                    with self.studio.db() as c:
                        c.execute('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                                  (owner, '2025-01-01', 'read', format(n,'064x'), time.time()))
                self.assertEqual(visit(student)['phase'], n)
                for other in (guest, visitor):
                    public = visit(other)
                    self.assertEqual(public['phase'], 0)
                    self.assertNotIn('water_message', public)
                    self.assertNotIn('growth_points', public)
            own = visit(student, 'water')
            self.assertEqual(own['phase'], 4)
            self.assertEqual(own['water_message'], [phrase['en'], phrase['ko']])
            self.assertNotIn('water_message', visit(student, 'water'))
            updated = dict(phrase, en='A seed takes time.')
            self.assertEqual(self.post(admin, path, dict(action='update', id=item['id'], previous=phrase, **updated)).status_code, 200)
            received = visit(visitor, 'water')
            self.assertEqual(received['phase'], 0)
            self.assertEqual(received['water_message'], [updated['en'], updated['ko']])
            self.assertEqual(student.get('/api/studio/garden').json['growth_points'], 4)
        finally:
            with self.studio.db() as c:
                c.execute('DELETE FROM garden_water_messages WHERE ko=?', (phrase['ko'],))
                c.execute('UPDATE garden_water_messages SET enabled=1')
                c.execute("DELETE FROM garden_water_turns WHERE visitor='student_b'")
                c.execute('DELETE FROM learning_garden WHERE owner=?', (owner,))
                c.execute('DELETE FROM students WHERE id=?', (owner,))
                self.assertIsNone(c.execute('SELECT 1 FROM garden_water_turns WHERE visitor=?', (owner,)).fetchone())

    def garden_message_db(self):
        import sqlite3
        c = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(c.close)
        c.row_factory = sqlite3.Row
        c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
        return c

    def test_garden_water_message_migration_keeps_saved_text_and_deletions(self):
        from studio_garden_messages import manage_water_messages, message_order, message_schema, water_messages
        c = self.garden_message_db()
        # The table exactly as PR #498 created it, with two saved messages.
        c.execute('''CREATE TABLE garden_water_messages(
            id TEXT PRIMARY KEY NOT NULL, en TEXT NOT NULL, ko TEXT NOT NULL, en_key TEXT NOT NULL UNIQUE)''')
        saved = [('a'*32, 'First leaf.', '첫 잎.'), ('b'*32, 'Second leaf.', '둘째 잎.')]
        c.executemany('INSERT INTO garden_water_messages VALUES(?,?,?,lower(?))', [(*row, row[1]) for row in saved])
        message_schema(c)
        items = water_messages(c)
        self.assertEqual(len(items), 19)
        self.assertEqual([tuple(item[k] for k in ('id','en','ko')) for item in items[17:]], saved)
        self.assertTrue(all(item['enabled'] and item['frequency'] == 1 for item in items))
        self.assertEqual(message_order(c), 'random')
        default = items[0]
        manage_water_messages(c, dict(action='delete', id=default['id'], previous=default))
        manage_water_messages(c, dict(action='order', order='sequence'))
        message_schema(c)
        self.assertEqual(water_messages(c), items[1:])
        self.assertEqual(message_order(c), 'sequence')

    def test_garden_water_messages_finish_a_round_before_repeating(self):
        from collections import Counter
        from studio_garden_messages import manage_water_messages, message_schema, next_water_message, water_messages
        c = self.garden_message_db()
        message_schema(c)
        items = water_messages(c)
        texts = {item['en'] for item in items}
        draw = lambda who='member': next_water_message(c, who)[0]
        previous = None
        for _ in range(30):
            chosen = [draw() for _ in items]
            self.assertEqual(set(chosen), texts)
            self.assertNotEqual(chosen[0], previous)
            previous = chosen[-1]
        # Another visitor and the administrator's preview have separate turns.
        first = [draw() for _ in range(8)]
        for _ in range(5):
            draw('visitor')
            manage_water_messages(c, dict(action='preview'))
        self.assertEqual(set(first + [draw() for _ in range(9)]), texts)
        # Turning a shown message off and on again must not repeat it early.
        shown = draw()
        ident = next(item['id'] for item in items if item['en'] == shown)
        manage_water_messages(c, dict(action='enable', id=ident, enabled=False))
        draw()
        manage_water_messages(c, dict(action='enable', id=ident, enabled=True))
        manage_water_messages(c, dict(action='add', en='A new leaf.', ko='새 잎.'))
        rest = [draw() for _ in range(16)]
        self.assertEqual(len(set(rest)), 16)
        self.assertNotIn(shown, rest)
        self.assertIn('A new leaf.', rest)
        # Frequent messages return only after every message has appeared once.
        items = water_messages(c)
        for item, frequency in zip(items, (2, 3)):
            manage_water_messages(c, dict(action='frequency', id=item['id'], frequency=frequency))
        c.execute('DELETE FROM garden_water_turns')
        for _ in range(30):
            chosen = [draw() for _ in range(18)]
            self.assertEqual(len(set(chosen)), 18)
            chosen += [draw() for _ in range(2)]
            counts = Counter(chosen)
            self.assertLessEqual(counts[items[0]['en']], 2)
            self.assertLessEqual(counts[items[1]['en']], 3)
            c.execute('DELETE FROM garden_water_turns')
        long = [draw() for _ in range(2100)]
        self.assertTrue(all(a != b for a, b in zip(long, long[1:])))
        counts = Counter(long)
        ordinary = counts[items[5]['en']]
        self.assertAlmostEqual(counts[items[0]['en']] / ordinary, 2, delta=.2)
        self.assertAlmostEqual(counts[items[1]['en']] / ordinary, 3, delta=.2)

    def test_garden_water_message_order_visibility_and_limits(self):
        from studio_garden_messages import manage_water_messages, message_schema, next_water_message, water_messages
        from studio_items import StudioActionError
        c = self.garden_message_db()
        message_schema(c)
        ids = lambda: [item['id'] for item in water_messages(c)]
        first, second, third, *others = ids()
        change = lambda action, **data: manage_water_messages(c, dict(action=action, **data))
        change('order', order='sequence')
        change('move', id=third, direction='up')
        change('move', id=first, direction='up')
        change('move', id=others[-1], direction='down')
        self.assertEqual(ids(), [first, third, second, *others])
        expected = [[item['en'], item['ko']] for item in water_messages(c)]
        self.assertEqual([next_water_message(c, 'member') for _ in range(34)], expected * 2)
        for bad in (dict(action='order', order='wrong'), dict(action='move', id=first, direction='left'),
                    dict(action='enable', id=first, enabled=1), dict(action='frequency', id=first, frequency=4),
                    dict(action='frequency', id=first, frequency=True), dict(action=['add']),
                    dict(action='enable', id='x', enabled=True)):
            with self.assertRaises(StudioActionError) as caught:
                manage_water_messages(c, bad)
            self.assertEqual(caught.exception.status, 400)
        for ident in [first, third, *others]:
            change('enable', id=ident, enabled=False)
        only = next(item for item in water_messages(c) if item['enabled'])
        for bad in (dict(action='enable', id=second, enabled=False), dict(action='delete', id=second, previous=only)):
            with self.assertRaises(StudioActionError) as caught:
                manage_water_messages(c, bad)
            self.assertEqual(caught.exception.status, 409)
        # One enabled message is the only case in which neighbours may match.
        self.assertEqual([next_water_message(c, 'member') for _ in range(3)], [[only['en'], only['ko']]] * 3)

    def test_friend_profiles_keep_tokens_and_ignore_retired_garden_names(self):
        import sqlite3
        from studio_friends import schema
        from studio_friend_directory import profile
        with sqlite3.connect(':memory:') as db:
            db.row_factory=sqlite3.Row
            db.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
            db.execute("CREATE TABLE friend_profiles(owner TEXT PRIMARY KEY,code TEXT UNIQUE NOT NULL,audience TEXT NOT NULL DEFAULT 'friends',garden_name TEXT,garden_name_key TEXT)")
            db.execute('CREATE UNIQUE INDEX friend_garden_name ON friend_profiles(garden_name_key)')
            db.execute("INSERT INTO friend_profiles VALUES('one',?,'public','JK-Garden','jk-garden')",('a'*16,))
            schema(db);schema(db)
            kept=profile(db,'one')
            self.assertEqual((kept['code'],kept['audience'],kept['discoverable'],kept['garden_name']),('a'*16,'public',0,'JK-Garden'))
            for owner in ('two','three'):
                made=profile(db,owner)
                self.assertEqual((made['audience'],made['garden_name'],profile(db,owner)['code']),('public',None,made['code']))

    def test_friend_discovery_requires_consent_and_never_exposes_private_profile(self):
        keys = ('discovery-a', 'discovery-b', 'discovery-c')
        a,b,c = (self.member(key) for key in keys)
        with self.studio.db() as db:
            for key, first, last in zip(keys, ('Zelda','Maybelle','Maybelle'), ('Green','Brown','Stone')):
                db.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,
                    policy_version,english_first_name,english_last_name,birth_date)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (key,'Private Korean name',key+'@example.invalid','01012345678','unused',
                     time.time(),1,self.studio.POLICY_VERSION,first,last,'1990-01-01'))
        def call(client, action, status=200, **data):
            r=self.post(client,'/api/friends',dict(action=action,**data))
            self.assertEqual(r.status_code,status,r.data)
            return r
        try:
            own,other,third=(call(x,'list').json for x in (a,b,c))
            self.assertNotIn('garden_name',own)
            self.assertNotIn('garden_name',a.get('/api/studio/garden').json)
            self.assertFalse(other['discoverable'])
            def results(query):
                response=call(a,'search',query=query)
                self.assertIn('no-store',response.headers['Cache-Control'])
                return response.json['people']
            self.assertEqual(results('Maybelle'),[])
            call(b,'discoverability',status=400,enabled='true')
            call(b,'discoverability',enabled=True)
            match=results('  mAybelle ')
            self.assertEqual(len(match),1)
            self.assertEqual(set(match[0]),{'name','code','state','follower','visit','message'})
            # The same name shared journals show. Only the initial of a family name tells two apart.
            self.assertEqual((match[0]['name'],match[0]['code']),('Maybelle B',other['code']))
            call(c,'discoverability',enabled=True)
            self.assertEqual({p['name'] for p in results('Maybelle')},{'Maybelle B','Maybelle S'})
            self.assertEqual([p['code'] for p in results('maybelle s')],[third['code']])
            # With a nickname, the English name no longer finds this member. The nickname does, however it is spaced.
            with patch('studio_request_context.throttled', return_value=False):
                self.assertEqual(self.post(b,'/api/student/nickname',dict(nickname='Book Worm')).status_code,200)
                self.assertEqual({p['name'] for p in results('Maybelle')},{'Maybelle S'})
                self.assertEqual(results('Maybelle B'),[])
                for query in ('book worm','BookWorm','book-worm'):
                    self.assertEqual([(p['name'],p['code']) for p in results(query)],[('book_worm',other['code'])])
                self.assertEqual(self.post(b,'/api/student/nickname',dict(nickname='')).status_code,200)
            for private in ('Private Korean name','1990-01-01','01012345678','Maybelle Brown','Brown','May',other['code']):
                self.assertEqual(results(private),[])
            call(a,'discoverability',enabled=True)
            self.assertEqual(results('Zelda'),[])
            self.assertEqual(call(b,'count').json,{'count':0,'messages':0})
            call(b,'account',private=True)
            call(a,'request',code=other['code'])
            self.assertEqual((call(a,'count').json['count'],call(b,'count').json['count'],call(c,'count').json['count']),(0,1,0))
            self.assertEqual(results('Maybelle B')[0]['state'],'requested')
            call(b,'accept',code=own['code'])
            self.assertEqual(call(b,'count').json['count'],0)
            self.assertEqual(results('Maybelle B')[0]['state'],'following')
            call(b,'account',private=False)
            self.assertEqual(call(a,'list').json['people'][0]['name'],'Maybelle B')
            call(a,'send',code=other['code'],text='Still friends')
            self.assertEqual((call(a,'count').json['count'],call(b,'count').json['count']),(0,1))
            call(self.studio.app.test_client(),'count',status=403)
            self.assertEqual(call(b,'chat',code=own['code']).json['items'][0]['text'],'Still friends')
            # Public gardens disclose a chosen nickname only, not an English or registered name.
            call(b,'scope',audience='public')
            guest=self.studio.app.test_client()
            self.assertIsNone(call(guest,'visit',code=other['code']).json['name'])
            self.assertEqual([i['name'] for i in call(guest,'feed',seed=1).json['items'] if i['code']==other['code']],[None])
            self.assertEqual(call(a,'visit',code=other['code']).json['name'],'Maybelle B')
            with patch('studio_request_context.throttled', return_value=False):
                self.assertEqual(self.post(b,'/api/student/nickname',dict(nickname='Book Worm')).status_code,200)
                public_visit=call(guest,'visit',code=other['code']).json
                self.assertEqual(public_visit['name'],'book_worm')
                self.assertFalse(public_visit['can_water'])
                self.assertNotIn('journal',public_visit)
                self.assertNotIn('comments',public_visit)
                self.assertEqual([i['name'] for i in call(guest,'feed',seed=1).json['items'] if i['code']==other['code']],['book_worm'])
                call(b,'scope',audience='members')
                call(guest,'visit',status=403,code=other['code'])
                self.assertNotIn(other['code'],[i['code'] for i in call(guest,'feed',seed=1).json['items']])
                call(b,'scope',audience='public')
                self.assertEqual(self.post(b,'/api/student/nickname',dict(nickname='')).status_code,200)
                self.assertIsNone(call(guest,'visit',code=other['code']).json['name'])
            call(b,'block',code=own['code'])
            self.assertEqual(results('Maybelle B'),[])
            self.assertEqual(call(b,'search',query='Zelda').json['people'],[])
            call(b,'unblock',code=own['code'])
            call(b,'discoverability',enabled=False)
            self.assertEqual(results('Maybelle B'),[])
            for client in (self.studio.app.test_client(),self.teacher()):
                call(client,'search',status=403,query='Maybelle')
                call(client,'discoverability',status=403,enabled=True)
            for query in ('','a','x'*65,None,123):
                call(a,'search',status=400,query=query)
            call(a,'rename',status=400,name='My own garden')
        finally:
            with self.studio.db() as db:
                db.executemany('DELETE FROM students WHERE id=?',[(key,) for key in keys])

    def test_writer_hears_about_likes_and_comments_on_a_shared_journal(self):
        import studio_diary_notices as notices
        from studio_diary_social import post_key
        me,friend,day='student_a','student_b',self.studio.now().date().isoformat()
        at=self.studio.now().isoformat()
        def rows(who=me):
            with self.studio.db() as c: return [(r['title'],r['target'],r['note_id'],r['detail']) for r in notices.notice_rows(c,who,set())]
        try:
            with self.studio.db() as c:
                c.execute('INSERT INTO diary_post_likes VALUES(?,?,?)',(me,day,me))
                c.execute('INSERT INTO diary_comments VALUES(?,?,?,?,?,?)',('own',me,day,me,'Mine',at))
            self.assertEqual(rows(),[])
            with self.studio.db() as c:
                c.execute('INSERT INTO diary_post_likes VALUES(?,?,?)',(me,day,friend))
                c.execute('INSERT INTO diary_comments VALUES(?,?,?,?,?,?)',('theirs',me,day,friend,'Lovely day',at))
            post=post_key(me,day)
            self.assertEqual([r[:3] for r in rows()],[('내 일기를 좋아해요','journal_post',post),('내 일기에 새 댓글','journal_comment',post)])
            self.assertIn('Lovely day',rows()[1][3])
            # An answer on a journal I can no longer open stays silent.
            with self.studio.db() as c: c.execute('INSERT INTO diary_comment_replies VALUES(?,?)',('own','theirs'))
            self.assertEqual(rows(friend),[])
            # Taking a like back, or a block, removes its news.
            with self.studio.db() as c: c.execute('DELETE FROM diary_post_likes WHERE owner=?',(friend,))
            self.assertEqual([r[1] for r in rows()],['journal_comment'])
            with self.studio.db() as c: c.execute("INSERT INTO friend_pairs(a,b,sender,state,thread,changed) VALUES(?,?,?,'blocked','t-notice',0)",(me,friend,me))
            self.assertEqual(rows(),[])
        finally:
            with self.studio.db() as c:
                c.execute("DELETE FROM friend_pairs WHERE thread='t-notice'");c.execute('DELETE FROM diary_comments WHERE post_owner=?',(me,));c.execute('DELETE FROM diary_post_likes WHERE post_owner=?',(me,))

    def test_nickname_is_found_by_default_and_opens_nothing_else(self):
        keys=('nick-a','nick-b','nick-c');a,b,_=(self.member(k) for k in keys)
        def call(client,action,status=200,**data):
            r=self.post(client,'/api/friends',dict(action=action,**data));self.assertEqual(r.status_code,status,r.data);return r.json
        with self.studio.db() as db:
            for key,nick in zip(keys,('nick_a','quiet_reader',None)):
                db.execute('''INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,nickname,nickname_key,english_first_name,english_last_name)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',(key,'Private',key+'@example.invalid','','unused',time.time(),1,self.studio.POLICY_VERSION,
                    nick,nick and nick.replace('_',''),'Rosalind','Hill'))
        try:
            # Someone who never opened the community is found too, without opening their Greenhouse or messages.
            found=call(a,'search',query='quiet_reader')['people']
            self.assertEqual([(p['name'],p['visit'],p['message']) for p in found],[('quiet_reader',False,False)])
            self.assertEqual(call(a,'search',query='quiet')['people'],[])
            # Members without a nickname stay hidden until they allow it.
            self.assertEqual(call(a,'search',query='Rosalind')['people'],[])
            self.assertTrue(call(b,'list')['discoverable'])
            call(b,'discoverability',enabled=False)
            self.assertFalse(call(b,'list')['discoverable'])
            self.assertEqual(call(a,'search',query='quiet_reader')['people'],[])
        finally:
            with self.studio.db() as db: db.executemany('DELETE FROM students WHERE id=?',[(k,) for k in keys])

    def test_garden_projection_shared_and_public_visit_read_only(self):
        from studio_garden_progress import garden_progress
        from studio_garden_care import appearance
        from studio_student_preview_data import selected_snapshot
        from studio_request_context import now
        owner = 'shared_garden_fixture'
        day = now().date().isoformat()
        studio = self.studio
        try:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (owner,owner,owner+'@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                studio.studio_save(c,'teacher_level_history',owner,{'level':'C2'})
                c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                              [(owner,'2025-01-%02d'%(i//12+1),'read',format(i,'064x'),time.time()) for i in range(105)])
                expected = garden_progress(c, owner, day)
                self.assertEqual(selected_snapshot(c,owner)['garden'], expected)
                self.assertEqual((expected['master_count'],expected['growth_points']), (1,5))
                self.assertIsNone(c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?',(owner,)).fetchone())
            member = self.member(owner)
            teacher_garden = self.teacher().get('/api/admin/student-learning?view=garden&owner='+owner).json['garden']
            self.assertEqual(teacher_garden,{k:v for k,v in expected.items() if k not in ('today','limit','gifts','next_gift')})
            profile = self.post(member,'/api/friends',{'action':'scope','audience':'public'}).json
            guest = self.studio.app.test_client()
            rendered = self.post(guest,'/api/friends',{'action':'visit','code':profile['code']})
            self.assertEqual(rendered.status_code,200)
            self.assertIn('no-store',rendered.headers['Cache-Control'])
            public = appearance(expected, expected['variety_order'])
            self.assertEqual({key:rendered.json[key] for key in public},public)
            for key in ('level','growth_points','counts','points','master_count','locked_level','variety_order'):
                self.assertNotIn(key,rendered.json)
            with studio.db() as c:
                self.assertIsNone(c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?',(owner,)).fetchone())
            owner_response = member.get('/api/studio/garden').json
            self.assertEqual({k:owner_response[k] for k in expected},expected)
            with studio.db() as c:
                self.assertEqual(c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?',(owner,)).fetchone()[0],1)
            self.assertEqual(guest.get('/api/studio/garden').status_code,403)
        finally:
            with studio.db() as c:
                for table in ('learning_garden','learning_garden_cycles','studio_items'):
                    c.execute('DELETE FROM '+table+' WHERE owner=?',(owner,))
                c.execute('DELETE FROM students WHERE id=?',(owner,))

    def test_garden_palette_preserves_current_and_collected_plants(self):
        import sqlite3
        from studio_garden_care import PALETTE_CHANGE, appearance, garden_order, water_schema
        with sqlite3.connect(':memory:') as c:
            c.execute('CREATE TABLE learning_garden(owner,created)')
            water_schema(c)
            c.executemany("INSERT INTO learning_garden VALUES('old',?)",
                          [(None,)] * 12 + [(PALETTE_CHANGE-1,)] * 1540)
            prior = garden_order(c,'old')
            self.assertEqual(prior[:16], list(range(16)))
            self.assertEqual(prior[16],19)
            self.assertEqual(sorted(prior),list(range(30)))
            self.assertEqual(garden_order(c,'new')[:3],[0,19,1])
            c.executemany("INSERT INTO learning_garden VALUES('old',?)",[(PALETTE_CHANGE,)]*120)
            self.assertEqual(garden_order(c,'old'), prior)
            for cycle in range(61):
                public=appearance(dict(master_count=cycle,growth_points=87),prior)
                self.assertEqual(public['variety_offset'],prior[cycle%30])
                self.assertEqual(set(public),{'variety_offset','new_seed','phase'})

    def test_garden_seed_choices_never_repeat_until_every_species_is_grown(self):
        from studio_garden_care import planted_order, seed_choice
        base, chosen = list(range(30)), {}
        for cycle in range(30):
            order = planted_order(base, chosen) if chosen else base
            self.assertIsNone(seed_choice(dict(master_count=cycle, growth_points=89), order, 'a', chosen))
            grown = [order[i % len(order)] for i in range(cycle + 1)]
            self.assertEqual(len(set(grown)), cycle + 1)
            offer = seed_choice(dict(master_count=cycle, growth_points=90), order, 'a', chosen)
            self.assertEqual(offer['cycle'], cycle + 1)
            self.assertEqual(len(set(offer['offers'])), min(3, 29 - cycle) or 3)
            if cycle < 29:
                self.assertFalse(set(offer['offers']) & set(grown))
            # Same three seeds after a refresh, and after changing the choice.
            pick = offer['offers'][-1]
            again = seed_choice(dict(master_count=cycle, growth_points=99), planted_order(base, {**chosen, cycle + 1: pick}), 'a', {cycle + 1: pick})
            self.assertEqual((again['offers'], again['chosen']), (offer['offers'], pick))
            if cycle % 3:                       # some students never choose
                chosen[cycle + 1] = pick
        # Points can jump past the watering stage; the new pot can still be chosen before it sprouts.
        self.assertEqual(seed_choice(dict(master_count=1, growth_points=2), base, 'b', {})['cycle'], 1)
        self.assertIsNone(seed_choice(dict(master_count=1, growth_points=2), base, 'b', {1: 4}))
        self.assertIsNone(seed_choice(dict(master_count=0, growth_points=2), base, 'b', {}))

    def test_garden_seed_choice_is_saved_for_the_signed_in_owner_only(self):
        owner, studio, path = 'seed_choice_fixture', self.studio, '/api/studio/garden'
        try:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (owner,owner,owner+'@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                studio.studio_save(c,'teacher_level_history',owner,{'level':'C2'})
                c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                              [(owner,'2025-01-%02d'%(i//12+1),'read',format(i,'064x'),time.time()) for i in range(92)])
            member = self.member(owner)
            seeds = member.get(path).json['seeds']
            self.assertEqual((seeds['cycle'], len(seeds['offers']), seeds['chosen']), (1, 3, None))
            wrong = next(i for i in range(30) if i not in seeds['offers'])
            for bad in ({'seed': wrong, 'cycle': 1}, {'seed': seeds['offers'][0], 'cycle': 2}, {'seed': '1', 'cycle': 1}, {'seed': None, 'cycle': 1}):
                self.assertEqual(self.post(member, path, bad).status_code, 409)
            for pick in seeds['offers'][:2]:
                saved = self.post(member, path, {'seed': pick, 'cycle': 1}).json
                self.assertEqual((saved['seeds']['chosen'], saved['variety_order'][1], saved['points']), (pick, pick, 92))
                self.assertEqual(saved['seeds']['offers'], seeds['offers'])
            with studio.db() as c:
                c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                              [(owner,'2025-02-01','read',format(i,'064x'),time.time()) for i in range(92, 101)])
            planted = member.get(path).json
            self.assertEqual((planted['master_count'], planted['variety_order'][1], planted['seeds']), (1, seeds['offers'][1], None))
            self.assertEqual(self.post(self.studio.app.test_client(), path, {'seed': 1, 'cycle': 1}).status_code, 403)
        finally:
            with studio.db() as c:
                for table in ('learning_garden','learning_garden_cycles','garden_seed_choices','studio_items'):
                    c.execute('DELETE FROM '+table+' WHERE owner=?',(owner,))
                c.execute('DELETE FROM students WHERE id=?',(owner,))

    def test_a_plant_takes_forty_learning_days_without_changing_old_gardens(self):
        import sqlite3
        import studio_garden_progress as progress
        c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
        c.execute('CREATE TABLE learning_garden(owner,day)')
        c.executemany('INSERT INTO learning_garden VALUES(?,?)',
                      [('a','2026-12-31')]*12+[('a','2027-01-01')]*12+[('a','2027-01-02')]*3)
        # Twelve earlier activities stay twelve steps; two learning days add 2.5 each.
        self.assertEqual(progress.growth_steps(c,'a'),17)
        self.assertEqual(progress.growth_steps(c,'nobody'),0)
        from datetime import date, timedelta
        from studio_learning_rules import garden_growth_state
        seen=[]
        for n in range(81):
            seen.append(garden_growth_state('A1',progress.growth_steps(c,'new')))
            c.execute('INSERT INTO learning_garden VALUES(?,?)',('new',(date(2027,1,1)+timedelta(n)).isoformat()))
        self.assertEqual([n for n in range(1,81) if seen[n]['master_count']>seen[n-1]['master_count']],[40,80])
        self.assertTrue(all(b['growth_points']>a['growth_points'] for a,b in zip(seen[:40],seen[1:40])))

    def test_level_picks_the_plant_and_never_swaps_one_already_growing(self):
        import sqlite3
        from studio_garden_care import (LEVEL_SPECIES, garden_order, garden_seeds, plant_seed, save_garden_layout,
                                        garden_layouts, settle_plant, species_index, water_schema)
        from studio_learning_rules import garden_growth_state
        groups=[group for _,group in LEVEL_SPECIES]
        self.assertEqual(sorted(i for group in groups for i in group),list(range(30)))
        self.assertEqual([len(group) for group in groups],[10,10,10])
        with sqlite3.connect(':memory:') as c:
            c.execute('CREATE TABLE learning_garden(owner,created)'); water_schema(c)
            def kind(owner,growth):
                order=garden_order(c,owner,growth); return species_index(owner,order[growth['master_count']%len(order)])
            for owner in ('ann','ben','kim-42','한글'):
                for level,group in (('unassessed',0),('A2',0),('B1',1),('C2',2)):
                    for total in (0,3,102,204):
                        self.assertIn(kind(owner,garden_growth_state(level,total)),groups[group])
                    self.assertTrue(all(species_index(owner,s) in groups[group]
                                        for s in garden_seeds(c,owner,garden_growth_state(level,95))['offers']))
            # The sprout settles its kind; an assessment afterwards changes only the next plant.
            before,after=garden_growth_state('A1',4),garden_growth_state('A1',5)
            planted=kind('ann',before); settle_plant(c,'ann',before,after)
            for level in ('A1','B2','C2'):
                self.assertEqual(kind('ann',garden_growth_state(level,40)),planted)
            nxt=garden_growth_state('B1',95); offer=garden_seeds(c,'ann',nxt)
            self.assertTrue(plant_seed(c,'ann',nxt,1,offer['offers'][0]))
            self.assertIn(kind('ann',garden_growth_state('C1',101)),groups[1])
            # A plant that was already growing before this rule keeps its original kind.
            self.assertEqual(garden_order(c,'old',garden_growth_state('A1',34)),garden_order(c,'old'))
            two=garden_growth_state('A1',230)
            good=[None,0,-1,1,None]
            self.assertTrue(save_garden_layout(c,'ann',two,{'view':'phone','places':good}))
            self.assertEqual(garden_layouts(c,'ann'),{'phone':good})
            self.assertEqual(garden_layouts(c,'ben'),{})
            for bad in (None,{},{'view':'phone','places':[0]*5},{'view':'phone','places':[-1,2,None,None,None]},
                        {'view':'wide','places':good},{'view':'x','places':good},{'view':[],'places':good},
                        {'view':'phone','places':[None,0,None,1,None]},{'view':'phone','places':[-1,True,None,None,None]},
                        {'view':'phone','places':[-1,'0',None,None,None]}):
                self.assertFalse(save_garden_layout(c,'ann',two,bad))

    def test_greenhouse_weather_is_shared_private_and_never_blocks(self):
        import studio_weather as weather
        def hour(time_,clouds,symbol): return {'time':time_,'data':{'instant':{'details':{'cloud_area_fraction':clouds}},'next_1_hours':{'summary':{'symbol_code':symbol}}}}
        noon=1798254000  # 2026-12-26T03:00:00Z
        sky=lambda clouds,symbol='':{'properties':{'timeseries':[hour('2026-12-26T01:00:00Z',5,'heavyrain'),hour('2026-12-26T03:00:00Z',clouds,symbol)]}}
        for expected,forecast,at in (('cloudy',sky(95.0),noon),('clear',sky(40.0),noon),('rain',sky(95.0,'lightrainshowers_day'),noon),
                                     ('cloudy',sky(99.0,'lightsnow'),noon),('clear',sky(95.0),noon+86400)):
            self.assertEqual(weather.describe(forecast,at),expected)
        self.assertEqual(self.studio.app.test_client().get('/api/studio/sky').status_code,403)
        with patch.dict(weather._state,weather='clear',until=0.0), patch.dict(os.environ,RENDER='true'):
            with patch.object(weather,'_fetch',return_value=('rain',time.time()+3600)) as fetch:
                self.assertEqual((weather.weather_now(),weather.weather_now(),fetch.call_count),('rain','rain',1))
            # When the rain stops, a rainbow shows for a while and then gives way to the real sky.
            weather._state.update(until=0.0)
            with patch.object(weather,'_fetch',return_value=('cloudy',time.time()+3600)):
                self.assertEqual((weather.weather_now(),weather.weather_now()),('rainbow','rainbow'))
            weather._state.update(rainbow=time.time()-1)
            self.assertEqual(weather.weather_now(),'cloudy')
            # A failed answer after rain is no reason for a rainbow.
            weather._state.update(weather='rain',until=0.0)
            with patch.object(weather,'_fetch',side_effect=OSError) as fetch:
                self.assertEqual((weather.weather_now(),weather.weather_now(),fetch.call_count),('clear','clear',1))
        with patch.dict(weather._state,weather='clear',until=0.0), patch.object(weather,'_fetch') as fetch:
            weather.weather_now(); fetch.assert_not_called()

    def test_garden_wilt_is_visual_only(self):
        import sqlite3
        from studio_garden_care import care, water_schema
        c=sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.execute('CREATE TABLE learning_garden(owner,day)')
        water_schema(c)
        c.execute("INSERT INTO learning_garden VALUES('a','2026-12-01')")
        for day,expected in [('03',0),('04',1),('08',2)]:
            self.assertEqual(care(c,'a','2026-12-'+day,'b')['wilt'],expected)
        c.executemany("INSERT INTO garden_water VALUES('a','2026-12-08',?)",[('b',),('c',)])
        self.assertEqual(care(c,'a','2026-12-08','c')['wilt'],1)
        self.assertEqual(care(c,'a','2026-12-09','c')['wilt'],2)
        # Received water keeps adding up, while only today's water counts as watered.
        c.execute("INSERT INTO garden_water VALUES('a','2026-12-09','b')")
        self.assertEqual(care(c,'a','2026-12-09','c'),dict(wilt=1,watered=False,drops=3))
        c.execute("DELETE FROM garden_water WHERE day='2026-12-09'")
        c.execute("INSERT INTO learning_garden VALUES('a','2026-12-09')")
        self.assertEqual(care(c,'a','2026-12-09','c')['wilt'],0)

    def test_speaking_feedback_requires_member_approval_and_consent(self):
        import base64
        from io import BytesIO
        import wave
        path = '/api/studio/speaking-feedback'
        student = self.member()
        buf = BytesIO()
        with wave.open(buf, 'wb') as w:
            w.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            w.writeframes(b'\x00' * 3200)
        audio = base64.b64encode(buf.getvalue()).decode()
        with patch.dict(os.environ, {'SPEAKING_AI_APPROVED': '0', 'OPENAI_API_KEY': 'test-only'}):
            self.assertFalse(student.get(path).json['enabled'])
            self.assertEqual(self.post(student, path, {'action': 'transcribe', 'consent': True, 'audio': audio}).status_code, 503)
        with patch.dict(os.environ, {'SPEAKING_AI_APPROVED': '1', 'OPENAI_API_KEY': 'test-only'}), \
             patch('studio_speaking_routes.transcribe', return_value={'transcript':'I went to the park.'}) as stt, \
             patch('studio_speaking_routes.suggest', return_value={'suggested_answer':'I went to the park after lunch.', 'feedback':['시간을 구체적으로 설명해 보세요.']}) as feedback:
            self.assertEqual(self.studio.app.test_client().get(path).status_code, 403)
            self.assertEqual(self.teacher().get(path).status_code, 403)
            self.assertTrue(student.get(path).json['enabled'])
            self.assertEqual(self.post(student, path, {'action':'transcribe','audio':audio}).status_code, 403)
            self.assertEqual(self.post(student, path, {'action':'transcribe','consent':True,'audio':'bad'}).status_code, 400)
            stt.assert_not_called()
            response = self.post(student, path, {'action':'transcribe','consent':True,'audio':audio})
            self.assertEqual(response.json['transcript'], 'I went to the park.')
            self.assertIn('no-store', response.headers['Cache-Control'])
            stt.assert_called_once_with(buf.getvalue())
            # A recording without speech is not reported as an outage.
            from studio_speaking_routes import NoSpeech
            stt.side_effect = NoSpeech()
            silent = self.post(student, path, {'action':'transcribe','consent':True,'audio':audio})
            self.assertEqual(silent.status_code, 422)
            self.assertIn('말소리를 찾지 못했어요', silent.json['error'])
            stt.side_effect = None
            invalid = dict(action='suggest', consent=True, exam='toss', goal='155', task='Respond to questions',
                           question='Where do you go?', transcript='I go park.', answer_seconds=15)
            self.assertEqual(self.post(student, path, invalid).status_code, 400)
            feedback.assert_not_called()
            response = self.post(student, path, {**invalid, 'goal':'150'})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(feedback.call_args.args[0]['goal'], '150')
            self.assertEqual(feedback.call_args.args[0]['transcript'], 'I go park.')
            self.assertEqual(len(response.json['feedback']), 1)
            # At the monthly OpenAI limit nothing is sent. Azure has separate limits.
            stt.reset_mock()
            with patch('studio_speaking_routes.openai_allowed', return_value=False):
                response = self.post(student, path, {'action':'transcribe','consent':True,'audio':audio})
            self.assertEqual(response.status_code, 429)
            self.assertIn('이번 달 AI 사용 한도', response.json['error'])
            stt.assert_not_called()

    def test_speaking_failures_name_their_reason_without_learner_text(self):
        import base64, wave
        from io import BytesIO
        path, student, buf = '/api/studio/speaking-feedback', self.member(), BytesIO()
        with wave.open(buf, 'wb') as w:
            w.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            w.writeframes(b'\x00' * 3200)
        recording = dict(action='transcribe', consent=True, audio=base64.b64encode(buf.getvalue()).decode())
        answer = dict(action='suggest', consent=True, exam='toss', goal='150', task='Respond to questions',
                      question='Where do you go?', transcript='My secret answer.', answer_seconds=15)
        reply = lambda text: dict(status='completed', output=[dict(type='message', content=[dict(type='output_text', text=text)])])
        with patch.dict(os.environ, {'SPEAKING_AI_APPROVED': '1', 'OPENAI_API_KEY': 'test-only'}):
            for data, provider, status, logged in (
                    (recording, dict(return_value=dict(text='  ')), 422, 'heard no words'),
                    (recording, dict(return_value=dict()), 502, 'transcribe, ValueError: Missing or invalid transcription'),
                    (recording, dict(side_effect=TimeoutError('My secret answer.')), 502, 'transcribe, TimeoutError'),
                    (answer, dict(return_value=dict(status='incomplete')), 502, 'suggest, ValueError: Incomplete speaking feedback'),
                    (answer, dict(return_value=reply('My secret answer.')), 502, 'suggest, JSONDecodeError')):
                with self.subTest(logged=logged), patch('studio_speaking_routes.provider_request', **provider), \
                     self.assertLogs(self.studio.app.logger, level='WARNING') as logs:
                    response = self.post(student, path, data)
                self.assertEqual(response.status_code, status)
                self.assertIn(logged, logs.output[-1])
                self.assertNotIn('secret', ' '.join(logs.output))

    def test_admin_sees_paid_services_and_sets_monthly_limits(self):
        import studio_paid_services as paid
        import studio_pronunciation_routes as pronunciation
        import studio_speech_service as speech
        s, path, teacher, student = self.studio, '/api/admin/paid-services', self.teacher(), self.member()
        day = s.now().date().isoformat()
        rows = lambda response: {row['id']: row for row in response.json['services']}
        for client in (student, s.app.test_client()):
            self.assertEqual(client.get(path).status_code, 403)
            self.assertEqual(self.post(client, path, dict(service='openai', limit=1)).status_code, 403)
        try:
            with s.db() as c:
                before = paid.used(c, 'openai', day[:7])
                paid.charge(c, 'openai', day, 12_340_000_000)
                c.commit()
            shown = teacher.get(path)
            self.assertIn('no-store', shown.headers['Cache-Control'])
            self.assertEqual({key: row['limit'] for key, row in rows(shown).items()},
                             dict(openai=9000, claude=10000, azure_voice=3600, azure_pronunciation=None, sms=None))
            self.assertAlmostEqual(rows(shown)['openai']['used'], 1234 + before / 1e7)
            for invalid in (dict(service='openai', limit=-1), dict(service='openai', limit=100001), dict(service='sms', limit=1.5),
                            dict(service='sms', limit='10'), dict(service='toss', limit=1), dict(service=['sms'], limit=1), dict(service='sms')):
                self.assertEqual(self.post(teacher, path, invalid).status_code, 400, invalid)
            self.assertEqual(rows(self.post(teacher, path, dict(service='azure_voice', limit=0)))['azure_voice']['limit'], 0)
            with self.assertRaisesRegex(ValueError, '이번 달'):
                s.tts_reserve('student_a', 1)
            self.assertEqual(self.post(teacher, path, dict(service='azure_voice', limit=None)).status_code, 200)
            with s.db() as c:
                self.assertGreater(speech.tts_monthly_total(c), 10**11)
            # A pronunciation check is refused before anything is counted or sent.
            self.assertEqual(self.post(teacher, path, dict(service='azure_pronunciation', limit=1)).status_code, 200)
            with s.db() as c, s.app.app_context():
                claim, failure = pronunciation.reserve_assessment(c, 'limit-test', None, bytes(44 + 32000 * 20))
                self.assertIsNone(failure)
                claim, failure = pronunciation.reserve_assessment(c, 'limit-test', 'Again.', bytes(44 + 32000 * 20))
                self.assertIsNone(claim)
                self.assertEqual(failure[1], 429)
                self.assertEqual(c.execute("SELECT uses FROM speech_daily WHERE owner='limit-test'").fetchone()[0], 1)
            log = [r['detail'] for r in teacher.get('/api/admin/activity-log').json['items'] if r['action'] == 'Monthly limit']
            self.assertIn('$36.00 → $0.00', log)
            self.assertIn('한도 없음 → $0.01', log)
        finally:
            with s.db() as c:
                for table in ('studio_service_limits', 'studio_service_usage', 'studio_openai_cost', 'assessment_requests'):
                    c.execute('DROP TABLE IF EXISTS ' + table)
                c.execute("DELETE FROM speech_daily WHERE owner='limit-test'")
                c.commit()

    def test_shared_private_http_responses(self):
        from flask import Response
        from studio_http import private_json, private_response
        with self.studio.app.app_context():
            for response in [private_json({'items': []}), private_json(items=[])]:
                self.assertEqual(response.get_json(), {'items': []})
                self.assertEqual(response.headers['Cache-Control'], 'private, no-store')
            stream=Response(iter([b'first', b'second']), status=206, mimetype='audio/wav',
                            headers={'Content-Range': 'bytes 0-10/20', 'Vary': 'Cookie'})
            self.assertIs(private_response(stream), stream)
            self.assertTrue(stream.is_streamed)
            self.assertEqual(stream.status_code, 206)
            self.assertEqual(stream.headers['Content-Range'], 'bytes 0-10/20')
            self.assertEqual(stream.headers['Vary'], 'Cookie')
            self.assertEqual(stream.headers['Cache-Control'], 'private, no-store')
            self.assertEqual(stream.get_data(), b'firstsecond')

    def test_visitors_get_only_the_sample_account_and_members_never_do(self):
        response = self.studio.app.test_client().get('/explore?student_id=anyone')
        page = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Sample Student', page)
        self.assertIn('"visitor":true', page)
        self.assertIn('sandbox allow-scripts', response.headers['Content-Security-Policy'])
        self.assertIn('noindex', response.headers['X-Robots-Tag'])
        self.assertIn('no-store', response.headers['Cache-Control'])
        # The page is the same whether or not anyone has joined, so it can hold no member's data.
        with self.studio.db() as c:
            c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                         VALUES('explore-check','Zyxmember','zyx@example.invalid','01099998888','unused',1,1,?)""", (self.studio.POLICY_VERSION,))
        self.assertEqual(self.studio.app.test_client().get('/explore').get_data(as_text=True), page)
        # A signed-in person goes to their own pages instead.
        for signed in (self.member(), self.teacher()):
            self.assertEqual(signed.get('/explore').status_code, 302)
        # The selected-student preview stays with the administrator.
        self.assertEqual(self.studio.app.test_client().get('/teacher/student-preview').status_code, 403)

    def test_teacher_student_preview_bootstraps_only_the_sample_account(self):
        import json
        import re

        path = '/teacher/student-preview'
        self.assertEqual(self.member().get(path).status_code, 403)
        response = self.teacher().get(path)
        self.assertEqual(response.status_code, 200)
        markup = response.get_data(as_text=True)
        match = re.search(r'<script type="application/json" id="studioBootstrap">(.*?)</script>', markup)
        self.assertIsNotNone(match)
        preview = json.loads(match.group(1))
        self.assertEqual(preview['me']['student']['id'], 'preview-student')
        self.assertEqual(preview['config']['policyVersion'], self.studio.POLICY_VERSION)
        self.assertEqual(preview['config']['clientKey'], '')
        self.assertIn("connect-src 'none'", response.headers['Content-Security-Policy'])

    def test_selected_student_preview_is_teacher_only_and_owner_scoped(self):
        import json
        import re

        path = '/teacher/student-preview'
        options = '/api/admin/student-preview-options'
        self.assertEqual(self.member().get(options).status_code, 403)
        self.assertEqual(self.member().get(path+'?student_id=student_b').status_code, 403)
        teacher = self.teacher()
        names = teacher.get(options)
        self.assertEqual(names.status_code, 200)
        self.assertIn('no-store', names.headers['Cache-Control'])
        self.assertIn('student_a', {r['id'] for r in names.json['students']})
        roster = teacher.get('/api/studio/workspace').json['students']
        self.assertEqual({r['id'] for r in roster if r['preview_eligible']},
                         {r['id'] for r in names.json['students']})
        self.assertEqual(self.member().get('/api/studio/workspace').json['students'], [])
        self.assertNotIn('password_hash', names.json['students'][0])
        self.assertEqual(teacher.get(path+'?student_id=missing').status_code, 404)
        response = teacher.get(path+'?student_id=student_a')
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertIn("connect-src 'none'", response.headers['Content-Security-Policy'])
        self.assertIn("sandbox allow-scripts", response.headers['Content-Security-Policy'])
        preview = json.loads(re.search(r'<script type="application/json" id="studioBootstrap">(.*?)</script>',
                                       response.get_data(as_text=True)).group(1))
        self.assertEqual(preview['me']['student']['id'], 'student_a')
        snapshot = preview['preview']
        self.assertTrue(any(r['id']=='student_a-note' for r in snapshot['notes']))
        self.assertTrue(any(r['id']=='student_a-material' for r in snapshot['materials']))
        self.assertTrue(all(r['owner']=='student_a' for r in snapshot['notes']+snapshot['materials']))
        serialized = json.dumps(snapshot)
        for private in ('student_b secret','private teacher note','student_a message','student_a-vocab'):
            self.assertNotIn(private, serialized)
        self.assertIsNone(snapshot['overview']['progress']['journals'])
        self.assertEqual(snapshot['overview']['tasks'], [])
        self.assertEqual(teacher.get('/api/student/me').json['teacher'], True)
        self.assertIsNone(teacher.get('/api/student/me').json['student'])

    def test_dispatch_claims_survive_uncertain_delivery_and_respect_channel_limits(self):
        s = self.studio
        key = 'synthetic-dispatch-only'
        email = 'member@example.test'
        events = [('reminder:lesson', email, 'Reminder', 'private details')]
        events += [('booking:' + str(i), email, 'Confirmed', 'private details') for i in range(12)]
        client = s.app.test_client()

        def dispatch(token=key):
            return client.post('/api/notifications/dispatch', json={},
                               headers={'Authorization':'Bearer ' + token, 'X-Booking-Request':'1'})

        with tempfile.TemporaryDirectory() as tmp, patch.multiple('studio_settings', DB=str(Path(tmp)/'dispatch.sqlite3'), MAIL_FROM='studio@example.test', BASE_URL='https://studio.example.test'), \
                patch.multiple('studio_push_delivery', NOTIFICATION_KEY=key, notification_ready=lambda: True, push_ready=lambda: True), \
                patch.multiple('studio_notification_dispatch', teacher_question_email=lambda: 'teacher@example.test'), \
                patch.multiple('studio_request_context', throttled=lambda kind: False), \
                patch.multiple('studio_health_routes', refresh_operational_alerts=lambda now: None), \
                patch.multiple('studio_checkout_policy', process_cash_receipt_queue=lambda: None), \
                patch.multiple('studio_notification_events', notification_events=lambda db, now: events), patch('studio_account_mail.deliver_email', side_effect=[TimeoutError()] + [True]*12) as mail, \
                patch('studio_push_delivery.send_push', return_value=True) as push:
            s.init_schema(s.settings.DB)
            with s.db() as c:
                c.execute("""INSERT INTO students(id,name,email,password_hash,created,verified,
                             booking_reminder,booking_reminder_email,booking_reminder_push)
                             VALUES('member','Sample',?,'unused',?,1,1,0,1)""", (email, time.time()))
                c.execute("UPDATE teacher_notice_preferences SET email=1,push=1 WHERE kind='system_error'")
                c.execute("INSERT INTO teacher_notice_events VALUES('system_error:test','system_error','','private details',?)",
                          (time.time(),))
                for owner in (s.TEACHER_PUSH_OWNER, 'member', 'other'):
                    c.execute("INSERT INTO push_subscriptions VALUES(?,?,'public','auth',?)",
                              ('https://push.example.test/' + owner, owner, time.time()))
            self.assertEqual(dispatch('wrong').status_code, 403)
            mail.assert_not_called()
            push.assert_not_called()
            self.assertEqual(dispatch().get_json(), dict(sent=9, failed_or_uncertain=1, claimed=10))
            with s.db() as c:
                self.assertEqual(c.execute("SELECT count(*) FROM site_reminders WHERE owner='member'").fetchone()[0], 13)
            self.assertEqual(dispatch().get_json(), dict(sent=5, failed_or_uncertain=0, claimed=5))
            self.assertEqual(dispatch().get_json(), dict(sent=0, failed_or_uncertain=0, claimed=0))
            self.assertEqual([call.args[0]['To'] for call in mail.call_args_list], ['teacher@example.test'] + [email]*12)
            self.assertNotIn('private details', mail.call_args_list[0].args[0].get_content())
            self.assertEqual([(call.args[1]['student_id'], call.args[4]) for call in push.call_args_list],
                             [(s.TEACHER_PUSH_OWNER, '/?page=admin'), ('member', '/')])
            for call in push.call_args_list:
                self.assertNotIn('private details', call.args[3])

    def test_speech_generation_reuses_only_same_owner_after_consent(self):
        s = self.studio
        text = 'A private practice phrase.'
        path = '/api/studio/tts'
        data = dict(consent=True, text=text, word_timing=True)
        first, other = self.member(), self.member('student_b')
        with tempfile.TemporaryDirectory() as tmp, patch.multiple('studio_speech_service', SPEECH_READY=True, tts_public_allowed=lambda: True), \
                patch.multiple('studio_request_context', throttled=lambda kind: False), \
                patch('studio_speech_service.tts_audio_timed', return_value=(b'synthetic audio', [], 'audio/mpeg')) as generate, \
                patch('studio_tts_routes.SpeechCache', side_effect=lambda db, secret: cache):
            from studio_speech_cache import SpeechCache
            cache = SpeechCache(Path(tmp)/'synthetic.db', 'local-only')
            with patch('studio_speech_service.tts_reserve') as reserve, patch.object(cache, 'prune', wraps=cache.prune) as prune:
                self.assertEqual(self.post(first, path, dict(data, consent=False)).status_code, 403)
                generate.assert_not_called()
                reserve.assert_not_called()
                responses = [self.post(client, path, data) for client in (first, first, other)]
                self.assertEqual([r.status_code for r in responses], [200]*3)
                self.assertEqual([r.get_json()['cached'] for r in responses], [False, True, False])
                self.assertTrue(all('no-store' in r.headers['Cache-Control'] for r in responses))
                self.assertEqual(generate.call_count, 2)
                self.assertEqual(prune.call_count, 2)  # cache hits never scan the entire directory
                self.assertEqual([c.args for c in reserve.call_args_list],
                                 [('student_a', len(text)), ('student_b', len(text))])

    def test_two_students_can_have_a_voice_made_at_the_same_time(self):
        import threading
        from studio_speech_cache import SpeechCache
        together, answers = threading.Barrier(2, timeout=10), {}

        def generate(text, options):
            if text.startswith('Together'):
                together.wait()  # Passes only while both requests are generating.
            return b'synthetic audio', [], 'audio/mpeg'

        def ask(name, client, text):
            answers[name] = self.post(client, '/api/studio/tts', dict(consent=True, text=text, word_timing=True))
        with tempfile.TemporaryDirectory() as tmp, patch.multiple('studio_speech_service', SPEECH_READY=True, tts_public_allowed=lambda: True), \
                patch('studio_request_context.throttled', return_value=False), patch('studio_speech_service.tts_reserve') as reserve, \
                patch('studio_speech_service.tts_audio_timed', side_effect=generate) as made:
            cache = SpeechCache(Path(tmp)/'synthetic.db', 'local-only')
            with patch('studio_tts_routes.SpeechCache', return_value=cache):
                rows = [('a', self.member(), 'Together one.'), ('b', self.member('student_b'), 'Together two.')]
                threads = [threading.Thread(target=ask, args=row) for row in rows]
                for thread in threads: thread.start()
                for thread in threads: thread.join(20)
                self.assertEqual({name: r.status_code for name, r in answers.items()}, dict(a=200, b=200))
                # The same clip asked for twice is made and charged once.
                made.reset_mock(); reserve.reset_mock(); answers.clear()
                same = [threading.Thread(target=ask, args=(name, self.member(), 'Once only.')) for name in 'cd']
                for thread in same: thread.start()
                for thread in same: thread.join(20)
                self.assertEqual({r.status_code for r in answers.values()}, {200})
                self.assertEqual((made.call_count, reserve.call_count), (1, 1))
                # Cleaning the cache delays keeping a clip, never hearing it.
                with cache.lock():
                    ask('held', self.member(), 'During cleaning.')
                self.assertEqual(answers['held'].status_code, 200)

    def test_pronunciation_overlapping_claim_consent_quota_and_provider_failure(self):
        import base64
        import io
        import json
        import wave

        s = self.studio
        path = '/api/studio/pronunciation'
        wav = io.BytesIO()
        with wave.open(wav, 'wb') as writer:
            writer.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            writer.writeframes(bytes(3200))
        data = dict(reference='Think again.', audio=base64.b64encode(wav.getvalue()).decode(), consent=True)
        first, duplicate = self.member(), self.member()

        def provider(req, timeout):
            self.assertEqual(timeout, 25)
            self.assertEqual(self.post(duplicate, path, data).status_code, 409)
            result = dict(AccuracyScore=89, FluencyScore=80, CompletenessScore=95,
                          Words=[dict(Word='Think', AccuracyScore=60, Phonemes=[dict(Phoneme='θ', AccuracyScore=55)]),
                                 dict(Word='again', ErrorType='Omission')])
            return io.BytesIO(json.dumps(dict(RecognitionStatus='Success', NBest=[result])).encode())

        with patch.multiple('studio_speech_service', SPEECH_READY=True, SPEECH_REGION='test', pronunciation_allowed=lambda: True), \
                patch.multiple('studio_pronunciation_routes', learning_intro_active=lambda day: False), patch('studio_pronunciation_routes.urlopen', side_effect=provider) as send:
            with s.db() as c:
                c.execute('CREATE TABLE IF NOT EXISTS speech_daily(owner TEXT, day TEXT, uses INTEGER NOT NULL, PRIMARY KEY(owner,day))')
                c.execute('INSERT INTO speech_daily VALUES(?,?,3)', ('student_a', s.now().date().isoformat()))
            try:
                self.assertEqual(self.post(first, path, dict(data, consent=False)).status_code, 403)
                self.assertEqual(self.post(first, path, dict(data, audio='bad')).status_code, 400)
                send.assert_not_called()
                response = self.post(first, path, data)
                self.assertEqual(response.status_code, 200)
                feedback = response.get_json()
                self.assertEqual(feedback['metrics'], dict(accuracy=89, fluency=80, completeness=95))
                self.assertEqual(feedback['words'][0]['phonemes'], [dict(sound='θ', score=55)])
                self.assertIn('/θ/', ' '.join(feedback['tips']))
                self.assertIn('again', ' '.join(feedback['tips']))
                send.side_effect = TimeoutError()
                self.assertEqual(self.post(first, path, data).status_code, 502)
                self.assertEqual(self.post(first, path, data).status_code, 429)
                self.assertEqual(send.call_count, 2)
                with s.db() as c:
                    self.assertEqual(c.execute("SELECT uses FROM speech_daily WHERE owner='student_a'").fetchone()[0], 5)
                    self.assertEqual(c.execute('SELECT count(*) FROM assessment_requests').fetchone()[0], 0)
            finally:
                with s.db() as c:
                    c.execute("DELETE FROM speech_daily WHERE owner='student_a'")

    def test_speaking_pronunciation_separate_mode_consent_and_shared_quota(self):
        import base64
        import io
        import wave
        from flask import jsonify
        s = self.studio
        member = self.member()
        path = '/api/studio/pronunciation'
        wav = io.BytesIO()
        with wave.open(wav,'wb') as writer:
            writer.setparams((1,2,16000,0,'NONE','not compressed'))
            writer.writeframes(bytes(3200))
        payload = dict(mode='speaking',audio=base64.b64encode(wav.getvalue()).decode(),consent=True)
        def unscripted(audio):
            self.assertEqual(audio,wav.getvalue())
            return jsonify(metrics={'accuracy':87,'fluency':76,'completeness':None},words=[],tips=[])
        with patch.multiple('studio_speech_service',SPEECH_READY=True,SPEECH_REGION='test',pronunciation_allowed=lambda:True), \
                patch.multiple('studio_pronunciation_routes',learning_intro_active=lambda day:False), \
                patch('studio_pronunciation_routes.request_unscripted_assessment',side_effect=unscripted) as assess, \
                patch('studio_pronunciation_routes.request_assessment',side_effect=lambda *args,**kwargs:jsonify(metrics={'accuracy':86,'fluency':76,'completeness':None},words=[],tips=[])) as scripted:
            with s.db() as c:
                c.execute('CREATE TABLE IF NOT EXISTS speech_daily(owner TEXT, day TEXT, uses INTEGER NOT NULL, PRIMARY KEY(owner,day))')
                c.execute('INSERT INTO speech_daily VALUES(?,?,3)',('student_a',s.now().date().isoformat()))
            try:
                self.assertEqual(self.post(member,path,dict(payload,consent=False)).status_code,403)
                self.assertEqual(self.post(member,path,dict(payload,mode='unknown')).status_code,400)
                self.assertEqual(self.post(member,path,dict(payload,audio='bad')).status_code,400)
                assess.assert_not_called()
                response=self.post(member,path,payload)
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.get_json()['metrics']['accuracy'],87)
                self.assertIsNone(response.get_json()['metrics']['completeness'])
                self.assertEqual(self.post(member,path,dict(payload,mode='speaking-read-aloud')).status_code,400)
                reading=dict(payload,mode='speaking-read-aloud',reference='Read this original passage.')
                self.assertEqual(self.post(member,path,dict(reading,consent=False)).status_code,403)
                self.assertEqual(self.post(member,path,reading).status_code,200)
                scripted.assert_called_once_with(reading['reference'],wav.getvalue(),partial=True)
                self.assertEqual(self.post(member,path,payload).status_code,429)
                assess.assert_called_once()
                with s.db() as c:
                    self.assertEqual(c.execute('SELECT count(*) FROM assessment_requests').fetchone()[0],0)
            finally:
                with s.db() as c:
                    c.execute("DELETE FROM speech_daily WHERE owner='student_a'")

    def test_bank_remitter_history_is_one_read_and_digests_are_lazy(self):
        s = self.studio
        now = time.time()
        name = 'Abcdefghijkl'
        with s.db() as c, patch.dict(os.environ, {'BANKAPI_RELAY_TOKEN':'x'*64}), \
                patch('studio_pass_checkout.bank_name_keys', wraps=s.bank_name_keys) as keys:
            c.execute('BEGIN')
            c.executemany("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,
                             created,payment_method,bank_depositor)
                             VALUES(?,'student_b',25,4,4,123456,'paid',?,'bank',?)""",
                          [('history-' + str(i), now, str(i)) for i in range(40)])
            reads = []
            c.set_trace_callback(lambda sql: reads.append(sql) if sql.lstrip().upper().startswith('SELECT') else None)
            self.assertFalse(s.bank_name_conflict(c, 'student_a', 123456, name, now))
            self.assertEqual(len(reads), 1)
            keys.assert_not_called()
            c.execute("INSERT INTO bankapi_prior_names(order_id,digest) VALUES('history-39',?)",
                      (s.bank_name_keys(name.lower(), 'x'*64)[0],))
            keys.reset_mock()
            reads.clear()
            self.assertTrue(s.bank_name_conflict(c, 'student_a', 123456, name, now))
            self.assertEqual(len(reads), 1)
            keys.assert_called_once()
            c.rollback()

    def test_slots_use_one_day_read_and_preserve_overlap_boundaries(self):
        from datetime import date, datetime

        s = self.studio
        day = date(2027, 1, 4)
        current = datetime(2027, 1, 4, 7, 0, tzinfo=s.KST)
        statuses = ('pending', 'processing', 'paid', 'demo', 'blocked', 'review', 'failed', 'cancelled')
        with s.db() as db, patch('studio_request_context.now', return_value=current):
            db.execute('BEGIN')
            for i, status in enumerate(statuses):
                db.execute("""INSERT INTO bookings(id,date,start,end,status) VALUES(?,?,?,?,?)""",
                           ('slot-' + status, str(day), s.hm(720 + 30*i), s.hm(750 + 30*i), status))
            for duration in sorted(s.VALID_DURATIONS):
                for exclude in ('', 'slot-paid'):
                    statements = []
                    db.set_trace_callback(statements.append)
                    try:
                        times = s.slots(db, day, duration, exclude)
                    finally:
                        db.set_trace_callback(None)
                    reads = [q for q in statements if q.lstrip().upper().startswith('SELECT')]
                    # One read each for the day's hours and its bookings.
                    self.assertEqual(len(reads), 2)
                    start, end = 720, 1320
                    expected = [s.hm(t) for t in range(start, end - duration + 1, 30)
                                if not any('slot-' + status != exclude and t < 750 + 30*i and t + duration > 720 + 30*i
                                            for i, status in enumerate(statuses[:6]))]
                    self.assertEqual(times, expected)
            self.assertNotIn('15:00', s.slots(db, day, 25, lead=9))
            self.assertIn('16:00', s.slots(db, day, 25, lead=9))
            db.rollback()

    def test_lesson_question_projection_preserves_owner_and_read_state(self):
        studio = self.studio
        note, foreign = 'projection-note', 'projection-foreign'
        ids = [note, foreign, 'projection-question', 'projection-reply', 'projection-mismatch']
        text = '질문' * 100
        try:
            with studio.db() as db:
                for ident, owner in ((note, 'student_a'), (foreign, 'student_b')):
                    studio.studio_save(db, 'note', owner, {'title':'Lesson', 'text':'private lesson body'}, ident)
                for ident, owner, parent, sender in (
                        (ids[2], 'student_a', note, 'student'), (ids[3], 'student_a', note, 'teacher'),
                        (ids[4], 'student_a', foreign, 'student')):
                    studio.studio_save(db, 'note_question', owner,
                                       dict(note_id=parent, sender=sender, text=text), ident)
                rows = list(studio.lesson_question_rows(db, owner='student_a', sender='teacher'))
                self.assertIn(ids[3], {row['id'] for row in rows})
                self.assertTrue(all('text' not in row.keys() and 'payload' not in row.keys() for row in rows))
            threads = self.teacher().get('/api/studio/note-inbox').get_json()['threads']
            thread, = [t for t in threads if t['note_id'] == note]
            self.assertEqual(thread['preview'], text[:160])
            self.assertEqual(thread['unread'], 1)
            self.assertNotIn(foreign, {t['note_id'] for t in threads})
            self.assertEqual(self.member().get('/api/studio/note-inbox').status_code, 403)
            with studio.db() as db:
                self.assertNotIn(ids[4], {row['id'] for row in studio.lesson_question_rows(db)})
                self.assertNotIn(ids[3], {row['id'] for row in studio.lesson_question_rows(db, owner='student_b')})
        finally:
            with studio.db() as db:
                db.executemany('DELETE FROM studio_items WHERE id=?', [(ident,) for ident in ids])

    def test_note_read_receipts_are_scoped_to_one_authorized_conversation(self):
        s=self.studio
        path='/api/studio/note-conversation'
        fixtures=[('read-note-a','student_a','note',{'title':'A'}),
                  ('read-note-b','student_a','note',{'title':'B'}),
                  ('read-reply-a','student_a','note_question',{'note_id':'read-note-a','sender':'teacher','text':'A','student_read':False}),
                  ('read-reply-b','student_a','note_question',{'note_id':'read-note-b','sender':'teacher','text':'B','student_read':False}),
                  ('read-own','student_a','note_question',{'note_id':'read-note-a','sender':'student','text':'own','student_read':False}),
                  ('read-foreign','student_b','note_question',{'note_id':'read-note-a','sender':'teacher','text':'foreign','student_read':False})]
        try:
            with s.db() as c:
                for ident,owner,kind,data in fixtures:
                    s.studio_save(c,kind,owner,data,ident)
            ids=[r[0] for r in fixtures]
            member=self.member()
            self.assertEqual(self.post(member,path,{'action':'read','note_id':'read-note-a','ids':ids}).status_code,200)
            self.assertEqual(self.post(self.member('student_b'),path,{'action':'read','note_id':'read-note-a','ids':ids}).status_code,404)
            with s.db() as c:
                actual={row['id']:row.get('student_read') for row in s.studio_read(c,'note_question') if row['id'] in ids}
            self.assertEqual(actual,{'read-reply-a':True,'read-reply-b':False,'read-own':False,'read-foreign':False})
        finally:
            with s.db() as c:
                c.executemany('DELETE FROM studio_items WHERE id=?',[(row[0],) for row in fixtures])

    def test_scrap_sources_keep_snapshots_and_idempotent_member_scope(self):
        import json

        studio, a, b = self.studio, self.member(), self.member('student_b')
        ident = 'saved-post-fixture'
        route = '/api/studio/action'
        def save(client, action):
            return self.post(client, route, dict(action=action, post_id=ident, owner='student_b'))
        try:
            with studio.db() as db:
                db.execute("""INSERT INTO board_posts(id,title,content,category,created,updated,visibility)
                              VALUES(?,'Board','Original','News',1,1,'members')""", (ident,))
                studio.studio_save(db, 'daily_marketing', 'public_marketing',
                                   dict(title='Daily', content='Original', category='Study', published=True,
                                        expression='fixture', cards=['a']), ident)
            for action in ('scrap_add', 'daily_scrap_add'):
                self.assertEqual(save(a, action).status_code, 200)
                self.assertTrue(save(a, action).get_json()['already_saved'])
            with studio.db() as db:
                db.execute("UPDATE board_posts SET content='Edited' WHERE id=?", (ident,))
                saved = {r['post_id']:r for r in studio.studio_read(db, 'scrap', 'student_a')}
                self.assertEqual(saved[ident]['text'], 'Original')
                self.assertTrue(saved[ident]['studio_authored'])
                self.assertEqual(saved['daily:' + ident]['cards'], ['a'])
                self.assertEqual(saved['daily:' + ident]['source_type'], 'daily')
                self.assertNotIn(ident, studio.saved_post_ids(db, 'student_b'))
                db.execute("UPDATE board_posts SET visibility='archived' WHERE id=?", (ident,))
                db.execute("UPDATE studio_items SET payload=? WHERE id=? AND kind='daily_marketing'",
                           (json.dumps(dict(published=False)),ident))
            for client in (a, b):
                for action in ('scrap_add', 'daily_scrap_add'):
                    self.assertEqual(save(client, action).status_code, 404)
        finally:
            with studio.db() as db:
                db.execute("DELETE FROM board_posts WHERE id=?", (ident,))
                db.execute("DELETE FROM studio_items WHERE kind='daily_marketing' AND id=?", (ident,))
                db.execute("""DELETE FROM studio_items WHERE kind='scrap' AND owner IN ('student_a','student_b')
                              AND json_extract(payload,'$.post_id') IN (?,?)""", (ident, 'daily:' + ident))

    def test_board_list_query_count_and_audience(self):
        from contextlib import contextmanager

        studio, client = self.studio, self.member()
        original_db = studio.db
        statements = []

        @contextmanager
        def traced(*args, **kwargs):
            with original_db(*args, **kwargs) as db:
                db.set_trace_callback(statements.append)
                yield db

        def fetch(client):
            statements.clear()
            with patch('studio_request_context.db', traced):
                response = client.get('/api/board')
            self.assertEqual(response.status_code, 200)
            rows = {r['id']: r for r in response.get_json()['posts']}
            return rows, sum(q.lstrip().upper().startswith('SELECT') for q in statements)

        ids = ['batch-public', 'batch-members', 'batch-hidden'] + ['batch-more-' + str(i) for i in range(30)]
        def insert(db, key, visibility):
            db.execute("""INSERT INTO board_posts(id,title,content,category,created,updated,visibility)
                          VALUES(?,?,'fixture','fixture',1,1,?)""", (key, key, visibility))

        try:
            with original_db() as db:
                for key, visibility in zip(ids, ('public', 'members', 'archived')):
                    insert(db, key, visibility)
                db.execute("INSERT INTO board_comments(id,post_id,student_id,name,content,created) VALUES('batch-c',?,'student_a','fixture','comment',1)", (ids[1],))
                db.execute("INSERT INTO post_thanks VALUES(?,'student_a')", (ids[1],))
                db.execute("INSERT INTO board_comment_likes VALUES('batch-c','student_a')")
                db.execute("INSERT INTO studio_post_videos VALUES(?,?)", ('board:' + ids[0], b'fixture'))
            first, first_count = fetch(client)
            with original_db() as db:
                for key in ids[3:]:
                    insert(db, key, 'public')
            second, second_count = fetch(client)
            self.assertEqual(first_count, second_count)
            self.assertEqual(first[ids[1]], second[ids[1]])
            self.assertEqual(second[ids[1]]['thanks_count'], 1)
            self.assertTrue(second[ids[1]]['thanked'])
            comment, = second[ids[1]]['comments']
            self.assertTrue(comment['mine'] and comment['liked'])
            self.assertNotIn('student_id', comment)
            self.assertNotIn(ids[2], second)
            guest, _ = fetch(studio.app.test_client())
            self.assertIn(ids[0], guest)
            self.assertTrue(guest[ids[0]]['studio_video'])
            with patch('studio_search_pages.seo_shared_rows', wraps=studio.seo_shared_rows) as read_posts:
                for ident in ids[:3]:
                    retired=client.get('/public/student-board/' + ident)
                    self.assertEqual(retired.status_code,302)
                    self.assertEqual(retired.headers['Location'],'/?page=neighbors')
                read_posts.assert_not_called()
            self.assertNotIn(ids[1], guest)
            self.assertEqual(guest[ids[0]]['comments'], [])
            teacher, _ = fetch(self.teacher())
            self.assertIn(ids[2], teacher)
            self.assertFalse(teacher[ids[1]]['thanked'])
        finally:
            with original_db() as db:
                db.execute("DELETE FROM board_comment_likes WHERE comment_id='batch-c'")
                db.execute("DELETE FROM studio_post_videos WHERE post_id=?", ('board:' + ids[0],))
                db.execute("DELETE FROM board_comments WHERE id='batch-c'")
                db.executemany("DELETE FROM board_posts WHERE id=?", [(key,) for key in ids])

    def test_member_reminder_queries_do_not_grow_with_other_accounts(self):
        from datetime import timedelta

        studio = self.studio
        current = studio.now()
        tomorrow = (current.date() + timedelta(days=1)).isoformat()
        with studio.db() as db:
            db.execute('BEGIN')
            for owner in ('inbox-a', 'inbox-b'):
                db.execute("""INSERT INTO students(id,name,email,password_hash,created,verified)
                              VALUES(?,?,?,'unused',?,1)""",
                           (owner, owner, owner + '@example.test', current.timestamp()))

            def booking(owner, ident):
                db.execute("""INSERT INTO bookings(id,student_id,date,start,end,status,duration,created)
                              VALUES(?,?,?,'13:00','13:50','paid',50,?)""",
                           (ident, owner, tomorrow, current.timestamp()))

            def member_events():
                statements = []
                db.set_trace_callback(statements.append)
                try:
                    events = studio.notification_events(db, current, 'inbox-a')
                finally:
                    db.set_trace_callback(None)
                return events, sum(sql.lstrip().upper().startswith('SELECT') for sql in statements)

            booking('inbox-a', 'my-booking')
            booking('inbox-a', 'moved-booking')
            db.execute("""INSERT INTO booking_events(booking_id,student_id,action,actor,created)
                          VALUES('moved-booking','inbox-a','rescheduled','student',?)""", (current.timestamp(),))
            before, first_count = member_events()
            for n in range(40):
                booking('inbox-b', 'other-' + str(n))
            after, second_count = member_events()
            self.assertEqual(before, after)
            self.assertEqual(second_count, first_count)
            keys = {event[0] for event in after}
            self.assertIn('booking:my-booking', keys)
            self.assertNotIn('booking:moved-booking', keys)
            all_events = studio.notification_events(db, current)
            self.assertEqual(set(after), {event for event in all_events if event[1] == 'inbox-a@example.test'})
            self.assertIn('booking:other-39', {event[0] for event in all_events})
            db.rollback()

    def test_teacher_notification_preferences_keep_opt_in_channels_independent(self):
        teacher,student=self.teacher(),self.member()
        path='/api/admin/question-notifications'
        denied=student.get(path)
        self.assertEqual(denied.status_code,403)
        self.assertEqual(denied.json['code'],'teacher_session_required')
        initial=teacher.get(path).get_json()['preferences']
        self.assertEqual(set(initial),set(self.studio.TEACHER_PREF_KEYS))
        updated=dict(initial,purchase_email=True,purchase_push=True,purchase_web=False)
        try:
            response=self.post(teacher,path,{'preferences':updated})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.get_json()['preferences'],updated)
            self.assertEqual(teacher.get(path).get_json()['preferences'],updated)
            legacy = self.post(teacher, path, {'email': True, 'push': False})
            self.assertEqual(legacy.get_json()['preferences'], dict(updated, question_email=True, question_push=False))
            self.assertEqual(self.post(teacher, path, {'preferences': updated}).status_code, 200)
            # A student may not update teacher preferences.
            self.assertEqual(self.post(student,path,{'preferences':initial}).status_code,403)
            self.assertEqual(teacher.get(path).get_json()['preferences'],updated)
        finally:
            self.assertEqual(self.post(teacher,path,{'preferences':initial}).status_code,200)

    def test_notification_push_roles_and_device_isolation(self):
        import base64
        s=self.studio
        member,teacher=self.member(),self.teacher()
        member_path='/api/student/push-subscription'
        teacher_path='/api/admin/question-push'
        keys={k:base64.urlsafe_b64encode(b'x'*n).decode().rstrip('=') for k,n in [('p256dh',65),('auth',16)]}
        first='https://fcm.googleapis.com/fcm/send/fictional-member'
        second='https://fcm.googleapis.com/fcm/send/fictional-teacher'
        payload=lambda endpoint: {'endpoint':endpoint,'keys':keys}
        try:
            with patch('studio_push_delivery.push_ready', return_value=True),patch('studio_request_context.throttled', return_value=False):
                denied=self.post(member,teacher_path,payload(second))
                self.assertEqual(denied.status_code,403)
                self.assertEqual(denied.json['code'],'teacher_session_required')
                self.assertEqual(self.post(teacher,member_path,payload(first)).status_code,403)
                self.assertEqual(self.post(member,member_path,payload(first)).status_code,200)
                self.assertEqual(self.post(teacher,teacher_path,payload(second)).status_code,200)
                self.assertEqual(self.post(teacher,teacher_path,{'disconnect':True,'endpoint':first}).status_code,200)
                with s.db() as c:
                    self.assertEqual(c.execute('SELECT student_id FROM push_subscriptions WHERE endpoint=?',(first,)).fetchone()[0],'student_a')
                    self.assertEqual(c.execute('SELECT student_id FROM push_subscriptions WHERE endpoint=?',(second,)).fetchone()[0],s.TEACHER_PUSH_OWNER)
                self.assertEqual(self.post(teacher,teacher_path,{'disconnect':True,'endpoint':second}).status_code,200)
                with s.db() as c:
                    self.assertIsNone(c.execute('SELECT 1 FROM push_subscriptions WHERE endpoint=?',(second,)).fetchone())
        finally:
            with s.db() as c:
                c.execute('DELETE FROM push_subscriptions WHERE endpoint IN (?,?)',(first,second))

    def test_notification_dismissal_is_private_and_preserves_source(self):
        s=self.studio
        path='/api/studio/notification-center'
        a,b,teacher=self.member(),self.member('student_b'),self.teacher()
        ids=('dismiss-test-a','dismiss-test-b','dismiss-test-teacher','dismiss-test-new','dismiss-test-new-teacher')
        def items(client):
            response=client.get(path)
            self.assertEqual(response.status_code,200)
            payload=response.get_json()
            self.assertEqual(payload['unread'],sum(not r['read'] for r in payload['items']))
            return {r['id'] for r in payload['items']}
        def save(owner,ident,sender):
            with s.db() as c:
                s.studio_save(c,'direct_message',owner,{'text':ident,'sender':sender,'teacher_read':False,'student_read':False},ident)
        try:
            save('student_a',ids[0],'teacher')
            save('student_b',ids[1],'teacher')
            save('student_a',ids[2],'student')
            self.assertIn('dm:'+ids[0],items(a))
            self.assertIn('dm:'+ids[1],items(b))
            self.assertIn('dm:'+ids[2],items(teacher))
            self.assertEqual(self.post(a,path,{'action':'dismiss','ids':['dm:'+ids[0],'dm:'+ids[1]]}).status_code,200)
            self.assertNotIn('dm:'+ids[0],items(self.member()))
            self.assertIn('dm:'+ids[1],items(b))
            self.assertEqual(self.post(a,path,{'action':'dismiss_all'}).status_code,200)
            self.assertFalse(items(a))
            self.assertEqual(self.post(teacher,path,{'action':'dismiss_all'}).status_code,200)
            self.assertFalse(items(teacher))
            save('student_a',ids[3],'teacher')
            save('student_a',ids[4],'student')
            self.assertIn('dm:'+ids[3],items(a))
            self.assertIn('dm:'+ids[4],items(teacher))
            self.assertNotIn('dm:'+ids[0],items(a))
            self.assertEqual(self.post(a,path,{'ids':['dm:'+ids[3]],'read':False}).status_code,403)
            self.assertEqual(self.post(s.app.test_client(),path,{'action':'dismiss_all'}).status_code,403)
            with s.db() as c:
                self.assertEqual(c.execute('SELECT count(*) FROM studio_items WHERE id IN (?,?,?,?,?)',ids).fetchone()[0],5)
                self.assertFalse(c.execute("SELECT 1 FROM site_notification_dismissals WHERE owner='student_a' AND event_key=?",('dm:'+ids[1],)).fetchone())
        finally:
            with s.db() as c:
                c.execute("DELETE FROM site_notification_dismissals WHERE owner IN ('student_a','__teacher__')")
                c.execute('DELETE FROM studio_items WHERE id IN (?,?,?,?,?)',ids)

    def test_accounting_routes_keep_existing_urls_and_permissions(self):
        s=self.studio
        member=self.member()
        teacher=self.teacher()
        expected={
            'admin_accounting':('/api/admin/accounting','GET'),
            'admin_accounting_close_month':('/api/admin/accounting/close-month','POST'),
            'admin_student_accounting':('/api/admin/accounting/student','GET'),
            'admin_accounting_entry':('/api/admin/accounting/entry','POST'),
            'admin_accounting_receipt':('/api/admin/accounting/receipt/<ident>','GET'),
            'admin_accounting_card_rate':('/api/admin/accounting/card-rate','POST'),
            'admin_accounting_import':('/api/admin/accounting/import/<action>','POST'),
        }
        rules={rule.endpoint:rule for rule in s.app.url_map.iter_rules()}
        for endpoint,(url,method) in expected.items():
            self.assertEqual(rules[endpoint].rule,url)
            self.assertIn(method,rules[endpoint].methods)
            target=url.replace('<ident>','not-found').replace('<action>','preview')
            response=member.get(target) if method=='GET' else self.post(member,target,{})
            self.assertEqual(response.status_code,403)
        response=teacher.get('/api/admin/accounting/student?owner=student_a')
        self.assertEqual(response.status_code,200)
        self.assertEqual(set(response.get_json()),{'payments','excluded_payments','entries','categories'})
        self.assertEqual(teacher.get('/api/admin/accounting/student?owner=not-found').status_code,404)

    def test_workspace_metadata_query_count_and_legacy_fields(self):
        from contextlib import contextmanager

        studio, member = self.studio, self.member()
        original_connect = studio.db
        statements = []
        @contextmanager
        def traced(*args, **kwargs):
            with original_connect(*args, **kwargs) as db:
                db.set_trace_callback(statements.append)
                yield db

        def workspace():
            statements.clear()
            with patch('studio_request_context.db', traced):
                response = member.get('/api/studio/workspace')
            self.assertEqual(response.status_code, 200)
            items = {row['id']: row for row in response.json['items']}
            reads = sum(q.lstrip().upper().startswith('SELECT') for q in statements)
            return items, reads

        prefix = 'batch-meta-'
        try:
            with studio.db() as db:
                db.execute("""INSERT INTO bookings(id,student_id,date,start,end,status)
                              VALUES(?,'student_a','2026-12-14','14:00','14:25','demo')""", (prefix+'booking',))
                for key, published in [('live', True), ('hidden', False)]:
                    studio.studio_save(db, 'daily_marketing', 'public_marketing',
                                       dict(published=published, source='original', url='source-url', studio_video=True),
                                       prefix + key)
                studio.studio_save(db, 'note', 'student_a', dict(booking=prefix+'booking'), prefix+'booked')
                studio.studio_save(db, 'scrap', 'student_a', dict(post_id='daily:'+prefix+'live', url='saved-url'),
                                   prefix+'saved')
            workspace()  # The first request can initialize a referral code.
            items, small = workspace()
            self.assertEqual(items[prefix+'booked']['lesson_date'], '2026-12-14')
            saved = items[prefix+'saved']
            self.assertEqual((saved['source'], saved['url']), ('original', 'saved-url'))
            self.assertIs(saved['studio_video'], True)
            with studio.db() as db:
                for i in range(24):
                    studio.studio_save(db, 'note', 'student_a',
                                       dict(historical=True, booking='unbooked', lesson_date='2025-01-03'),
                                       prefix+'history-'+str(i))
                    studio.studio_save(db, 'scrap', 'student_a', dict(post_id='daily:'+prefix+'hidden', studio_video=True),
                                       prefix+'private-'+str(i))
                studio.studio_save(db, 'note', 'student_b', dict(booking=prefix+'booking'), prefix+'foreign')
            items, large = workspace()
            historical = items[prefix+'history-0']
            self.assertEqual((historical['lesson_date'], historical['student_name']), ('2025-01-03', 'student_a'))
            self.assertIs(items[prefix+'private-0']['studio_video'], False)
            self.assertNotIn('source', items[prefix+'private-0'])
            self.assertNotIn(prefix+'foreign', items)
            other = self.member('student_b').get('/api/studio/workspace').json['items']
            foreign = next(row for row in other if row['id'] == prefix+'foreign')
            self.assertNotIn('lesson_date', foreign)
            self.assertNotIn('student_name', foreign)
            self.assertEqual(large, small)
        finally:
            with studio.db() as db:
                db.execute("DELETE FROM studio_items WHERE id LIKE 'batch-meta-%'")
                db.execute('DELETE FROM bookings WHERE id=?', (prefix+'booking',))

    def test_studio_action_role_boundary_and_notebook_retries(self):
        studio = self.studio
        path = '/api/studio/action'
        member, teacher = self.member(), self.teacher()
        teacher_actions = ('historical_note','teacher_lesson_note','note','student_level_set','profile_note_add',
                           'profile_note_delete','learning_goal_add','learning_goal_edit','learning_goal_delete',
                           'manual','adjust','reward','moderate')
        student_actions = ('vocab_add','vocab_update','vocab_delete','scrap_add','daily_scrap_add','scrap_delete',
                           'student_lesson_note_edit','lesson_annotation','referral','vocab_review','scrap_excerpt','scrap_update','scrap_progress','slide_scrap_add')
        for client, denied in ((member,teacher_actions), (teacher,student_actions)):
            for action in denied:
                with self.subTest(action=action):
                    self.assertEqual(self.post(client,path,dict(action=action,owner='student_b')).status_code,403)
        self.assertEqual(self.post(studio.app.test_client(),path,dict(action='vocab_add')).status_code,401)
        key = 'Notebook STRASSE fixture'
        data = dict(action='vocab_add', owner='student_b', expression=key, meaning='gloss')
        try:
            self.assertEqual(self.post(member,path,data).json, {'ok':True})
            duplicate = self.post(member,path,dict(data,expression='  notebook   Straße  fixture ',meaning=''))
            self.assertEqual(duplicate.json, {'ok':True,'already_saved':True})
            self.assertEqual(self.post(member,path,dict(data,meaning='other')).json, {'ok':True})
            missing = self.post(member,path,dict(data,meaning='third',material_id='student_b-material'))
            self.assertEqual(missing.status_code,404)
            with studio.db() as db:
                rows = [r for r in studio.studio_read(db,'vocab','student_a') if r.get('expression')==key]
                self.assertEqual({r['meaning'] for r in rows}, {'gloss','other'})
                self.assertFalse(any(r.get('expression')==key for r in studio.studio_read(db,'vocab','student_b')))
        finally:
            with studio.db() as db:
                db.execute("DELETE FROM studio_items WHERE kind='vocab' AND owner='student_a' AND json_extract(payload,'$.expression')=?", (key,))

    def test_notebook_review_and_excerpt_owner_boundaries(self):
        studio, member, other = self.studio, self.member(), self.member('student_b')
        path = '/api/studio/action'
        expression = 'review state fixture expression'
        excerpt = 'notebook excerpt fixture text'
        material = 'notebook-origin-fixture'
        try:
            with studio.db() as db:
                studio.studio_save(db, 'lesson_material', 'student_a', dict(title='Fixture'), material)
            source = dict(source_kind='material', source_id=material, source_page=2)
            self.assertEqual(self.post(member,path,dict(action='vocab_add', expression=expression, **source)).status_code,200)
            self.assertEqual(self.post(other,path,dict(action='vocab_add', expression=expression, **source)).status_code,404)
            self.assertEqual(self.post(member,path,dict(action='scrap_excerpt',text=excerpt,**source)).status_code,200)
            self.assertTrue(self.post(member,path,dict(action='scrap_excerpt',text=excerpt,**source)).json['already_saved'])
            self.assertEqual(self.post(other,path,dict(action='scrap_excerpt',text=excerpt,**source)).status_code,404)
            with studio.db() as db:
                vocab=next(r for r in studio.studio_read(db,'vocab','student_a') if r.get('expression')==expression)
                scrap=next(r for r in studio.studio_read(db,'scrap','student_a') if r.get('text')==excerpt)
            self.assertEqual(vocab['source_id'],material)
            self.assertEqual(scrap['source_page'],2)
            self.assertEqual(self.post(other,path,dict(action='vocab_review',id=vocab['id'],mastered=True)).status_code,404)
            self.assertEqual(self.post(member,path,dict(action='vocab_review',id=vocab['id'],mastered='true')).status_code,400)
            self.assertEqual(self.post(member,path,dict(action='vocab_review',id=vocab['id'],mastered=True)).status_code,200)
            self.assertEqual(self.post(other,path,dict(action='scrap_update',id=scrap['id'],memo='not mine')).status_code,404)
            self.assertEqual(self.post(member,path,dict(action='scrap_update',id=scrap['id'],memo='my memo')).status_code,200)
            place=dict(step=2,total=6,done=False,missed=['decent'])
            self.assertEqual(self.post(other,path,dict(action='scrap_progress',id=scrap['id'],lesson=place)).status_code,404)
            for wrong in (None,dict(place,step=7),dict(place,step=True),dict(place,done=1),dict(place,missed=['a']*121),dict(place,total=141),dict(place,missed=[1]),dict(place,level='expert'),dict(place,level=None),dict(place,at=1),dict(place,at='a'*201)):
                self.assertEqual(self.post(member,path,dict(action='scrap_progress',id=scrap['id'],lesson=wrong)).status_code,400)
            self.assertEqual(self.post(member,path,dict(action='scrap_progress',id=scrap['id'],lesson=dict(place,step=139,total=140,missed=['word'+str(i) for i in range(120)]))).status_code,200)
            self.assertEqual(self.post(member,path,dict(action='scrap_progress',id=scrap['id'],lesson=dict(place,extra='x'))).status_code,200)
            with studio.db() as db:
                kept=next(r for r in studio.studio_read(db,'scrap','student_a') if r['id']==scrap['id'])
            # The place joins the scrap without touching its memo or text.
            self.assertEqual((kept['lesson'],kept['memo'],kept['text']),(place,'my memo',excerpt))
            with studio.db() as db:
                row=next(r for r in studio.studio_read(db,'vocab','student_a') if r['id']==vocab['id'])
                from studio_vocab_review import mastered_vocab_ids
                self.assertIn(vocab['id'], mastered_vocab_ids(db,'student_a'))
                self.assertEqual(row['source_id'],material)
                row=next(r for r in studio.studio_read(db,'scrap','student_a') if r['id']==scrap['id'])
                self.assertEqual(row['memo'],'my memo')
                self.assertEqual(row['text'],excerpt)
            def current_vocab():
                return next(r for r in member.get('/api/studio/workspace').json['items'] if r['id']==vocab['id'])
            self.assertTrue(current_vocab()['mastered'])
            self.assertEqual(self.post(member,path,dict(action='vocab_review',id=vocab['id'],mastered=False)).status_code,200)
            self.assertFalse(current_vocab()['mastered'])
        finally:
            with studio.db() as db:
                db.execute("DELETE FROM studio_items WHERE id=? OR json_extract(payload,'$.expression')=? OR json_extract(payload,'$.text')=?",(material,expression,excerpt))

    def test_toofish_aggregate_engagement_is_admin_only_and_transactional(self):
        from studio_items import studio_save
        guest, member, other, admin = self.studio.app.test_client(), self.member(), self.member('student_b'), self.teacher()
        endpoint, admin_endpoint, action = '/api/daily-beatitudes/view', '/api/admin/daily-beatitudes', '/api/studio/action'
        post, draft, another = 'engagement-post', 'engagement-draft', 'engagement-other'
        slide = dict(id='e'*32, name='test.jpg')
        base = dict(title='Engagement fixture', content='Test', category='Daily English', source='직접 작성', published=True)
        with self.studio.db() as c:
            for ident, payload in ((post, dict(base, slides=[slide])), (draft, dict(base, published=False)), (another, base)):
                studio_save(c, 'daily_marketing', 'public_marketing', payload, ident)
            studio_save(c, 'scrap', 'student_b', dict(source_type='slide', slide=slide), 'engagement-legacy-slide')
        def cleanup():
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE id LIKE 'engagement-%' OR (kind='scrap' AND (json_extract(payload,'$.post_id')=? OR json_extract(payload,'$.source_id')=?)) OR (kind='vocab' AND json_extract(payload,'$.expression') LIKE 'fixture-engagement-%')", ('daily:'+post, post))
        self.addCleanup(cleanup)
        def stats(ident=post):
            return next(p['engagement'] for p in admin.get(admin_endpoint).json['posts'] if p['id']==ident)
        self.assertEqual(stats(), dict(views=0, scrappers=1, vocabulary_adds=0))
        for client in (guest, member, other):
            self.assertEqual(client.get(admin_endpoint).status_code, 403)
            self.assertTrue(all('engagement' not in p for p in client.get('/api/daily-beatitudes').json['posts']))
        self.assertEqual(guest.post(endpoint, json={'post_id':post}).status_code,403)
        for client in (guest, member, admin):
            self.assertEqual(self.post(client,endpoint,dict(post_id=post)).json,dict(ok=True))
        guest.set_cookie('blissful_analytics_excluded','1')
        self.assertEqual(self.post(guest,endpoint,dict(post_id=post)).status_code,200)
        guest.delete_cookie('blissful_analytics_excluded')
        for ident in (draft,'does-not-exist'):
            self.assertEqual(self.post(guest,endpoint,dict(post_id=ident)).status_code,404)
        self.assertEqual(stats()['views'],2)
        for data in (dict(action='daily_scrap_add',post_id=post), dict(action='slide_scrap_add',post_id=post,slide_id=slide['id'])):
            self.assertEqual(self.post(member,action,data).json,dict(ok=True))
            self.assertTrue(self.post(member,action,data).json['already_saved'])
        self.assertEqual(stats()['scrappers'],2)
        def word(client, expression, kind='toofish', ident=post):
            return self.post(client, action, dict(action='vocab_add',expression='fixture-engagement-'+expression,source_kind=kind,source_id=ident))
        self.assertEqual(word(member,'one').json,dict(ok=True))
        self.assertTrue(word(member,'one').json['already_saved'])
        self.assertEqual(word(other,'one').status_code,200)
        self.assertEqual(word(member,'unknown',ident='does-not-exist').status_code,404)
        self.assertEqual(word(member,'draft',ident=draft).status_code,404)
        self.assertEqual(word(member,'stolen','toofish_scrap','engagement-legacy-slide').status_code,404)
        self.assertEqual(word(other,'copy','toofish_scrap','engagement-legacy-slide').status_code,200)
        self.assertEqual(stats(),dict(views=2,scrappers=2,vocabulary_adds=3))
        self.assertEqual(stats(another),dict(views=0,scrappers=0,vocabulary_adds=0))
        with self.studio.db() as c:
            c.execute("DELETE FROM studio_items WHERE kind='vocab' AND json_extract(payload,'$.expression')='fixture-engagement-one'")
            c.execute("DELETE FROM studio_items WHERE owner='student_a' AND kind='scrap' AND (json_extract(payload,'$.post_id')=? OR json_extract(payload,'$.source_id')=?)", ('daily:'+post,post))
            c.execute("UPDATE studio_items SET payload=json_set(payload,'$.published',json('false')) WHERE id=?",(post,))
        self.assertEqual(stats(),dict(views=2,scrappers=1,vocabulary_adds=3))
        self.assertEqual(self.post(member,endpoint,dict(post_id=post)).status_code,404)
        self.assertEqual(word(other,'withdrawn-copy','toofish_scrap','engagement-legacy-slide').status_code,200)
        self.assertEqual(stats()['vocabulary_adds'],4)
        self.assertEqual(self.post(admin,'/api/admin/daily-beatitudes/delete',dict(id=post)).status_code,200)
        with self.studio.db() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM toofish_post_stats WHERE post_id=?",(post,)).fetchone())

    def test_notebook_reads_once_and_retains_section_order(self):
        studio = self.studio
        owner = 'student_a'
        with studio.db() as db:
            db.execute('BEGIN')
            studio.studio_save(db, 'scrap', owner, dict(title='Saved by A'), 'notebook-query-fixture')
            expected = studio.studio_read(db,'vocab',owner) + studio.studio_read(db,'scrap',owner)
            statements = []
            db.set_trace_callback(statements.append)
            try:
                result = studio.notebook_items(db,owner)
            finally:
                db.set_trace_callback(None)
                db.rollback()
            self.assertEqual(result,expected)
            self.assertEqual(len(statements),1)

    def test_three_megabyte_uploads_are_accepted_with_formatted_text(self):
        import base64
        from studio_accounting_validation import receipt_payload
        from studio_items import studio_attachment
        limit = 3 * 1024 * 1024
        encoded = lambda size: base64.b64encode(b'x' * size).decode()
        teacher, path = self.teacher(), '/api/admin/material-library'
        rich = '<p>' + 'a' * 1400000 + '</p>'
        saved = self.post(teacher, path, dict(action='save', title='Limit fixture', text='Text', rich=rich,
                                              attachment=dict(name='limit.pdf', data=encoded(limit))))
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(self.post(teacher, path, dict(action='delete', ids=[saved.json['id']])).status_code, 200)
        self.assertEqual(self.post(teacher, path, dict(action='save', title='Too large', text='',
                         attachment=dict(name='large.pdf', data=encoded(limit + 1)))).status_code, 400)
        with self.assertRaisesRegex(ValueError, '3 MB'):
            studio_attachment(dict(attachment=dict(name='large.pdf', data=encoded(limit + 1))))
        pdf = lambda size: base64.b64encode(b'%PDF-' + b'x' * (size - 5)).decode()
        self.assertEqual(len(receipt_payload(dict(receipt=pdf(limit), receipt_name='r.pdf'))[2]), limit)
        with self.assertRaisesRegex(ValueError, '3 MB'):
            receipt_payload(dict(receipt=pdf(limit + 1), receipt_name='r.pdf'))

    def test_every_teacher_form_keeps_several_files_under_its_own_access_rule(self):
        import base64
        teacher, member, other, guest = self.teacher(), self.member(), self.member('student_b'), self.studio.app.test_client()
        up = '/api/admin/attachment-file'
        b64 = lambda text: base64.b64encode(text.encode()).decode()

        def upload(name, text):
            result = self.post(teacher, up, dict(name=name, data=b64(text)))
            self.assertEqual(result.status_code, 200, result.json)
            return result.json['id']

        for client in (member, guest):
            self.assertEqual(self.post(client, up, dict(name='a.pdf', data=b64('a'))).status_code, 403)
        for bad in (dict(name='a.exe', data=b64('a')), dict(name='a.pdf', data=''), {}):
            self.assertEqual(self.post(teacher, up, bad).status_code, 400)
        one, two, three = upload('one.pdf', '%PDF-one'), upload('둘째.txt', 'two'), upload('three.txt', 'three')
        text = lambda response: base64.b64decode(response.json['attachment']['data']).decode()
        deferred = {'X-Studio-Attachments': 'deferred'}
        materials, library, action = '/api/studio/materials', '/api/admin/material-library', '/api/studio/action'
        made = []
        try:
            # Lesson material: list, search, open and edit.
            saved = self.post(teacher, materials, dict(owner='student_a', title='', text='', attachment_files=[one, two]))
            self.assertEqual(saved.status_code, 200, saved.json)
            ident = saved.json['id']; made.append(ident)
            row = member.get(materials + '?q=둘째').json['items'][0]
            self.assertEqual((row['id'], row['attachment']), (ident, dict(name='one.pdf', count=2)))
            shown = member.get(materials + '?id=' + ident, headers=deferred).json['item']['attachment']
            self.assertEqual(shown, dict(name='one.pdf', material_id=ident, more=[dict(id=two, name='둘째.txt')]))
            path = '/api/studio/attachment?material_id=' + ident
            self.assertEqual([text(member.get(path)), text(member.get(path + '&file=' + two))], ['%PDF-one', 'two'])
            self.assertEqual([other.get(path + '&file=' + two).status_code, member.get(path + '&file=' + three).status_code,
                              guest.get(path + '&file=' + two).status_code], [404, 404, 403])
            # The student's own title survives a teacher's edit and is never shown to the teacher.
            rename = lambda client, title: self.post(client, materials, dict(action='rename', id=ident, title=title)).status_code
            self.assertEqual([rename(other, 'Mine'), rename(member, 'My book')], [404, 200])
            change = dict(owner='student_a', id=ident, title='Book', text='', attachment_files=['current', two, three])
            self.assertEqual(self.post(teacher, materials, change).status_code, 200)
            detail = lambda client, extra='': client.get(materials + '?id=' + ident + extra, headers=deferred).json['item']
            self.assertEqual((detail(member)['title'], detail(member)['original_title']), ('My book', 'Book'))
            self.assertEqual(member.get(materials + '?q=My book').json['items'][0]['title'], 'My book')
            self.assertEqual((detail(teacher, '&owner=student_a')['title'],
                              teacher.get(materials + '?owner=student_a').json['items'][0]['title']), ('Book', 'Book'))
            self.assertNotIn('student_title', detail(teacher, '&owner=student_a'))
            self.assertEqual((rename(member, ' '), detail(member)['title']), (200, 'Book'))

            # Library copies, assignments and lesson notes carry every file.
            source = self.post(teacher, library, dict(action='copy_sent', owner='student_a', id=ident)).json['id']; made.append(source)
            self.assertEqual(next(r for r in teacher.get(library + '?q=three').json['items'] if r['id'] == source)['files'], 3)
            note = self.post(teacher, action, dict(action='historical_note', owner='student_a', lesson_date='2026-01-02',
                             text='', attachment_files=[three], library_material_id=source))
            self.assertEqual(note.status_code, 200, note.json)
            note_id = note.json['note_id']; made.append(note_id)
            self.assertEqual([note.json['attachment']['name'], *(f['name'] for f in note.json['attachment']['more'])],
                             ['three.txt', 'one.pdf', '둘째.txt'])
            item = next(r for r in member.get('/api/studio/workspace', headers=deferred).json['items'] if r['id'] == note_id)
            self.assertEqual(item['attachment']['more'], note.json['attachment']['more'])
            self.assertEqual(text(member.get('/api/studio/attachment?note_id=%s&file=%s' % (note_id, two))), 'two')
            cleared = self.post(teacher, action, dict(action='historical_note', owner='student_a', booking=note.json['booking'],
                                lesson_date='2026-01-02', text='Kept', attachment_files=[], library_material_id=source))
            self.assertIsNone(cleared.json['attachment'])

            # Community posts and scraps follow the post's visibility.
            post = dict(title='Files', content='Text', category='General', visibility='members', shareable=False,
                        attachment_files=[one, two])
            board = self.post(teacher, '/api/admin/board/save', post).json['id']
            read = '/api/post-attachment?board_id=%s&file=%s' % (board, two)
            self.assertEqual((text(member.get(read)), guest.get(read).status_code), ('two', 404))
            self.assertEqual(self.post(member, action, dict(action='scrap_add', post_id=board)).status_code, 200)
            scrap = next(r for r in member.get('/api/studio/workspace').json['items'] if r['kind'] == 'scrap' and r['post_id'] == board)
            made.append(scrap['id'])
            self.assertEqual(self.post(teacher, '/api/admin/board/save', dict(post, id=board, visibility='private')).status_code, 200)
            self.assertEqual(member.get(read).status_code, 404)
            kept = '/api/studio/attachment?scrap_id=%s&file=%s' % (scrap['id'], two)
            self.assertEqual((text(member.get(kept)), other.get(kept).status_code), ('two', 404))
            self.assertEqual(self.post(teacher, '/api/admin/board/delete', dict(id=board)).status_code, 200)
            daily = dict(source='직접 작성', category='오늘의 영어', title='Daily', content='Text', published=True, cta=False,
                         attachment_files=[one, two])
            from studio_daily_posts import DAILY_CATEGORIES
            daily['category'] = sorted(DAILY_CATEGORIES)[0]
            saved = self.post(teacher, '/api/admin/daily-beatitudes/save', daily)
            self.assertEqual(saved.status_code, 200, saved.json)
            made.append(saved.json['id'])
            read = '/api/post-attachment?daily_id=%s&file=%s' % (saved.json['id'], two)
            self.assertEqual(text(guest.get(read)), 'two')
            self.assertEqual(self.post(teacher, '/api/admin/daily-beatitudes/save', dict(daily, id=saved.json['id'], published=False)).status_code, 200)
            self.assertEqual((guest.get(read).status_code, text(teacher.get(read))), (404, 'two'))

            # Toofish slides follow the post too, and give its shared link a picture.
            from test_post_slides import picture
            slide = self.post(teacher, '/api/admin/attachment-file', dict(name='01.jpg', data=base64.b64encode(picture()).decode())).json['id']
            url = '/api/post-slide/%s/%s' % (saved.json['id'], slide)
            for published, status in ((False, 404), (True, 200)):
                self.assertEqual(self.post(teacher, '/api/admin/daily-beatitudes/save', dict(daily, id=saved.json['id'], published=published, slides=[slide])).status_code, 200)
                self.assertEqual((guest.get(url).status_code, teacher.get(url).data), (status, picture()))
            self.assertEqual(guest.get(url).mimetype, 'image/jpeg')
            self.assertEqual(guest.get('/api/post-slide/%s/%s' % (saved.json['id'], one)).status_code, 404)
            self.assertIn(url, guest.get('/public/beatitudes/' + saved.json['id']).get_data(as_text=True))

            # Background music: checked on save, kept by an older form, removed on request.
            clip = dict(track='usuan1100772', start=5, length=30)
            shown = lambda: next(p for p in guest.get('/api/daily-beatitudes').json['posts'] if p['id'] == saved.json['id'])['music']
            save = lambda **music: self.post(teacher, '/api/admin/daily-beatitudes/save', dict(daily, id=saved.json['id'], **music))
            for sent, kept in ((dict(music=clip), clip), ({}, clip), (dict(music=dict(track='apple:1234567')), dict(track='apple:1234567')), (dict(music=None), None)):
                self.assertEqual(save(**sent).status_code, 200)
                self.assertEqual(shown(), kept)
            for bad in ('x', {}, dict(track='none'), dict(clip, start=-1), dict(clip, length=99999), dict(track='https://example.com/a.mp3')):
                self.assertEqual(save(music=bad).status_code, 400)

            # One picture with its words can be kept by a member, and outlives the post.
            note = dict(text='He hesitates.', meaning='망설여요.', words=[dict(expression='hesitate', meaning='망설이다')])
            self.assertEqual(save(slides=[slide], slide_notes=[note]).status_code, 200)
            self.assertEqual(save(slides=[slide]).status_code, 200)
            listed = lambda who: next(p for p in who.get('/api/daily-beatitudes').json['posts'] if p['id'] == saved.json['id'])
            self.assertEqual(listed(guest)['slides'][0], dict(id=slide, name='01.jpg', **note))
            for bad in ([note, note], 'x', [dict(words='x')], [dict(words=[dict(expression='a')])], [dict(text='x' * 601)]):
                self.assertEqual(save(slides=[slide], slide_notes=bad).status_code, 400)
            keep = dict(action='slide_scrap_add', post_id=saved.json['id'], slide_id=slide)
            self.assertEqual(self.post(member, '/api/studio/action', dict(keep, slide_id='0' * 32)).status_code, 404)
            self.assertEqual(self.post(member, '/api/studio/action', keep).json, {'ok': True})
            self.assertEqual(self.post(member, '/api/studio/action', keep).json, {'ok': True, 'already_saved': True})
            self.assertEqual((listed(member)['scrapped_slides'], listed(guest)['scrapped_slides']), ([slide], []))
            self.assertEqual(save(slides=[]).status_code, 200)
            self.assertEqual(self.post(member, '/api/studio/action', keep).status_code, 404)
            with self.studio.db() as c:
                kept = c.execute("SELECT id FROM studio_items WHERE kind='scrap' AND json_extract(payload,'$.slide.id')=?", (slide,)).fetchone()['id']
            view = '/api/studio/scrap-slide/' + kept
            self.assertEqual((member.get(view).data, teacher.get(view).status_code, guest.get(view).status_code), (picture(), 200, 403))
            self.assertEqual(self.post(member, '/api/studio/action', dict(action='scrap_delete', id=kept)).status_code, 200)
            self.assertEqual(member.get(view).status_code, 404)

            # Accounting receipts.
            entry = dict(kind='expense', day='2026-01-02', description='Several receipts', category='Other', amount=1000,
                         vat=None, method='Card', reference='', fees=0, recurring=False)
            ledger = '/api/admin/accounting/entry'
            second = upload('second.pdf', '%PDF-second')
            self.assertEqual(self.post(teacher, ledger, dict(entry, attachment_files=[one, two])).status_code, 400)
            self.assertEqual(self.post(teacher, ledger, dict(entry, attachment_files=[one, second])).status_code, 200)
            find = lambda: next(r for r in teacher.get('/api/admin/accounting?month=2026-01').json['entries']
                                if r['description'] == 'Several receipts' and r['voided'] is None)
            first = find()
            self.assertEqual(json.loads(first['receipt_more']), [dict(id=second, name='second.pdf')])
            receipt = lambda ident, extra='': teacher.get('/api/admin/accounting/receipt/' + ident + extra)
            self.assertEqual([receipt(first['id']).data, receipt(first['id'], '?file=' + second).data], [b'%PDF-one', b'%PDF-second'])
            self.assertEqual([receipt(first['id'], '?file=' + three).status_code,
                              member.get('/api/admin/accounting/receipt/' + first['id'] + '?file=' + second).status_code], [404, 403])
            # Editing without touching the receipts keeps both; removing the first promotes the second.
            self.assertEqual(self.post(teacher, ledger, dict(entry, action='edit_entry', id=first['id'], amount=2000)).status_code, 200)
            self.assertEqual(json.loads(find()['receipt_more']), [dict(id=second, name='second.pdf')])
            self.assertEqual(self.post(teacher, ledger, dict(entry, action='edit_entry', id=find()['id'], attachment_files=[second])).status_code, 200)
            self.assertEqual((find()['receipt_name'], find()['receipt_more']), ('second.pdf', ''))
        finally:
            with self.studio.db() as db:
                db.execute("DELETE FROM accounting_entries WHERE description='Several receipts'")
                db.executemany('DELETE FROM studio_items WHERE id=?', [(i,) for i in made])

    def test_student_note_changes_and_material_reads_are_scoped(self):
        studio, owner = self.studio, 'student_a'
        member, other = self.member(), self.member('student_b')
        path = '/api/studio/action'
        note, material, second = ('scoped-edit-note','scoped-edit-material','scoped-edit-second')
        annot = dict(action='lesson_annotation', note_id=material, revision='edition-1',
                     marks=[dict(start=0,end=8,type='highlight',unused='field')])
        edit = dict(action='student_lesson_note_edit', note_id=note, text='My edits', hw_today='My homework')
        try:
            with studio.db() as db:
                for ident, kind in ((note,'note'), (material,'lesson_material'), (second,'lesson_material')):
                    studio.studio_save(db, kind, owner, dict(text='Original', title='Fixture'), ident)
                for i in range(25):
                    source = material if i == 0 else second
                    studio.studio_save(db, 'vocab', owner, dict(expression='word', material_id=source), 'scoped-edit-v'+str(i))
                    if i:
                        studio.studio_save(db, 'lesson_annotation', owner, dict(note_id=second), 'scoped-edit-a'+str(i))
            self.assertEqual(self.post(other,path,dict(annot,owner=owner)).status_code,404)
            self.assertEqual(self.post(other,path,dict(edit,owner=owner)).status_code,404)
            self.assertEqual(self.post(self.teacher(),path,dict(annot,owner=owner)).status_code,403)
            self.assertEqual(self.post(member,path,dict(edit,note_id=material)).status_code,404)
            self.assertEqual(self.post(member,path,edit).status_code,200)
            with studio.db() as db:
                studio.studio_save(db,'note',owner,dict(text='Teacher changed this later',title='Fixture'),note)
            self.assertEqual(self.post(member,path,dict(edit,text='Revision')).status_code,200)
            # The student's own version never reaches the teacher's workspace.
            kinds = lambda client: {r['kind'] for r in client.get('/api/studio/workspace').json['items']}
            self.assertIn('student_lesson_note_edit', kinds(member))
            self.assertNotIn('student_lesson_note_edit', kinds(self.teacher()))
            self.assertEqual(self.post(member,path,annot).status_code,200)
            self.assertEqual(self.post(member,path,dict(annot,marks=[dict(start=False,end=1,type='underline')])).status_code,400)
            original = studio.studio_read
            decoded = {}
            def counted(db, kind=None, *args, **kwargs):
                rows = original(db, kind, *args, **kwargs)
                decoded[kind] = len(rows)
                return rows
            url = '/api/studio/materials?id=' + material
            with patch('studio_materials.studio_read', counted):
                response = member.get(url)
            self.assertEqual(response.status_code,200)
            self.assertEqual([r['id'] for r in response.json['student_notes']], ['scoped-edit-v0'])
            annotation, = response.json['annotations']
            self.assertEqual(annotation['marks'], [dict(start=0,end=8,type='highlight')])
            self.assertEqual(self.teacher().get(url+'&owner='+owner).json['annotations'], [])
            self.assertEqual(other.get(url).status_code,404)
            self.assertEqual(self.post(member,path,dict(annot,marks=[])).status_code,200)
            with studio.db() as db:
                edits = [r for r in original(db,'student_lesson_note_edit',owner) if r.get('note_id') == note]
                self.assertEqual([(r['text'],r['hw_today']) for r in edits], [('Revision','My homework')])
                self.assertEqual(edits[0]['base'], dict(text='Original',hw_previous='',hw_today=''))
                self.assertFalse(db.execute('SELECT 1 FROM studio_items WHERE id=?',(annotation['id'],)).fetchone())
                self.assertEqual(db.execute("SELECT json_extract(payload,'$.text') FROM studio_items WHERE id=?",
                                            (note,)).fetchone()[0], 'Teacher changed this later')
            self.assertEqual({k:decoded[k] for k in ('vocab','lesson_annotation')}, {'vocab':1,'lesson_annotation':1})
        finally:
            with studio.db() as db:
                db.execute("DELETE FROM studio_items WHERE owner=? AND (id LIKE 'scoped-edit-%' OR "
                           "(kind IN ('student_lesson_note_edit','lesson_annotation') AND json_extract(payload,'$.note_id') IN (?,?)))",
                           (owner,note,material))

    def test_booked_note_update_preserves_attachment_and_owner(self):
        studio = self.studio
        teacher, member = self.teacher(), self.member()
        path = '/api/studio/action'
        booking = 'note-save-fixture'
        data = dict(action='note', owner='student_a', booking=booking, title='First title',
                    text='Lesson', hw_previous='Previous', hw_today='Today', teaching_materials='Unit 2',
                    attachment={'name':'fixture.txt', 'data':'c2F2ZWQ='})
        def saved(db):
            return [n for n in studio.studio_read(db, 'note', 'student_a') if n.get('booking') == booking]
        try:
            with studio.db() as db:
                db.execute("""INSERT INTO bookings(id,student_id,date,start,end,status)
                              VALUES(?,?,'2026-12-14','14:00','14:25','demo')""", (booking, 'student_a'))
            with patch('studio_notice_visibility.queue_content_notification') as notify:
                self.assertEqual(self.post(member, path, data).status_code, 403)
                self.assertEqual(self.post(teacher, path, dict(data, owner='student_b')).status_code, 400)
                self.assertEqual(self.post(teacher, path, data).status_code, 200)
                with studio.db() as db:
                    original, = saved(db)
                    db.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (booking,))
                self.assertEqual(self.post(teacher, path, dict(action='note', owner='student_a',
                                                               booking=booking, text='Revision')).status_code, 200)
                notify.assert_called_once()
                self.assertEqual(notify.call_args.args[1:], ('lesson_note_notice', original['id'], 'student_a'))
            with studio.db() as db:
                updated, = saved(db)
                for key in ('id','owner','created','title','attachment','hw_previous','hw_today','teaching_materials'):
                    self.assertEqual(original[key], updated[key], key)
                self.assertEqual(updated['text'], 'Revision')
                self.assertTrue(studio.teacher_note_allowed(db, 'student_a', booking))
                self.assertFalse(studio.teacher_note_allowed(db, 'student_b', booking))
        finally:
            with studio.db() as db:
                for row in saved(db):
                    db.execute("DELETE FROM studio_items WHERE kind='note' AND owner='student_a' AND id=?", (row['id'],))
                db.execute('DELETE FROM bookings WHERE id=?', (booking,))

    def test_lesson_materials_are_optional_and_preserved(self):
        s=self.studio
        teacher=self.teacher()
        member=self.member()
        path='/api/studio/action'
        payload={'action':'historical_note','owner':'student_a','lesson_date':'2026-12-01','title':'Material note','text':'','teaching_materials':'English File, Unit 3, pp. 20–21'}
        try:
            self.assertEqual(self.post(teacher,path,payload).status_code,200)
            with s.db() as c:
                note=next(n for n in s.studio_read(c,'note','student_a') if n['title']=='Material note')
            self.assertEqual(note['teaching_materials'],payload['teaching_materials'])
            self.assertTrue(any(n.get('teaching_materials')==payload['teaching_materials'] for n in member.get('/api/studio/workspace').get_json()['items']))
            self.assertFalse(any(n.get('teaching_materials')==payload['teaching_materials'] for n in self.member('student_b').get('/api/studio/workspace').get_json()['items']))
            update=dict(payload,booking=note['booking'],text='Updated note')
            del update['teaching_materials']
            self.assertEqual(self.post(teacher,path,update).status_code,200)
            with s.db() as c:
                self.assertEqual(next(n for n in s.studio_read(c,'note','student_a') if n['id']==note['id'])['teaching_materials'],payload['teaching_materials'])
            self.assertEqual(self.post(teacher,path,dict(update,teaching_materials='x'*501)).status_code,400)
            draft_path='/api/admin/lesson-note-draft'
            key={'owner':'student_a','booking':note['booking']}
            self.assertEqual(self.post(member,draft_path,dict(key,action='get')).status_code,403)
            saved=self.post(teacher,draft_path,dict(key,action='save',expected=0,draft={'text':'Draft','teaching_materials':'Draft book'}))
            self.assertEqual(saved.status_code,200,saved.get_json())
            self.assertEqual(saved.get_json()['draft']['teaching_materials'],'Draft book')
            version=saved.get_json()['version']
            legacy=self.post(teacher,draft_path,dict(key,action='save',expected=version,draft={'text':'Old client draft'}))
            self.assertEqual(legacy.status_code,200,legacy.get_json())
            self.assertEqual(legacy.get_json()['draft']['teaching_materials'],'Draft book')
            self.assertEqual(self.post(teacher,draft_path,dict(key,action='save',expected=version,draft={'text':'Stale'})).status_code,409)
            self.assertEqual(self.post(teacher,draft_path,dict(key,action='version',version=version)).get_json()['draft']['teaching_materials'],'Draft book')
            with s.db() as c:
                published=next(n for n in s.studio_read(c,'note','student_a') if n['id']==note['id'])
            self.assertEqual(published['teaching_materials'],payload['teaching_materials'])
        finally:
            with s.db() as c:
                for n in s.studio_read(c,'note','student_a'):
                    if n.get('title')=='Material note':
                        c.execute("DELETE FROM lesson_note_drafts WHERE owner=? AND booking=?",('student_a',n['booking']))
                        c.execute("DELETE FROM studio_items WHERE id=?",(n['id'],))

    def test_teacher_reading_voice_is_private_and_persistent(self):
        s=self.studio
        teacher=self.teacher()
        member=self.member()
        guest=s.app.test_client()
        path='/api/admin/speech-voice'
        for client in (member,guest):
            self.assertEqual(client.get(path).status_code,403)
            self.assertEqual(self.post(client,path,{'voice':'device:microsoft'}).status_code,403)
        with s.db() as c:
            original=s.teacher_reading_voice(c)
        try:
            self.assertEqual(self.post(teacher,path,{'voice':'invalid'}).status_code,400)
            response=self.post(teacher,path,{'voice':'device:microsoft'})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.get_json()['voice'],'device:microsoft')
            self.assertIn('no-store',response.headers['Cache-Control'])
            self.assertEqual(self.teacher().get(path).get_json()['voice'],'device:microsoft')
            with s.app.test_request_context():
                self.assertNotIn('teacher_speech_voice',s.studio_session_snapshot())
            with s.app.test_request_context():
                from flask import session
                session['teacher']=True
                self.assertEqual(s.studio_session_snapshot()['teacher_speech_voice'],'device:microsoft')
        finally:
            with s.db() as c:
                c.execute('UPDATE teacher_identity SET speech_voice=? WHERE id=1',(original,))

    def test_reader_policy_overview_privacy_and_review_schedule(self):
        from studio_documents import reader_library_store
        s=self.studio
        teacher=self.teacher(); alice=self.member(); bob=self.member('student_b')
        self.assertEqual(s.BUNDLE_PRICES[(50,8)],370000)
        self.assertEqual(s.BUNDLE_PRICES[(100,4)],360000)
        self.assertEqual(alice.get('/api/admin/reader/policy').status_code,403)
        self.assertEqual(self.post(teacher,'/api/admin/reader/policy',dict(student_limit=0,teacher_limit=200)).status_code,400)
        try:
            self.assertEqual(self.post(teacher,'/api/admin/reader/policy',dict(student_limit=2,teacher_limit=100)).status_code,200)
            with s.db() as c:
                stamp=time.time()-84*86400
                ident=reader_library_store(c,'student_a','expiry-test.txt',b'expiry-test',[{'page':1,'text':'test','source':'text'}],stamp)
                s.studio_save(c,'mistake','student_a',dict(key='review-test',before='I am agree',after='I agree',source_day=s.now().date().isoformat(),next_review=s.now().date().isoformat()),'review-test')
            own=alice.get('/api/reader/library').get_json()
            self.assertEqual(own['limit'],2)
            self.assertIn(ident,[r['id'] for r in own['expiring']])
            self.assertNotIn(ident,[r['id'] for r in bob.get('/api/reader/library').get_json()['items']])
            self.assertEqual(self.post(bob,'/api/reader/library',dict(action='open',id=ident)).status_code,404)
            overview=alice.get('/api/learning/overview')
            self.assertEqual(overview.status_code,200,overview.get_json())
            self.assertEqual(overview.get_json()['expiring_count'],1)
            self.assertEqual(bob.get('/api/learning/overview').get_json()['expiring_count'],0)
            self.assertEqual(self.post(bob,'/api/learning/mistakes',dict(action='review',id='review-test',remembered=True)).status_code,404)
            self.assertEqual(self.post(alice,'/api/learning/mistakes',dict(action='review',id='review-test',remembered=True)).status_code,200)
            self.assertEqual(self.post(alice,'/api/learning/mistakes',dict(action='review',id='review-test',remembered=True)).status_code,409)
        finally:
            with s.db() as c:
                c.execute("DELETE FROM reader_library WHERE name='expiry-test.txt'")
                c.execute("DELETE FROM studio_items WHERE id='review-test'")
                c.execute("UPDATE reader_library_policy SET student_limit=30,teacher_limit=200 WHERE id=1")

    @patch('studio_request_context.now')
    def test_mistake_archive_and_four_review_dates(self, clock):
        from datetime import datetime, timedelta
        from studio_mistake_review import save_mistakes

        path = '/api/learning/mistakes'
        member, other = self.member(), self.member('student_b')
        start = datetime.fromisoformat('2026-12-19T10:00:00+09:00')
        clock.return_value = start
        day = start.date().isoformat()
        candidates = [dict(key='archive-test', before='I go', after='I went', priority=True)]

        def check(offset, stage, archived, next_offset, bucket):
            clock.return_value = start + timedelta(days=offset)
            item, = member.get(path).json['items']
            self.assertIs(item['archived'], archived)
            self.assertIs(item['mastered'], stage == 4)
            self.assertEqual(item['review_stage'], stage)
            date = (start + timedelta(days=next_offset)).date().isoformat() if next_offset else ''
            self.assertEqual(item['next_review'], date)
            overview = member.get('/api/learning/overview').json
            counts = dict(due=0, waiting=0, completed=0, stages=[0]*5)
            counts['stages'][stage]=1
            counts[bucket] = 1
            self.assertEqual(overview['mistake_progress'], counts)
            self.assertEqual(overview['mistakes_due'], counts['due'])
            return item['id']

        try:
            with self.studio.db() as c:
                self.assertEqual(save_mistakes(c, 'student_a', day, candidates), 1)
            ident = check(0, 0, False, 1, 'waiting')
            review = dict(action='review', id=ident, remembered=True)
            self.assertEqual(self.post(member, path, review).status_code, 409)
            self.assertEqual(other.get(path).json['items'], [])
            self.assertEqual(other.get('/api/learning/overview').json['mistake_progress'], dict(due=0, waiting=0, completed=0, stages=[0]*5))
            check(1, 0, False, 1, 'due')
            self.assertEqual(self.post(other, path, review).status_code, 404)
            self.assertEqual(self.post(member, path, dict(review, remembered=1)).status_code, 400)
            self.assertEqual(self.post(member, path, review).status_code, 200)
            self.assertEqual(self.post(member, path, review).status_code, 409)
            check(1, 1, True, 8, 'waiting')
            with self.studio.db() as c:
                self.assertEqual(save_mistakes(c, 'student_a', day, candidates, source_vocab_id='student_a-vocab'), 0)
            check(7, 1, True, 8, 'waiting')
            self.assertEqual(self.post(member, path, review).status_code, 409)
            check(8, 1, True, 8, 'due')
            self.assertEqual(self.post(member, path, review).status_code, 200)
            check(8, 2, True, 29, 'waiting')
            check(28, 2, True, 29, 'waiting')
            self.assertEqual(self.post(member, path, review).status_code, 409)
            check(29, 2, True, 29, 'due')
            self.assertEqual(self.post(member, path, review).status_code, 200)
            check(29, 3, True, 59, 'waiting')
            check(58, 3, True, 59, 'waiting')
            self.assertEqual(self.post(member, path, review).status_code, 409)
            check(59, 3, True, 59, 'due')
            self.assertEqual(self.post(member, path, review).status_code, 200)
            check(59, 4, True, None, 'completed')
            self.assertEqual(self.post(member, path, dict(review, remembered=False)).status_code, 409)
        finally:
            with self.studio.db() as c:
                c.execute("""DELETE FROM studio_items WHERE owner='student_a' AND kind='mistake'
                             AND json_extract(payload,'$.key')='archive-test'""")

    def test_five_r_saved_month_cohorts_match_owner_scoped_lists(self):
        from datetime import datetime
        member,other=self.member(),self.member('student_b')
        nov=datetime.fromisoformat('2026-11-30T23:59:59+09:00').timestamp()
        dec=datetime.fromisoformat('2026-12-01T00:00:00+09:00').timestamp()
        ids=[]
        try:
            with self.studio.db() as c:
                for suffix,owner,created,stage in [('nov','student_a',nov,1),('nov-ms','student_a',nov*1000,4),('dec','student_a',dec,3),('other','student_b',nov,2)]:
                    ident='cohort-mistake-'+suffix;ids.append(ident)
                    self.studio.studio_save(c,'mistake',owner,dict(key=ident,before='I go',after='I went',source_day='2026-12-01',review_stage=stage,review_cycle=5,next_review='2099-01-01'),ident)
                    c.execute('UPDATE studio_items SET created=? WHERE id=?',(created,ident))
                    ident='cohort-vocab-'+suffix;ids.append(ident)
                    self.studio.studio_save(c,'vocab',owner,dict(expression=ident),ident)
                    c.execute('UPDATE studio_items SET created=? WHERE id=?',(created,ident))
            path='/api/learning/mistakes?month=2026-11'
            data=member.get(path).json
            self.assertEqual(data['progress']['stages'],[0,1,0,0,1])
            self.assertEqual({r['id'] for r in data['items']},{'cohort-mistake-nov','cohort-mistake-nov-ms'})
            self.assertEqual(other.get(path).json['progress']['stages'],[0,0,1,0,0])
            self.assertEqual(member.get('/api/learning/mistakes?month=2026-12').json['progress']['stages'][3],1)
            self.assertEqual(member.get('/api/learning/mistakes?month=2026-13').status_code,400)
            cohorts=member.get('/api/learning/overview').json['review_cohorts']
            self.assertEqual(cohorts['mistake']['2026-11'],data['progress']['stages'])
            self.assertEqual(cohorts['vocab']['2026-11'],member.get('/api/learning/vocab-review?month=2026-11').json['stages'])
            self.assertEqual(cohorts['vocab']['2026-11'],[2,0,0,0,0])
        finally:
            with self.studio.db() as c:
                c.executemany('DELETE FROM studio_items WHERE id=?',[(ident,) for ident in ids])

    def test_current_review_periods_count_saved_or_reviewed_items(self):
        from datetime import date, datetime
        owner='review-period-fixture'
        member=self.member(owner)
        clock=datetime.fromisoformat('2026-12-22T09:00:00+09:00')
        stamp=lambda day:datetime.fromisoformat(day+'T12:00:00+09:00').timestamp()
        # suffix, save day, last review, stage
        rows=[('today','2026-12-22','',0),('week','2026-12-21','',0),('sunday','2026-12-20','',1),
              ('reviewed','2026-10-05','2026-12-22',3),('old','2026-10-06','2026-11-30',2)]
        expected={'today':[1,0,0,1,0],'this_week':[2,0,0,1,0],'month':[2,1,0,1,0],'all':[2,1,1,1,0],'2026-10':[0,0,1,1,0]}
        ids=[]
        try:
            with self.studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (owner,owner,owner+'@example.invalid','','unused',time.time(),1,self.studio.POLICY_VERSION))
                for suffix,saved,reviewed,stage in rows:
                    for kind in ('mistake','vocab'):
                        ident=f'period-{kind}-{suffix}';ids.append(ident)
                        payload=dict(expression=ident) if kind=='vocab' else dict(key=ident,before='I go',after='I went',source_day=saved,
                            review_stage=stage,review_cycle=5,next_review='2099-01-01',**({'last_review':reviewed} if reviewed else {}))
                        self.studio.studio_save(c,kind,owner,payload,ident)
                        c.execute('UPDATE studio_items SET created=? WHERE id=?',(stamp(saved),ident))
                    if stage:
                        c.execute('INSERT INTO vocab_review_schedule VALUES(?,?,?,?)',('period-vocab-'+suffix,stage,'2099-01-01',reviewed))
            with patch('studio_request_context.now',return_value=clock):
                overview=member.get('/api/learning/overview').json
                self.assertEqual(overview['progress_default'],'today')
                self.assertEqual(overview['progress_starts'],dict(today='2026-12-22',this_week='2026-12-21',month='2026-12-01'))
                for period,stages in expected.items():
                    for kind in ('mistake','vocab'):
                        self.assertEqual(overview['review_cohorts'][kind][period],stages,(kind,period))
                    # The opened list must match the count that was selected.
                    self.assertEqual(member.get('/api/learning/mistakes?month='+period).json['progress']['stages'],stages)
                    data=member.get('/api/learning/vocab-review?month='+period).json
                    self.assertEqual(data['stages'],stages)
                    self.assertEqual(data['months'],['2026-12','2026-10'])
                self.assertEqual(member.get('/api/learning/mistakes?month=week').status_code,400)
        finally:
            with self.studio.db() as c:
                c.executemany('DELETE FROM studio_items WHERE id=?',[(ident,) for ident in ids])
                c.execute('DELETE FROM students WHERE id=?',(owner,))
        from studio_review_periods import default_period
        for day,period in [('2026-12-22','today'),('2026-12-27','this_week'),('2026-12-31','month'),
                           ('2027-01-31','month'),('2028-02-28','today'),('2028-02-29','month')]:
            self.assertEqual(default_period(date.fromisoformat(day)),period,day)

    def test_encouragement_is_owner_written_and_empty_until_saved(self):
        path='/api/admin/learning/encouragements'
        admin,member,guest,review=self.teacher(),self.member(),self.studio.app.test_client(),self.teacher()
        with review.session_transaction() as session:
            session['review_scope']=True
        blank=lambda:{period:{state:dict(en='',ko='') for state in ('recorded','empty')} for period in ('today','this_week','month')}
        shown=lambda:member.get('/api/learning/overview').json['encouragements']
        self.assertEqual(admin.get(path).json['items'],{})
        self.assertEqual(shown(),{})
        items=blank()
        items['today']['empty']=dict(en='  Begin   small. ',ko='작게 시작해요.')
        items['month']['recorded']['ko']='한 달 동안 <잘> 했어요.'
        saved={'today':{'empty':dict(en='Begin small.',ko='작게 시작해요.')},'month':{'recorded':dict(en='',ko='한 달 동안 <잘> 했어요.')}}
        try:
            for client in (member,guest,review):
                self.assertEqual(client.get(path).status_code,403)
                self.assertEqual(self.post(client,path,dict(items=items,previous={})).status_code,403)
            self.assertEqual(admin.post(path,json=dict(items=items,previous={})).status_code,403)
            long,control,missing=blank(),blank(),blank()
            long['today']['empty']['en']='a'*161;control['today']['empty']['en']='a\x00b';del missing['month']
            for bad in ({},dict(items=[]),dict(items=dict(blank(),today='x')),dict(items=long),dict(items=control),dict(items=missing)):
                self.assertEqual(self.post(admin,path,dict(bad,previous={})).status_code,400)
            result=self.post(admin,path,dict(items=items,previous={}))
            self.assertEqual(result.json['items'],saved)
            self.assertIn('no-store',result.headers['Cache-Control'])
            self.assertEqual(shown(),saved)
            self.assertEqual(self.post(admin,path,dict(items=blank(),previous={})).status_code,409)
            self.assertEqual(self.post(admin,path,dict(items=blank(),previous=saved)).json['items'],{})
            self.assertEqual(shown(),{})
        finally:
            with self.studio.db() as c:
                c.execute('DELETE FROM learning_encouragements')

    def test_legacy_mistakes_keep_dates_and_archive_after_retry(self):
        from datetime import timedelta

        path = '/api/learning/mistakes'
        member = self.member()
        today = self.studio.now().date()
        tomorrow = (today + timedelta(days=1)).isoformat()
        dates = [today.isoformat(), today.isoformat(), tomorrow, today.isoformat(), tomorrow, tomorrow]

        def stored():
            with self.studio.db() as c:
                return dict(c.execute("SELECT id,payload FROM studio_items WHERE id LIKE 'legacy-mistake-%'"))

        try:
            with self.studio.db() as c:
                for stage, date in enumerate(dates):
                    payload = dict(review_stage=stage, next_review=date, mastered=stage == 5)
                    self.studio.studio_save(c, 'mistake', 'student_a', payload, f'legacy-mistake-{stage}')
            before = stored()
            items = {item['id']: item for item in member.get(path).json['items']}
            for stage, date in enumerate(dates):
                item = items[f'legacy-mistake-{stage}']
                self.assertIs(item['archived'], stage > 0)
                self.assertIs(item['mastered'], stage >= 3)
                self.assertEqual(item['review_stage'], stage if stage<3 else 4)
                self.assertEqual(item['next_review'], date if stage < 3 else '')
            overview = member.get('/api/learning/overview').json
            self.assertEqual(overview['mistake_progress'], dict(due=2, waiting=1, completed=3, stages=[1,1,1,0,3]))
            self.assertEqual(overview['mistakes_due'], 2)
            self.assertEqual(stored(), before)
            for stage, expected in enumerate((200, 200, 409, 409, 409, 409)):
                data = dict(action='review', id=f'legacy-mistake-{stage}', remembered=False)
                self.assertEqual(self.post(member, path, data).status_code, expected)
            items = {item['id']: item for item in member.get(path).json['items']}
            for stage in (0, 1):
                item = items[f'legacy-mistake-{stage}']
                self.assertIs(item['archived'], stage == 1)
                self.assertEqual((item['review_stage'], item['next_review']), (0, tomorrow))
        finally:
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE id LIKE 'legacy-mistake-%'")

    def test_garden_completion_passes_seed_to_next_plant_and_retains_history(self):
        # Several activities on one day still count one step each here, whatever the date of the run.
        rule=patch('studio_garden_progress.GARDEN_DAILY_FROM','9999-01-01'); rule.start(); self.addCleanup(rule.stop)
        from studio_student_preview_data import selected_snapshot
        owner='garden_fixture'
        studio=self.studio
        path='/api/studio/garden'
        try:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (owner,owner,owner+'@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                studio.studio_save(c,'teacher_level_history',owner,{'level':'C2'})
                c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                              [(owner,'2025-01-%02d'%(i//12+1),'read',format(i,'064x'),time.time()) for i in range(99)])
            client=self.member(owner)
            self.assertEqual(client.get(path).json['growth_points'],99)
            activity={'activity':'listen','item_hash':'a'*64}
            seed=self.post(client,path,activity).json
            self.assertTrue(seed['awarded'])
            self.assertEqual((seed['points'],seed['master_count'],seed['growth_points']),(100,1,0))
            self.assertFalse(self.post(client,path,activity).json['awarded'])
            growth=self.post(client,path,{'activity':'shadow','item_hash':'b'*64}).json
            self.assertEqual((growth['master_count'],growth['growth_points']),(1,1))
            self.assertEqual(client.get(path).json['master_count'],1)
            self.assertEqual(growth['counts'],{'read':99,'listen':1,'shadow':1})
            self.assertEqual((growth['today'],growth['limit']),(2,12))
            # A snapshot may predate the latest cycle. Staff reads must project it without saving it.
            cycle_sql='SELECT completed FROM learning_garden_cycles WHERE owner=?'
            with studio.db() as c:
                self.assertEqual(c.execute(cycle_sql,(owner,)).fetchone()[0],1)
                c.execute('UPDATE learning_garden_cycles SET completed=0 WHERE owner=?',(owner,))
            teacher_path='/api/admin/student-learning?view=garden&owner='+owner
            teacher_garden=self.teacher().get(teacher_path).json['garden']
            self.assertNotIn('garden_name',growth)
            private_fields={'awarded','wilt','watered','drops','seeds','layouts','audience','look','writing_sky','code','comments','encouragements','party','visitors'}
            expected={key:value for key,value in growth.items() if key not in private_fields}
            self.assertEqual(teacher_garden,{key:value for key,value in expected.items() if key not in ('today','limit','gifts','next_gift','gain')})
            self.assertIn(self.member().get(teacher_path).status_code,(401,403))
            with studio.db() as c:
                self.assertEqual(selected_snapshot(c,owner)['garden'],{key:value for key,value in expected.items() if key!='gain'})
                self.assertEqual(c.execute(cycle_sql,(owner,)).fetchone()[0],0)
            self.assertEqual(client.get(path).json['master_count'],1)
            with studio.db() as c:
                self.assertEqual(c.execute(cycle_sql,(owner,)).fetchone()[0],1)
                rows=c.execute("SELECT object_id FROM content_notification_events WHERE kind='garden_growth_notice' AND student_id=?",(owner,))
                self.assertEqual([r[0] for r in rows],['0-100'])
        finally:
            with studio.db() as c:
                c.execute('DELETE FROM content_notification_events WHERE student_id=?',(owner,))
                for table in ('learning_garden','learning_garden_cycles','studio_items'):
                    c.execute('DELETE FROM '+table+' WHERE owner=?',(owner,))
                c.execute('DELETE FROM students WHERE id=?',(owner,))


    def test_homework_is_private_until_completed_and_grows_garden_once(self):
        studio = self.studio
        member, other, teacher = self.member(), self.member('student_b'), self.teacher()
        path = '/api/learning/homework'
        note = 'homework-response-regression'
        try:
            with studio.db() as c:
                studio.studio_save(c, 'note', 'student_a', dict(title='Homework',hw_today='Write three sentences',text='Teacher original'), note)
                before=c.execute("SELECT COUNT(*) FROM learning_garden WHERE owner='student_a' AND activity='homework'").fetchone()[0]
            payload=dict(note_id=note,action='save',text='Draft response')
            self.assertEqual(self.post(other,path,payload).status_code,404)
            self.assertEqual(self.post(teacher,path,payload).status_code,403)
            self.assertEqual(member.get(path+'?note_id='+note).json['status'],'not_started')
            def listed(client):
                return next((r for r in client.get('/api/studio/workspace').json['items'] if r['id']==note),None)
            self.assertEqual(listed(member)['homework_status'],'not_started')
            draft=self.post(member,path,dict(payload,expected_updated=None))
            self.assertEqual(draft.status_code,200)
            self.assertEqual(draft.json['status'],'in_progress')
            self.assertEqual(listed(member)['homework_status'],'in_progress')
            self.assertNotIn('homework_status',listed(teacher))
            self.assertIsNone(listed(other))
            self.assertNotIn('Draft response',member.get('/api/studio/workspace').get_data(as_text=True))
            self.assertEqual(self.post(member,path,dict(payload,expected_updated=None)).status_code,409)
            self.assertEqual(member.get(path+'?note_id='+note).json['text'],'Draft response')
            self.assertEqual(teacher.get(path+'?note_id='+note).json['text'],'')
            self.assertEqual(self.post(member,path,dict(payload,action='complete',text=' ')).status_code,400)
            completed=self.post(member,path,dict(payload,action='complete',text='My finished assignment'))
            self.assertEqual(completed.status_code,200,completed.json)
            self.assertTrue(completed.json['completed'])
            self.assertTrue(completed.json['awarded'])
            self.assertEqual(teacher.get(path+'?note_id='+note).json['text'],'My finished assignment')
            self.assertEqual(completed.json['status'],'completed')
            self.assertEqual(listed(member)['homework_status'],'completed')
            revision=self.post(member,path,dict(payload,text='New private revision',expected_updated=completed.json['updated']))
            self.assertEqual(revision.status_code,200)
            self.assertEqual(teacher.get(path+'?note_id='+note).json['text'],'My finished assignment')
            again=self.post(member,path,dict(payload,action='complete',text='Updated work',expected_updated=revision.json['updated']))
            self.assertFalse(again.json['awarded'])
            self.assertTrue(again.json['completed'])
            self.assertEqual(other.get(path+'?note_id='+note).status_code,404)
            self.assertEqual(member.get('/api/learning/overview').json['homework']['note_id'],note)
            self.assertTrue(member.get('/api/learning/overview').json['homework']['completed'])
            with studio.db() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM learning_garden WHERE owner='student_a' AND activity='homework'").fetchone()[0],before+1)
                self.assertEqual(c.execute("SELECT json_extract(payload,'$.hw_today') FROM studio_items WHERE id=?",(note,)).fetchone()[0],'Write three sentences')
        finally:
            import hashlib
            digest=hashlib.sha256(('homework:'+note).encode()).hexdigest()
            with studio.db() as c:
                c.execute("DELETE FROM learning_garden WHERE owner='student_a' AND activity='homework' AND item_hash=?",(digest,))
                c.execute("DELETE FROM studio_items WHERE id=? OR (kind='student_homework' AND json_extract(payload,'$.note_id')=?)",(note,note))

    def test_reading_position_is_scoped_and_persists_offsets(self):
        studio=self.studio
        member,other,teacher=self.member(),self.member('student_b'),self.teacher()
        ident='position-test-material'
        path='/api/learning/position'
        payload=dict(kind='material',id=ident,part='text',offset=8,fingerprint='abcdef01:24')
        try:
            with studio.db() as c:
                studio.studio_save(c,'lesson_material','student_a',{'title':'Position test','text':'Sample original passage.'},ident)
            self.assertEqual(self.post(other,path,payload).status_code,404)
            self.assertEqual(self.post(teacher,path,payload).status_code,403)
            result=self.post(member,path,payload)
            self.assertEqual(result.status_code,200,result.json)
            query=path+'?kind=material&id='+ident
            self.assertEqual(member.get(query+'&part=text').json['position']['offset'],8)
            self.assertEqual(other.get(query).status_code,404)
            self.assertEqual(self.post(member,path,dict(payload,offset=12)).status_code,200)
            self.assertEqual(member.get(query).json['position']['offset'],12)
            # Original-layout PDF reading stores a normalized page coordinate,
            # independent of and without replacing the audio word offset.
            visual=dict(payload,part='pdf-view:2',offset=5340)
            self.assertEqual(self.post(member,path,visual).status_code,200)
            latest=member.get(path+'?kind=material&id='+ident).json['position']
            self.assertEqual((latest['part'],latest['offset']),('pdf-view:2',5340))
            self.assertEqual(member.get(query+'&part=text').json['position']['offset'],12)
            self.assertEqual(self.post(other,path,visual).status_code,404)
            self.assertEqual(self.post(member,path,dict(visual,offset=10001)).status_code,400)

            self.assertEqual(self.post(member,path,dict(payload,offset=-1)).status_code,400)
            self.assertEqual(member.get('/api/learning/overview').json['last_material_read'],ident)
        finally:
            with studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE id=? OR (kind='learning_position' AND json_extract(payload,'$.source_id')=?)",(ident,ident))

    def test_note_draft_accepts_own_lost_save_but_not_another_window(self):
        s = self.studio
        teacher, path = self.teacher(), '/api/admin/lesson-note-draft'
        def save(text, expected, editor=None, number=None):
            data = dict(owner='student_a',booking='new-date-note',action='save',expected=expected,draft=dict(text=text))
            if editor:data.update(editor=editor,save_number=number)
            return self.post(teacher,path,data)
        try:
            first = save('One',0,'window-a',1)
            self.assertEqual(first.status_code,200,first.json)
            self.assertNotIn('_writer',first.json['draft'])
            # The answer to the first save never arrived.
            second = save('One, two',0,'window-a',3)
            self.assertEqual(second.status_code,200,second.json)
            self.assertEqual(second.json['draft']['text'],'One, two')
            # A late earlier request, another window and an older page cannot overwrite it.
            for args in (('window-a',2),('window-b',9),()):
                self.assertEqual(save('Stale',0,*args).status_code,409)
            # The same content is not a conflict.
            same = save('One, two',0,'window-b',1)
            self.assertEqual((same.status_code,same.json['version']),(200,second.json['version']))
            self.assertEqual(save('Bad',second.json['version'],'window-a','4').status_code,400)
            old = self.post(teacher,path,dict(owner='student_a',booking='new-date-note',action='version',version=first.json['version']))
            self.assertNotIn('_writer',old.json['draft'])
        finally:
            with s.db() as c:
                c.execute("DELETE FROM lesson_note_drafts WHERE booking='new-date-note' AND owner='student_a'")

    def test_new_date_note_draft_is_private_until_published(self):
        s = self.studio
        teacher, member = self.teacher(), self.member()
        path = '/api/admin/lesson-note-draft'
        key = dict(owner='student_a',booking='new-date-note')
        note = None
        try:
            draft=dict(title='Private new note fixture',text='Unpublished',lesson_date='2026-12-01',hw_goal='shadow')
            saved=self.post(teacher,path,dict(key,action='save',expected=0,draft=draft))
            self.assertEqual(saved.status_code,200,saved.json)
            self.assertEqual(self.post(member,path,dict(key,action='get')).status_code,403)
            self.assertNotIn('Private new note fixture',member.get('/api/studio/workspace').get_data(as_text=True))
            fetched=self.post(teacher,path,dict(key,action='get')).json['draft']
            self.assertEqual(fetched['lesson_date'],'2026-12-01')
            self.assertEqual(fetched['hw_goal'],'shadow')
            self.assertIsNone(self.post(teacher,path,dict(key,owner='student_b',action='get')).json['draft'])
            published=self.post(teacher,'/api/studio/action',dict(draft,action='historical_note',owner='student_a',draft_booking='new-date-note'))
            self.assertEqual(published.status_code,200,published.json)
            note=published.json['note_id']
            self.assertIsNone(self.post(teacher,path,dict(key,action='get')).json['draft'])
            self.assertIn('Private new note fixture',member.get('/api/studio/workspace').get_data(as_text=True))
        finally:
            with s.db() as c:
                c.execute("DELETE FROM lesson_note_drafts WHERE booking='new-date-note' AND owner='student_a'")
                if note:c.execute("DELETE FROM studio_items WHERE id=?",(note,))

    def test_homework_accept_is_explicit_idempotent_and_owner_scoped(self):
        s = self.studio
        teacher, member, other = self.teacher(), self.member(), self.member('student_b')
        tasks, homework = '/api/learning/tasks', '/api/learning/homework'
        note = 'opt-in-homework-fixture'
        try:
            with s.db() as c:
                s.studio_save(c, 'note', 'student_a',
                    dict(title='Shadowing task', hw_today='Practice chapter four',
                         hw_goal='shadow', hw_deadline='2099-03-01'), note)
            def linked(client):
                return [x for x in client.get(tasks).json['items'] if x.get('note_id') == note]
            self.assertEqual(linked(member), [])
            accept = dict(action='accept_homework', note_id=note)
            self.assertEqual(self.post(other,tasks,accept).status_code,404)
            self.assertEqual(self.post(teacher,tasks,accept).status_code,403)
            self.assertEqual(self.post(member,tasks,accept).status_code,200)
            self.assertEqual(self.post(member,tasks,accept).status_code,200)
            item, = linked(member)
            self.assertEqual(item['goal'],'shadow')
            self.assertEqual(item['deadline'],'2099-03-01')
            self.assertEqual(linked(other),[])
            self.assertTrue(member.get(homework+'?note_id='+note).json['accepted'])
            self.assertNotIn('accepted',teacher.get(homework+'?note_id='+note).json)
            self.assertEqual(self.post(member,tasks,dict(action='check',id=item['id'],done=True)).status_code,200)
            self.assertFalse(member.get(homework+'?note_id='+note).json['completed'])
            self.assertEqual(self.post(member,tasks,dict(action='check',id=item['id'],done=False)).status_code,200)
            self.assertEqual(self.post(member,homework,dict(action='complete',note_id=note,text='Done')).status_code,200)
            self.assertTrue(linked(member)[0]['done'])
            self.assertEqual(self.post(member,tasks,dict(action='delete',id=item['id'])).status_code,200)
            self.assertFalse(member.get(homework+'?note_id='+note).json['accepted'])
            self.assertTrue(member.get(homework+'?note_id='+note).json['completed'])
        finally:
            import hashlib
            digest=hashlib.sha256(('homework:'+note).encode()).hexdigest()
            with s.db() as c:
                c.execute("DELETE FROM studio_items WHERE id=? OR json_extract(payload,'$.note_id')=?", (note,note))
                c.execute("DELETE FROM learning_garden WHERE owner='student_a' AND item_hash=?", (digest,))

    def test_teacher_material_library_assign_snapshot_and_note_attachment(self):
        s = self.studio
        teacher, member, other = self.teacher(), self.member(), self.member('student_b')
        path = '/api/admin/material-library'
        template = None
        note = None
        duplicate = None
        copied = None
        try:
            self.assertEqual(member.get(path).status_code,403)
            self.assertEqual(self.post(member,path,dict(action='save',text='Bad')).status_code,403)
            import base64
            attachment=dict(name='test.txt',data=base64.b64encode(b'Original material').decode())
            created=self.post(teacher,path,dict(action='save',title='Library regression',text='Material text',
                                              tags='Business, Intermediate',attachment=attachment))
            self.assertEqual(created.status_code,200,created.json)
            template=created.json['id']
            self.assertEqual(teacher.get(path+'?q=Intermediate').json['items'][0]['id'],template)
            self.assertNotIn(template,teacher.get('/api/studio/workspace').get_data(as_text=True))
            self.assertNotIn(template,member.get('/api/studio/workspace').get_data(as_text=True))
            assignment=dict(action='assign',ids=[template],owners=['student_a','student_b'])
            self.assertEqual(self.post(member,path,assignment).status_code,403)
            self.assertEqual(self.post(teacher,path,dict(assignment,owners=['student_a','missing'])).status_code,404)
            self.assertEqual(self.post(teacher,path,assignment).json['assigned'],2)
            self.assertEqual(self.post(teacher,path,assignment).json['assigned'],0)
            def delivered(client):
                return next(r for r in client.get('/api/studio/materials?q=Library+regression').json['items'] if r['title']=='Library regression')
            a,b=delivered(member),delivered(other)
            self.assertNotEqual(a['id'],b['id'])
            self.assertEqual(member.get('/api/studio/materials?id='+b['id']).status_code,404)
            attached=self.post(teacher,'/api/studio/action',dict(action='historical_note',owner='student_a',
                lesson_date='2026-12-01',title='Library note regression',text='Note',library_material_id=template,
                hw_today='Practice',hw_goal='shadow',hw_deadline='2027-01-01'))
            self.assertEqual(attached.status_code,200,attached.json)
            note=attached.json['note_id']
            self.assertEqual(self.post(teacher,path,dict(action='save',id=template,title='Updated template',text='Updated')).status_code,200)
            self.assertEqual(member.get('/api/studio/materials?id='+a['id']).json['item']['text'],'Material text')
            published=next(x for x in member.get('/api/studio/workspace').json['items'] if x['id']==note)
            self.assertEqual(published['attachment'],attachment)
            self.assertEqual(published['hw_goal'],'shadow')
            self.assertEqual(self.post(teacher,path,dict(action='archive',id=template,value=True)).status_code,200)
            self.assertEqual(self.post(teacher,path,assignment).status_code,400)
            self.assertEqual(member.get('/api/studio/materials?id='+a['id']).status_code,200)
            self.assertEqual(teacher.get(path+'?archived=1').json['items'][0]['id'],template)
            self.assertEqual(self.post(member,path,dict(action='delete',ids=[template])).status_code,403)
            self.assertEqual(self.post(teacher,path,dict(action='delete',ids=[])).status_code,400)
            self.assertEqual(self.post(teacher,path,dict(action='delete',ids=[template,a['id']])).status_code,404)
            self.assertEqual(teacher.get(path+'?id='+template).status_code,200)
            duplicate=self.post(teacher,path,dict(action='duplicate',id=template)).json['id']
            self.assertEqual(self.post(teacher,path,dict(action='delete',ids=[template,duplicate,template])).json['deleted'],2)
            self.assertEqual(teacher.get(path+'?id='+template).status_code,404)
            self.assertEqual(teacher.get(path+'?id='+duplicate).status_code,404)
            self.assertNotIn(template,[r['id'] for r in teacher.get(path+'?archived=1').json['items']])
            self.assertEqual(self.post(teacher,path,assignment).status_code,404)
            self.assertEqual(member.get('/api/studio/materials?id='+a['id']).json['item']['text'],'Material text')
            self.assertEqual(other.get('/api/studio/materials?id='+b['id']).json['item']['attachment'],attachment)
            published=next(x for x in member.get('/api/studio/workspace').json['items'] if x['id']==note)
            self.assertEqual(published['attachment'],attachment)
            copied=self.post(teacher,path,dict(action='copy_sent',owner='student_a',id=a['id'])).json['id']
            self.assertNotEqual(copied,template)
            self.assertEqual(teacher.get(path+'?id='+copied).json['item']['title'],'Library regression')
            self.assertEqual(self.post(teacher,path,dict(action='copy_sent',owner='student_a',id=a['id'])).json['id'],copied)
            self.assertEqual(self.post(teacher,path,dict(action='delete',id=copied)).json['deleted'],1)
        finally:
            with s.db() as c:
                if template:
                    c.execute("DELETE FROM studio_items WHERE id=? OR json_extract(payload,'$.library_id')=?", (template,template))
                if note:
                    c.execute("DELETE FROM studio_items WHERE id=?", (note,))
                if duplicate or copied:
                    c.execute("DELETE FROM studio_items WHERE id IN (?,?)", (duplicate,copied))

    def test_learning_tasks_are_private_persistent_and_reversible(self):
        path='/api/learning/tasks'
        member=self.member(); other=self.member('student_b'); teacher=self.teacher()
        self.assertEqual(teacher.get(path).status_code,403)
        self.assertEqual(self.post(member,path,dict(action='add',text=' ')).status_code,400)
        result=self.post(member,path,dict(action='add',text=' Read chapter 2 '))
        self.assertEqual(result.status_code,200,result.get_json())
        item=next(x for x in result.json['items'] if x['text']=='Read chapter 2')
        ident=item['id']
        try:
            self.assertFalse(item['done'])
            self.assertFalse(item['urgent'])
            self.assertFalse(item['important'])
            self.assertEqual(self.post(other,path,dict(action='priority',id=ident,urgent=True)).status_code,404)
            self.assertEqual(self.post(member,path,dict(action='priority',id=ident,urgent='true')).status_code,400)
            marked=self.post(member,path,dict(action='priority',id=ident,urgent=True,important=True))
            selected=next(x for x in marked.json['items'] if x['id']==ident)
            self.assertTrue(selected['urgent'] and selected['important'])
            self.assertEqual(self.post(other,path,dict(action='check',id=ident,done=True)).status_code,404)
            self.assertNotIn(ident,[x['id'] for x in other.get(path).json['items']])
            self.assertNotIn(ident,[x['id'] for x in teacher.get('/api/studio/workspace').json['items']])
            self.assertEqual(self.post(member,path,dict(action='check',id=ident,done='true')).status_code,400)
            for done in (True,False):
                self.assertEqual(self.post(member,path,dict(action='check',id=ident,done=done)).status_code,200)
                current=next(x for x in self.member().get('/api/learning/overview').json['tasks'] if x['id']==ident)
                self.assertIs(current['done'],done)
                self.assertEqual(bool(current['completed_at']),done)
                self.assertTrue(current['urgent'] and current['important'])
            edited=self.post(member,path,dict(action='edit',id=ident,text='Read chapter 3'))
            changed=next(x for x in edited.json['items'] if x['id']==ident)
            self.assertEqual(changed['text'],'Read chapter 3')
            self.assertTrue(changed['urgent'] and changed['important'])
            unmarked=self.post(member,path,dict(action='priority',id=ident,urgent=False))
            changed=next(x for x in unmarked.json['items'] if x['id']==ident)
            self.assertFalse(changed['urgent'])
            self.assertTrue(changed['important'])
            self.assertEqual(self.post(member,path,dict(action='delete',id=ident)).status_code,200)
            self.assertNotIn(ident,[x['id'] for x in member.get(path).json['items']])
        finally:
            with self.studio.db() as c: c.execute('DELETE FROM studio_items WHERE id=?',(ident,))

    def test_task_weekly_repeat_idempotency_and_delete_undo(self):
        from studio_learning_tasks import learning_tasks, apply_task_change
        path='/api/learning/tasks'
        member=self.member(); other=self.member('student_b')
        data=dict(action='add', text='Weekly task', repeat_days=[0,2],
                  request_id='synthetic-task-retry-123')
        result=self.post(member,path,data)
        self.assertEqual(result.status_code,200,result.json)
        ident=next(x['id'] for x in result.json['items'] if x['text']=='Weekly task')
        try:
            retry=self.post(member,path,data)
            self.assertEqual([x['id'] for x in retry.json['items'] if x['text']=='Weekly task'],[ident])
            with self.studio.db() as c:
                apply_task_change(c,'student_a',dict(action='check',id=ident,done=True),'2027-01-04')
                self.assertTrue(next(x for x in learning_tasks(c,'student_a','2027-01-05') if x['id']==ident)['done'])
                self.assertFalse(next(x for x in learning_tasks(c,'student_a','2027-01-06') if x['id']==ident)['done'])
            self.assertEqual(self.post(member,path,dict(action='delete',id=ident,undoable=True)).status_code,200)
            self.assertNotIn(ident,[x['id'] for x in member.get(path).json['items']])
            self.assertEqual(self.post(other,path,dict(action='restore',id=ident)).status_code,404)
            restored=self.post(member,path,dict(action='restore',id=ident))
            self.assertEqual(restored.status_code,200,restored.json)
            self.assertEqual(next(x for x in restored.json['items'] if x['id']==ident)['repeat_days'],[0,2])
            self.assertEqual(self.post(member,path,dict(action='delete',id=ident,undoable=True)).status_code,200)
            with self.studio.db() as c:
                c.execute("UPDATE studio_items SET payload=json_set(payload,'$.delete_until',1) WHERE id=?",(ident,))
            self.assertEqual(self.post(member,path,dict(action='restore',id=ident)).status_code,404)
        finally:
            with self.studio.db() as c: c.execute('DELETE FROM studio_items WHERE id=?',(ident,))

    def test_task_deadlines_archive_without_completion(self):
        from datetime import timedelta
        path='/api/learning/tasks'
        member=self.member(); other=self.member('student_b')
        today=self.studio.now().date()
        yesterday=(today-timedelta(days=1)).isoformat()
        tomorrow=(today+timedelta(days=1)).isoformat()
        created=[]
        try:
            fixtures=[
                ('ordinary-expired',yesterday,False,False),
                ('urgent-expired',yesterday,True,False),
                ('important-expired',yesterday,False,True),
                ('both-expired',yesterday,True,True),
                ('today-due',today.isoformat(),False,False),
                ('future-due',tomorrow,False,False),
                ('no-deadline',None,False,False),
            ]
            for text,deadline,urgent,important in fixtures:
                result=self.post(member,path,dict(action='add',text=text,deadline=deadline,urgent=urgent,important=important))
                self.assertEqual(result.status_code,200,result.json)
                created.append(next(x['id'] for x in result.json['items'] if x['text']==text))
            latest={x['text']:x for x in member.get('/api/learning/overview').json['tasks']}
            for text,deadline,_,_ in fixtures:
                item=latest[text]
                self.assertEqual(item['deadline'],deadline)
                self.assertFalse(item['done'])
                self.assertEqual(item['expired'],text=='ordinary-expired')
            ordinary=created[0]
            self.assertEqual(self.post(other,path,dict(action='deadline',id=ordinary,deadline=tomorrow)).status_code,404)
            for invalid in ('2026-02-30','2026-1-1',123,{},True):
                self.assertEqual(self.post(member,path,dict(action='deadline',id=ordinary,deadline=invalid)).status_code,400)
            self.assertEqual(self.post(member,path,dict(action='reopen',id=ordinary)).status_code,200)
            reopened=next(x for x in member.get(path).json['items'] if x['id']==ordinary)
            self.assertFalse(reopened['done'] or reopened['expired'])
            self.assertEqual(reopened['deadline'],yesterday)
            # Clearing a deadline, rescheduling, and manually finishing preserve ownership and provenance.
            self.assertEqual(self.post(member,path,dict(action='deadline',id=ordinary,deadline=None)).status_code,200)
            self.assertEqual(self.post(member,path,dict(action='deadline',id=ordinary,deadline=tomorrow)).status_code,200)
            result=self.post(member,path,dict(action='check',id=ordinary,done=True))
            manual=next(x for x in result.json['items'] if x['id']==ordinary)
            self.assertTrue(manual['done'])
            self.assertFalse(manual['expired'])
            self.assertEqual(manual['deadline'],tomorrow)
            self.assertFalse(set(created)&{x['id'] for x in other.get(path).json['items']})
            # Simulate the first access after midnight in Korea; no job or schema migration is needed.
            from studio_learning_tasks import learning_tasks
            with self.studio.db() as c:
                later={x['text']:x for x in learning_tasks(c,'student_a',(today+timedelta(days=2)).isoformat())}
                self.assertFalse(later['today-due']['done'])
                self.assertTrue(later['today-due']['expired'])
                self.assertFalse(later['future-due']['done'])
                self.assertTrue(later['future-due']['expired'])
                self.assertFalse(later['no-deadline']['done'])
                self.assertFalse(later['urgent-expired']['done'] or later['important-expired']['done'])
                self.assertFalse(later['urgent-expired']['expired'] or later['important-expired']['expired'])
            persisted={x['text']:x for x in member.get(path).json['items']}
            self.assertTrue(persisted['today-due']['expired'])
            # Expired is not completion and rescheduling or priority restores activity.
            for item in ('today-due', 'future-due'):
                ident=persisted[item]['id']
                action=dict(action='priority',urgent=True) if item=='today-due' else dict(action='deadline',deadline=None)
                result=self.post(member,path,dict(id=ident,**action))
                restored=next(x for x in result.json['items'] if x['id']==ident)
                self.assertFalse(restored['done'] or restored['expired'])
            # Legacy automatic-completion rows convert owner-locally; real completions stay checked.
            with self.studio.db() as c:
                legacy=dict(text='Legacy auto expiry',done=True,auto_completed=True,deadline=yesterday)
                legacy_id=self.studio.studio_save(c,'learning_task','student_a',legacy)
                other_id=self.studio.studio_save(c,'learning_task','student_b',legacy)
                created.extend([legacy_id,other_id])
            converted=next(x for x in member.get(path).json['items'] if x['id']==legacy_id)
            self.assertFalse(converted['done'])
            self.assertTrue(converted['expired'])
            self.assertTrue(next(x for x in member.get(path).json['items'] if x['id']==ordinary)['done'])
            with self.studio.db() as c:
                self.assertEqual(c.execute("SELECT json_extract(payload,'$.auto_completed') FROM studio_items WHERE id=?",(other_id,)).fetchone()[0],1)
        finally:
            with self.studio.db() as c:
                c.executemany('DELETE FROM studio_items WHERE id=?', [(x,) for x in created])

    def test_diary_reflection_only_on_approved_member_learning_surfaces(self):
        teacher, member, guest = self.teacher(), self.member(), self.studio.app.test_client()
        day = self.studio.now().date().isoformat()
        admin = '/api/admin/diary/topic'
        student = '/api/student/diary/topic'
        overview = '/api/learning/overview'
        self.assertEqual(guest.get(overview).status_code, 403)
        self.assertEqual(guest.get(student).status_code, 403)
        prompt = dict(day=day, topic='A question?', hint='질문', example='A letter.',
                      reflection=dict(title='Member reflection', thought='What do you remember?'))
        try:
            self.assertEqual(self.post(teacher, admin, dict(prompt, action='save_draft')).status_code, 200)
            self.assertIsNone(member.get(overview).json['journal_prompt'])
            self.assertEqual(self.post(teacher, admin, dict(prompt, action='approve')).status_code, 200)
            revised = dict(prompt, action='save_draft', reflection=dict(title='Private revision'))
            self.assertEqual(self.post(teacher, admin, revised).status_code, 200)
            result = member.get(overview)
            self.assertIn('no-store', result.headers['Cache-Control'])
            self.assertEqual(result.json['topic'], prompt['topic'])
            self.assertEqual(result.json['journal_prompt'], dict(prompt, source='teacher'))
            self.assertEqual(member.get(student).json['topic'], result.json['journal_prompt'])
            for viewer in (guest, member, teacher):
                for suffix in ('', '?day=' + day):
                    feed = viewer.get('/api/diary/community' + suffix)
                    self.assertEqual(feed.status_code, 200)
                    self.assertEqual(feed.json['topic']['topic'], prompt['topic'])
                    self.assertNotIn('reflection', feed.json['topic'])
                    self.assertNotIn(prompt['reflection']['title'], feed.get_data(as_text=True))
        finally:
            for action in ('discard', 'delete'):
                self.post(teacher, admin, dict(day=day, action=action))

    def test_diary_overview_counts_entries_but_not_duplicate_learning_dates(self):
        import uuid
        s=self.studio
        member=self.member()
        day=s.now().date().isoformat()
        before=member.get('/api/learning/overview').json
        keys=[day+'~'+uuid.uuid4().hex for _ in range(2)]
        try:
            for key in keys:
                result=self.post(member,'/api/student/diary',dict(action='save',day=day,entry_id=key,original='I go home.'))
                self.assertEqual(result.status_code,200,result.json)
            draft=member.get('/api/learning/overview').json
            # Autosaved text is writing activity, not a confirmed daily diary.
            self.assertEqual(draft['journal_done'], before['journal_done'])
            if not before['journal_done']:
                self.assertEqual(draft['journal_status'],'in_progress')
                self.assertIn(draft['journal_draft_id'],keys)
            for key in keys:
                result=self.post(member,'/api/student/diary',dict(action='publish',day=day,entry_id=key,visibility='private'))
                self.assertEqual(result.status_code,200,result.json)
            after=member.get('/api/learning/overview').json
            self.assertTrue(after['journal_done'])
            self.assertEqual(after['journal_status'],'completed')
            self.assertIsNone(after['journal_draft_id'])
            self.assertEqual(after['progress']['journals'],before['progress']['journals']+2)
            self.assertIn(after['progress']['days']-before['progress']['days'],(0,1))
            with s.db() as c:
                c.execute('UPDATE private_diary SET corrected=?,feedback=? WHERE owner=? AND day=?',
                          ('I went home.','[필수 교정] I go → I went\nPast tense.','student_a',keys[0]))
            candidates=member.get('/api/learning/mistakes?day='+day+'&entry_id='+keys[0]).json['candidates']
            self.assertEqual(len(candidates),1)
            self.assertEqual(member.get('/api/learning/mistakes?day='+day+'&entry_id='+keys[1]).json['candidates'],[])
        finally:
            for key in keys:
                self.post(member,'/api/student/diary',dict(action='delete',day=day,entry_id=key))

    def test_reader_annotations_position_and_pdf_are_private(self):
        import io
        from PIL import Image
        from studio_documents import reader_library_store
        s=self.studio
        member=self.member(); other=self.member('student_b'); teacher=self.teacher()
        path='/api/reader/library'
        output=io.BytesIO()
        image=Image.new('RGB',(90,120),'white')
        image.save(output,format='PDF',save_all=True,append_images=[image])
        with s.db() as c:
            ident=reader_library_store(c,'student_a','reader-test.pdf',output.getvalue(),[{'page':1,'text':'😀 Hello world','source':'text'},{'page':2,'text':'Second page','source':'text'}],time.time())
        try:
            action=dict(action='annotate',id=ident,page=1,start=3,end=8,note='Private note',color='green',note_color='purple')
            for client in (other,teacher):
                self.assertEqual(self.post(client,path,action).status_code,404)
                self.assertEqual(client.get(path+'/'+ident+'/layout?page=1').status_code,404)
            self.assertEqual(self.post(member,path,dict(action,end=100)).status_code,400)
            self.assertEqual(self.post(member,path,dict(action,color='invalid')).status_code,400)
            self.assertEqual(self.post(member,path,dict(action,start=1)).status_code,400)
            response=self.post(member,path,action)
            self.assertEqual(response.status_code,200,response.get_json())
            annotation=response.json['annotations'][0]
            self.assertEqual(annotation['quote'],'Hello')
            self.assertEqual(annotation['color'],'green')
            self.assertEqual(annotation['note_color'],'purple')
            self.assertEqual(self.post(member,path,dict(action='position',id=ident,page=1,offset=3)).status_code,200)
            opened=self.post(self.member(),path,dict(action='open',id=ident)).json
            self.assertEqual((opened['position_page'],opened['position_offset']),(1,3))
            self.assertEqual(opened['annotations'],[annotation])
            bookmark=dict(action='bookmark',id=ident,page=1,offset=3)
            for client in (other,teacher):
                self.assertEqual(self.post(client,path,bookmark).status_code,404)
                self.assertEqual(client.get(path+'/'+ident+'/outline').status_code,404)
            self.assertEqual(self.post(member,path,dict(bookmark,offset=1)).status_code,400)
            marked=self.post(member,path,bookmark)
            self.assertEqual(marked.status_code,200,marked.json)
            saved_mark=marked.json['bookmarks'][0]
            self.assertEqual(saved_mark['title'],'Hello world')
            self.assertEqual(self.post(member,path,bookmark).json['bookmarks'],[saved_mark])
            self.assertEqual(self.post(self.member(),path,dict(action='open',id=ident)).json['bookmarks'],[saved_mark])
            self.assertEqual(member.get(path+'/'+ident+'/outline').json['items'],[])
            self.assertEqual(self.post(other,path,dict(action='delete_bookmark',id=ident,bookmark_id=saved_mark['id'])).status_code,404)
            self.assertEqual(self.post(member,path,dict(action='delete_bookmark',id=ident,bookmark_id=saved_mark['id'])).json['bookmarks'],[])

            # Another browser/session for the same account gets the most recently
            # persisted position. Downloading does not change the recent order.
            other_session=self.member()
            self.assertEqual(self.post(other_session,path,dict(action='position',id=ident,page=0,offset=3)).status_code,200)
            fresh=self.post(member,path,dict(action='open',id=ident)).json
            self.assertEqual((fresh['position_page'],fresh['position_offset']),(0,3))
            before_download=next(r for r in member.get(path).json['items'] if r['id']==ident)['accessed']
            downloaded=self.post(other_session,path,dict(action='download',id=ident))
            self.assertEqual(downloaded.status_code,200)
            self.assertEqual(downloaded.json['data'],fresh['data'])
            self.assertEqual(next(r for r in member.get(path).json['items'] if r['id']==ident)['accessed'],before_download)
            self.assertEqual(self.post(other,path,dict(action='download',id=ident)).status_code,404)
            edit=self.post(member,path,dict(action='edit_annotation',id=ident,annotation_id=annotation['id'],note='Updated',note_color='blue'))
            self.assertEqual(edit.json['annotations'][0]['note'],'Updated')
            self.assertEqual(edit.json['annotations'][0]['note_color'],'blue')
            recolored=self.post(member,path,dict(action='annotate',id=ident,page=1,start=3,end=8,color='blue')).json['annotations']
            self.assertEqual(len(recolored),1)
            self.assertEqual((recolored[0]['color'],recolored[0]['note']),('blue','Updated'))
            for n in (1,2):
                preview=member.get(path+'/'+ident+'/layout?page='+str(n))
                self.assertEqual(preview.status_code,200)
                self.assertIn('image',preview.json)
                self.assertEqual(preview.json['page'],n)
                self.assertIn('no-store',preview.headers['Cache-Control'])
            self.assertEqual(member.get(path+'/'+ident+'/layout?page=3').status_code,404)
            deleted=self.post(member,path,dict(action='delete_annotation',id=ident,annotation_id=annotation['id']))
            self.assertEqual(deleted.json['annotations'],[])
            batch=dict(action='annotate_ranges',id=ident,color='pink',ranges=[dict(page=1,start=3,end=8),dict(page=2,start=0,end=6)])
            self.assertEqual(self.post(other,path,batch).status_code,404)
            result=self.post(member,path,batch)
            self.assertEqual(result.status_code,200,result.json)
            self.assertEqual([(a['page'],a['quote'],a['color']) for a in result.json['annotations']],[(1,'Hello','pink'),(2,'Second','pink')])
            self.assertEqual(self.post(member,path,dict(batch,ranges=[dict(page=1,start=9,end=14),dict(page=2,start=0,end=100)])).status_code,400)
            self.assertEqual(self.post(member,path,dict(action='open',id=ident)).json['annotations'],result.json['annotations'])
        finally:
            with s.db() as c: c.execute('DELETE FROM reader_library WHERE id=?',(ident,))

    def test_teacher_enrollment_undo_and_activity_privacy(self):
        s=self.studio
        teacher=self.teacher(); member=self.member()
        self.assertEqual(teacher.get('/api/admin/note-template').status_code,404)
        self.assertEqual(self.post(teacher,'/api/admin/note-template',{'text':'obsolete'}).status_code,404)
        self.assertEqual(member.get('/api/admin/activity-log').status_code,403)
        try:
            change=dict(student_id='student_a',enrollment_status='inactive',expected_status='active')
            self.assertEqual(self.post(teacher,'/api/admin/student-enrollment-status',change).status_code,200)
            self.assertEqual(self.post(teacher,'/api/admin/student-enrollment-status',change).status_code,409)
            self.assertEqual(self.post(teacher,'/api/admin/student-enrollment-status',dict(change,enrollment_status='active',expected_status='inactive')).status_code,200)
            self.assertTrue(any(r['action']=='Enrollment status' for r in teacher.get('/api/admin/activity-log').get_json()['items']))
            self.assertFalse(any(r['kind']=='teacher_enrollment_history' for r in member.get('/api/studio/workspace').get_json()['items']))
        finally:
            with s.db() as c:
                c.execute("UPDATE students SET enrollment_status='active' WHERE id='student_a'")
                c.execute("DELETE FROM studio_items WHERE owner='student_a' AND kind='teacher_enrollment_history'")

    def test_admin_external_cash_receipt_record_requires_real_payment_and_teacher(self):
        s=self.studio
        ident='manual-cash-receipt-regression'
        payload={'id':ident,'action':'record_external','cash_receipt_type':'personal','approval':'123456789','verified':True}
        self.assertEqual(self.post(self.member(),'/api/admin/cash-receipt',payload).status_code,403)
        self.assertEqual(self.post(self.teacher(),'/api/admin/cash-receipt',payload).status_code,409)

    def test_pass_expiry_requires_teacher_and_allows_reauthenticated_session(self):
        from datetime import timedelta
        s=self.studio
        ident='expiry-session-regression'
        client=s.app.test_client()
        target=(s.now().date()+timedelta(days=30)).isoformat()
        payload={'id':ident,'expires_on':target}
        with s.db() as c:
            c.execute('INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created) VALUES(?,?,?,?,?,?,?,?)',
                      (ident,'student_a',25,4,4,100000,'paid',time.time()))
        try:
            self.assertEqual(self.post(client,'/api/admin/pass-expiry',payload).status_code,403)
            self.assertEqual(self.post(self.member(),'/api/admin/pass-expiry',payload).status_code,403)
            with patch('studio_request_context.throttled', return_value=False):
                login=self.post(client,'/api/admin/login',{'password':'local-regression-only-password'})
            self.assertEqual(login.status_code,200)
            self.assertTrue(client.get('/api/student/me').get_json()['teacher'])
            self.assertEqual(self.post(client,'/api/admin/pass-expiry',dict(payload,expires_on='2027-02-30')).status_code,400)
            result=self.post(client,'/api/admin/pass-expiry',payload)
            self.assertEqual(result.status_code,200,result.get_json())
            self.assertEqual(self.post(client,'/api/admin/pass-expiry',payload).status_code,200)
            with s.db() as c:
                self.assertEqual(c.execute('SELECT expires_at FROM pass_orders WHERE id=?',(ident,)).fetchone()[0],result.get_json()['expires_at'])
                events=c.execute('SELECT old_expiry,new_expiry,reason FROM pass_expiry_events WHERE order_id=?',(ident,)).fetchall()
                self.assertEqual(len(events),1)
                self.assertEqual(events[0]['new_expiry'],result.get_json()['expires_at'])
                self.assertEqual(events[0]['reason'],'Teacher manual expiry update')
            direct=self.teacher()
            self.assertEqual(self.post(direct,'/api/admin/pass-expiry',dict(payload,expires_on=(s.now().date()+timedelta(days=31)).isoformat())).status_code,200)
        finally:
            with s.db() as c:
                c.execute('DELETE FROM pass_expiry_events WHERE order_id=?',(ident,))
                c.execute('DELETE FROM pass_orders WHERE id=?',(ident,))

    def test_paid_window_cannot_slide_past_day_seven(self):
        import studio_passes as passes
        s=self.studio
        day=86400
        paid=passes.pass_lesson_start('2032-05-01','12:00')
        with s.db() as c, patch.object(passes.time,'time',return_value=paid):
            c.execute('BEGIN')
            try:
                for q,weeks in ((4,6),(8,10)):
                    ident=f'window-{q}'
                    def order():
                        return c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone()
                    c.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,validity_weeks)
                                 VALUES(?,?,25,?,?,100000,'paid',?,?)""",(ident,ident,q,q,paid-day,weeks))
                    self.assertIsNone(order()['validity_deadline'])
                    c.execute("INSERT INTO accounting_payments VALUES(?,?,'Card',1)",(ident,paid))
                    deadline=paid+7*day
                    expiry=deadline+weeks*7*day
                    self.assertEqual((order()['validity_start_at'],order()['expires_at']),(deadline,expiry))
                    for start in (paid+day,deadline-1,deadline,deadline+1,paid+12*day):
                        anchor,until,valid=passes.pass_window(c,order(),start)
                        self.assertEqual((anchor,until,valid),(min(start,deadline),min(start,deadline)+weeks*7*day,True))
                    self.assertTrue(passes.usable_orders(c,ident,25,'paid',expiry))
                    self.assertFalse(passes.usable_orders(c,ident,25,'paid',expiry+1))
                    passes.debit_pass(c,ident,25,'paid',paid+day+1500)
                    self.assertEqual(order()['validity_start_at'],paid+day)
                    c.execute("""INSERT INTO bookings(id,student_id,date,start,end,duration,status,pass_order)
                                 VALUES(?,?,'2032-05-02','12:00','12:25',25,'paid',?)""",(ident,ident,ident))
                    booking=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
                    c.execute("UPDATE bookings SET date='2032-05-12' WHERE id=?",(ident,))
                    passes.refresh_pass_windows(c,booking)
                    self.assertEqual(order()['validity_start_at'],deadline)
                    c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(ident,))
                    passes.refresh_pass_windows(c,booking)
                    self.assertEqual((order()['validity_start_at'],order()['expires_at']),(deadline,expiry))
                    c.execute("INSERT OR IGNORE INTO accounting_payments VALUES(?,?,'Card',1)",(ident,paid+day))
                    self.assertEqual(order()['expires_at'],expiry)
                    with patch.object(passes.time,'time',return_value=expiry+1):
                        self.assertFalse(passes.usable_orders(c,ident,25,'paid'))
            finally:
                c.rollback()

    def test_legacy_pass_validity_begins_at_first_lesson(self):
        from datetime import timedelta
        s=self.studio
        ident='first-lesson-validity-regression'
        with s.db() as c:
            c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,validity_weeks) VALUES(?,?,?,?,?,?,?,?,?)",(ident,'student_a',25,4,4,100000,'paid',time.time(),6))
            try:
                start=s.now()+timedelta(days=12)
                until=start.timestamp()+25*60
                self.assertEqual(s.issued_pass_validity(25,100000,4),(None,6))
                self.assertEqual(s.issued_pass_validity(100,700000,8),(None,10))
                self.assertEqual(s.issued_pass_validity(50,0,2),(None,6))
                self.assertIsNotNone(s.issued_pass_validity(50,24000,1)[0])
                order=c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone()
                self.assertIsNone(order['expires_at'])
                anchor,expiry,ok=s.pass_window(c,order,start.timestamp())
                self.assertTrue(ok)
                self.assertAlmostEqual(anchor,start.timestamp(),places=3)
                self.assertAlmostEqual(expiry,start.timestamp()+42*86400,places=3)
                self.assertEqual(s.debit_pass(c,'student_a',25,'paid',until),[[ident,1]])
                activated=c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone()
                self.assertAlmostEqual(activated['expires_at'],expiry,places=3)
                self.assertAlmostEqual(activated['validity_start_at'],anchor,places=3)
                with patch.object(s.time,'time',return_value=anchor+60):
                    self.assertFalse(any(r['id']==ident for r in s.usable_orders(c,'student_a',25,'paid',expiry+60)))
            finally:
                c.execute('DELETE FROM pass_orders WHERE id=?',(ident,))

    def test_concurrent_booking_and_repeat_rollback(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from datetime import timedelta
        s=self.studio
        isolated=str(Path(self.temp.name)/'booking-concurrency.sqlite3')
        s.init_schema(isolated)
        s.init_workspace(isolated)
        s.install_teacher_notice_triggers(isolated)
        with patch.multiple('studio_settings',DB=isolated,PUBLIC=False,STAGING=False,REVIEW_MODE=False), patch('studio_checkout_policy.real_pass_mode', return_value=True), patch('studio_calendar_sync.google_calendar_enabled', return_value=False):
            with s.db() as c:
                for owner in ('race_a','race_b'):
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                              (owner,owner,owner+'@example.invalid','','unused',time.time(),1,s.POLICY_VERSION))
                    c.execute('INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created) VALUES(?,?,?,?,?,?,?,?)',
                              ('pass-'+owner,owner,25,4,1,100000,'paid',time.time()))
                choice=None
                for offset in range(7,22):
                    day=s.now().date()+timedelta(days=offset)
                    choices=set(s.slots(c,day,25)) & set(s.slots(c,day+timedelta(weeks=1),25))
                    if choices:
                        choice=(day.isoformat(),sorted(choices)[0])
                        break
            self.assertIsNotNone(choice,'No two consecutive available weekly slots in test fixture')
            day,start=choice
            payload={'date':day,'start':start,'duration':25,'lesson_mode':'online'}
            # A second weekly lesson cannot be paid for. The first debit and booking must roll back.
            failed=self.post(self.member('race_a'),'/api/book',dict(payload,repeat_count=2))
            self.assertEqual(failed.status_code,409,failed.get_data(as_text=True))
            with s.db() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM bookings WHERE student_id IS NOT NULL").fetchone()[0],0)
                self.assertEqual(c.execute("SELECT remaining FROM pass_orders WHERE id='pass-race_a'").fetchone()[0],1)
            gate=Barrier(2)
            def reserve(owner):
                client=self.member(owner)
                gate.wait(timeout=10)
                result=self.post(client,'/api/book',payload)
                return result.status_code
            with ThreadPoolExecutor(max_workers=2) as pool:
                statuses=list(pool.map(reserve,('race_a','race_b')))
            self.assertEqual(sorted(statuses),[200,409])
            with s.db() as c:
                rows=c.execute("SELECT student_id,pass_order FROM bookings WHERE status='paid'").fetchall()
                self.assertEqual(len(rows),1)
                self.assertEqual(rows[0]['pass_order'],'pass-'+rows[0]['student_id'])
                self.assertEqual(c.execute('SELECT SUM(remaining) FROM pass_orders').fetchone()[0],1)
                self.assertEqual(c.execute('SELECT remaining FROM pass_orders WHERE id=?',(rows[0]['pass_order'],)).fetchone()[0],0)

    def test_future_dated_lesson_note_does_not_create_booking_or_pass(self):
        from datetime import timedelta
        s=self.studio
        owner='student_a'
        day=(s.now().date()+timedelta(days=14)).isoformat()
        title='Future dated note regression'
        with s.db() as c:
            before=tuple(c.execute('SELECT COUNT(*) FROM '+table+' WHERE student_id=?',(owner,)).fetchone()[0] for table in ('bookings','pass_orders'))
        data={'action':'historical_note','owner':owner,'lesson_date':day,'lesson_start':'10:00','title':title,'text':'Lesson preparation','teacher_private':'Private preparation'}
        self.assertNotEqual(self.post(self.member('student_b'),'/api/studio/action',data).status_code,200)
        try:
            result=self.post(self.teacher(),'/api/studio/action',data)
            self.assertEqual(result.status_code,200,result.get_data(as_text=True))
            with s.db() as c:
                note=next(n for n in s.studio_read(c,'note',owner) if n.get('title')==title)
                self.assertEqual(note['lesson_date'],day)
                self.assertEqual(result.json['booking'],note['booking'])
                self.assertEqual(result.json['note_id'],note['id'])
                self.assertTrue(any(n.get('booking')==note['booking'] and n.get('text')=='Private preparation' for n in s.studio_read(c,'teacher_lesson_note',owner)))
                after=tuple(c.execute('SELECT COUNT(*) FROM '+table+' WHERE student_id=?',(owner,)).fetchone()[0] for table in ('bookings','pass_orders'))
                self.assertEqual(before,after)
            later=(s.now().date()+timedelta(days=30)).isoformat()
            repeated=self.post(self.teacher(),'/api/studio/action',dict(data,booking=note['booking'],lesson_date=later,text='Edited preparation'))
            self.assertEqual(repeated.status_code,200,repeated.json)
            self.assertEqual(repeated.json['note_id'],note['id'])
            items=self.member(owner).get('/api/studio/workspace').json['items']
            notes=[n for n in items if n.get('title')==title]
            self.assertEqual(len(notes),1)
            self.assertEqual((notes[0]['lesson_date'],notes[0]['text']),(later,'Edited preparation'))
            email_path='/api/admin/lesson-note-email'
            self.assertEqual(self.post(self.member(owner),email_path,dict(owner=owner,booking=note['booking'])).status_code,403)
            with patch('studio_account_mail.deliver_email') as delivery:
                self.assertEqual(self.post(self.teacher(),email_path,dict(owner='student_b',booking=note['booking'])).status_code,404)
                self.assertEqual(self.post(self.teacher(),email_path,dict(owner=owner,booking=note['booking'])).status_code,409)
                delivery.assert_not_called()
                with s.db() as c:
                    original=c.execute('SELECT email,lesson_note_notice FROM students WHERE id=?',(owner,)).fetchone()
                    c.execute('UPDATE students SET email=?,lesson_note_notice=1 WHERE id=?',('student@example.org',owner))
                try:
                    delivery.return_value=True
                    with patch('studio_settings.MAIL_FROM', 'studio@example.org'):
                        self.assertEqual(self.post(self.teacher(),email_path,dict(owner=owner,booking=note['booking'])).status_code,200)
                    message=delivery.call_args.args[0]
                    self.assertEqual(str(message['To']),'student@example.org')
                    self.assertNotIn('Private preparation',message.get_content())
                    self.assertNotIn('Edited preparation',message.get_content())
                finally:
                    with s.db() as c:
                        c.execute('UPDATE students SET email=?,lesson_note_notice=? WHERE id=?',(*original,owner))
            self.assertFalse(any(n.get('text')=='Private preparation' for n in items))
        finally:
            with s.db() as c:
                for n in s.studio_read(c,'note',owner):
                    if n.get('title')==title:
                        for private in s.studio_read(c,'teacher_lesson_note',owner):
                            if private.get('booking')==n.get('booking'):
                                c.execute('DELETE FROM studio_items WHERE id=?',(private['id'],))
                        c.execute('DELETE FROM studio_items WHERE id=?',(n['id'],))

    def test_only_a_trial_pass_needs_phone_verification(self):
        s=self.studio
        isolated=str(Path(self.temp.name)/'purchase-phone.sqlite3')
        s.init_schema(isolated)
        self.assertFalse(s.settings.SIGNUP_PHONE_VERIFICATION_REQUIRED)
        bank={'bank':'Test','account':'000','holder':'Test'}
        with patch.multiple('studio_settings',DB=isolated,PUBLIC=True,STAGING=False,REVIEW_MODE=False,MAIL_READY=True,
                            GUEST_TRIAL_ENABLED=True,BANK_ENABLED=True,BANK_ACCOUNT=bank), \
                patch.dict(os.environ,{'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}), \
                patch('studio_request_context.throttled',return_value=False), \
                patch('studio_account_mail.deliver_email',return_value=True) as mail, \
                patch('studio_sms_delivery.send_solapi_sms',return_value=True) as sms:
            import re
            self.assertEqual(self.bank_relay().status_code,200)
            client=s.app.test_client()
            self.assertFalse(client.get('/api/config').json['signupPhoneVerificationRequired'])
            email='buy-phone@example.invalid';phone='01000009375'
            self.post(client,'/api/student/signup-email',{'email':email})
            code=re.search(r'이메일 인증번호: ([0-9]{6})',mail.call_args.args[0].get_content()).group(1)
            self.post(client,'/api/student/signup-verify',{'email':email,'code':code})
            joined=self.post(client,'/api/student/register',dict(phone=phone,email=email,name='Regression',
                english_first_name='Buyer',english_last_name='Tester',birth_date='1990-01-01',password='Z7!qT9fL2s',
                consent='on',policy_version=s.POLICY_VERSION))
            self.assertEqual(joined.status_code,200,joined.json)
            self.assertEqual(joined.json['student']['phone_verified'],0)
            sms.assert_not_called()
            order={'duration':25,'quantity':4,'method':'bank','order_before_transfer':True,'depositor':'Regression',
                   'policy_version':s.POLICY_VERSION,'accept':True}
            trial={**order,'duration':50,'quantity':1}
            blocked=self.post(client,'/api/passes/purchase',trial)
            self.assertEqual(blocked.status_code,403)
            self.assertIn('휴대폰 인증',blocked.json['error'])
            bought=self.post(client,'/api/passes/purchase',order)
            self.assertEqual(bought.status_code,200,bought.json)
            sms.assert_not_called()
            with s.db() as c:
                c.execute('DELETE FROM pass_orders')
            fields=dict(phone=phone,consent=True,policy_version=s.POLICY_VERSION,purpose='member')
            self.assertEqual(self.post(client,'/api/guest-trial/send',fields).status_code,200)
            verified=self.post(client,'/api/student/phone-verify',{**fields,'code':sms.call_args.args[1]})
            self.assertEqual(verified.json['student']['phone_verified'],1)
            bought=self.post(client,'/api/passes/purchase',trial)
            self.assertEqual(bought.status_code,200,bought.json)
            self.assertEqual(sms.call_count,1)

    def test_signup_phone_independent_of_email(self):
        studio=self.studio
        client=studio.app.test_client()
        other=studio.app.test_client()
        phone='01000009371'
        email='phone-first-regression@example.invalid'
        fields=dict(phone=phone,consent=True,policy_version=studio.POLICY_VERSION,purpose='signup')
        signup=dict(phone=phone,email=email,name='Regression',english_first_name='Phonefirst',english_last_name='Tester',
                    birth_date='1990-01-01',password='Z7!qT9fL2s',consent='on',policy_version=studio.POLICY_VERSION)
        with patch('studio_settings.GUEST_TRIAL_ENABLED', True), patch('studio_settings.SIGNUP_PHONE_VERIFICATION_REQUIRED', True), patch('studio_settings.MAIL_READY', True), patch('studio_account_mail.deliver_email', return_value=True) as mail, patch('studio_sms_delivery.send_solapi_sms', return_value=True) as sms:
            self.assertEqual(self.post(client,'/api/guest-trial/send',fields).status_code,200)
            code=sms.call_args.args[1]
            self.assertEqual(self.post(other,'/api/student/signup-phone-verify',dict(fields,code=code)).status_code,403)
            self.assertEqual(self.post(client,'/api/student/signup-phone-verify',dict(fields,code=code)).status_code,200)
            status=client.get('/api/student/signup-status').get_json()
            self.assertFalse(status['verified'])
            self.assertEqual(status['phone_verification']['phone'],studio.trial_phone(phone))
            self.assertEqual(self.post(client,'/api/student/register',signup).get_json()['field'],'email_verification')
            self.assertEqual(self.post(client,'/api/student/signup-email',dict(email=email)).status_code,200)
            import re
            email_code=re.search(r'이메일 인증번호: ([0-9]{6})',mail.call_args.args[0].get_content()).group(1)
            verified=self.post(client,'/api/student/signup-verify',dict(email=email,code=email_code))
            self.assertEqual(verified.status_code,200)
            self.assertEqual(verified.get_json()['phone_verification']['phone'],studio.trial_phone(phone))
            self.assertEqual(self.post(client,'/api/student/register',dict(signup,phone='01000009372')).get_json()['field'],'code')
            completed=self.post(client,'/api/student/register',signup)
            self.assertEqual(completed.status_code,200,completed.get_json())
            self.assertTrue(completed.get_json()['student']['phone_verified'])
            self.assertIsNone(client.get('/api/student/signup-status').get_json()['phone_verification'])

    def test_signup_duplicate_phone_message_precedes_student_session_guard(self):
        s=self.studio
        isolated=str(Path(self.temp.name)/'duplicate-signup-phone.sqlite3')
        s.init_schema(isolated)
        with patch.multiple('studio_settings',DB=isolated,GUEST_TRIAL_ENABLED=True), patch('studio_request_context.throttled', return_value=False), patch('studio_sms_delivery.send_solapi_sms', return_value=True) as sms:
            with s.db() as c:
                for ident,phone in [('member_duplicate','010-0000-9373'),('trialguest_duplicate','+821000009374')]:
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                              (ident,ident,ident+'@example.invalid',phone,'unused',time.time(),1,s.POLICY_VERSION))
            fields=dict(phone='01000009373',consent=True,policy_version=s.POLICY_VERSION,purpose='signup')
            for client in (s.app.test_client(),self.member('member_duplicate'),self.teacher()):
                response=self.post(client,'/api/guest-trial/send',fields)
                self.assertEqual(response.status_code,409)
                self.assertEqual(response.json['error'],s.SIGNUP_PHONE_TAKEN)
            sms.assert_not_called()
            response=self.post(s.app.test_client(),'/api/guest-trial/send',dict(fields,phone='01000009374'))
            self.assertEqual(response.status_code,200,response.get_data(as_text=True))
            sms.assert_called_once()
            for client,phone,session_key,session_value in (
                (self.member('member_duplicate'),'01000009375','student_id','member_duplicate'),
                (self.teacher(),'01000009376','teacher',True),
                (self.member('missing_stale_account'),'01000009377','student_id','missing_stale_account'),
            ):
                fresh=dict(fields,phone=phone)
                sent=self.post(client,'/api/guest-trial/send',fresh)
                self.assertEqual(sent.status_code,200,sent.get_data(as_text=True))
                code=sms.call_args.args[1]
                confirmed=self.post(client,'/api/student/signup-phone-verify',dict(fresh,code=code))
                self.assertEqual(confirmed.status_code,200,confirmed.get_data(as_text=True))
                self.assertEqual(client.get('/api/student/signup-status').json['phone_verification']['phone'],s.trial_phone(phone))
                with client.session_transaction() as sess:
                    self.assertEqual(sess.get(session_key),session_value)

    def bank_relay(self, deposits=()):
        return self.studio.app.test_client().post('/api/internal/bankapi/preview',json={'operation':'reconcile','deposits':list(deposits)},headers={'X-Booking-Request':'1','Authorization':'Bearer '+'a'*64})

    def bank_deposit(self, ident, name, amount):
        import hmac, hashlib
        with self.studio.db() as c:
            created=c.execute('SELECT created FROM pass_orders WHERE id=?',(ident,)).fetchone()[0]
        # Synthetic timestamp strictly after order creation (server accepts up to 5 seconds clock skew).
        stamp=int(created)+1
        return {'reference':hashlib.sha256(ident.encode()).hexdigest(),'name_digest':hmac.new(b'a'*64,name.encode(),hashlib.sha256).hexdigest(),'amount':amount,'timestamp':stamp}

    def test_analytics_excludes_nonproduction_and_teacher_browsers(self):
        s=self.studio
        guest=s.app.test_client()
        self.assertEqual(guest.get('/analytics-client.js').get_data(as_text=True),'')
        self.assertEqual(guest.get('/analytics-frame').status_code,404)
        with patch('studio_settings.PUBLIC', True), patch('studio_settings.STAGING', False), patch('studio_settings.REVIEW_MODE', False), patch('studio_settings.CORE_LAUNCH', False):
            client=guest.get('/analytics-client.js')
            self.assertIn('window.blissfulAnalytics',client.get_data(as_text=True))
            self.assertIn('no-store',client.headers['Cache-Control'])
            self.assertIn('Cookie',client.headers['Vary'])
            frame=guest.get('/analytics-frame')
            self.assertEqual(frame.status_code,200)
            self.assertIn('no-store',frame.headers['Cache-Control'])
            manual=s.app.test_client()
            self.assertEqual(manual.get('/?analytics=off').status_code,200)
            self.assertEqual(manual.get_cookie('blissful_analytics_excluded').value,'1')
            self.assertEqual(manual.get('/analytics-frame').status_code,404)
            self.assertEqual(self.member().get('/analytics-frame').status_code,200)
            teacher=self.teacher()
            self.assertTrue(teacher.get('/analytics-client.js').get_data(as_text=True).endswith('window.blissfulAnalytics?.excludeTeacher();'))
            self.assertEqual(teacher.get('/analytics-frame').status_code,404)
            guest.set_cookie('blissful_analytics_excluded','1')
            self.assertEqual(guest.get('/analytics-frame').status_code,404)
            guest.delete_cookie('blissful_analytics_excluded')
            self.assertEqual(guest.get('/analytics-frame').status_code,200)
            with patch('studio_settings.STAGING', True):
                # Unauthenticated staging is blocked before dispatch; authenticated
                # staging still cannot retrieve the analytics implementation.
                self.assertEqual(guest.get('/analytics-client.js').status_code,401)
                self.assertEqual(guest.get('/analytics-frame').status_code,401)
                with s.app.test_request_context('/analytics-client.js'):
                    self.assertEqual(s.analytics_client().get_data(as_text=True),'')
                from werkzeug.exceptions import NotFound
                with s.app.test_request_context('/analytics-frame'), self.assertRaises(NotFound):
                    s.analytics_frame()
            with patch('studio_settings.REVIEW_MODE', True):
                self.assertEqual(guest.get('/analytics-client.js').get_data(as_text=True),'')
                self.assertEqual(guest.get('/analytics-frame').status_code,404)
            with patch('studio_settings.CORE_LAUNCH', True):
                self.assertEqual(guest.get('/analytics-client.js').get_data(as_text=True),'')
                self.assertEqual(guest.get('/analytics-frame').status_code,404)
        # Login cookie is first-party and remains after logout, including student tests.
        login=self.post(guest,'/api/admin/login',{'password':s.ADMIN,'switch_student':True})
        self.assertEqual(login.status_code,200)
        cookie=guest.get_cookie('blissful_analytics_excluded')
        self.assertIsNotNone(cookie)
        self.assertEqual(cookie.value,'1')
        self.assertTrue(cookie.secure)
        self.assertEqual(cookie.same_site,'Lax')
        self.assertEqual(self.post(guest,'/api/admin/logout',{}).status_code,200)
        self.assertEqual(guest.get_cookie('blissful_analytics_excluded').value,'1')

    def test_admin_login_switches_student_only_after_password_verification(self):
        import hashlib
        s=self.studio
        member=self.member()
        token='isolated-admin-switch-token'
        digest=hashlib.sha256(token.encode()).hexdigest()
        with s.db() as c:
            c.execute('INSERT INTO student_remember_sessions(digest,student_id,version,expires) VALUES(?,?,?,?)',(digest,'student_a',0,time.time()+3600))
        with member.session_transaction() as sess:
            sess.update(remember_token=token,remember_until=int(time.time())+3600,remember_duration=s.REMEMBER_SECONDS)
            sess.permanent=True
        background=member.get('/api/student/me')
        self.assertEqual(background.json['student']['id'],'student_a')
        self.assertNotIn('Set-Cookie',background.headers)
        with patch('studio_request_context.throttled', return_value=False):
            bad=self.post(member,'/api/admin/login',{'password':'wrong','switch_student':True})
            self.assertEqual(bad.status_code,401)
            with member.session_transaction() as sess:
                self.assertEqual(sess['student_id'],'student_a')
                self.assertEqual(sess['remember_token'],token)
                self.assertFalse(sess.get('teacher',False))
            with s.db() as c:
                self.assertIsNotNone(c.execute('SELECT 1 FROM student_remember_sessions WHERE digest=?',(digest,)).fetchone())
            result=self.post(member,'/api/admin/login',{'password':s.ADMIN,'switch_student':False})
            self.assertEqual(result.status_code,200)
            self.assertTrue(result.json['switched_student'])
            with member.session_transaction() as sess:
                self.assertTrue(sess['teacher'])
                self.assertNotIn('student_id',sess)
                self.assertNotIn('remember_token',sess)
            with s.db() as c:
                self.assertIsNone(c.execute('SELECT 1 FROM student_remember_sessions WHERE digest=?',(digest,)).fetchone())
            self.assertTrue(member.get('/api/student/me').json['teacher'])

    def test_contact_email_reply_and_member_access(self):
        s=self.studio
        path='/api/studio/contact'
        with patch('studio_request_context.throttled', return_value=False), patch('studio_contact_routes.send_contact_reply_email', return_value='sent') as send:
            guest=s.app.test_client()
            self.assertEqual(self.post(guest,path,{'action':'new','name':'Guest','title':'Missing email','text':'Question'}).status_code,400)
            result=self.post(guest,path,{'action':'new','name':'Guest','email':'guest@example.com','title':'Email enquiry test','text':'Question'})
            self.assertEqual(result.status_code,200)
            self.assertNotIn('code',result.json)
            self.assertEqual(guest.get(path).json['items'],[])
            teacher=self.teacher()
            enquiry=next(r for r in teacher.get(path).json['items'] if r['title']=='Email enquiry test')
            reply=self.post(teacher,path,{'action':'reply','id':enquiry['id'],'text':'Answer'})
            self.assertEqual(reply.json['email_state'],'sent')
            send.assert_called_once_with('guest@example.com','Answer',False)
            member=self.member()
            result=self.post(member,path,{'action':'new','title':'Member enquiry test','text':'Question','email':'untrusted@example.com'})
            self.assertEqual(result.status_code,200)
            enquiry=next(r for r in member.get(path).json['items'] if r['title']=='Member enquiry test')
            self.assertEqual(self.post(teacher,path,{'action':'reply','id':enquiry['id'],'text':'Member answer'}).status_code,200)
            send.assert_called_with('student_a@example.invalid','Member answer',True)
            answer=next(r for r in member.get(path).json['items'] if r['id']==enquiry['id'])
            self.assertEqual(answer['replies'][0]['text'],'Member answer')
            self.assertNotIn('email_state',answer['replies'][0])
            self.assertFalse(any(r['id']==enquiry['id'] for r in self.member('student_b').get(path).json['items']))

    def test_student_remember_login_is_opt_in_and_revocable(self):
        from datetime import datetime, timezone
        s=self.studio
        owner='remember_test'
        email='remember-test@example.invalid'
        password='SyntheticRemember7!'
        with s.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',(owner,'Remember test',email,'',s.password_hash(password),time.time(),1,s.POLICY_VERSION))
        try:
            with patch('studio_request_context.throttled', return_value=False):
                ordinary=s.app.test_client()
                self.assertEqual(self.post(ordinary,'/api/student/login',{'email':email,'password':password}).status_code,200)
                self.assertIsNone(ordinary.get_cookie('session').expires)
                saved=s.app.test_client()
                self.assertEqual(self.post(saved,'/api/student/login',{'email':email,'password':password,'remember_login':True}).status_code,200)
                cookie=saved.get_cookie('session')
                self.assertTrue(cookie.http_only)
                self.assertGreater((cookie.expires-datetime.now(timezone.utc)).total_seconds(),13*86400)
                self.assertLessEqual((cookie.expires-datetime.now(timezone.utc)).total_seconds(),14*86400)
                self.assertEqual(saved.get('/api/student/me').json['student']['id'],owner)
                with saved.session_transaction() as sess:
                    self.assertIn('remember_token',sess)
                    self.assertNotIn(password,str(dict(sess)))
                # A copied cookie cannot restore access after explicit logout.
                copied=s.app.test_client()
                copied.set_cookie('session',cookie.value)
                self.assertEqual(self.post(saved,'/api/student/logout',{}).status_code,200)
                self.assertIsNone(copied.get('/api/student/me').json['student'])
                self.assertEqual(s.app.permanent_session_lifetime.total_seconds(),12*3600)
        finally:
            with s.db() as c:
                c.execute('DELETE FROM student_remember_sessions WHERE student_id=?',(owner,))
                c.execute('DELETE FROM students WHERE id=?',(owner,))

    def test_same_account_can_use_independent_browser_sessions(self):
        import json, re
        s=self.studio
        owner='multi_browser_test'
        email='multi-browser@example.invalid'
        password='SyntheticMultiBrowser7!'
        with s.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      (owner,'Multi browser test',email,'',s.password_hash(password),time.time(),1,s.POLICY_VERSION))
        def verify_member(client):
            response=client.get('/api/student/me')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json['student']['id'],owner)
            for route,section in (('booking','student'),('my-lessons','myLessons'),('profile','profile'),('passes','passes')):
                page=client.get('/?page='+route)
                self.assertEqual(page.status_code,200)
                self.assertIn('no-store',page.headers['Cache-Control'])
                self.assertIn('Cookie',page.headers.get('Vary',''))
                html=page.get_data(as_text=True)
                match=re.search(r'<script type="application/json" id="studioBootstrap">(.*?)</script>',html,re.S)
                self.assertIsNotNone(match)
                self.assertEqual(json.loads(match.group(1))['me']['student']['id'],owner)
                self.assertIn('<section id="'+section+'">',html)
        try:
            a,b,cookie_only=(s.app.test_client() for _ in range(3))
            with patch('studio_request_context.throttled', return_value=False):
                credentials={'email':email,'password':password,'remember_login':True}
                self.assertEqual(self.post(a,'/api/student/login',credentials).status_code,200)
                verify_member(a)
                self.assertEqual(self.post(b,'/api/student/login',credentials).status_code,200)
                self.assertEqual(self.post(cookie_only,'/api/student/login',dict(credentials,remember_login=False)).status_code,200)
                with a.session_transaction() as sess: token_a=sess['remember_token']
                with b.session_transaction() as sess: token_b=sess['remember_token']
                self.assertNotEqual(token_a,token_b)
                for client in (a,b,cookie_only): verify_member(client)
                self.assertEqual(self.post(a,'/api/student/logout',{}).status_code,200)
                self.assertIsNone(a.get('/api/student/me').json['student'])
                verify_member(b)
                verify_member(cookie_only)
                self.assertEqual(self.post(b,'/api/student/logout',{}).status_code,200)
                self.assertIsNone(b.get('/api/student/me').json['student'])
                verify_member(cookie_only)
        finally:
            with s.db() as c:
                c.execute('DELETE FROM student_remember_sessions WHERE student_id=?',(owner,))
                c.execute('DELETE FROM students WHERE id=?',(owner,))

    def test_login_snapshot_failure_rolls_back_remember_token(self):
        s=self.studio
        owner='snapshot_failure_test'
        email='snapshot-failure@example.invalid'
        password='SyntheticSnapshot7!'
        with s.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',(owner,'Snapshot test',email,'',s.password_hash(password),time.time(),1,s.POLICY_VERSION))
        try:
            client=s.app.test_client()
            with patch('studio_request_context.throttled', return_value=False), patch('studio_request_context.student', return_value=None):
                response=self.post(client,'/api/student/login',{'email':email,'password':password,'remember_login':True})
                self.assertEqual(response.status_code,503)
            with client.session_transaction() as sess:
                self.assertNotIn('student_id',sess)
                self.assertNotIn('remember_token',sess)
            with s.db() as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM student_remember_sessions WHERE student_id=?',(owner,)).fetchone()[0],0)
        finally:
            with s.db() as c:
                c.execute('DELETE FROM student_remember_sessions WHERE student_id=?',(owner,))
                c.execute('DELETE FROM students WHERE id=?',(owner,))

    def test_logout_ignores_malformed_optional_json_but_keeps_csrf_guard(self):
        s=self.studio
        client=self.member()
        self.assertEqual(client.post('/api/student/logout',json={}).status_code,403)
        self.assertEqual(client.get('/api/student/me').json['student']['id'],'student_a')
        response=client.post('/api/student/logout',data='[]',content_type='application/json',headers={'X-Booking-Request':'1'})
        self.assertEqual(response.status_code,200)
        self.assertIsNone(client.get('/api/student/me').json['student'])

    def test_bootstrap_session_is_server_verified_and_not_cached(self):
        import json, re
        member=self.member()
        response=member.get('/?page=passes')
        self.assertEqual(response.status_code,200)
        self.assertIn('no-store',response.headers['Cache-Control'])
        self.assertIn('Cookie',response.headers.get('Vary',''))
        def extract(response):
            raw=re.search(r'<script type="application/json" id="studioBootstrap">(.*?)</script>',response.get_data(as_text=True),re.S)
            self.assertIsNotNone(raw)
            return json.loads(raw.group(1))
        boot=extract(response)
        self.assertEqual(boot['me']['student']['id'],'student_a')
        self.assertEqual(boot['config']['policyVersion'],self.studio.POLICY_VERSION)
        self.assertNotIn('password_hash',boot['me']['student'])
        self.assertNotIn('remember_token',boot['me']['student'])
        self.assertIsNone(extract(self.studio.app.test_client().get('/'))['me']['student'])
        self.assertEqual(extract(self.member('student_b').get('/'))['me']['student']['id'],'student_b')

    def test_homepage_gzip_excludes_members_and_query_routes(self):
        import gzip
        guest=self.studio.app.test_client()
        headers={'Accept-Encoding':'gzip'}
        response=guest.get('/',headers=headers)
        self.assertEqual(response.headers.get('Content-Encoding'),'gzip')
        self.assertIn(b'id="studioBootstrap"',gzip.decompress(response.data))
        self.assertLess(len(response.data),len(gzip.decompress(response.data)))
        self.assertIn('Accept-Encoding',response.headers.get('Vary',''))
        self.assertIn('no-store',response.headers.get('Cache-Control',''))
        self.assertNotIn('Content-Encoding',self.member().get('/',headers=headers).headers)
        self.assertNotIn('Content-Encoding',guest.get('/?page=login',headers=headers).headers)

    def test_verified_member_direct_route_renders_member_shell(self):
        member=self.member()
        for route,section in (('booking','student'),('my-lessons','myLessons'),('profile','profile'),('passes','passes')):
            page=member.get('/?page='+route).get_data(as_text=True)
            self.assertIn('<section id="'+section+'">',page)
            self.assertIn('<section class="hidden" id="account">',page)
        guest=self.studio.app.test_client().get('/?page=booking').get_data(as_text=True)
        self.assertIn('<section class="hidden" id="student">',guest)

    def test_legacy_remember_deadline_is_shortened_from_original_issue(self):
        from studio_sessions import StudentRememberSessionInterface, REMEMBER_SECONDS, LEGACY_REMEMBER_SECONDS
        issued=int(time.time())-3600
        data={'student_id':'student_a','_permanent':True,'remember_token':'synthetic','remember_until':issued+LEGACY_REMEMBER_SECONDS}
        StudentRememberSessionInterface.normalize_remember_deadline(data)
        self.assertEqual(data['remember_until'],issued+REMEMBER_SECONDS)
        self.assertTrue(StudentRememberSessionInterface.remembered(data))
        StudentRememberSessionInterface.normalize_remember_deadline(data)
        self.assertEqual(data['remember_until'],issued+REMEMBER_SECONDS)

    def test_review_cookie_isolated_from_regular_session(self):
        from flask import Flask, session, jsonify
        from studio_sessions import StudentRememberSessionInterface
        app = Flask(__name__)
        app.secret_key = 'isolated-cookie-regression-secret'
        app.session_interface = StudentRememberSessionInterface()
        @app.get('/set/<ident>')
        @app.get('/review/set/<ident>')
        def set_identity(ident):
            session.clear()
            session['student_id'] = ident
            return jsonify(ok=True)
        @app.get('/me')
        @app.get('/review/me')
        def identity():
            return jsonify(student=session.get('student_id'))
        @app.get('/review/logout')
        def review_logout():
            session.clear()
            return jsonify(ok=True)
        client = app.test_client()
        client.get('/set/ordinary')
        self.assertIsNone(client.get('/review/me').json['student'])
        client.get('/review/set/reviewer')
        self.assertIsNotNone(client.get_cookie('session'))
        self.assertIsNotNone(client.get_cookie('session_review', path='/review'))
        self.assertEqual(client.get('/me').json['student'], 'ordinary')
        self.assertEqual(client.get('/review/me').json['student'], 'reviewer')
        client.get('/review/logout')
        self.assertIsNone(client.get('/review/me').json['student'])
        self.assertEqual(client.get('/me').json['student'], 'ordinary')

    def test_content_studio_retired(self):
        teacher=self.teacher()
        page=teacher.get('/').get_data(as_text=True)
        self.assertNotIn('id="contentStudioPage"',page)
        self.assertNotIn("function socialStudio(",page)
        self.assertEqual(teacher.get('/studio-advanced-editor').status_code,404)
        self.assertEqual(teacher.get('/api/admin/content-studio/config').status_code,404)
        self.assertEqual(self.post(teacher,'/api/admin/content-studio/video',{}).status_code,404)

    def test_regular_post_video_and_buffer_visibility(self):
        import base64
        teacher=self.teacher()
        guest=self.studio.app.test_client()
        # Synthetic MP4 container header: verifies upload/permission handling, not playback.
        raw=b'\x00\x00\x00\x18ftypisom'+b'\x00'*20
        data=base64.b64encode(raw).decode()
        payload={'title':'Video regression','content':'Public learning example','category':'General','pinned':False,'visibility':'members','shareable':True,'post_video':data}
        # Use escaped source text so the test module contains no literal NUL bytes.
        response=self.post(teacher,'/api/admin/board/save',payload)
        self.assertEqual(response.status_code,200,response.get_data(as_text=True))
        ident=response.json['id']
        try:
            route='/api/studio/board-video/'+ident
            self.assertEqual(guest.get(route).status_code,404)
            self.assertEqual(self.member().get(route).data,raw)
            self.assertEqual(teacher.get(route).data,raw)
            self.assertEqual(self.post(teacher,'/api/admin/post-social/options',{'page':'board','id':ident}).status_code,400)
            payload.update(id=ident,visibility='public')
            del payload['post_video']
            self.assertEqual(self.post(teacher,'/api/admin/board/save',payload).status_code,200)
            self.assertEqual(guest.get(route).data,raw)
            self.assertEqual(self.post(self.member(),'/api/admin/post-social/options',{'page':'board','id':ident}).status_code,403)
            options=self.post(teacher,'/api/admin/post-social/options',{'page':'board','id':ident})
            self.assertEqual(options.status_code,200,options.get_data(as_text=True))
            self.assertEqual(options.json['channels']['youtube']['kind'],'video')
            self.assertEqual(options.json['channels']['googlebusiness']['kind'],'')
            self.assertFalse(options.json['publishing_allowed'])
            self.assertEqual(self.post(teacher,'/api/admin/post-social/publish',{'page':'board','id':ident,'channel':'youtube','caption':'Test'}).status_code,403)
            payload['post_video']=''
            self.assertEqual(self.post(teacher,'/api/admin/board/save',payload).status_code,200)
            self.assertEqual(guest.get(route).status_code,404)
        finally:
            self.post(teacher,'/api/admin/board/delete',{'id':ident})

    def test_regular_social_media_selection(self):
        choose=self.studio.regular_social_media
        self.assertEqual(choose('instagram',b'image',b'video'),('video',b'video'))
        self.assertEqual(choose('googlebusiness',b'image',b'video'),('image',b'image'))
        self.assertEqual(choose('facebook',None,None),('',None))
        self.assertEqual(choose('youtube',b'image',None),(None,None))

    def test_deleted_accounting_entries_cannot_be_restored(self):
        s=self.studio
        teacher=self.teacher()
        with s.db() as c:
            s.accounting.insert(c,'deleted-regression',s.accounting.entry(dict(kind='sale',amount=12000,student_id='student_a'),s.now().date()),time.time())
        try:
            url='/api/admin/accounting/entry'
            self.assertEqual(self.post(teacher,url,dict(action='void',id='deleted-regression')).status_code,200)
            self.assertEqual(self.post(teacher,url,dict(action='restore_entry',id='deleted-regression')).status_code,409)
            self.assertEqual(self.post(teacher,url,dict(action='restore_payment',id='purchase:deleted-regression')).status_code,409)
            self.assertEqual(self.post(teacher,url,dict(action='edit_entry',id='deleted-regression',amount=10000)).status_code,404)
            with s.db() as c:
                row=c.execute("SELECT voided,void_reason FROM accounting_entries WHERE id='deleted-regression'").fetchone()
                self.assertIsNotNone(row['voided'])
                self.assertEqual(row['void_reason'],'deleted')
        finally:
            with s.db() as c:
                c.execute("DELETE FROM accounting_entries WHERE id='deleted-regression'")

    def test_accounting_admin_only(self):
        for c in (self.member(),self.studio.app.test_client()):
            self.assertEqual(c.get('/api/admin/accounting').status_code,403)
            self.assertEqual(self.post(c,'/api/admin/accounting/entry',{'action':'add'}).status_code,403)
            self.assertEqual(c.get('/api/admin/accounting/receipt/not-found').status_code,403)
        self.assertEqual(self.teacher().get('/api/admin/accounting').status_code,200)

    def test_teacher_reader_document_access_and_text(self):
        import base64
        payload={'name':'lesson.txt','data':base64.b64encode('Hello.\n\n안녕하세요.'.encode('utf-8')).decode('ascii')}
        for c in (self.member(),self.studio.app.test_client()):
            self.assertEqual(self.post(c,'/api/admin/reader/document',payload).status_code,403)
        response=self.post(self.teacher(),'/api/admin/reader/document',payload)
        self.assertEqual(response.status_code,200,response.get_data(as_text=True))
        self.assertEqual(response.json['pages'],[{'page':1,'text':'Hello.\n\n안녕하세요.','source':'text'}])
        self.assertIn('no-store',response.headers['Cache-Control'])
        self.assertEqual(self.post(self.teacher(),'/api/admin/reader/document',dict(payload,name='lesson.exe')).status_code,400)

    def test_reader_paste_title_is_private_and_preserved_on_duplicate_save(self):
        import base64
        member=self.member()
        upload='/api/student/reader/document'
        library='/api/reader/library'
        payload=dict(name='lesson.txt',title='  연습 / Day 1  ',save=True,folder='연습',
                     data=base64.b64encode(b'Hello from the Reader').decode())
        self.assertEqual(self.post(member,library,dict(action='create_folder',folder='연습')).status_code,200)
        self.addCleanup(self.post,member,library,dict(action='delete_folder',folder='연습'))
        response=self.post(member,upload,payload)
        self.assertEqual(response.status_code,200,response.json)
        ident=response.json['id']
        try:
            self.assertEqual((response.json['name'],response.json['folder']),('연습 / Day 1','연습'))
            opened=self.post(member,library,dict(action='open',id=ident)).json
            self.assertEqual(opened['folder'],'연습')
            self.assertEqual((opened['name'],opened['filename'],opened['data']),
                             ('연습 / Day 1','lesson.txt',payload['data']))
            rename=dict(action='rename',id=ident,name='  복습  ')
            self.assertEqual(self.post(self.member('student_b'),library,rename).status_code,404)
            self.assertEqual(self.post(member,library,rename).status_code,200)
            mark=dict(action='annotate',id=ident,page=1,start=0,end=5,color='green')
            notes=self.post(member,library,mark).json['annotations']
            self.assertEqual(self.post(member,library,dict(action='position',id=ident,page=0,offset=6)).status_code,200)
            duplicate=self.post(member,upload,dict(payload,title='Different title',folder='삭제한 폴더')).json
            self.assertEqual((duplicate['id'],duplicate['name'],duplicate['folder']),(ident,'복습','연습'))
            self.assertEqual(duplicate['annotations'],notes)
            self.assertEqual(duplicate['position_offset'],6)
        finally:
            self.post(member,library,dict(action='delete',id=ident))

    def test_reader_upload_folder_is_owner_scoped_and_checked_again_after_extraction(self):
        path='/api/reader/library'
        upload='/api/student/reader/document'
        a,b=self.member(),self.member('student_b')
        payload=dict(name='handout.txt',save=True,data='SGFuZG91dA==',folder='Handouts')
        self.assertEqual(self.post(a,path,dict(action='create_folder',folder='Handouts')).status_code,200)
        self.addCleanup(self.post,a,path,dict(action='delete_folder',folder='Handouts'))
        with patch('studio_reader_uploads.reserve_reader_document') as quota:
            for client,folder in [(b,'Handouts'),(a,None),(a,' '),(a,[])]:
                rejected=self.post(client,upload,dict(payload,folder=folder))
                self.assertEqual(rejected.status_code,400)
                self.assertIn('폴더',rejected.json['error'])
            quota.assert_not_called()
        before=a.get(path).json['items']
        def rename_during_extraction(*args):
            self.post(a,path,dict(action='rename_folder',folder='Handouts',name='Notes'))
            return [dict(page=1,text='Handout',source='text')]
        self.addCleanup(self.post,a,path,dict(action='delete_folder',folder='Notes'))
        with patch('studio_reader_uploads.teacher_reader_document',side_effect=rename_during_extraction):
            self.assertEqual(self.post(a,upload,payload).status_code,400)
        self.assertEqual(a.get(path).json['items'],before)
        saved=self.post(a,upload,dict(payload,folder='Notes')).json
        self.addCleanup(self.post,a,path,dict(action='delete',id=saved['id']))
        self.assertEqual(saved['folder'],'Notes')
        self.assertEqual(self.post(a,path,dict(action='open',id=saved['id'])).json['data'],payload['data'])

    def test_reader_folder_schema_keeps_legacy_documents_and_cleans_up_deleted_students(self):
        import sqlite3
        from studio_reader_library import (create_reader_folder, reader_library_folders,
                                           reader_library_init, reader_library_store)
        c=sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.row_factory=sqlite3.Row
        c.executescript("CREATE TABLE students(id TEXT PRIMARY KEY); INSERT INTO students VALUES('a');")
        reader_library_init(c)
        c.execute('DROP TRIGGER reader_library_folders_student_deleted')
        c.execute('DROP TABLE reader_library_folders')
        reader_library_store(c,'a','old.txt',b'legacy',[],time.time())
        c.execute("UPDATE reader_library SET folder='예전 폴더',position_offset=2")
        before=c.execute('SELECT * FROM reader_library').fetchone()
        reader_library_init(c)
        c.execute('UPDATE reader_library_policy SET student_limit=1')
        create_reader_folder(c,'a','새 폴더')
        reader_library_init(c)
        self.assertEqual(c.execute('SELECT * FROM reader_library').fetchone(),before)
        self.assertCountEqual(reader_library_folders(c,'a'),['예전 폴더','새 폴더'])
        with self.assertRaises(ValueError):
            create_reader_folder(c,'a','추가 폴더')
        create_reader_folder(c,'teacher','새 폴더')
        c.execute("DELETE FROM students WHERE id='a'")
        self.assertEqual(reader_library_folders(c,'a'),[])
        self.assertEqual(reader_library_folders(c,'teacher'),['새 폴더'])
        with self.assertRaises(LookupError):
            create_reader_folder(c,'a','stale')

    def test_reader_empty_folders_are_private_and_reject_duplicates_and_stale_requests(self):
        path='/api/reader/library'
        a,b=self.member(),self.member('student_b')
        create=dict(action='create_folder',folder='  Unit 3  ')
        rename=dict(action='rename_folder',folder='Unit 3',name='복습')
        delete=dict(action='delete_folder',folder='Unit 3')
        self.assertEqual(self.post(self.studio.app.test_client(),path,create).status_code,403)
        try:
            response=self.post(a,path,create)
            self.assertEqual(response.status_code,200,response.json)
            self.assertIn('no-store',response.headers['Cache-Control'])
            self.assertIn('Unit 3',a.get(path).json['folders'])
            self.assertNotIn('Unit 3',b.get(path).json['folders'])
            for name in ('   ',None,12,'a'*65,'a\nb','Unit 3',' unit 3 '):
                self.assertEqual(self.post(a,path,dict(create,folder=name)).status_code,400)
            self.assertEqual(self.post(b,path,rename).status_code,404)
            self.assertEqual(self.post(b,path,delete).status_code,404)
            self.assertEqual(self.post(b,path,create).status_code,200)
            self.assertIn('복습',self.post(a,path,rename).json['folders'])
            self.assertEqual(self.post(a,path,delete).status_code,404)
            self.assertIn('Unit 3',b.get(path).json['folders'])
        finally:
            self.post(a,path,delete)
            self.post(a,path,dict(delete,folder='복습'))
            self.post(b,path,delete)

    def test_reader_folder_moves_and_delete_keep_other_metadata_and_originals(self):
        from studio_reader_library import reader_library_store
        path='/api/reader/library'
        a,b=self.member(),self.member('student_b')
        with self.studio.db() as c:
            ids=[reader_library_store(c,owner,'folder.txt',raw,[],time.time())
                 for owner,raw in [('student_a',b'one'),('student_a',b'two'),('student_b',b'one')]]
        def opened(client,ident):
            return self.post(client,path,dict(action='open',id=ident)).json
        def move(client,ident,folder,**options):
            return self.post(client,path,dict(action='organize',id=ident,folder=folder,**options)).status_code
        try:
            for client,ident in zip((a,a,b),ids):
                self.assertEqual(move(client,ident,'Legacy',tags=['English']),200)
            self.assertIn('Legacy',a.get(path).json['folders'])
            self.assertEqual(self.post(a,path,dict(action='create_folder',folder='Legacy')).status_code,400)
            self.assertEqual(move(b,ids[0],'Private',require_existing_folder=False),404)
            self.assertNotIn('Private',b.get(path).json['folders'])
            self.assertEqual(move(a,ids[0],'New',require_existing_folder=False,tags=['']),400)
            self.assertNotIn('New',a.get(path).json['folders'])
            self.assertEqual(move(a,ids[0],'New',require_existing_folder=False,previous_folder='Legacy'),200)
            self.assertEqual(move(a,ids[0],'',previous_folder='Legacy'),404)
            self.assertEqual(move(a,ids[0],'',previous_folder='New'),200)
            self.assertIn('New',a.get(path).json['folders'])
            self.assertEqual(move(a,ids[0],'Legacy',require_existing_folder=True),200)
            self.post(a,path,dict(action='position',id=ids[0],page=0,offset=2))
            before=[opened(a,ident) for ident in ids[:2]]
            self.assertEqual(before[0]['tags'],['English'])
            rename=dict(action='rename_folder',folder='Legacy',name='New')
            self.assertEqual(self.post(a,path,rename).status_code,400)
            self.assertEqual(self.post(a,path,dict(rename,name='Review')).status_code,200)
            self.assertEqual(move(a,ids[0],'Legacy',require_existing_folder=True),404)
            self.assertEqual([opened(a,i)['folder'] for i in ids[:2]],['Review','Review'])
            self.assertEqual(self.post(a,path,dict(action='delete_folder',folder='Review')).status_code,200)
            # Opening a document starts its 90 days again, so only that date may move, and only later.
            after=[opened(a,i) for i in ids[:2]]
            self.assertTrue(all(new['expires']>=old['expires'] for new,old in zip(after,before)))
            self.assertEqual([dict(item,expires=None) for item in after],[dict(item,folder='',expires=None) for item in before])
            self.assertEqual(opened(b,ids[2])['folder'],'Legacy')
        finally:
            for client,ident in zip((a,a,b),ids):
                self.post(client,path,dict(action='delete',id=ident))
            self.post(a,path,dict(action='delete_folder',folder='New'))

    def test_reader_invalid_title_rejected_before_saving_and_ordinary_upload_unchanged(self):
        teacher=self.teacher()
        upload='/api/admin/reader/document'
        library='/api/reader/library'
        payload=dict(name='ordinary.txt',save=True,data='VGVzdCBwYXN0ZQ==')
        for title in ('  ', 'a'*256, 123):
            self.assertEqual(self.post(teacher,upload,dict(payload,title=title)).status_code,400)
        response=self.post(teacher,upload,payload)
        self.assertEqual(response.status_code,200,response.json)
        ident=response.json['id']
        try:
            self.assertNotIn('name',response.json)
            self.assertEqual(response.json['folder'],'')
            opened=self.post(teacher,library,dict(action='open',id=ident)).json
            self.assertEqual((opened['name'],opened['filename']),('ordinary.txt','ordinary.txt'))
        finally:
            self.post(teacher,library,dict(action='delete',id=ident))

    def test_teacher_reader_docx_paragraph_order(self):
        import io
        from zipfile import ZipFile
        output=io.BytesIO()
        with ZipFile(output,'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>First</w:t></w:r></w:p><w:p><w:r><w:t>Second</w:t><w:tab/><w:t>word</w:t></w:r></w:p></w:body></w:document>')
        pages=self.studio.teacher_reader_document(output.getvalue(),'.docx')
        self.assertEqual(pages[0]['text'],'First\n\nSecond\tword')
        with self.assertRaisesRegex(ValueError, '6 MB'):
            self.studio.teacher_reader_document(b'x'*(6*1024*1024+1),'.txt')
        with self.assertRaisesRegex(ValueError, '10만 자'):
            self.studio.teacher_reader_document(b'x'*100001,'.txt')

    def test_word_preview_and_reader_share_paragraph_semantics(self):
        import base64
        from io import BytesIO
        from zipfile import ZipFile

        output = BytesIO()
        with ZipFile(output,'w') as archive:
            archive.writestr('word/document.xml', """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body><w:p><w:pPr><w:pStyle w:val="Title"/></w:pPr><w:r><w:t>My</w:t><w:tab/><w:t>lesson</w:t></w:r></w:p>
              <w:tbl><w:tr><w:tc><w:p><w:r><w:t>A</w:t><w:br/><w:t>B</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
              </w:body></w:document>""")
        raw = output.getvalue()
        material = 'shared-word-reader-fixture'
        attachment = dict(name='fixture.docx',data=base64.b64encode(raw).decode())
        try:
            with self.studio.db() as db:
                self.studio.studio_save(db,'lesson_material','student_a',dict(attachment=attachment),material)
            url = '/api/studio/materials/'+material+'/docx-preview'
            result = self.member().get(url)
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.json['blocks'], [dict(kind='paragraph',style='Title',text='My\tlesson'),
                                                     dict(kind='table',rows=[['A\nB']])])
            self.assertEqual(self.member('student_b').get(url).status_code,404)
            pages = self.studio.teacher_reader_document(raw,'.docx')
            self.assertEqual(pages[0]['text'],'My\tlesson\n\nA\nB')
        finally:
            with self.studio.db() as db:
                db.execute("DELETE FROM studio_items WHERE id=? AND owner='student_a'",(material,))

    def test_teacher_reader_scanned_pdf_keeps_page_positions(self):
        import io
        from PIL import Image
        output=io.BytesIO()
        image=Image.new('RGB',(100,100),'white')
        image.save(output,format='PDF',save_all=True,append_images=[image])
        pages=self.studio.teacher_reader_document(output.getvalue(),'.pdf')
        self.assertEqual([p['page'] for p in pages],[1,2])
        self.assertEqual([p['source'] for p in pages],['scan','scan'])
        self.assertEqual([p['text'] for p in pages],['',''])

    def test_footer_wordmark_and_policy_order(self):
        import io
        from PIL import Image
        client=self.studio.app.test_client()
        response=client.get('/blissful-footer-wordmark.png')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.mimetype,'image/png')
        with Image.open(io.BytesIO(response.data)) as logo:
            self.assertGreater(logo.width,logo.height)
            self.assertEqual(logo.mode,'RGBA')
        page=client.get('/').get_data(as_text=True)
        footer=page.split('<footer>',1)[1].split('</footer>',1)[0]
        self.assertIn('src="/blissful-footer-wordmark.png"',footer)
        self.assertIn('aria-label="고객센터"',footer)
        self.assertIn('class="footer-business-row"',footer)
        self.assertIn('class="footer-bottom-row"',footer)
        self.assertNotIn('id="viewToggle"',footer)
        self.assertLess(footer.index('id="businessFooter"'),footer.index('class="policyLinks"'))
        self.assertIn('href="/admin-login" class="business-name-admin"',footer)
        self.assertIn('>Blissful Studio</a>)',footer)
        self.assertLess(footer.index('class="policyLinks"'),footer.index('id="contactCenterOpen"'))
        contact=footer.split('id="contactCenterOpen"',1)[1].split('</button>',1)[0]
        self.assertIn('aria-label="고객센터"',contact)
        self.assertIn('<svg',contact)
        self.assertNotIn('>고객센터<',contact)
        self.assertIn('data-field="상호명"',footer)
        self.assertIn('<section class="business-footer" id="businessFooter"',footer)
        self.assertNotIn('Customer Contact Center',footer)
        self.assertNotIn('>Admin login</button>',footer)

    def test_admin_entry_renders_login_without_home_calendar(self):
        client=self.studio.app.test_client()
        for url in ('/admin-login','/?page=admin'):
            with self.subTest(url=url):
                response=client.get(url)
                self.assertEqual(response.status_code,200)
                page=response.get_data(as_text=True)
                self.assertIn('<section class="hidden" id="account">',page)
                self.assertIn('<section id="teacher">',page)
                self.assertIn('<form id="loginForm"',page)
                self.assertIn('<form id="loginForm" method="post" autocomplete="on"',page)
                self.assertIn('name="username" value="blissful-admin" autocomplete="username"',page)
                self.assertIn('autocomplete="current-password" id="adminKey" name="password"',page)
                self.assertIn('id="rememberAdminPassword"',page)
                self.assertIn('<div class="hidden" id="dashboard">',page)
                self.assertIn('no-store',response.headers.get('Cache-Control',''))
                self.assertIn('noindex',response.headers.get('X-Robots-Tag',''))
        home=client.get('/').get_data(as_text=True)
        self.assertIn('<section id="account">',home)
        self.assertNotIn('<section class="hidden" id="teacher">',home)

    def test_board_routes_hide_home_calendar_before_javascript(self):
        client=self.studio.app.test_client()
        with patch('studio_search_pages.seo_enabled', return_value=True), patch('studio_search_pages.seo_shared_rows', return_value=[]):
            retired=client.get('/public/student-board')
            self.assertEqual(retired.status_code,302)
            self.assertEqual(retired.headers['Location'],'/?page=neighbors')
            self.assertNotIn('/public/student-board',client.get('/sitemap.xml').get_data(as_text=True))
            for url,view in (('/public/beatitudes','dailyBeatitudes'),('/?page=seven-days-beatitudes','sevenBeatitudes'),('/?page=neighbors','neighborsPage'),('/?page=favbread','sevenBeatitudes'),
                             ('/public/about','about'),('/?page=board','sevenBeatitudes'),('/?page=daily-beatitudes','dailyBeatitudes')):
                with self.subTest(url=url):
                    response=client.get(url)
                    self.assertEqual(response.status_code,200)
                    page=response.get_data(as_text=True)
                    self.assertIn('<section class="hidden" id="account">',page)
                    self.assertNotIn('<section id="account">',page)
                    self.assertIn('<section id="'+view+'">',page)
            home=client.get('/').get_data(as_text=True)
            self.assertIn('<section id="account">',home)
            self.assertNotIn('<section class="hidden" id="board">',home)

    def test_favbread_search_routes_are_public_text_only_and_revoke_immediately(self):
        from studio_diary_community import post_key
        from studio_diary_search import SEARCH_POLICY
        import studio_request_context as context
        from xml.etree import ElementTree as ET

        day = context.now().date().isoformat()
        # Isolate journal fixtures from all other launch tests.
        with tempfile.TemporaryDirectory() as root, patch('studio_settings.DB', str(Path(root)/'search.sqlite3')):
            import studio_schema
            from studio_workspace_schema import init_workspace
            studio_schema.init_schema(str(Path(root)/'search.sqlite3'))
            init_workspace(str(Path(root)/'search.sqlite3'))
            with context.db() as c:
                c.execute("""INSERT INTO students(id,name,email,password_hash,created,verified)
                             VALUES('student_a','Secret legal name','private@example.invalid','unused',0,1)""")
            client = self.studio.app.test_client()
            member = self.member()
            key = post_key('student_a', day)
            path = '/public/journal/'+key
            def urls():
                return {node.text for node in ET.fromstring(client.get('/sitemap.xml').data)
                        .findall('.//{*}loc')}
            self.assertNotIn(self.studio.seo_origin()+path, urls())  # no journal schema yet
            self.assertEqual(client.get(path).status_code, 404)
            def change(**kwargs):
                return self.post(member, '/api/student/diary', dict(day=day, **kwargs))
            draft = change(action='save', original='Private before-edit text.', title='<script>alert(1)</script>')
            self.assertEqual(draft.status_code, 200, draft.get_json())
            stamp = draft.json['item']['updated']
            with context.db() as c:
                c.execute("UPDATE private_diary SET corrected=?,feedback=? WHERE owner=? AND day=?",
                          ('Public after-edit <b>text</b>.','Private feedback.','student_a',day))
            def publish(visibility='public', policy=SEARCH_POLICY):
                return change(action='publish', visibility=visibility,
                              updated=stamp, share_consent=True, search_policy=policy)
            self.assertEqual(publish(policy=None).status_code, 200)
            self.assertEqual(client.get(path).status_code, 404)
            self.assertNotIn(self.studio.seo_origin()+path, urls())
            self.assertEqual(publish().status_code, 200)
            response = client.get(path, headers={'Host':'untrusted.example'})
            self.assertEqual(response.status_code, 200)
            html = response.get_data(as_text=True)
            self.assertIn('Public after-edit &lt;b&gt;text&lt;/b&gt;.', html)
            self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html)
            for private in ('Private before-edit text.', 'Private feedback.', 'private@example.invalid',
                            'Secret legal name', '<script>alert(1)</script>', 'untrusted.example'):
                self.assertNotIn(private, html)
            self.assertIn('name="robots" content="index, follow', html)
            self.assertNotIn('X-Robots-Tag', response.headers)
            self.assertIn('no-store', response.headers['Cache-Control'])
            self.assertIn(self.studio.seo_origin()+path, urls())
            self.assertIn(self.studio.seo_origin()+path, html)
            self.assertNotIn('Disallow: /public/', client.get('/robots.txt').text)
            self.assertIn('noindex', client.get('/policy/privacy').headers['X-Robots-Tag'])
            self.assertEqual(client.get('/public/journal/not-a-key').status_code, 404)
            with patch('studio_settings.REVIEW_MODE', True):
                self.assertEqual(client.get(path).status_code, 404)
                self.assertNotIn(self.studio.seo_origin()+path, urls())
            for visibility in ('member_only', 'private'):
                self.assertEqual(publish(visibility).status_code, 200)
                blocked = client.get(path)
                self.assertEqual(blocked.status_code, 404)
                self.assertIn('noindex', blocked.headers['X-Robots-Tag'])
                self.assertNotIn(self.studio.seo_origin()+path, urls())
                self.assertEqual(publish().status_code, 200)
            self.assertEqual(self.post(member, '/api/diary/community/delete', {'post':key}).status_code, 200)
            self.assertEqual(client.get(path).status_code, 404)
            self.assertNotIn(self.studio.seo_origin()+path, urls())
            self.assertEqual(publish().status_code, 200)
            self.assertEqual(change(action='delete').status_code, 200)
            self.assertEqual(client.get(path).status_code, 404)
            self.assertNotIn(self.studio.seo_origin()+path, urls())

    def test_home_shortcut_brand_assets(self):
        import io
        from PIL import Image
        client=self.studio.app.test_client()
        manifest=client.get('/blissful-studio.webmanifest')
        self.assertEqual(client.get('/manifest.webmanifest').json,manifest.json)
        self.assertEqual(manifest.status_code,200)
        self.assertEqual(manifest.json['short_name'],'Blissful Studio')
        self.assertEqual(manifest.json['name'],'Blissful Studio')
        self.assertEqual(manifest.json['start_url'],'/')
        for variant,size in [('180',180),('192',192),('512',512),('512-maskable',512)]:
            response=client.get('/studio-shortcut-icon/'+variant+'.png')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.mimetype,'image/png')
            self.assertIn('public',response.headers['Cache-Control'])
            with Image.open(io.BytesIO(response.data)) as icon:
                self.assertEqual(icon.size,(size,size))
                self.assertEqual(icon.getpixel((0,0)),(250,247,237))
                self.assertGreater(len(icon.getcolors(size*size)),20)
        for icon in manifest.json['icons']:
            response=client.get(icon['src'])
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.mimetype,'image/png')
            with Image.open(io.BytesIO(response.data)) as image:
                self.assertEqual(image.size,tuple(map(int,icon['sizes'].split('x'))))
        self.assertEqual(client.get('/studio-shortcut-icon/invalid.png').status_code,404)
        for variant,size in [('180',180),('192',192),('512',512),('512-maskable',512)]:
            response=client.get('/static/blissful-home-v3-'+variant+'.png')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.mimetype,'image/png')
            with Image.open(io.BytesIO(response.data)) as icon:
                self.assertEqual(icon.size,(size,size))
        for size in (192,512):
            legacy=client.get(f'/static/blissful-icon-{size}.png')
            approved=client.get(f'/blissful-studio-icon-{size}.png')
            self.assertEqual(legacy.status_code,200)
            with Image.open(io.BytesIO(legacy.data)) as old, Image.open(io.BytesIO(approved.data)) as brand:
                self.assertEqual(old.convert('RGB').tobytes(),brand.convert('RGB').tobytes())
        worker=(Path(self.studio.app.static_folder)/'service-worker.js').read_text()
        self.assertIn("icon:'/blissful-studio-icon-192.png?v=4'",worker)
        self.assertNotIn("icon:'/static/blissful-icon-192.png'",worker)
        self.assertIn("badge:'/blissful-push-badge.png?v=1'",worker)
        self.assertNotIn("badge:'/blissful-bookmark-icon.png",worker)
        badge=client.get('/blissful-push-badge.png?v=1')
        self.assertEqual(badge.status_code,200)
        self.assertEqual(badge.mimetype,'image/png')
        self.assertIn('public',badge.headers['Cache-Control'])
        with Image.open(io.BytesIO(badge.data)) as image:
            self.assertEqual(image.size,(96,96))
            self.assertEqual(image.mode,'RGBA')
            alpha=image.getchannel('A')
            self.assertEqual(alpha.getextrema(),(0,255))
            self.assertEqual(alpha.getpixel((0,0)),0)
            self.assertEqual(alpha.getpixel((95,95)),0)
            self.assertGreater(alpha.getbbox()[0],0)
            self.assertLess(alpha.getbbox()[2],96)
            opaque=sum(a>127 for a in alpha.getdata())
            self.assertGreater(opaque,96*96//10)
            self.assertLess(opaque,96*96//2)
            # The exact same three-leaf shape is recognizable at badge size.
            with Image.open(io.BytesIO(client.get('/blissful-bookmark-icon.png').data)) as favicon:
                red=favicon.convert('RGB').resize((96,96),Image.Resampling.LANCZOS).getchannel('R')
                mark=[a>127 for a in alpha.getdata()]
                browser_mark=[r<171 for r in red.getdata()]
                self.assertGreater(sum(a==b for a,b in zip(mark,browser_mark))/len(mark),.98)
        with patch.multiple('studio_settings',STAGING=True,REVIEW_MODE=False):
            self.assertEqual(client.get('/blissful-push-badge.png').status_code,401)
        for url in ['/apple-touch-icon.png','/apple-touch-icon-precomposed.png']:
            response=client.get(url)
            self.assertEqual(response.status_code,200)
            with Image.open(io.BytesIO(response.data)) as icon:
                self.assertEqual(icon.size,(180,180))
        favicon=client.get('/favicon.ico?v=5')
        self.assertEqual(favicon.status_code,200)
        with Image.open(io.BytesIO(favicon.data)) as icon:
            self.assertEqual(icon.format,'ICO')
            self.assertIn((192,192),icon.ico.sizes())
        page=client.get('/').get_data(as_text=True)
        early=page[:2048]
        self.assertEqual(self.studio.SEO_TITLE,'영어로 소통하는 즐거움 블리스풀 스튜디오')
        self.assertIn('<title>'+self.studio.SEO_TITLE+'</title>',early)
        for url in ('/home-screen','/?shortcut=1'):
            shortcut=client.get(url)
            self.assertEqual(shortcut.status_code,200)
            shortcut_page=shortcut.get_data(as_text=True)
            self.assertIn('<title>Blissful Studio</title>',shortcut_page[:2048])
            self.assertIn('<meta property="og:title" content="Blissful Studio">',shortcut_page[:2048])
            self.assertIn('<meta name="twitter:title" content="Blissful Studio">',shortcut_page[:2048])
            self.assertIn('href="/blissful-studio-icon-192.png"',shortcut_page[:2048])
            self.assertIn('href="/blissful-studio.webmanifest"',shortcut_page[:2048])
            self.assertIn('noindex',shortcut.headers.get('X-Robots-Tag',''))
            self.assertIn('name="robots" content="noindex, nofollow"',shortcut_page)
            self.assertIn('/home-screen"',shortcut_page)
        page += self.delivered_core(client, client.get('/?page=home').get_data(as_text=True))
        self.assertIn('휴대폰 브라우저의 메뉴(⋮) 또는 공유 버튼에서 ‘홈 화면에 추가’를 선택해 주세요.',page)
        self.assertNotIn('이름이 다르게 표시되면 Blissful Studio로 변경해 주세요.',page)
        self.assertNotIn('홈 화면 추가용 페이지',page)
        self.assertIn('<meta name="application-name" content="Blissful Studio">',early)
        self.assertIn('<meta name="apple-mobile-web-app-title" content="Blissful Studio">',early)
        self.assertIn('href="/blissful-studio.webmanifest"',early)
        self.assertIn('href="/blissful-studio-icon-180.png"',early)
        self.assertIn('href="/blissful-studio-icon-192.png"',early)
        self.assertIn('href="/blissful-bookmark-icon.png"',early)
        self.assertLess(page.index('rel="manifest"'),page.index('<link rel="stylesheet" href="/studio-assets/home-'))
        self.assertLess(page.index('rel="manifest"'),page.index('<script'))
        self.assertNotIn("beforeinstallprompt',e=>e.preventDefault()",page)


    def test_review_mode_home_screen_public_branding_only(self):
        import io
        from PIL import Image
        client=self.studio.app.test_client()
        with patch.multiple('studio_settings',REVIEW_MODE=True,STAGING=True,REVIEW_ENABLED=False):
            for path in ('/', '/home-screen', '/?shortcut=1'):
                self.assertEqual(client.get(path).status_code,404,path)
            for variant,size in [('180',180),('192',192),('512',512),('512-maskable',512)]:
                response=client.get('/blissful-studio-icon-'+variant+'.png')
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.mimetype,'image/png')
                with Image.open(io.BytesIO(response.data)) as image:
                    self.assertEqual(image.size,(size,size))
            self.assertEqual(client.get('/favicon.ico').status_code,200)
            manifest=client.get('/blissful-studio.webmanifest')
            self.assertEqual(manifest.status_code,200)
            self.assertEqual(manifest.json['name'],'Blissful Studio')
            self.assertEqual(manifest.json['short_name'],'Blissful Studio')
            self.assertEqual(manifest.json['start_url'],'/')
            for url in ('/studio','/studio/'):
                old=client.get(url)
                self.assertEqual(old.status_code,302)
                self.assertEqual(old.headers['Location'],'/')
                self.assertEqual(client.get(url,follow_redirects=True).status_code,404)
            for path in ('/studio?preview=1','/studio?page=login','/api/config','/service-worker.js','/manifest.webmanifest','/static/index.html','/blissful-studio-icon-invalid.png'):
                self.assertEqual(client.get(path).status_code,401,path)
        with patch.multiple('studio_settings',REVIEW_MODE=False,STAGING=True):
            self.assertEqual(client.get('/studio').status_code,401)
            self.assertEqual(client.get('/home-screen').status_code,401)
            self.assertEqual(client.get('/blissful-studio-icon-192.png').status_code,401)

    def test_retired_payment_reviewer_entry_preserves_normal_policies(self):
        import studio_settings
        self.assertFalse(studio_settings.REVIEW_ENABLED)
        self.assertFalse(studio_settings.REVIEW_CHECKOUT)
        client = self.studio.app.test_client()
        for path in ('/review', '/review/api/config', '/review/payment/success', '/review/payment/fail'):
            self.assertEqual(client.get(path).status_code,404,path)
        self.assertEqual(client.get('/api/studio/reviews').status_code,200)
        for name in ('privacy','terms','refund'):
            response=client.get('/review-policy/'+name)
            self.assertEqual(response.status_code,200)
            self.assertNotIn('심사용 정책 안내',response.get_data(as_text=True))

    def test_studio_alias_normal_mode(self):
        client=self.studio.app.test_client()
        for path in ('/studio','/studio/'):
            r=client.get(path)
            self.assertEqual(r.status_code,302)
            self.assertEqual(r.headers['Location'],'/')

    def test_public_search_favicon(self):
        import io
        from PIL import Image
        s=self.studio
        client=s.app.test_client()
        for staging,review in ((False,False),(True,True)):
            with patch.multiple('studio_settings',STAGING=staging,REVIEW_MODE=review,REVIEW_ENABLED=False):
                root=client.get('/')
                self.assertEqual(root.status_code,404 if review else 200)
                if not review:
                    self.assertIn('<link rel="icon" type="image/png" sizes="192x192" href="/blissful-bookmark-icon.png">',root.get_data(as_text=True)[:2048])
                for path in ('/blissful-studio-icon-192.png','/blissful-studio-icon-512.png','/favicon.ico','/blissful-bookmark-icon.png'):
                    response=client.get(path)
                    self.assertEqual(response.status_code,200)
                    self.assertNotIn('noindex',response.headers.get('X-Robots-Tag',''))
                    with Image.open(io.BytesIO(response.data)) as icon:
                        self.assertEqual(icon.width,icon.height)
                        self.assertGreaterEqual(icon.width,48)
        with patch.multiple('studio_settings',STAGING=False,REVIEW_MODE=False):
            browser=client.get('/blissful-bookmark-icon.png')
            shortcut=client.get('/blissful-studio-icon-192.png')
            self.assertNotEqual(browser.data,shortcut.data)
            with Image.open(io.BytesIO(browser.data)) as icon:
                self.assertEqual(icon.size,(192,192))
                rgb=icon.convert('RGB')
                self.assertEqual(rgb.getpixel((0,0)),(238,230,245))
                self.assertIn((104,70,135),set(rgb.getdata()))
                favicon=client.get('/favicon.ico')
                with Image.open(io.BytesIO(favicon.data)) as ico:
                    self.assertEqual(ico.ico.getimage((192,192)).convert('RGB').tobytes(),rgb.tobytes())
            self.assertEqual(client.get('/apple-touch-icon.png').data,client.get('/blissful-studio-icon-180.png').data)
            launcher=client.get('/home-screen').get_data(as_text=True)
            self.assertIn('<link rel="icon" type="image/png" sizes="192x192" href="/blissful-studio-icon-192.png">',launcher)
            self.assertNotIn('href="/blissful-bookmark-icon.png"',launcher[:2048])
            manifest=client.get('/blissful-studio.webmanifest').json
            self.assertTrue(all(i['src'].startswith('/blissful-studio-icon-') for i in manifest['icons']))
        with patch.multiple('studio_settings',STAGING=True,REVIEW_MODE=False):
            self.assertEqual(client.get('/blissful-bookmark-icon.png').status_code,401)
            response=client.get('/blissful-studio-icon-192.png')
            self.assertEqual(response.status_code,401)
            self.assertIn('noindex',response.headers.get('X-Robots-Tag',''))

    def test_bilingual_search_site_name(self):
        import json, re
        s=self.studio
        name='블리스풀 영어 스튜디오 Blissful English Studio'
        with patch('studio_search_pages.seo_enabled', return_value=True):
            page=s.seo_apply_head('<html><head><title>Old</title></head><body></body></html>',s.SEO_TITLE,s.SEO_DESCRIPTION,'/',kind='home')
        self.assertIn('<meta property="og:site_name" content="'+name+'">',page)
        self.assertIn('"@type":"WebSite","@id":"'+s.seo_origin()+'/#website","name":"'+name+'"',page)
        self.assertIn('"alternateName":["Blissful English Studio","블리스풀 영어 스튜디오","블리스풀 스튜디오","Blissful Studio","블리스풀 영어","Blissful English"]',page)
        with patch('studio_search_pages.seo_enabled', return_value=True):
            home=s.app.test_client().get('/').get_data(as_text=True)
        data=json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',home,re.S).group(1))
        studio=next(x for x in data['@graph'] if x['@id'].endswith('/#studio'))
        visible=re.sub(r'<(script|style)\b.*?</\1>','',home[home.index('<body'):],flags=re.S)
        for searched in ('블리스풀 스튜디오','블리스풀 영어','블리스풀 영어 스튜디오','Blissful Studio','Blissful English Studio','Blissful English'):
            with self.subTest(searched=searched):
                self.assertIn(searched,[studio['name'],*studio['alternateName']])
                self.assertIn(searched,visible)
        self.assertIn('<title>'+s.SEO_TITLE+'</title>',page)

    def test_brand_first_home_description_and_about_credentials(self):
        client=self.studio.app.test_client()
        expected='영등포구청역·방배역 대면 및 화상 영어회화 수업. 억지로 공부하는 영어가 아닌, 즐거운 일상의 대화로 만나는 영어. 편안한 분위기 속에서 자신의 생각과 마음을 자유롭게 표현해 보세요. 맞춤형 1:1 영어회화, 비즈니스 영어, 오픽, 토익스피킹, 영어 원서 읽기.'
        self.assertEqual(self.studio.SEO_DESCRIPTION,expected)
        self.assertLessEqual(len(expected),170)
        for path in ('/','/home-screen'):
            page=client.get(path).get_data(as_text=True)
            self.assertIn('<meta name="description" content="'+expected+'">',page)
            self.assertIn('<meta property="og:description" content="'+expected+'">',page)
            # Education credentials belong on the introduction page, not the home card.
            guest_card=page.split('id="guestIntro"',1)[1].split('</section>',1)[0]
            for credential in ('토론토대학','런던대학','LLB','TESOL'):
                self.assertNotIn(credential,guest_card)
        with patch('studio_search_pages.seo_enabled', return_value=True):
            response=client.get('/public/about')
            self.assertEqual(response.status_code,200)
            about=response.get_data(as_text=True)
            self.assertIn('<meta name="description" content="영등포구청역·방배역 대면 및 화상 영어회화 수업. 토론토대학(University of Toronto)',about)
            self.assertIn('class="teacher-credentials teacher-credentials-subtle"',about)
            self.assertIn('TESOL Certificate</span>',about)
            self.assertIn('"@type":"Person"',about)
            self.assertIn('"hasCredential"',about)
        with patch.multiple('studio_settings',REVIEW_MODE=True,STAGING=True,REVIEW_ENABLED=False):
            for path in ('/','/home-screen'):
                response=client.get(path)
                self.assertEqual(response.status_code,404)

    def test_terms_class_size_in_public_and_draft_policies(self):
        from pathlib import Path
        client=self.studio.app.test_client()
        for approved in (True,False):
            with patch.multiple('studio_settings', PUBLIC=approved, POLICY_APPROVED=approved,
                                POLICY_DIR=Path(__file__).resolve().parents[1]/'policies'):
                response=client.get('/policy/terms')
                self.assertEqual(response.status_code,200)
                page=response.get_data(as_text=True)
                self.assertIn('수업당 정원은 최대 8명입니다.',page)
                self.assertIn('독서모임은 최대 4명입니다.',page)
                for policy in (page,client.get('/policy/refund').get_data(as_text=True)):
                    self.assertIn('첫 수업이 늦어지면, 유효기간은 결제 7일 뒤부터 시작돼요.',policy)
                    self.assertNotIn('수업 전이라도',policy)
                self.assertIn('대면 또는 온라인으로 영어 수업을 제공합니다.',page)
                self.assertNotIn('성인',page)
                self.assertNotIn('1:1',page)

    def test_one_won_bank_pass_restricted_and_not_bookable(self):
        s=self.studio
        student=self.member()
        teacher=self.teacher()
        payload={'duration':25,'quantity':4,'method':'bank','order_before_transfer':True,'bank_test_pass':True,'depositor':'Test one won','policy_version':s.POLICY_VERSION,'accept':True}
        with patch.multiple('studio_settings',PUBLIC=True,STAGING=False,REVIEW_MODE=False,BANK_ENABLED=True,BANK_ACCOUNT={'bank':'Test','account':'000','holder':'Test'}), patch.dict(os.environ,{'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}):
            self.assertEqual(self.bank_relay().status_code,200)
            self.assertFalse(student.get('/api/student/passes').json['bank_test_allowed'])
            self.assertEqual(self.post(student,'/api/passes/purchase',payload).status_code,403)
            self.assertEqual(self.post(student,'/api/admin/bank-test-members',{'owner':'student_a','enabled':True}).status_code,403)
            self.assertEqual(self.post(teacher,'/api/admin/bank-test-members',{'owner':'student_a','enabled':True}).status_code,200)
            self.assertTrue(student.get('/api/student/passes').json['bank_test_allowed'])
            self.assertFalse(self.member('student_b').get('/api/student/passes').json['bank_test_allowed'])
            r=self.post(student,'/api/passes/purchase',payload)
            self.assertEqual(r.status_code,200,r.json)
            self.assertEqual(r.json['amount'],1)
            ident=r.json['id']
            try:
                edit={'id':ident,'depositor':'Corrected one won'}
                other=self.member('student_b')
                self.assertEqual(self.post(other,'/api/student/bank-order/depositor',edit).status_code,404)
                self.assertEqual(self.post(student,'/api/student/bank-order/depositor',edit).status_code,200)
                self.assertEqual(self.bank_relay([self.bank_deposit(ident,'Test one won',1)]).json['issued'],0)
                deposit=self.bank_deposit(ident,'CORRECTED ONE WON',1)
                self.assertEqual(self.bank_relay([deposit]).json['issued'],1)
                self.assertEqual(self.bank_relay([deposit]).json['issued'],0)
                with s.db() as c:
                    row=c.execute('SELECT status,remaining FROM pass_orders WHERE id=?',(ident,)).fetchone()
                    self.assertEqual(tuple(row),('paid',4))
                    self.assertEqual(c.execute('SELECT COUNT(*) FROM accounting_payments WHERE order_id=?',(ident,)).fetchone()[0],1)
                    self.assertFalse(any(o['id']==ident for o in s.usable_orders(c,'student_a',25,'paid')))
                    self.assertIsNone(c.execute('SELECT 1 FROM bank_cash_receipts WHERE order_id=?',(ident,)).fetchone())
                # Existing real test payment can explicitly request a receipt, never twice.
                receipt={'id':ident,'cash_receipt_type':'personal','cash_receipt_identifier':'01012345678'}
                with patch('studio_checkout_policy.cash_receipts_enabled', return_value=True), patch('studio_checkout_policy.process_cash_receipt_queue'):
                    self.assertEqual(self.post(other,'/api/student/test-cash-receipt',receipt).status_code,403)
                    self.assertEqual(self.post(student,'/api/student/test-cash-receipt',{**receipt,'id':''}).status_code,400)
                    result=self.post(student,'/api/student/test-cash-receipt',receipt)
                    self.assertEqual(result.status_code,200,result.json)
                    self.assertEqual(result.json['cash_receipt']['status'],'queued')
                    self.assertEqual(self.post(student,'/api/student/test-cash-receipt',receipt).status_code,409)
                # Both pass lists load the same public receipt summary without a lookup per row.
                with patch.object(s.cash_receipts,'summary',side_effect=AssertionError('Per-order receipt query')):
                    for client,path in ((student,'/api/student/passes'),(teacher,'/api/admin/passes')):
                        rows=client.get(path).json['orders']
                        order=next(row for row in rows if row['id']==ident)
                        self.assertEqual(order['cash_receipt'],result.json['cash_receipt'])
                        self.assertNotIn(receipt['cash_receipt_identifier'],str(order))
                        self.assertFalse({'identifier','provider_id','cancel_id'} & order['cash_receipt'].keys())
                # Exercise the real worker using a simulated PaySync response, never issue a live receipt in CI.
                calls=[]
                def provider(path,payload=None):
                    calls.append((path,payload))
                    return {'id':'crt_onewon','status':'ISSUED','kind':'ORIGINAL','amount':1,'ntsConfirmNum':'TEST-APPROVAL'}
                with patch.object(s.cash_receipts,'configured',return_value=True), s.db() as c:
                    self.assertTrue(s.cash_receipts.process_one(c,call=provider))
                    self.assertEqual(calls[0][1],{'type':'PERSONAL','selfIssued':False,'amount':1,'identifier':'01012345678'})
                    self.assertEqual(s.cash_receipts.summary(c,ident)['status'],'ISSUED')
                    self.assertEqual(c.execute('SELECT identifier FROM bank_cash_receipts WHERE order_id=?',(ident,)).fetchone()[0],'')
                self.assertFalse(any(o['id']==ident for o in student.get('/api/student/certificates').json['orders']))
                self.assertEqual(self.post(student,'/api/student/bank-order/depositor',{'id':ident,'depositor':'After paid'}).status_code,409)
            finally:
                self.post(teacher,'/api/admin/bank-test-members',{'owner':'student_a','enabled':False})
                with s.db() as c:
                    c.execute('DELETE FROM bank_cash_receipts WHERE order_id=?',(ident,))
                    c.execute('DELETE FROM bankapi_prior_names WHERE order_id=?',(ident,))
                    c.execute('DELETE FROM accounting_payments WHERE order_id=?',(ident,))
                    c.execute('DELETE FROM purchase_consents WHERE order_id=?',(ident,))
                    c.execute('DELETE FROM pass_orders WHERE id=?',(ident,))

    def test_repeat_confirmed_bank_purchase_same_remitter(self):
        s=self.studio
        member=self.member()
        payload={'duration':25,'quantity':4,'method':'bank','order_before_transfer':True,'depositor':'Repeat purchase test','policy_version':s.POLICY_VERSION,'accept':True}
        ids=[]
        with patch.multiple('studio_settings',PUBLIC=True,STAGING=False,REVIEW_MODE=False,BANK_ENABLED=True,BANK_ACCOUNT={'bank':'Test','account':'000','holder':'Test'}), patch.dict(os.environ,{'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}):
            self.assertEqual(self.bank_relay().status_code,200)
            try:
                first=self.post(member,'/api/passes/purchase',payload)
                self.assertEqual(first.status_code,200,first.json)
                ids.append(first.json['id'])
                with s.db() as c:
                    c.execute("UPDATE pass_orders SET created=? WHERE id=?",(time.time()-120,ids[0]))
                dep1=self.bank_deposit(ids[0],payload['depositor'],100000)
                self.assertEqual(self.bank_relay([dep1]).json['issued'],1)
                second=self.post(member,'/api/passes/purchase',payload)
                self.assertEqual(second.status_code,200,second.json)
                ids.append(second.json['id'])
                self.assertNotEqual(ids[0],ids[1])
                self.assertEqual(self.post(member,'/api/passes/purchase',payload).json['id'],ids[1])
                self.assertEqual(self.post(self.member('student_b'),'/api/passes/purchase',payload).status_code,409)
                self.assertEqual(self.bank_relay([dep1]).json['issued'],0)
                dep2=self.bank_deposit(ids[1],payload['depositor'].upper(),100000)
                self.assertEqual(self.bank_relay([dep1,dep2]).json['issued'],1)
                self.assertEqual(self.bank_relay([dep1,dep2]).json['issued'],0)
                with s.db() as c:
                    rows=c.execute("SELECT status,remaining,bank_reference FROM pass_orders WHERE id IN (?,?)",tuple(ids)).fetchall()
                    self.assertEqual(len(rows),2)
                    self.assertTrue(all(r['status']=='paid' and r['remaining']==4 for r in rows))
                    self.assertEqual(len({r['bank_reference'] for r in rows}),2)
            finally:
                with s.db() as c:
                    for ident in ids:
                        c.execute('DELETE FROM bank_cash_receipts WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM bankapi_prior_names WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM accounting_payments WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM purchase_consents WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM pass_orders WHERE id=?',(ident,))

    @contextmanager
    def galaxy_checkout(self):
        import secrets
        owner = 'galaxy_fixture'
        token = secrets.token_hex(32)
        base = 'https://trigger.macrodroid.com/mock-device/blissfulorder'
        phone = '+821000000000'
        with self.studio.db() as c:
            c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,phone_verified)
                         VALUES(?,?,?,?,?,?,?,?,1)""", (owner,'모의 주문','galaxy@example.invalid',phone,
                                                       'unused',time.time(),1,self.studio.POLICY_VERSION))
            c.execute('INSERT INTO trial_guest_phones VALUES(?,?)', (phone,owner))
        with patch.multiple('studio_settings', PUBLIC=True, STAGING=False, REVIEW_MODE=False), \
                patch.dict(os.environ, MACRODROID_WEBHOOK_URL=base, MACRODROID_INVOICE_TOKEN=token), \
                patch('studio_card_invoices.http.client.HTTPSConnection') as connection:
            connection.return_value.getresponse.return_value.__enter__.return_value.status = 200
            member = self.member(owner)
            device = self.studio.app.test_client()

            def purchase(duration=50, quantity=4, **extras):
                data = dict(duration=duration, quantity=quantity, method='card',
                            accept=True, policy_version=self.studio.POLICY_VERSION)
                response = self.post(member, '/api/passes/purchase', {**data, **extras})
                response.get_data()
                response.close()  # WSGI closes the iterator after checkout has completed.
                return response

            def invoice(ref, credential=token, *, webhook=None):
                headers = {'Authorization':'Bearer '+credential, 'X-Order-Id':ref}
                if webhook is not None:
                    headers['X-Webhook-Order-Id'] = webhook
                return device.get('/api/macrodroid/invoice', headers=headers)

            def cancel(ident):
                res = self.post(member, '/api/student/card-order/delete', {'id':ident})
                self.assertEqual(res.status_code, 200, res.json)

            try:
                yield purchase, invoice, cancel, connection
            finally:
                with self.studio.db() as c:
                    # Non-queue checkout also persists cancellation notices now. Remove only this fixture's notices.
                    c.execute("DELETE FROM teacher_notice_events WHERE id IN (SELECT 'system_error:invoice:cancelled:'||id FROM pass_orders WHERE student_id=?)",(owner,))
                    c.execute("DELETE FROM teacher_notice_events WHERE id IN (SELECT 'system_error:invoice:cancel-request:'||r.id FROM pass_order_requests r JOIN pass_orders p ON p.id=r.order_id WHERE p.student_id=?)",(owner,))
                    c.execute('DELETE FROM pass_order_requests WHERE order_id IN (SELECT id FROM pass_orders WHERE student_id=?)',(owner,))
                    c.execute('DELETE FROM purchase_consents WHERE order_id IN (SELECT id FROM pass_orders WHERE student_id=?)', (owner,))
                    c.execute('DELETE FROM pass_orders WHERE student_id=?', (owner,))
                    c.execute('DELETE FROM trial_guest_phones WHERE student_id=?', (owner,))
                    c.execute('DELETE FROM students WHERE id=?', (owner,))

    @contextmanager
    def purchase_alerts(self):
        """Disposable live-mode database and fake transports only."""
        s = self.studio
        with tempfile.TemporaryDirectory() as tmp, \
                patch.multiple('studio_settings', DB=str(Path(tmp)/'notice.sqlite3'),
                               MAIL_FROM='studio@example.test', BASE_URL='https://studio.example.test'), \
                patch.multiple('studio_push_delivery', notification_ready=lambda: True, push_ready=lambda: True), \
                patch('studio_notification_dispatch.native_push_ready', return_value=False), \
                patch('studio_push_delivery.send_push', return_value=True) as push, \
                patch('studio_account_mail.deliver_email', return_value=True) as mail:
            s.init_schema(s.settings.DB)
            s.init_workspace(s.settings.DB)
            s.install_teacher_notice_triggers(s.settings.DB)
            with s.db() as c:
                c.execute("UPDATE teacher_notice_preferences SET push=1,email=1 WHERE kind='purchase'")
                for owner in (s.TEACHER_PUSH_OWNER, 'galaxy_fixture'):
                    c.execute("INSERT INTO push_subscriptions VALUES(?,?,'public','auth',?)",
                              ('https://push.example.test/'+owner, owner, time.time()))
            with self.galaxy_checkout() as (buy, _, cancel, _):
                yield buy, cancel, push, mail

    def test_invoice_request_alert_is_immediate_private_and_separate_from_payment(self):
        import studio_notification_dispatch as dispatch
        with self.purchase_alerts() as (buy, cancel, push, mail), \
                patch('studio_card_invoices.payssam_browser.requested', return_value=True), \
                patch('studio_card_invoices.payssam_browser.configured', return_value=True), \
                patch('studio_card_invoices._wake') as wake:
            self.assertEqual(buy(accept=False).status_code,403)
            push.assert_not_called()
            first = buy().json
            ident = first['id']
            self.assertEqual(first['status'],'card_pending')
            wake.set.assert_called_once()
            push.assert_called_once()
            self.assertEqual(push.call_args.args[1]['student_id'],self.studio.TEACHER_PUSH_OWNER)
            self.assertEqual(push.call_args.args[2],'수강권 청구서 신청')
            self.assertEqual(buy().json['id'],ident)
            push.assert_called_once()
            path = '/api/studio/notification-center'
            def purchases(client):
                return [r for r in client.get(path).json['items'] if r['id'].startswith('teacher:purchase:')]
            rows = purchases(self.teacher())
            self.assertEqual([r['title'] for r in rows],['수강권 청구서 신청'])
            self.assertFalse(rows[0]['read'])
            self.assertEqual((rows[0]['target'],rows[0]['order_owner']),('teacher_students','galaxy_fixture'))
            self.assertIn('50분 × 4회 · 190,000원',rows[0]['detail'])
            self.assertEqual(purchases(self.member('galaxy_fixture')),[])
            with self.studio.db() as c:
                order = c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone()
                self.assertEqual(order['remaining'],0)
                self.assertIn(order['display_number'],rows[0]['detail'])
                c.execute("UPDATE card_invoice_jobs SET state='sent' WHERE order_id=?",(ident,))
                self.assertEqual(purchases(self.teacher()),rows)
                c.execute("UPDATE pass_orders SET status='paid',paymentKey='payssam:123456ABCDEF' WHERE id=?",(ident,))
                c.execute("INSERT INTO accounting_payments(order_id,paid_at,method,live) VALUES(?,?,'Card',1)",
                          (ident,time.time()))
                tally = dict(claimed=0, sent=0, failed_or_uncertain=0)
                for _ in range(2):
                    dispatch.dispatch_teacher_events(c,tally,time.time(),'admin@example.test')
                self.assertEqual(tally,dict(claimed=3, sent=3, failed_or_uncertain=0))
            self.assertCountEqual([r['title'] for r in purchases(self.teacher())],
                                  ['수강권 청구서 신청','수강권 결제 완료'])
            self.assertEqual([call.args[2] for call in push.call_args_list],
                             ['수강권 청구서 신청','수강권 결제 완료'])
            self.assertEqual(mail.call_count,2)
            for private in ('모의 주문','190,000',ident,order['display_number'],'01000000000'):
                self.assertNotIn(private,str(push.call_args_list))
                for call in mail.call_args_list:
                    self.assertNotIn(private,call.args[0].get_content())

    def test_teacher_web_revision_is_private_and_tracks_committed_orders(self):
        path = '/api/studio/notification-center'
        check = path + '?revision=1'
        with self.purchase_alerts() as (buy, cancel, push, mail), \
                patch('studio_push_delivery.notification_ready',return_value=False):
            teacher = self.teacher()
            member = self.member('galaxy_fixture')
            self.assertEqual(member.get(check).status_code,403)
            self.assertEqual(self.studio.app.test_client().get(check).status_code,403)
            self.assertNotIn('revision',member.get(path).json)
            before = teacher.get(path).json['revision']
            self.assertEqual(teacher.get(check).json,dict(revision=before))
            first = buy().json['id']
            marker = teacher.get(check).json
            self.assertNotEqual(marker,dict(revision=before))
            self.assertEqual(set(marker),{'revision'})
            self.assertNotIn(first,marker['revision'])
            self.assertEqual(buy().json['id'],first)
            self.assertEqual(teacher.get(check).json,marker)
            inbox = teacher.get(path).json
            self.assertEqual(inbox['revision'],marker['revision'])
            notice = next(r for r in inbox['items'] if r['title']=='수강권 청구서 신청')
            self.assertFalse(notice['read'])
            self.assertEqual(self.post(teacher,path,dict(ids=[notice['id']])).json['unread'],inbox['unread']-1)
            with self.studio.db() as c:
                c.execute("UPDATE pass_orders SET status='paid' WHERE id=?",(first,))
            self.assertNotEqual(teacher.get(check).json,marker)
            paid = teacher.get(path).json
            self.assertEqual(paid['unread'],inbox['unread'])
            self.assertTrue(any(r['title']=='수강권 결제 완료' and not r['read'] for r in paid['items']))
            push.assert_not_called()
            mail.assert_not_called()

    def test_purchase_channel_independence_and_new_order_after_cancel(self):
        from studio_notification_dispatch import dispatch_teacher_events
        with self.purchase_alerts() as (buy, cancel, push, mail), patch.dict(os.environ,MACRODROID_WEBHOOK_URL=''):
            with self.studio.db() as c:
                c.execute("UPDATE teacher_notice_preferences SET push=0,email=0 WHERE kind='purchase'")
                c.execute("UPDATE teacher_notice_preferences SET push=1 WHERE kind='system_error'")
                first = buy().json['id']
                push.assert_not_called()
                stored = c.execute("SELECT id FROM teacher_notice_events WHERE kind='purchase'").fetchall()
                self.assertEqual([r[0] for r in stored],['purchase:invoice-request:'+first])
                c.execute("UPDATE teacher_notice_preferences SET push=0 WHERE kind='system_error'")
                cancel(first)
                c.execute("UPDATE teacher_notice_preferences SET push=1,web=0 WHERE kind='purchase'")
                push.side_effect = TimeoutError()
                second = buy().json
                self.assertNotEqual(first,second['id'])
                self.assertEqual(second['status'],'card_pending')
                self.assertEqual(buy().json['id'],second['id'])
                push.assert_called_once()
                self.assertFalse(any(r['id'].startswith('teacher:purchase:') for r in
                    self.teacher().get('/api/studio/notification-center').json['items']))
                self.assertEqual(c.execute("SELECT state FROM notification_log").fetchone()[0],'failed_or_uncertain')
                c.execute("UPDATE teacher_notice_preferences SET push=0 WHERE kind='purchase'")
                dispatch_teacher_events(c,dict(claimed=0,sent=0,failed_or_uncertain=0),time.time(),None)
                push.assert_called_once()

    def test_invoice_rollback_never_wakes_provider_or_notifies(self):
        import sqlite3
        with self.purchase_alerts() as (buy, cancel, push, mail), patch('studio_card_invoices._notify') as provider:
            with self.studio.db() as c:
                c.execute("""CREATE TRIGGER reject_consent BEFORE INSERT ON purchase_consents BEGIN
                             SELECT RAISE(ABORT, 'fixture rollback'); END""")
                with self.assertRaisesRegex(sqlite3.IntegrityError, 'fixture rollback'):
                    buy()
                self.assertEqual(c.execute("SELECT COUNT(*) FROM pass_orders").fetchone()[0],0)
                self.assertEqual(c.execute("SELECT COUNT(*) FROM teacher_notice_events WHERE kind='purchase'").fetchone()[0],0)
            provider.assert_not_called()
            push.assert_not_called()
            mail.assert_not_called()

    def test_manual_sale_notice_only_on_new_member_payment(self):
        with self.purchase_alerts() as (buy, cancel, push, mail):
            teacher = self.teacher()
            def post_entry(**data):
                response = self.post(teacher,'/api/admin/accounting/entry',data)
                self.assertEqual(response.status_code,200,response.json)
                response.close()
            post_entry(kind='sale', amount=190000)
            post_entry(kind='refund', amount=190000, student_id='galaxy_fixture')
            push.assert_not_called()
            post_entry(kind='sale', amount=190000, student_id='galaxy_fixture')
            push.assert_called_once()
            self.assertEqual(push.call_args.args[2],'수동 결제 등록')
            with self.studio.db() as c:
                ident = c.execute("SELECT id FROM accounting_entries WHERE kind='sale' AND student_id<>''").fetchone()[0]
                post_entry(action='edit_entry', id=ident, amount=180000)
                push.assert_called_once()
                self.assertEqual(c.execute("SELECT COUNT(*) FROM pass_orders").fetchone()[0],0)
                self.assertEqual(c.execute("SELECT COUNT(*) FROM teacher_notice_events WHERE kind='purchase'").fetchone()[0],1)

    @contextmanager
    def galaxy_queue(self):
        import studio_card_invoices as invoices
        from types import SimpleNamespace
        with self.galaxy_checkout() as (buy, legacy, cancel, connection), \
                patch.dict(os.environ, MACRODROID_QUEUE_ENABLED='1'):
            client = self.studio.app.test_client()
            def event(action, ref, claim='', **extra):
                headers = {'Authorization':'Bearer '+os.environ['MACRODROID_INVOICE_TOKEN'],
                           'X-Order-Id':ref,'X-Webhook-Order-Id':ref,'X-Invoice-Claim':claim,
                           'X-Booking-Request':'1'}
                return client.post('/api/macrodroid/invoice/'+action, json={}, headers={**headers, **extra})

            def tick(advance=0):
                nonlocal offset
                offset += advance
                invoices._tick()
                return connection.return_value.request.call_args.args[1].split('?orderId=')[1]

            def row(ident):
                with self.studio.db() as c:
                    return dict(c.execute('SELECT * FROM card_invoice_jobs WHERE order_id=?',(ident,)).fetchone())

            def expire(ident):
                with self.studio.db() as c:
                    c.execute('UPDATE card_invoice_jobs SET deadline=1 WHERE order_id=?',(ident,))

            def notices():
                with self.studio.db() as c:
                    return [dict(r) for r in c.execute("SELECT * FROM teacher_notice_events WHERE id LIKE 'system_error:invoice:%'")]

            from datetime import timedelta
            offset = 0
            actual_now = invoices.context.now
            clock = SimpleNamespace(time=lambda: time.time() + offset)
            try:
                with patch.object(invoices, 'time', clock), patch.object(
                        invoices.context, 'now', lambda: actual_now()+timedelta(seconds=offset)):
                    yield SimpleNamespace(buy=buy, cancel=cancel, event=event, tick=tick, row=row, expire=expire,
                                          notices=notices, connection=connection, legacy=legacy)
            finally:
                with self.studio.db() as c:
                    c.execute("DELETE FROM teacher_notice_events WHERE id LIKE 'system_error:invoice:%'")
                    c.execute('DELETE FROM card_invoice_capacity')

    def test_galaxy_test_phone_is_device_only_and_cannot_send(self):
        ref = 'TEST50x8'
        with self.galaxy_queue() as q, patch.dict(os.environ, MACRODROID_QUEUE_ENABLED='0'):
            for bad in ('', '010', '010-00x0-0000', '010000000000'):
                with patch.dict(os.environ, MACRODROID_TEST_PHONE=bad):
                    result = q.event('claim', ref)
                    self.assertEqual(result.status_code, 503)
                    self.assertNotIn('phone', result.json)
            for phone in ('01000000009', '010-0000-0009', '+82 10 0000 0009'):
                with patch.dict(os.environ, MACRODROID_TEST_PHONE=phone):
                    result = q.event('claim', ref)
                    self.assertEqual(result.status_code, 200)
                    self.assertIn('no-store', result.headers['Cache-Control'])
                    self.assertEqual(result.json, dict(orderId=ref, name='테스트', phone='01000000009',
                        amount='370000', formattedAmount='370,000', item='[테스트] 영어 수강권 50분 × 8회', test=True))
                    self.assertEqual(q.legacy(ref).json['phone'], '010')
                    self.assertEqual(q.event('claim', ref, Authorization='Bearer invalid').status_code, 401)
                    self.assertEqual(q.event('claim', ref, **{'X-Webhook-Order-Id':'different'}).status_code, 409)
                    for operation in ('authorize', 'sent', 'low', 'sufficient'):
                        self.assertEqual(q.event(operation, ref).status_code, 400)
            q.connection.assert_not_called()
            with self.studio.db() as c:
                self.assertIsNone(c.execute("SELECT 1 FROM pass_orders WHERE student_id='galaxy_fixture'").fetchone())
                self.assertIsNone(c.execute('SELECT 1 FROM card_invoice_jobs').fetchone())

    def test_galaxy_same_bundle_simultaneous_students_are_isolated(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        import studio_card_invoices as invoices
        other = 'galaxy_second'
        with self.galaxy_queue() as q, patch.dict(os.environ, MACRODROID_TEST_PHONE='01000000009'):
            with self.studio.db() as c:
                c.execute('''INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                             VALUES(?,?,?,?,?,?,?,?)''', (other, '동시 주문', 'second@example.invalid',
                             '+821000000001', 'unused', time.time(), 1, self.studio.POLICY_VERSION))
            try:
                barrier = Barrier(2, timeout=10)
                def buy(owner):
                    client = self.member(owner)
                    barrier.wait()
                    response = self.post(client, '/api/passes/purchase',
                        dict(duration=50, quantity=8, method='card', accept=True, policy_version=self.studio.POLICY_VERSION))
                    response.get_data()
                    response.close()
                    self.assertEqual(response.status_code, 200)
                    return response.json['id']

                with ThreadPoolExecutor(2) as pool:
                    orders = list(pool.map(buy, ['galaxy_fixture', other]))
                    self.assertNotEqual(*orders)
                    list(pool.map(lambda _: invoices._tick(), range(2)))
                expected = dict(zip(orders, [('모의 주문','01000000000'),('동시 주문','01000000001')]))
                with self.studio.db() as c:
                    first, second = [r[0] for r in c.execute(
                        'SELECT order_id FROM card_invoice_jobs WHERE order_id IN (?,?) ORDER BY created,rowid', orders)]
                self.assertEqual(q.connection.call_count, 1)
                self.assertEqual(q.row(second)['state'], 'queued')
                ref = q.tick()
                form = q.event('claim', ref).json
                self.assertEqual((form['name'], form['phone']), expected[first])
                claim = form['claim']
                self.assertEqual(q.event('authorize', ref, claim).status_code, 200)
                q.tick()
                self.assertEqual(q.connection.call_count, 1)
                self.assertEqual(q.event('sent', ref, claim).status_code, 200)
                q.tick(4)
                self.assertEqual(q.connection.call_count, 1)
                self.assertEqual(q.row(second)['state'], 'queued')
                next_ref = q.tick(1)
                self.assertNotEqual(ref, next_ref)
                second_form = q.event('claim', next_ref).json
                self.assertEqual((second_form['name'], second_form['phone']), expected[second])
                self.assertEqual(q.event('authorize', next_ref, claim).status_code, 409)
                self.assertEqual(q.connection.call_count, 2)
                with self.studio.db() as c:
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM pass_orders WHERE id IN (?,?) AND status='card_pending'",
                                               orders).fetchone()[0], 2)
            finally:
                with self.studio.db() as c:
                    c.execute('DELETE FROM purchase_consents WHERE order_id IN (SELECT id FROM pass_orders WHERE student_id=?)', (other,))
                    c.execute('DELETE FROM pass_orders WHERE student_id=?', (other,))
                    c.execute('DELETE FROM students WHERE id=?', (other,))

    def test_galaxy_queue_serial_and_independent_from_payment(self):
        from concurrent.futures import ThreadPoolExecutor
        import studio_card_invoices as invoices
        with self.galaxy_queue() as q:
            a = q.buy().json
            self.assertEqual(q.row(a['id'])['state'], 'queued')
            self.assertNotIn('invoice_state',a)
            self.assertTrue(a['invoice_auto'] and a['can_cancel_card'])
            self.assertNotIn('invoice_sent',a)
            self.assertEqual(q.buy().json['id'], a['id'])
            b = q.buy(100,8).json
            with ThreadPoolExecutor(3) as pool:
                list(pool.map(lambda _: invoices._tick(), range(3)))
            ref = q.tick()
            self.assertEqual(q.connection.call_count, 1)
            self.assertEqual(q.row(b['id'])['state'], 'queued')
            self.assertEqual(q.legacy(ref, webhook=ref).status_code, 409)
            self.assertEqual(q.event('claim',ref,Authorization='Bearer invalid').status_code,401)
            self.assertEqual(q.event('claim',ref,**{'X-Webhook-Order-Id':'stale'}).status_code,409)
            self.assertEqual(q.event('claim',ref,**{'X-Booking-Request':'0'}).status_code,403)
            with patch.dict(os.environ, MACRODROID_TEST_PHONE='01000000009'):
                self.assertTrue(q.event('claim','TEST100x8').json['test'])
            self.assertEqual(q.event('authorize','TEST100x8').status_code,400)
            form = q.event('claim',ref).json
            self.assertEqual(form['formattedAmount'],'190,000')
            self.assertFalse(form['test'])
            self.assertEqual(q.event('claim',ref).status_code,409)
            claim = form['claim']
            self.assertEqual(q.event('sent',ref,claim).status_code,409)
            self.assertEqual(q.event('authorize',ref,'wrong').status_code,409)
            self.assertEqual(q.event('authorize',ref,claim).status_code,200)
            self.assertEqual(q.event('authorize',ref,claim).status_code,409)
            q.tick()
            self.assertEqual(q.connection.call_count, 1)
            for _ in range(2):
                self.assertEqual(q.event('sent',ref,claim).status_code,200)
            ref2 = q.tick(5)
            self.assertNotEqual(ref,ref2)
            self.assertEqual(q.event('claim',ref2).json['formattedAmount'],'700,000')
            repeated=q.buy().json
            self.assertNotIn('invoice_state',repeated)
            self.assertTrue(repeated['invoice_auto'])
            self.assertFalse(repeated['can_cancel_card'])
            orders = self.teacher().get('/api/admin/passes').json['orders']
            r = next(x for x in orders if x['id']==a['id'])
            self.assertEqual((r['invoice_state'],r['status'],r['remaining']), ('sent','card_pending',0))
            self.assertTrue(r['invoice_sent_at'])
            self.assertEqual(q.notices(),[])
            member = self.member('galaxy_fixture')
            own = next(x for x in member.get('/api/student/passes').json['orders'] if x['id']==a['id'])
            self.assertFalse(own['can_cancel_card'])
            self.assertNotIn('invoice_sent',own)
            self.assertNotIn('invoice_sent',repeated)
            self.assertFalse({'claim','binding','delivery','invoice_attempts','invoice_state','invoice_sent_at'} & set(own))
            self.assertNotIn(claim,str(orders))
            self.assertNotIn(ref,str(orders))

    def test_invoice_order_requests_are_owned_idempotent_and_verified(self):
        from concurrent.futures import ThreadPoolExecutor
        with self.galaxy_queue() as q:
            member=self.member('galaxy_fixture')
            teacher=self.teacher()
            ident=q.buy().json['id']
            endpoint='/api/student/order-request'
            resolve='/api/admin/order-request'
            data={'id':ident,'kind':'cancel'}
            def history():
                return next(o for o in member.get('/api/student/passes').json['orders'] if o['id']==ident)
            def alerts(client):
                return [r for r in client.get('/api/studio/notification-center').json['items']
                        if ':order-request:' in r['id']]
            self.assertEqual(self.post(member,endpoint,data).status_code,409)
            ref=q.tick()
            claim=q.event('claim',ref).json['claim']
            q.event('authorize',ref,claim)
            self.assertEqual(self.post(self.member(),endpoint,data).status_code,404)
            self.assertEqual(self.post(member,endpoint,dict(data,kind='refund')).status_code,409)
            with ThreadPoolExecutor(2) as pool:
                requests=list(pool.map(lambda _:self.post(self.member('galaxy_fixture'),endpoint,data),range(2)))
            self.assertEqual([r.status_code for r in requests],[200,200])
            self.assertEqual(requests[0].json,requests[1].json)
            decision=dict(id=ident,request_id=requests[0].json['request_id'],action='cancel',verified=True)
            self.assertEqual(self.post(member,resolve,decision).status_code,403)
            self.assertEqual(self.post(teacher,resolve,decision).status_code,409)
            self.assertEqual(q.event('sent',ref,claim).status_code,200)
            replacement=q.buy().json
            self.assertNotEqual(replacement['id'],ident)
            self.assertIsNone(replacement.get('request_state'))
            self.assertEqual(q.buy().json['id'],replacement['id'])
            self.assertEqual(history()['request_state'],'pending')
            self.assertEqual(history()['status'],'card_pending')
            self.assertNotIn('invoice_state',history())
            self.assertEqual(len(alerts(teacher)),1)
            self.assertEqual(alerts(teacher)[0]['order_owner'],'galaxy_fixture')
            request_key = 'system_error:invoice:cancel-request:'+str(requests[0].json['request_id'])
            self.assertEqual(sum(n['id']==request_key for n in q.notices()),1)
            self.assertFalse(any(r['id']=='teacher:'+request_key for r in teacher.get('/api/studio/notification-center').json['items']))
            self.assertFalse(alerts(member))
            self.assertEqual(self.post(teacher,resolve,dict(decision,verified=False)).status_code,409)
            self.assertEqual(self.post(teacher,resolve,dict(decision,id='wrong')).status_code,404)
            self.assertEqual(self.post(member,'/api/student/card-order/delete',{'id':ident}).status_code,409)
            self.assertEqual(self.post(teacher,resolve,decision).status_code,200)
            self.assertEqual(self.post(teacher,resolve,decision).status_code,409)
            self.assertEqual(history()['status'],'card_cancelled')
            self.assertEqual(history()['request_state'],'completed')
            self.assertEqual(q.row(ident)['state'],'sent')
            self.assertIn('system_error:invoice:cancelled:'+ident,{n['id'] for n in q.notices()})
            from studio_notification_state import teacher_notice_dispatchable
            with self.studio.db() as c:
                self.assertFalse(teacher_notice_dispatchable(c, {'id':request_key}))
            self.assertEqual(q.row(replacement['id'])['state'],'queued')
            self.assertEqual(q.buy().json['id'],replacement['id'])
            self.assertFalse(alerts(teacher))
            self.assertEqual(self.post(member,endpoint,data).status_code,409)

    def test_card_reorder_retries_create_one_new_invoice_and_keep_the_original(self):
        from concurrent.futures import ThreadPoolExecutor
        with self.galaxy_queue() as q:
            member=self.member('galaxy_fixture')
            old=q.buy(invoice_phone='01000000001').json['id']
            ref=q.tick()
            claim=q.event('claim',ref).json['claim']
            q.event('authorize',ref,claim)
            q.event('sent',ref,claim)
            request=self.post(member,'/api/student/order-request',dict(id=old,kind='cancel'))
            self.assertEqual(request.status_code,200)

            def reorder(_):
                data=dict(duration=50,quantity=4,method='card',accept=True,
                          policy_version=self.studio.POLICY_VERSION,invoice_phone='01000000002')
                return self.post(self.member('galaxy_fixture'),'/api/passes/purchase',data)

            with ThreadPoolExecutor(2) as pool:
                responses=list(pool.map(reorder,range(2)))
            self.assertEqual([r.status_code for r in responses],[200,200])
            new=responses[0].json['id']
            self.assertNotEqual(old,new)
            self.assertEqual(responses[1].json['id'],new)
            orders={o['id']:o for o in member.get('/api/student/passes').json['orders']}
            self.assertEqual(set(orders),{old,new})
            self.assertEqual(orders[old]['request_state'],'pending')
            self.assertIsNone(orders[new]['request_state'])
            self.assertNotEqual(orders[old]['display_number'],orders[new]['display_number'])
            self.assertEqual([orders[i]['invoice_phone_last4'] for i in (old,new)],['0001','0002'])
            self.assertEqual([orders[i]['remaining'] for i in (old,new)],[0,0])
            self.assertEqual(member.get('/api/admin/passes').status_code,401)
            other=self.member('student_b').get('/api/student/passes').json['orders']
            self.assertFalse({old,new} & {r['id'] for r in other})
            teacher=self.teacher()
            staff={o['id']:o for o in teacher.get('/api/admin/passes').json['orders']}
            self.assertEqual(staff[old]['request_id'],request.json['request_id'])
            self.assertIsNone(staff[new]['request_id'])
            self.assertEqual([staff[i]['invoice_state'] for i in (old,new)],['sent','queued'])
            for ident in (old,new):
                self.assertIsNone(orders[ident]['cash_receipt'])
                self.assertFalse({'student_id','name','email','username','request_id','bank_reference',
                                  'invoice_state','invoice_sent_at','invoice_attempts'} & orders[ident].keys())
                for key in ('request_kind','request_state','status','display_number','invoice_phone_last4'):
                    self.assertEqual(orders[ident][key],staff[ident][key])
            self.assertEqual(q.buy(invoice_phone='01000000001').status_code,409)
            self.assertEqual(q.row(old)['state'],'sent')
            self.assertEqual(q.row(new)['state'],'queued')
            decision=dict(id=old,request_id=request.json['request_id'],action='decline')
            self.assertEqual(self.post(teacher,'/api/admin/order-request',decision).status_code,200)
            self.assertEqual(q.buy(invoice_phone='01000000002').json['id'],new)
            # A fresh request after a decline must replace the old state without duplicating either order.
            latest=self.post(member,'/api/student/order-request',dict(id=old,kind='cancel')).json['request_id']
            self.assertNotEqual(latest,decision['request_id'])
            for client,path in ((member,'/api/student/passes'),(teacher,'/api/admin/passes')):
                rows=[o for o in client.get(path).json['orders'] if o['id'] in (old,new)]
                self.assertEqual([(o['id'],o['request_state']) for o in rows],[(new,None),(old,'pending')])
                if client is teacher:
                    self.assertEqual(rows[1]['request_id'],latest)
            second=q.tick(5)
            self.assertNotEqual(second,ref)
            self.assertEqual(q.event('claim',second).json['phone'],'01000000002')

    def test_playwright_watchdog_retries_before_grant_but_never_after(self):
        import studio_card_invoices as invoices
        import studio_payssam_browser as browser
        calls = []

        def fake_attempt(name, phone, item, amount, *, authorize, capacity):
            calls.append(phone)
            if len(calls) == 1:
                raise browser.DeliveryRetryable('fixture pre-grant timeout')
            self.assertTrue(capacity(False))
            self.assertTrue(authorize())
            raise browser.DeliveryRetryable('fixture post-grant timeout')

        with self.galaxy_queue() as q, patch.dict(os.environ, PAYSSAM_PLAYWRIGHT_ENABLED='1'), \
                patch('studio_payssam_browser.configured', return_value=True), \
                patch('studio_payssam_attempt.send_isolated', side_effect=fake_attempt):
            order = q.buy(invoice_phone='01000000001')
            self.assertEqual(order.status_code, 200, order.json)
            ident = order.json['id']
            invoices._tick()
            job = q.row(ident)
            self.assertEqual((job['state'], job['attempts']), ('queued', 1))
            due = job['deadline']
            self.assertTrue(any('browser-retry-1:' in n['id'] for n in q.notices()))
            with patch.object(invoices.time, 'time', return_value=due-1):
                invoices._tick()
            self.assertEqual(len(calls), 1)
            with patch.object(invoices.time, 'time', return_value=due+1):
                invoices._tick()
            self.assertEqual((q.row(ident)['state'], q.row(ident)['attempts']), ('review', 2))
            self.assertTrue(any(':review:' in n['id'] for n in q.notices()))
            with patch.object(invoices.time, 'time', return_value=due+100):
                invoices._tick()
            self.assertEqual(len(calls), 2)
            self.assertEqual(q.row(ident)['state'], 'review')
            q.connection.assert_not_called()

    def test_playwright_pregrant_exhaustion_routes_only_tagged_job_to_opt_in_galaxy(self):
        import studio_card_invoices as invoices
        import studio_payssam_browser as browser
        with self.galaxy_queue() as q, patch.dict(os.environ,
                PAYSSAM_PLAYWRIGHT_ENABLED='1', PAYSSAM_MACRODROID_FALLBACK_ENABLED='1'), \
                patch('studio_payssam_browser.configured', return_value=True), \
                patch('studio_payssam_attempt.send_isolated',
                      side_effect=browser.DeliveryRetryable('fixture transient')):
            ident = q.buy(invoice_phone='01000000001').json['id']
            initial = q.row(ident)
            for _ in range(4):
                with patch.object(invoices.time, 'time', return_value=max(time.time(), q.row(ident)['deadline']+0.01)):
                    invoices._tick()
            fallback = q.row(ident)
            self.assertEqual((fallback['provider'],fallback['state'],fallback['attempts']),
                             ('macrodroid_fallback','queued',0))
            self.assertEqual(fallback['invoice_code'], initial['invoice_code'])
            self.assertEqual(fallback['binding'], initial['binding'])
            q.connection.assert_not_called()
            with patch.object(invoices.time, 'time', return_value=fallback['deadline']+1):
                invoices._tick()
                ref = q.connection.return_value.request.call_args.args[1].split('?orderId=')[1]
                self.assertEqual(q.event('claim', '0'*32).status_code, 409)
                claimed = q.event('claim', ref)
                self.assertEqual(claimed.status_code, 200)
                self.assertEqual(claimed.json['item'],
                                 f"영어 수강권 50분 × 4회 [BES-{initial['invoice_code']}]")
                self.assertEqual(claimed.json['phone'], '01000000001')
                claim = claimed.json['claim']
                self.assertEqual(q.event('authorize', ref, claim).status_code, 200)
                self.assertEqual(q.event('authorize', ref, claim).status_code, 409)
                # A disable after a grant prevents new work, not truthful late receipts.
                with patch.dict(os.environ, PAYSSAM_MACRODROID_FALLBACK_ENABLED='0'):
                    self.assertEqual(q.event('claim', ref).status_code, 404)
                    self.assertEqual(q.event('sent', ref, claim).status_code, 200)
            self.assertEqual(q.row(ident)['state'], 'sent')
            self.assertTrue(any('device-fallback-success:' in n['id'] for n in q.notices()))
            q.connection.assert_called_once()
            orders = self.member('galaxy_fixture').get('/api/student/passes').json['orders']
            order = next(r for r in orders if r['id']==ident)
            self.assertEqual(order['status'],'card_pending')
            self.assertFalse({'invoice_provider','invoice_code','invoice_state'} & set(order))

    def test_blocked_playwright_hands_over_at_once_only_before_grant(self):
        import studio_card_invoices as invoices
        import studio_payssam_browser as browser
        for reason, granted, opted_in, expected in (
                (browser.LOGIN_REQUIRED, False, '1', ('macrodroid_fallback', 'queued')),
                (browser.MERCHANT_UNCONFIRMED + ' (마지막 단계: 전체 사업장명 일치: 2개)', False, '1', ('macrodroid_fallback', 'queued')),
                (browser.LOGIN_REQUIRED, False, '0', ('playwright', 'failed')),
                (browser.NO_POINTS, False, '1', ('playwright', 'failed')),
                ('청구서 발송 결과를 확인할 수 없습니다.', True, '1', ('playwright', 'review'))):
            def attempt(*args, authorize, capacity):
                if granted:
                    self.assertTrue(authorize())
                raise browser.DeliveryBlocked(reason)
            with self.subTest(reason=reason, opted_in=opted_in), self.galaxy_queue() as q, \
                    patch.dict(os.environ, PAYSSAM_PLAYWRIGHT_ENABLED='1',
                               PAYSSAM_MACRODROID_FALLBACK_ENABLED=opted_in), \
                    patch('studio_payssam_browser.configured', return_value=True), \
                    patch('studio_payssam_attempt.send_isolated', side_effect=attempt):
                ident = q.buy(invoice_phone='01000000001').json['id']
                invoices._tick()
                job = q.row(ident)
                self.assertEqual((job['provider'], job['state']), expected)
                q.connection.assert_not_called()

    def test_missing_browser_login_sends_new_order_to_the_phone(self):
        import studio_card_invoices as invoices
        with self.galaxy_queue() as q, patch.dict(os.environ, PAYSSAM_PLAYWRIGHT_ENABLED='1',
                PAYSSAM_MACRODROID_FALLBACK_ENABLED='1'), \
                patch('studio_payssam_browser.configured', return_value=False):
            ident = q.buy(invoice_phone='01000000001').json['id']
            self.assertEqual(q.row(ident)['provider'], 'macrodroid_fallback')
            ref = q.tick()
            claim = q.event('claim', ref).json['claim']
            self.assertEqual(q.event('authorize', ref, claim).status_code, 200)
            self.assertEqual(q.event('sent', ref, claim).status_code, 200)
            self.assertEqual(q.row(ident)['state'], 'sent')
            q.connection.assert_called_once()

    def test_idle_login_check_warns_once_a_day_and_clears_on_recovery(self):
        import studio_payssam_browser as browser
        import studio_payssam_session as session
        expired = browser.DeliveryBlocked(browser.LOGIN_REQUIRED)
        with self.galaxy_queue() as q, patch.object(session, '_next_check', 0), \
                patch('studio_payssam_attempt.check_session_isolated') as check:
            base = 1_800_000_000
            def run(offset):
                alerts = []
                session.dispatch(self.studio.DB, lambda: base+offset, alerts, fallback_enabled=True)
                return alerts
            def warnings():
                return [n for n in q.notices() if ':session:' in n['id']]
            check.side_effect = browser.DeliveryRetryable('fixture outage')
            self.assertFalse(run(0))
            self.assertFalse(warnings())
            check.side_effect = expired
            self.assertFalse(run(60))
            self.assertEqual(check.call_count, 1)
            self.assertEqual(len(run(400)), 1)
            self.assertFalse(run(400+7200))
            self.assertEqual(len(warnings()), 1)
            self.assertIn('전용폰', warnings()[0]['detail'])
            check.side_effect = browser.DeliveryBlocked('fixture step')
            self.assertEqual(len(run(400+2*7200)), 1)
            self.assertFalse(run(400+3*7200))
            self.assertEqual(len(warnings()), 1)
            self.assertIn('fixture step', warnings()[0]['detail'])
            check.side_effect = expired
            self.assertEqual(len(run(400+86400)), 1)
            check.side_effect = None
            run(400+2*86400)
            self.assertFalse(warnings())
            # A waiting order always has priority over the check.
            q.buy(invoice_phone='01000000001')
            count = check.call_count
            run(400+3*86400)
            self.assertEqual(check.call_count, count)

    def test_playwright_reorder_preserves_cancellation_and_never_sends_twice(self):
        import studio_card_invoices as invoices
        sent = []
        def fake_send(name, phone, item, amount, *, authorize, capacity):
            self.assertTrue(capacity(False))
            self.assertTrue(authorize())
            self.assertFalse(authorize())
            sent.append((phone, item, amount))
            return True
        with self.galaxy_queue() as q, patch.dict(os.environ, PAYSSAM_PLAYWRIGHT_ENABLED='1'), \
                patch('studio_payssam_browser.configured', return_value=True), \
                patch('studio_payssam_attempt.send_isolated', side_effect=fake_send):
            member = self.member('galaxy_fixture')
            first = q.buy(invoice_phone='01000000001')
            self.assertEqual(first.status_code, 200, first.json)
            old = first.json['id']
            self.assertEqual(q.row(old)['provider'], 'playwright')
            self.assertTrue(first.json['can_cancel_card'])
            invoices._tick()
            self.assertEqual(q.row(old)['state'], 'sent')
            def item(ident):
                code = q.row(ident)['invoice_code']
                self.assertRegex(code, r'^[0-9A-F]{12}$')
                return f'영어 수강권 50분 × 4회 [BES-{code}]'
            self.assertEqual(sent, [('01000000001', item(old), 190000)])
            # This test covers the fallback when external cancellation can't be verified.
            blocked = patch('studio_payssam_attempt.void_isolated', return_value=False)
            void = blocked.start()
            self.addCleanup(blocked.stop)
            self.assertEqual(self.post(member, '/api/student/card-order/delete', {'id':old}).status_code, 409)
            request = self.post(member, '/api/student/order-request', dict(id=old, kind='cancel'))
            self.assertEqual(request.status_code, 200, request.json)
            watching = next(o for o in member.get('/api/student/passes').json['orders'] if o['id']==old)
            self.assertTrue(watching['watch_payment'])
            self.assertFalse({'invoice_code','invoice_void_state','watch_void'} & set(watching))
            new = q.buy(invoice_phone='01000000002').json['id']
            self.assertNotEqual(new, old)
            self.assertEqual(q.buy(invoice_phone='01000000002').json['id'], new)
            q.cancel(new)
            self.assertEqual(q.row(new)['state'], 'stopped')
            replacement = q.buy(invoice_phone='01000000003').json['id']
            self.assertNotIn(replacement, (old, new))
            self.assertEqual(q.buy(invoice_phone='01000000003').json['id'], replacement)
            invoices._tick()
            self.assertEqual(len(sent), 1)
            with patch.object(invoices.time, 'time', return_value=time.time()+6):
                invoices._tick()
                invoices._tick()
            self.assertEqual(sent, [('01000000001', item(old), 190000),
                                    ('01000000003', item(replacement), 190000)])
            self.assertNotEqual(item(old), item(replacement))
            void.assert_called_once()
            self.assertEqual(q.row(replacement)['state'], 'sent')
            q.connection.assert_not_called()
            orders = {order['id']: order for order in member.get('/api/student/passes').json['orders']}
            self.assertEqual([orders[i]['status'] for i in (old,new,replacement)],
                             ['card_pending','card_cancelled','card_pending'])
            self.assertEqual(orders[old]['request_state'], 'pending')
            self.assertFalse(orders[old]['watch_payment'])
            self.assertTrue(orders[old]['can_request_card_cancel'])
            self.assertFalse(orders[old]['can_cancel_card'])
            staff = {order['id']:order for order in self.teacher().get('/api/admin/passes').json['orders']}
            self.assertEqual(staff[old]['invoice_void_state'], 'review')
            self.assertFalse(staff[old]['invoice_void_active'])
            with patch.object(invoices.time, 'time', return_value=time.time()+3600):
                late_staff = {o['id']: o for o in self.teacher().get('/api/admin/passes').json['orders']}
                late_member = {o['id']: o for o in member.get('/api/student/passes').json['orders']}
            self.assertEqual(late_staff[old]['invoice_void_state'], 'review')
            self.assertFalse(late_staff[old]['invoice_void_active'])
            self.assertTrue(late_staff[old]['can_resolve_card_cancel'])
            self.assertFalse({'invoice_void_state','invoice_void_active'} & set(late_member[old]))
            self.assertEqual(staff[old]['invoice_code'], q.row(old)['invoice_code'])
            self.assertTrue(staff[old]['can_resolve_card_cancel'])
            self.assertFalse(staff[new]['can_resolve_card_cancel'])
            self.assertNotIn('can_resolve_card_cancel',orders[old])
            self.assertEqual([orders[i]['remaining'] for i in (old,new,replacement)], [0,0,0])
            self.assertTrue(all('invoice_state' not in orders[i] for i in (old,new,replacement)))

    def test_card_trial_reorder_only_while_unpaid_and_cancellation_pending(self):
        with self.galaxy_queue() as q:
            member=self.member('galaxy_fixture')
            old=q.buy(50,1).json['id']
            ref=q.tick()
            claim=q.event('claim',ref).json['claim']
            q.event('authorize',ref,claim)
            q.event('sent',ref,claim)
            self.assertEqual(q.buy(50,1).json['id'],old)
            request=self.post(member,'/api/student/order-request',dict(id=old,kind='cancel'))
            self.assertEqual(request.status_code,200)
            new=q.buy(50,1).json['id']
            self.assertNotEqual(old,new)
            self.assertEqual(q.buy(50,1).json['id'],new)
            # An old invoice may settle before its cancellation is resolved.
            with self.studio.db() as c:
                c.execute("UPDATE pass_orders SET status='paid',remaining=1 WHERE id=?",(old,))
            self.assertEqual(q.buy(50,1).status_code,409)
            sends=q.connection.return_value.request.call_count
            q.tick(5)
            self.assertEqual(q.connection.return_value.request.call_count,sends)
            self.assertEqual(q.row(new)['state'],'stopped')
            self.assertEqual(q.row(old)['state'],'sent')
            q.cancel(new)
            self.assertEqual(q.buy(50,1).status_code,409)

    def test_trial_invoice_rechecks_payment_before_authorization(self):
        with self.galaxy_queue() as q:
            ident=q.buy(50,1).json['id']
            ref=q.tick()
            claim=q.event('claim',ref).json['claim']
            with self.studio.db() as c:
                c.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created)
                             VALUES('earlier_trial','galaxy_fixture',50,1,0,22000,'paid',?)""",(time.time()-86400,))
            self.assertEqual(q.event('authorize',ref,claim).status_code,409)
            self.assertEqual(q.row(ident)['state'],'stopped')
            q.cancel(ident)
            self.assertEqual(q.buy(50,1).status_code,409)
            # Trial restrictions do not block a regular order.
            self.assertEqual(q.buy(50,4).status_code,200)

    def test_single_passes_are_priced_by_count_and_never_treated_as_a_trial(self):
        s = self.studio
        with self.galaxy_queue() as q:
            for n, count, amount in ((25,1,30000),(25,3,90000),(25,5,125000),(25,9,217000),(50,1,50000),(50,3,150000),(50,4,190000),(50,5,238000),(50,7,334000),(50,8,370000),(50,9,418000),(100,1,95000),(100,5,450000)):
                order = q.buy(n, count, single=True)
                self.assertEqual((order.status_code, order.json['amount']), (200, amount), (n, count))
            for n, count in ((100,13),(50,0),(25,13),(50,13),(50,-1)):
                self.assertEqual(q.buy(n, count, single=True).status_code, 400, (n, count))
            self.assertEqual(q.buy(50, 5).status_code, 400)
            self.assertEqual(q.buy(25, 1).status_code, 400)
            # The bundle, trial and single pass of one size stay separate orders.
            self.assertEqual((q.buy(50, 4).json['amount'], q.buy(50, 1).json['amount']), (190000, 24000))
            self.assertEqual(q.buy(50, 1, single=True).json['amount'], 50000)

    def test_single_pass_invoice_settles_with_regular_validity(self):
        import studio_order_policy as policy
        from studio_paid_orders import settle_payssam
        with self.galaxy_queue() as q:
            for count, weeks in ((1, 6), (4, 6), (5, 10), (8, 10), (9, 14)):
                ident = q.buy(50, count, single=True).json['id']
                ref = q.tick(120)
                details = q.event('claim', ref).json
                self.assertEqual(details['item'].split(' [')[0], f'영어 수강권 50분 × {count}회')
                q.event('authorize', ref, details['claim'])
                q.event('sent', ref, details['claim'])
                with self.studio.db() as c:
                    # The queue clock runs ahead of the settlement clock here.
                    c.execute('UPDATE pass_orders SET created=? WHERE id=?', (time.time(), ident))
                    c.execute('UPDATE card_invoice_jobs SET sent_at=? WHERE order_id=?', (time.time(), ident))
                    code = c.execute('SELECT invoice_code FROM card_invoice_jobs WHERE order_id=?', (ident,)).fetchone()[0]
                    c.commit()
                    c.execute('BEGIN IMMEDIATE')
                    with patch('studio_paid_orders.issue_paid_receipt', return_value={}), \
                            patch('studio_paid_orders.notice_visibility.queue_content_notification'):
                        paid = time.time() + 1
                        self.assertTrue(settle_payssam(c, ident, paid, 'payssam:'+code))
                    row = c.execute('SELECT * FROM pass_orders WHERE id=?', (ident,)).fetchone()
                    self.assertEqual((row['status'], row['remaining'], row['validity_weeks']), ('paid', count, weeks))
                    self.assertAlmostEqual(row['expires_at'], paid+(weeks+1)*7*86400, delta=1)
                    self.assertEqual(policy.trial_purchase_blocker(c, 'galaxy_fixture'), 'regular')
                    self.assertFalse(policy.pending_trial_orders(c, 'galaxy_fixture'))
                    c.commit()
            # A first single pass counts as regular study, so the trial is no longer offered.
            self.assertEqual(q.buy(50, 1).status_code, 409)
            self.assertEqual(q.buy(50, 1, single=True).status_code, 200)
            with self.studio.db() as c:
                c.execute("DELETE FROM accounting_payments WHERE order_id IN (SELECT id FROM pass_orders WHERE student_id='galaxy_fixture')")

    COMBINED = [dict(duration=50, quantity=1), dict(duration=25, quantity=2), dict(duration=100, quantity=1)]

    def test_combined_purchase_is_one_invoice_and_becomes_separate_passes_when_paid(self):
        import studio_order_policy as policy
        from studio_paid_orders import settle_payssam
        s = self.studio
        with self.galaxy_queue() as q:
            member = self.member('galaxy_fixture')
            order = q.buy(items=self.COMBINED)
            self.assertEqual((order.status_code, order.json['amount']), (200, 205000), order.json)
            ident = order.json['id']
            # The same basket resumes. Another basket is another order.
            self.assertEqual(q.buy(items=self.COMBINED[::-1]).json['id'], ident)
            other = q.buy(items=[dict(duration=25, quantity=2), dict(duration=100, quantity=1)]).json
            self.assertEqual(other['amount'], 155000)
            self.assertNotEqual(other['id'], ident)
            q.cancel(other['id'])
            waiting = next(o for o in member.get('/api/student/passes').json['orders'] if o['id'] == ident)
            self.assertEqual([(i['duration'], i['quantity'], i['amount']) for i in waiting['items']],
                             [(25,2,60000),(100,1,95000),(50,1,50000)])
            with s.db() as c:
                self.assertFalse(policy.pending_trial_orders(c, 'galaxy_fixture'))
            ref = q.tick()
            details = q.event('claim', ref).json
            self.assertEqual((details['amount'], details['item'].split(' [')[0]),
                             ('205000', '영어 수강권 25분 × 2회 + 50분 × 1회 + 100분 × 1회'))
            self.assertEqual(q.event('authorize', ref, details['claim']).status_code, 200)
            q.event('sent', ref, details['claim'])
            with s.db() as c:
                c.execute('UPDATE card_invoice_jobs SET sent_at=? WHERE order_id=?', (time.time(), ident))
                code = c.execute('SELECT invoice_code FROM card_invoice_jobs WHERE order_id=?', (ident,)).fetchone()[0]
                c.commit()
                c.execute('BEGIN IMMEDIATE')
                paid = time.time() + 1
                self.assertTrue(settle_payssam(c, ident, paid, 'payssam:'+code))
                self.assertFalse(settle_payssam(c, ident, paid, 'payssam:'+code))
                c.commit()
                rows = c.execute('''SELECT p.*,a.live,m.amount AS receipt FROM pass_orders p JOIN accounting_payments a ON a.order_id=p.id
                    JOIN manual_payment_receipts m ON m.order_id=p.id WHERE p.student_id='galaxy_fixture' AND p.status='paid' ORDER BY p.duration''').fetchall()
                self.assertEqual([(r['duration'], r['quantity'], r['remaining'], r['amount'], r['receipt'], r['validity_weeks'], r['live']) for r in rows],
                                 [(25,2,2,60000,60000,6,1),(50,1,1,50000,50000,6,1),(100,1,1,95000,95000,6,1)])
                self.assertEqual(len({r['paymentKey'] for r in rows}), 3)
                self.assertEqual(len({r['display_number'] for r in rows}), 3)
                for r in rows:
                    self.assertAlmostEqual(r['expires_at'], paid+7*7*86400, delta=1)
                    self.assertEqual(len(s.usable_orders(c, 'galaxy_fixture', r['duration'], 'paid')), 1)
                self.assertEqual(policy.trial_purchase_blocker(c, 'galaxy_fixture'), 'regular')
            self.assertFalse(any('items' in o for o in member.get('/api/student/passes').json['orders'] if o['status'] == 'paid'))
            with s.db() as c:
                ids = [r['id'] for r in rows]
                for table in ('accounting_payments', 'manual_payment_receipts'):
                    c.execute(f"DELETE FROM {table} WHERE order_id IN ({','.join('?'*len(ids))})", ids)

    def test_combined_purchase_rejects_anything_but_distinct_listed_sizes(self):
        with self.galaxy_queue() as q:
            size = lambda n, count: dict(duration=n, quantity=count)
            for items in ([], [size(25,2)], [size(25,2), size(25,1)], [size(25,2), size(50,13)], [size(25,2), size(30,1)],
                          [size(25,2), size(50,0)], [size(25,2), size(50,True)], [size(25,2), size('50',1)],
                          [size(25,1), size(50,1), size(100,1), size(25,3)], 'x', [size(25,2), None]):
                self.assertEqual(q.buy(items=items).status_code, 400, items)

    def test_combined_bank_transfer_settles_once_with_matching_cash_receipts(self):
        s = self.studio
        student = self.member()
        payload = dict(items=self.COMBINED, method='bank', order_before_transfer=True, depositor='Combined name',
                       policy_version=s.POLICY_VERSION, accept=True)
        with patch.multiple('studio_settings', PUBLIC=True, STAGING=False, REVIEW_MODE=False, BANK_ENABLED=True,
                            BANK_ACCOUNT={'bank':'Test Bank','account':'000-000','holder':'Test'}), \
                patch('studio_checkout_policy.cash_receipts_enabled', return_value=True), \
                patch.dict(os.environ, {'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}):
            self.assertEqual(self.bank_relay().status_code, 200)
            order = self.post(student, '/api/passes/purchase', payload)
            self.assertEqual((order.status_code, order.json['amount']), (200, 205000), order.json)
            ident = order.json['id']
            ids = [ident, ident+'_2', ident+'_3']
            try:
                self.assertEqual(self.post(student, '/api/passes/purchase', payload).json['id'], ident)
                self.assertEqual(self.post(student, '/api/passes/purchase', dict(payload, items=self.COMBINED[:2])).status_code, 409)
                status = student.get('/api/student/bank-order/status?id='+ident).json['order']
                self.assertEqual(len(status['items']), 3)
                deposit = self.bank_deposit(ident, 'Combined name', 205000)
                self.assertEqual(self.bank_relay([deposit]).json['issued'], 1)
                self.assertEqual(self.bank_relay([deposit]).json['issued'], 0)
                with s.db() as c:
                    rows = [c.execute('SELECT * FROM pass_orders WHERE id=?', (i,)).fetchone() for i in ids]
                    self.assertEqual([(r['status'], r['amount'], r['remaining']) for r in rows],
                                     [('paid',60000,2),('paid',95000,1),('paid',50000,1)])
                    receipts = c.execute('SELECT status,self_issued FROM bank_cash_receipts WHERE order_id IN (?,?,?)', ids).fetchall()
                    self.assertEqual([tuple(r) for r in receipts], [('queued',1)]*3)
                # The same student can buy one of the sizes again without a false conflict.
                with s.db() as c:
                    c.execute("UPDATE pass_orders SET created=created-120 WHERE id IN (?,?,?)", ids)
                    c.execute("UPDATE accounting_payments SET paid_at=paid_at-60 WHERE order_id IN (?,?,?)", ids)
                again = self.post(student, '/api/passes/purchase', dict(payload, items=None, duration=100, quantity=1, single=True))
                self.assertEqual(again.status_code, 200, again.json)
                ids.append(again.json['id'])
            finally:
                with s.db() as c:
                    for i in ids:
                        for table in ('bank_cash_receipts','bankapi_prior_names','accounting_payments','purchase_consents','manual_payment_receipts','pass_order_items'):
                            c.execute(f'DELETE FROM {table} WHERE order_id=?', (i,))
                        c.execute('DELETE FROM pass_orders WHERE id=?', (i,))

    def test_trial_checkout_only_resumes_matching_active_method_and_price(self):
        with self.galaxy_queue() as q, patch('studio_checkout_policy.bank_enabled',return_value=True), \
                patch('studio_checkout_policy.checkout_enabled',return_value=True):
            member=self.member('galaxy_fixture')
            old=q.buy(50,1).json['id']
            ref=q.tick()
            claim=q.event('claim',ref).json['claim']
            q.event('authorize',ref,claim)
            q.event('sent',ref,claim)
            request=self.post(member,'/api/student/order-request',dict(id=old,kind='cancel'))
            self.assertEqual(request.status_code,200)
            bank=dict(method='bank',depositor='Test',order_before_transfer=True)
            replacement=q.buy(50,1,**bank).json
            self.assertNotEqual(old,replacement['id'])
            self.assertEqual(q.buy(50,1,**bank).json['id'],replacement['id'])
            self.assertEqual(q.buy(50,1).status_code,409)
            self.assertEqual(q.buy(50,1,method='toss').status_code,409)
            with self.studio.db() as c:
                c.execute("UPDATE pass_orders SET status='bank_rejected' WHERE id=?",(replacement['id'],))
            toss=q.buy(50,1,method='toss').json
            self.assertEqual(q.buy(50,1,method='toss').json['id'],toss['id'])
            with patch.dict('studio_settings.BUNDLE_PRICES',{(50,1):toss['amount']+1000}):
                self.assertEqual(q.buy(50,1,method='toss').status_code,409)
            # Once staff decline the original request, a second outstanding
            # payment method must not be resumed in preference to the other.
            decision=dict(id=old,request_id=request.json['request_id'],action='decline')
            self.assertEqual(self.post(self.teacher(),'/api/admin/order-request',decision).status_code,200)
            self.assertEqual(q.buy(50,1,method='toss').status_code,409)
            self.assertEqual(q.buy(50,1).status_code,409)
            self.assertEqual(len(member.get('/api/student/passes').json['orders']),3)

    def test_card_cancel_request_with_new_payment_evidence_cannot_release_checkout(self):
        with self.galaxy_queue() as q:
            member=self.member('galaxy_fixture')
            ident=q.buy().json['id']
            ref=q.tick()
            claim=q.event('claim',ref).json['claim']
            q.event('authorize',ref,claim)
            q.event('sent',ref,claim)
            request=self.post(member,'/api/student/order-request',dict(id=ident,kind='cancel'))
            self.assertEqual(request.status_code,200)
            with self.studio.db() as c:
                c.execute("UPDATE pass_orders SET paymentKey='simulated' WHERE id=?",(ident,))
            decision=dict(id=ident,request_id=request.json['request_id'],action='cancel',verified=True)
            self.assertEqual(self.post(self.teacher(),'/api/admin/order-request',decision).status_code,409)
            self.assertEqual(q.buy().status_code,409)
            self.assertEqual(len(member.get('/api/student/passes').json['orders']),1)

    def test_refund_request_never_changes_pass_and_respects_payment_evidence(self):
        with self.galaxy_queue() as q:
            member=self.member('galaxy_fixture')
            teacher=self.teacher()
            ident=q.buy().json['id']
            ref=q.tick()
            claim=q.event('claim',ref).json['claim']
            q.event('authorize',ref,claim)
            q.event('sent',ref,claim)
            path='/api/student/order-request'
            data={'id':ident,'kind':'refund'}
            def history():
                return next(o for o in member.get('/api/student/passes').json['orders'] if o['id']==ident)
            def request():
                return self.post(member,path,data)
            self.assertEqual(request().status_code,409)
            try:
                with self.studio.db() as c:
                    c.execute("UPDATE pass_orders SET status='paid',paymentKey='sample-payment',remaining=3 WHERE id=?",(ident,))
                    c.execute("INSERT INTO accounting_payments VALUES(?,?,'Card',0)",(ident,time.time()))
                self.assertEqual(request().status_code,409)
                with self.studio.db() as c:
                    c.execute("UPDATE accounting_payments SET live=1 WHERE order_id=?",(ident,))
                self.assertEqual(self.post(self.member(),path,data).status_code,404)
                first=request()
                self.assertEqual(first.status_code,200,first.json)
                self.assertEqual(first.json,request().json)
                self.assertEqual((history()['request_state'],history()['status'],history()['remaining']),('pending','paid',3))
                decision=dict(id=ident,request_id=first.json['request_id'],action='cancel',verified=True)
                resolve='/api/admin/order-request'
                self.assertEqual(self.post(teacher,resolve,decision).status_code,409)
                decision['action']='decline'
                self.assertEqual(self.post(teacher,resolve,decision).status_code,200)
                self.assertEqual(history()['request_state'],'declined')
                self.assertEqual(history()['remaining'],3)
                self.assertNotEqual(first.json,request().json)
                self.assertEqual(self.post(teacher,resolve,decision).status_code,409)
                path_admin='/api/admin/pass-refund'
                hold=self.post(teacher,path_admin,dict(id=ident,action='hold'))
                self.assertEqual(hold.status_code,200,hold.json)
                self.assertEqual(request().status_code,409)
                self.assertEqual(history()['status'],'refund_pending')
                self.assertEqual(self.post(teacher,path_admin,dict(id=ident,action='release',verified=True)).status_code,200)
                self.assertEqual(history()['request_state'],'declined')
                self.assertEqual(request().status_code,200)
                self.assertEqual(self.post(teacher,path_admin,dict(id=ident,action='hold')).status_code,200)
                with patch('studio_checkout_policy.process_cash_receipt_queue'):
                    result=self.post(teacher,path_admin,dict(id=ident,action='complete',amount=120000,
                                     reference='synthetic',verified=True))
                self.assertEqual(result.status_code,200,result.json)
                last=history()
                self.assertEqual((last['status'],last['request_state'],last['remaining']),('refunded','completed',0))
                self.assertEqual(request().status_code,409)
            finally:
                with self.studio.db() as c:
                    c.execute('DELETE FROM accounting_payments WHERE order_id=?',(ident,))
                    c.execute('DELETE FROM pass_refund_events WHERE order_id=?',(ident,))

    def test_galaxy_student_cannot_cancel_once_dispatch_is_authorized(self):
        with self.galaxy_queue() as q:
            ident=q.buy().json['id']
            ref=q.tick()
            claim=q.event('claim',ref).json['claim']
            self.assertEqual(q.event('authorize',ref,claim).get_data(as_text=True),ref)
            def blocked():
                denied=self.post(self.member('galaxy_fixture'),'/api/student/card-order/delete',{'id':ident})
                self.assertEqual(denied.status_code,409)
                self.assertNotIn('발송',str(denied.json))
                repeated=q.buy().json
                self.assertEqual(repeated['id'],ident)
                self.assertFalse(repeated['can_cancel_card'])
                self.assertNotIn('invoice_state',repeated)
            blocked()
            q.expire(ident)
            q.tick()
            blocked()
            self.assertEqual(q.event('sent',ref,claim).status_code,200)
            blocked()
            self.assertEqual(q.row(ident)['state'],'sent')

    def test_galaxy_invoice_destination_belongs_only_to_its_order(self):
        with self.galaxy_queue() as q:
            for phone in ('', None, 1012345678, '010', '+82100000000x', '011-0000-0000', ['01000000009']):
                self.assertEqual(q.buy(invoice_phone=phone).status_code, 422)
            a = q.buy(invoice_phone='010-0000-0009').json
            self.assertEqual(a['invoice_phone_last4'], '0009')
            self.assertNotIn('01000000009', str(a))
            self.assertEqual(q.buy(invoice_phone='+82 10 0000 0009').json['id'], a['id'])
            self.assertEqual(q.buy(invoice_phone='01000000008').status_code, 409)
            self.assertEqual(q.buy().json['invoice_phone_last4'], '0009')
            with self.studio.db() as c:
                self.assertEqual(c.execute("SELECT phone FROM students WHERE id='galaxy_fixture'").fetchone()[0],'+821000000000')
                self.assertEqual(c.execute("SELECT COUNT(*) FROM card_invoice_jobs").fetchone()[0],1)
            for response in (self.member('galaxy_fixture').get('/api/student/passes'), self.teacher().get('/api/admin/passes')):
                own = next(x for x in response.json['orders'] if x['id']==a['id'])
                self.assertEqual(own['invoice_phone_last4'], '0009')
                self.assertNotIn('01000000009', str(own))
            ref = q.tick()
            self.assertNotIn('01000000009', str(q.connection.call_args_list))
            form = q.event('claim', ref).json
            self.assertEqual(form['phone'],'01000000009')
            self.assertEqual(q.event('authorize',ref,form['claim']).status_code,200)
            self.assertEqual(q.event('sent',ref,form['claim']).status_code,200)
            # A new order arriving during the cooldown cannot skip the gap.
            b = q.buy(50,8).json
            q.tick(3)
            self.assertEqual(q.row(b['id'])['state'],'queued')
            self.assertEqual(q.event('sent',ref,form['claim']).status_code,200)
            second = q.tick(2)
            self.assertEqual(q.event('claim',second).json['phone'],'01000000000')

    def test_galaxy_alternate_number_cannot_verify_a_member_or_redirect_a_claim(self):
        with self.galaxy_queue() as q:
            with self.studio.db() as c:
                c.execute("UPDATE students SET phone='',phone_verified=0 WHERE id='galaxy_fixture'")
            self.assertEqual(q.buy().status_code,422)
            self.assertEqual(q.buy(50,1,invoice_phone='01000000008').status_code,403)
            ident=q.buy(invoice_phone='01000000008').json['id']
            ref=q.tick()
            form=q.event('claim',ref).json
            self.assertEqual(form['phone'],'01000000008')
            with self.studio.db() as c:
                c.execute("UPDATE card_invoice_jobs SET recipient_phone='01000000007' WHERE order_id=?",(ident,))
            self.assertEqual(q.event('authorize',ref,form['claim']).status_code,409)
            self.assertEqual(q.row(ident)['state'],'failed')
        with self.galaxy_checkout() as (buy, _, __, connection):
            self.assertEqual(buy(invoice_phone='01000000009').status_code,409)
            connection.assert_not_called()

    def test_galaxy_queue_pre_send_retries_then_alert_and_advance(self):
        with self.galaxy_queue() as q:
            a = q.buy().json['id']
            q.connection.return_value.request.side_effect=OSError('offline')
            with self.assertLogs('studio_card_invoices',level='WARNING'):
                stale = q.tick()
            initial = q.notices()
            self.assertEqual([item['id'] for item in initial], ['system_error:invoice:retry:'+a])
            self.assertIn('다시 시도', initial[0]['detail'])
            q.connection.return_value.request.side_effect=None
            for attempt, interval in enumerate((30,60,120,300,300,300,300,300), start=1):
                # Expire each 30s offer, then check just before the next retry.
                if interval > 30:
                    q.tick(30)
                    self.assertEqual(q.row(a)['state'],'queued')
                    q.tick(interval-31)
                else:
                    q.tick(29)
                self.assertEqual(q.connection.call_count,attempt)
                fresh=q.tick(1)
                self.assertNotEqual(fresh,stale)
                self.assertEqual(q.event('claim',stale).status_code,409)
                self.assertEqual(q.connection.call_count,attempt+1)
                stale=fresh
            self.assertEqual(q.notices(),initial)
            b = q.buy(25,8).json['id']
            q.tick(90)  # 30 minutes from purchase
            self.assertEqual(q.row(a)['attempts'],9)
            self.assertEqual(q.row(a)['state'],'failed')
            self.assertEqual(q.row(b)['state'],'offered')
            own=self.member('galaxy_fixture').get('/api/student/passes').json['orders']
            self.assertFalse(any('invoice_state' in row for row in own))
            self.assertTrue(next(row for row in own if row['id']==a)['can_cancel_card'])
            teacher=self.teacher().get('/api/admin/passes').json['orders']
            self.assertEqual(next(row for row in teacher if row['id']==a)['invoice_state'],'failed')
            self.assertEqual(len(q.notices()),1)
            self.assertIn('자동 발송',q.notices()[0]['detail'])
            self.assertEqual(q.notices()[0]['id'],'system_error:invoice:failed:'+a)

    def test_galaxy_backoff_leaves_phone_free_and_preserves_the_recipient(self):
        with self.galaxy_queue() as q:
            a=q.buy(invoice_phone='01000000009').json['id']
            stale=q.tick()
            second=q.tick(30)
            q.tick(30)
            self.assertEqual(q.row(a)['state'],'queued')
            self.assertEqual(q.event('claim',second).status_code,409)
            b=q.buy(25,4).json['id']
            other=q.tick()
            self.assertNotIn(other,(stale,second))
            self.assertEqual(q.row(b)['state'],'offered')
            q.cancel(b)
            retry=q.tick(30)
            form=q.event('claim',retry).json
            self.assertEqual(form['phone'],'01000000009')
            q.tick(90)
            self.assertEqual(q.event('authorize',retry,form['claim']).status_code,409)
            fourth=q.tick(30)
            self.assertEqual(q.event('authorize',fourth,form['claim']).status_code,409)
            self.assertEqual(q.event('claim',fourth).json['phone'],'01000000009')
            q.cancel(a)
            q.tick(300)
            self.assertEqual(q.connection.call_count,5)
            # Cancellation notices are intentional; transient retry notices are cleared.
            self.assertEqual({n['id'] for n in q.notices()}, {
                'system_error:invoice:cancelled:'+a, 'system_error:invoice:cancelled:'+b})

    def test_galaxy_queue_uncertain_never_resends_and_late_ack_resolves(self):
        with self.galaxy_queue() as q:
            a = q.buy().json['id']
            b = q.buy(25,4).json['id']
            ref = q.tick()
            lease = q.event('claim',ref).json['claim']
            self.assertEqual(q.event('authorize',ref,lease).status_code,200)
            q.expire(a)
            q.tick()
            self.assertEqual(q.row(b)['state'],'offered')
            self.assertEqual(q.row(a)['state'],'review')
            self.assertEqual(q.row(a)['attempts'],1)
            self.assertEqual(q.event('claim',ref).status_code,409)
            self.assertEqual(q.event('authorize',ref,lease).status_code,409)
            self.assertEqual(q.event('sent',ref,'bogus').status_code,409)
            self.assertEqual(len(q.notices()),1)
            self.assertIn('재발송 전에',q.notices()[0]['detail'])
            self.assertEqual(q.event('sent',ref,lease).status_code,200)
            self.assertEqual(q.row(a)['state'],'sent')
            self.assertEqual(q.notices(),[])

    def test_galaxy_queue_rechecks_order_at_final_permission(self):
        for change in ('cancel','paid','expired','phone','price'):
            with self.subTest(change=change), self.galaxy_queue() as q:
                a = q.buy().json['id']
                ref = q.tick()
                lease = q.event('claim',ref).json['claim']
                if change=='cancel':
                    q.cancel(a)
                else:
                    with self.studio.db() as c:
                        if change=='phone':
                            c.execute("UPDATE students SET phone='+821000000001' WHERE id='galaxy_fixture'")
                        else:
                            field={'paid':"status='paid'",'expired':"created=1",'price':'amount=5'}[change]
                            c.execute('UPDATE pass_orders SET '+field+' WHERE id=?',(a,))
                self.assertEqual(q.event('authorize',ref,lease).status_code,409)
                self.assertEqual(q.row(a)['state'],'stopped' if change in ('cancel','paid') else 'failed')
                q.tick()
                self.assertEqual(q.connection.call_count,1)

    def test_galaxy_queue_low_points_alert_once_per_low_period(self):
        import studio_notice_feed as feed
        with self.galaxy_queue() as q:
            for n, qty, level, count in [(50,4,'low',1),(50,8,'low',1),(25,4,'sufficient',1),(25,8,'low',2)]:
                q.buy(n,qty)
                ref = q.tick(5)
                lease = q.event('claim',ref).json['claim']
                self.assertEqual(q.event(level,ref,lease).status_code,200)
                self.assertEqual(len(q.notices()),count)
                self.assertEqual(q.event('authorize',ref,lease).status_code,200)
                self.assertEqual(q.event('sent',ref,lease).status_code,200)
            with self.studio.db() as c:
                teacher=feed.site_notice_rows(c,True,'')
                member=feed.site_notice_rows(c,False,'galaxy_fixture')
                self.assertTrue(any('쌤포인트' in notice['title'] for notice in teacher))
                self.assertFalse(any('쌤포인트' in notice['title'] for notice in member))

    def test_galaxy_all_seven_card_invoices(self):
        cases = [(25,4,100000,'100,000'), (25,8,192000,'192,000'),
                 (50,4,190000,'190,000'), (50,8,370000,'370,000'),
                 (100,4,360000,'360,000'), (100,8,700000,'700,000'),
                 (50,1,24000,'24,000')]
        with self.galaxy_checkout() as (buy, invoice, cancel, connection):
            for minutes, count, price, formatted in cases:
                with self.subTest(minutes=minutes, count=count, price=price):
                    connection.reset_mock()
                    practice = invoice(f'TEST{minutes}x{count}')
                    self.assertEqual(practice.status_code, 200, practice.json)
                    self.assertTrue(practice.json['test'])
                    self.assertEqual(practice.json['name'], '테스트')
                    self.assertEqual(practice.json['phone'], '010')
                    self.assertEqual(practice.json['amount'], str(price))
                    self.assertEqual(practice.json['formattedAmount'], formatted)
                    order = buy(minutes, count, amount=1, name='ignored', phone='ignored')
                    self.assertEqual(order.status_code, 200, order.json)
                    self.assertEqual(order.json['amount'], price)
                    self.assertEqual(buy(minutes, count).json['id'], order.json['id'])
                    connection.assert_called_once_with('trigger.macrodroid.com', timeout=3)
                    send = connection.return_value.request
                    send.assert_called_once()
                    ref = send.call_args.args[1].split('=')[-1]
                    self.assertRegex(ref, '^[0-9a-f]{32}$')
                    send.assert_called_with('GET', '/mock-device/blissfulorder?orderId='+ref)
                    self.assertNotIn(ref, order.get_data(as_text=True))
                    self.assertNotEqual(ref, order.json['id'].removeprefix('card_'))
                    res = invoice(ref)
                    self.assertEqual(res.status_code, 200, res.json)
                    self.assertEqual(res.headers['Cache-Control'], 'no-store')
                    label = '체험 수강권' if count == 1 else '영어 수강권'
                    self.assertEqual(res.json, dict(name='모의 주문', phone='01000000000', amount=str(price),
                        formattedAmount=formatted, item=f'{label} {minutes}분 × {count}회', orderId=ref, test=False))
                    self.assertEqual(practice.json['item'], '[테스트] '+res.json['item'])
                    with self.studio.db() as c:
                        row = c.execute('SELECT status, remaining FROM pass_orders WHERE id=?',(order.json['id'],)).fetchone()
                        self.assertEqual(tuple(row), ('card_pending',0))
                    cancel(order.json['id'])
                    self.assertEqual(invoice(ref).status_code, 404)

    def test_galaxy_protects_contacts_and_ambiguous_taps(self):
        with self.galaxy_checkout() as (buy, invoice, cancel, connection):
            rehearsal = invoice('TEST003')
            self.assertTrue(rehearsal.json['test'])
            self.assertEqual(rehearsal.json['phone'], '010')
            self.assertEqual(invoice('TEST003', 'wrong').status_code, 401)
            self.assertEqual(invoice('TEST25x1').status_code, 400)
            order = buy()
            ref = connection.return_value.request.call_args.args[1].split('=')[-1]
            self.assertEqual(self.teacher().get('/api/macrodroid/invoice?orderId='+ref).status_code,401)
            self.assertEqual(invoice(ref,'wrong').status_code,401)
            self.assertEqual(invoice(order.json['id']).status_code,400)
            self.assertEqual(invoice('0'*32).status_code,404)
            with patch('studio_settings.REVIEW_MODE', True):
                self.assertEqual(invoice(ref).status_code,404)
            another = buy(100,8)
            second = connection.return_value.request.call_args.args[1].split('=')[-1]
            self.assertNotEqual(ref,second)
            for alias in (ref, second):
                result = invoice(alias)
                self.assertEqual(result.status_code,409)
                self.assertNotIn('phone',result.json)
            cancel(another.json['id'])
            self.assertEqual(invoice(second).status_code,404)
            self.assertEqual(invoice(ref).status_code,200)
            with patch('studio_card_invoices.time.time',return_value=time.time()+1801):
                self.assertEqual(invoice(ref).status_code,404)
            with self.studio.db() as c:
                c.execute("UPDATE students SET name='변경' WHERE id='galaxy_fixture'")
                self.assertEqual(invoice(ref).status_code,404)
                c.execute("UPDATE students SET name='모의 주문' WHERE id='galaxy_fixture'")
                c.execute("UPDATE pass_orders SET status='paid' WHERE id=?",(order.json['id'],))
                self.assertEqual(invoice(ref).status_code,404)

    def test_galaxy_webhook_matches_one_order_regardless_of_other_unpaid_orders(self):
        with self.galaxy_checkout() as (buy, invoice, cancel, connection):
            # Three pending orders cover both sides of the old LIMIT 2. Use two
            # people and the same bundle so price alone can never select a person.
            other = 'galaxy_other'
            with self.studio.db() as c:
                c.execute('''INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                             VALUES(?,?,?,?,?,?,?,?)''', (other, '다른 학생', 'other@example.invalid',
                             '+821000000001', 'unused', time.time(), 1, self.studio.POLICY_VERSION))
            try:
                send = connection.return_value.request
                first = buy()
                ref_a = send.call_args.args[1].split('=')[-1]
                third = buy(100,8)
                ref_c = send.call_args.args[1].split('=')[-1]
                with self.studio.db() as c:
                    c.execute('UPDATE pass_orders SET created=? WHERE id=?',
                              (time.time()-600, first.json['id']))
                second = self.post(self.member(other), '/api/passes/purchase',
                                   dict(duration=50, quantity=4, method='card', accept=True,
                                        policy_version=self.studio.POLICY_VERSION))
                second.get_data()
                second.close()
                self.assertEqual(second.status_code, 200)
                ref_b = send.call_args.args[1].split('=')[-1]
                self.assertEqual(len({ref_a,ref_b,ref_c}), 3)
                for ref, who, phone, price in [(ref_b,'다른 학생','01000000001','190000'),
                                               (ref_a,'모의 주문','01000000000','190000'),
                                               (ref_c,'모의 주문','01000000000','700000')]:
                    data = invoice(ref, webhook=ref)
                    self.assertEqual(data.status_code, 200)
                    self.assertEqual([data.json[k] for k in ('orderId','name','phone','amount')],
                                     [ref, who, phone, price])
                    self.assertEqual(data.headers['Cache-Control'], 'no-store')
                for ref, hook, status in [(ref_a,ref_b,409),(ref_b,None,409),(ref_b,'',409),
                                          ('0'*32,'0'*32,404)]:
                    denied = invoice(ref, webhook=hook)
                    self.assertEqual(denied.status_code, status)
                    self.assertNotIn('phone', denied.json)
                self.assertEqual(invoice(ref_b,'invalid',webhook=ref_b).status_code, 401)
                with patch('studio_card_invoices.time.time', return_value=time.time()+1300):
                    self.assertEqual(invoice(ref_a,webhook=ref_a).status_code, 404)
                    self.assertEqual(invoice(ref_b,webhook=ref_b).status_code, 200)
                cancel(third.json['id'])
                self.assertEqual(invoice(ref_c,webhook=ref_c).status_code, 404)
                with self.studio.db() as c:
                    c.execute("UPDATE students SET phone='+821000000002' WHERE id=?", (other,))
                    self.assertEqual(invoice(ref_b,webhook=ref_b).status_code, 404)
                    self.assertEqual(invoice(ref_a,webhook=ref_a).status_code, 200)
                    c.execute("UPDATE pass_orders SET status='paid' WHERE id=?", (first.json['id'],))
                    self.assertEqual(invoice(ref_a,webhook=ref_a).status_code, 404)
                self.assertEqual(send.call_count,3)
            finally:
                with self.studio.db() as c:
                    c.execute('DELETE FROM purchase_consents WHERE order_id IN (SELECT id FROM pass_orders WHERE student_id=?)', (other,))
                    c.execute('DELETE FROM pass_orders WHERE student_id=?', (other,))
                    c.execute('DELETE FROM students WHERE id=?', (other,))

    def test_galaxy_skips_bank_and_rejects_unusable_contacts(self):
        with self.galaxy_checkout() as (buy, invoice, cancel, connection):
            with patch('studio_checkout_policy.bank_enabled',return_value=True):
                bank = buy(method='bank', depositor='모의 주문', order_before_transfer=True)
                self.assertEqual(bank.json['status'],'bank_pending')
                connection.assert_not_called()
            for phone in ('010-0000-0000', '', '010'):
                with self.studio.db() as c:
                    c.execute("UPDATE students SET phone=? WHERE id='galaxy_fixture'",(phone,))
                order = buy()
                ref = connection.return_value.request.call_args.args[1].split('=')[-1]
                result = invoice(ref)
                if phone == '010-0000-0000':
                    self.assertEqual(result.json['phone'],'01000000000')
                else:
                    self.assertEqual(result.status_code,422)
                    self.assertNotIn('name',result.json)
                cancel(order.json['id'])

    def test_galaxy_disabled_and_delivery_failure_preserve_checkout(self):
        with self.galaxy_checkout() as (buy, invoice, cancel, connection):
            base = os.environ['MACRODROID_WEBHOOK_URL']
            for url in ('', base+'?orderId=TEST003', base.replace('https:', 'http:'),
                        base.replace('.com/', '.com.invalid/'), base.replace('.com/', '.com@invalid/')):
                with patch.dict(os.environ, MACRODROID_WEBHOOK_URL=url):
                    cancel(buy().json['id'])
                    self.assertEqual(invoice('TEST003').status_code,404)
            for token in ('','short',base):
                with patch.dict(os.environ, MACRODROID_INVOICE_TOKEN=token):
                    cancel(buy().json['id'])
                    self.assertEqual(invoice('TEST003').status_code,404)
            self.assertEqual(buy(25,1).status_code,400)
            self.assertEqual(buy(50,4,accept=False).status_code,403)
            connection.assert_not_called()
            connection.return_value.request.side_effect = TimeoutError(base)
            with self.assertLogs('studio_card_invoices',level='WARNING') as captured:
                result = buy()
            self.assertNotIn(base, str(captured.output))
            self.assertEqual(result.json['status'],'card_pending')
            self.assertEqual(buy().json['id'], result.json['id'])
            connection.assert_called_once()
            cancel(result.json['id'])
            connection.return_value.request.side_effect = None
            connection.return_value.getresponse.return_value.__enter__.return_value.status = 302
            with self.assertLogs('studio_card_invoices',level='WARNING'):
                self.assertEqual(buy().json['status'],'card_pending')
            self.assertEqual(connection.return_value.request.call_count,2)

    def test_separate_card_request_and_cancelled_bank_reorder(self):
        s=self.studio
        member=self.member()
        payload={'duration':25,'quantity':4,'method':'bank','order_before_transfer':True,'depositor':'Separated card reorder test','policy_version':s.POLICY_VERSION,'accept':True}
        ids=[]
        with patch.multiple('studio_settings',PUBLIC=True,STAGING=False,REVIEW_MODE=False,BANK_ENABLED=True,BANK_ACCOUNT={'bank':'Test','account':'000','holder':'Test'}), patch.dict(os.environ,{'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}):
            self.assertEqual(self.bank_relay().status_code,200)
            try:
                first=self.post(member,'/api/passes/purchase',payload)
                self.assertEqual(first.status_code,200,first.json)
                ids.append(first.json['id'])
                with s.db() as c:
                    c.execute("UPDATE pass_orders SET created=? WHERE id=?",(time.time()-120,ids[0]))
                for _ in range(2):
                    self.assertEqual(self.post(member,'/api/student/bank-order/cancel-request',{'id':ids[0],'not_transferred':True}).status_code,200)
                self.assertEqual(self.post(member,'/api/student/bank-order/delete',{'id':ids[0]}).status_code,200)
                second=self.post(member,'/api/passes/purchase',payload)
                self.assertEqual(second.status_code,200,second.json)
                ids.append(second.json['id'])
                card=self.post(member,'/api/passes/purchase',{**payload,'method':'card','depositor':''})
                self.assertEqual(card.status_code,200,card.json)
                ids.append(card.json['id'])
                self.assertEqual(card.json['status'],'card_pending')
                self.assertNotIn('bankAccount',card.json)
                self.assertEqual(self.bank_relay([self.bank_deposit(ids[1],payload['depositor'],100000)]).json['issued'],0)
                with s.db() as c:
                    row=c.execute("SELECT status,payment_method,bank_auto,remaining FROM pass_orders WHERE id=?",(ids[2],)).fetchone()
                    self.assertEqual(tuple(row),('card_pending','card',0,0))
                self.assertEqual(self.post(member,'/api/student/card-order/delete',{'id':ids[2]}).status_code,200)
                from studio_notification_state import invoice_notice_key
                keys=(invoice_notice_key('bank-cancel-request',ids[0]),invoice_notice_key('bank-cancelled',ids[0]),invoice_notice_key('cancelled',ids[2]))
                with s.db() as c:
                    self.assertEqual(c.execute('SELECT count(*) FROM teacher_notice_events WHERE id IN (?,?,?)',keys).fetchone()[0],3)
                student_notices=member.get('/api/studio/notification-center').json['items']
                self.assertFalse(any(r['id'] in {'teacher:'+key for key in keys} for r in student_notices))
            finally:
                with s.db() as c:
                    for ident in ids:
                        c.execute("DELETE FROM teacher_notice_events WHERE id IN (?,?,?)",('system_error:invoice:bank-cancel-request:'+ident,'system_error:invoice:bank-cancelled:'+ident,'system_error:invoice:cancelled:'+ident))
                        c.execute('DELETE FROM bank_cash_receipts WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM bankapi_prior_names WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM accounting_payments WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM purchase_consents WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM pass_orders WHERE id=?',(ident,))

    def test_one_won_bank_pass_additional_durations(self):
        s=self.studio
        member=self.member()
        teacher=self.teacher()
        purchase='/api/passes/purchase'
        payload={'quantity':4,'method':'bank','order_before_transfer':True,
                 'bank_test_pass':True,'policy_version':s.POLICY_VERSION,'accept':True}
        ids=[]
        with patch.multiple('studio_settings',PUBLIC=True,STAGING=False,REVIEW_MODE=False,BANK_ENABLED=True,BANK_ACCOUNT={'bank':'Test','account':'000','holder':'Test'}), patch.dict(os.environ,{'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}):
            self.assertEqual(self.bank_relay().status_code,200)
            for duration in (50,100):
                self.assertEqual(self.post(member,purchase,{**payload,'duration':duration,'depositor':'Test extra '+str(duration)}).status_code,403)
            self.assertEqual(self.post(teacher,'/api/admin/bank-test-members',{'owner':'student_a','enabled':True}).status_code,200)
            try:
                for invalid in ({'duration':50,'quantity':8},{'duration':100,'quantity':1},{'duration':75,'quantity':4}):
                    self.assertEqual(self.post(member,purchase,{**payload,**invalid,'depositor':'Invalid test'}).status_code,400)
                for duration in (50,100):
                    with self.subTest(duration=duration):
                        name='Test extra '+str(duration)
                        order=self.post(member,purchase,{**payload,'duration':duration,'depositor':name})
                        self.assertEqual(order.status_code,200,order.json)
                        ident=order.json['id']
                        ids.append(ident)
                        self.assertEqual(order.json['amount'],1)
                        deposit=self.bank_deposit(ident,name,1)
                        self.assertEqual(self.bank_relay([deposit]).json['issued'],1)
                        self.assertEqual(self.bank_relay([deposit]).json['issued'],0)
                        with s.db() as c:
                            row=c.execute('SELECT duration,quantity,amount,status,remaining FROM pass_orders WHERE id=?',(ident,)).fetchone()
                            self.assertEqual(tuple(row),(duration,4,1,'paid',4))
                            self.assertFalse(any(o['id']==ident for o in s.usable_orders(c,'student_a',duration,'paid')))
                        self.assertFalse(any(o['id']==ident for o in member.get('/api/student/certificates').json['orders']))
            finally:
                self.post(teacher,'/api/admin/bank-test-members',{'owner':'student_a','enabled':False})
                with s.db() as c:
                    for ident in ids:
                        c.execute('DELETE FROM bank_cash_receipts WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM bankapi_prior_names WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM accounting_payments WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM purchase_consents WHERE order_id=?',(ident,))
                        c.execute('DELETE FROM pass_orders WHERE id=?',(ident,))

    def test_bank_transfer_pending_and_automatic_confirmation(self):
        s=self.studio
        student=self.member()
        teacher=self.teacher()
        payload={'duration':25,'quantity':4,'method':'bank','order_before_transfer':True,'depositor':'Test depositor','policy_version':s.POLICY_VERSION,'accept':True}
        self.assertEqual(self.post(student,'/api/passes/purchase',payload).status_code,503)
        with patch.multiple('studio_settings',PUBLIC=True,STAGING=False,REVIEW_MODE=False,BANK_ENABLED=True,BANK_ACCOUNT={'bank':'Test Bank','account':'000-000','holder':'Test'}), patch.dict(os.environ,{'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}):
            self.assertEqual(self.post(student,'/api/passes/purchase',payload).status_code,503)
            self.assertEqual(self.bank_relay().status_code,200)
            order=self.post(student,'/api/passes/purchase',payload)
            self.assertEqual(order.status_code,200,order.get_data(as_text=True))
            ident=order.json['id']
            try:
                self.assertEqual(order.json['status'],'bank_pending')
                status_path='/api/student/bank-order/status?id='+ident
                pending=student.get(status_path)
                self.assertEqual(pending.json['order']['status'],'bank_pending')
                self.assertEqual(pending.headers['Cache-Control'],'no-store')
                self.assertEqual(self.member('student_b').get(status_path).status_code,404)
                self.assertEqual(s.app.test_client().get(status_path).status_code,401)
                self.assertNotIn('bank_reference',pending.json['order'])
                self.assertEqual(self.post(student,'/api/passes/purchase',payload).json['id'],ident)
                with s.db() as c:
                    self.assertEqual(c.execute('SELECT remaining FROM pass_orders WHERE id=?',(ident,)).fetchone()[0],0)
                confirm={'id':ident,'action':'confirm','amount':100000,'reference':'test-bank-transaction','verified':True}
                self.assertEqual(self.post(student,'/api/admin/bank-transfer',confirm).status_code,403)
                self.assertEqual(self.post(teacher,'/api/admin/bank-transfer',dict(confirm,amount=1)).status_code,400)
                self.assertEqual(self.post(teacher,'/api/admin/bank-transfer',confirm).status_code,400)
                deposit=self.bank_deposit(ident,'Test depositor',100000)
                result=self.bank_relay([deposit])
                self.assertEqual(result.json['issued'],1,result.get_data(as_text=True))
                self.assertEqual(self.bank_relay([deposit]).json['issued'],0)
                self.assertEqual(student.get(status_path).json['order']['status'],'paid')
                with s.db() as c:
                    row=c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone()
                    self.assertEqual((row['status'],row['remaining']),('paid',4))
                    paid_at=c.execute('SELECT paid_at FROM accounting_payments WHERE order_id=?',(ident,)).fetchone()[0]
                    self.assertEqual(row['validity_deadline'],paid_at+7*86400)
                    self.assertEqual(row['validity_start_at'],row['validity_deadline'])
                    self.assertEqual(row['expires_at'],paid_at+49*86400)
                    self.assertEqual(row['validity_weeks'],6)
                    self.assertEqual(c.execute('SELECT method,live FROM accounting_payments WHERE order_id=?',(ident,)).fetchone()['live'],1)
                    self.assertEqual(len(s.usable_orders(c,'student_a',25,'paid')),1)
                receipt=next(r for r in student.get('/api/student/passes').json['orders'] if r['id']==ident)
                self.assertRegex(receipt['display_number'],r'^[A-Z]{1,2}-[0-9]{6}-[A-F0-9]{4}\Z')
                self.assertEqual(next(r for r in teacher.get('/api/admin/passes').json['orders'] if r['id']==ident)['display_number'],receipt['display_number'])
                self.assertEqual(receipt['payment_detail'],'Bank transfer')
                self.assertEqual(receipt['payment_live'],1)
                self.assertGreater(receipt['paid_at'],0)
                self.assertNotIn('bank_reference',receipt)
                self.assertFalse(any(r['id']==ident for r in self.member('student_b').get('/api/student/passes').json['orders']))
            finally:
                with s.db() as c:
                    c.execute('DELETE FROM accounting_payments WHERE order_id=?',(ident,))
                    c.execute('DELETE FROM purchase_consents WHERE order_id=?',(ident,))
                    c.execute('DELETE FROM pass_orders WHERE id=?',(ident,))

    def test_material_isolation(self):
        c = self.member()
        response = c.get('/api/studio/materials?owner=student_b')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([x['owner'] for x in response.json['items']], ['student_a'])
        self.assertEqual(self.post(c, '/api/studio/materials', {'owner':'student_b','title':'bad','text':'bad'}).status_code, 403)

    def test_workspace_and_teacher_notes_isolation(self):
        result = self.member().get('/api/studio/workspace?owner=student_b')
        self.assertEqual(result.status_code, 200)
        self.assertTrue(all(i['owner']=='student_a' for i in result.json['items']))
        self.assertNotIn('private teacher note', result.get_data(as_text=True))
        self.assertEqual(result.json['students'], [])

    def test_workspace_excludes_unneeded_payloads_before_decoding(self):
        s=self.studio
        ident='workspace-filter-regression-invalid'
        with s.db() as c:
            c.execute("INSERT INTO studio_items(id,kind,owner,payload,created) VALUES(?,?,?,?,?)",
                      (ident,'lesson_material','student_a','not-json',time.time()))
        try:
            for client in (self.member(),self.teacher()):
                result=client.get('/api/studio/workspace')
                self.assertEqual(result.status_code,200)
                self.assertFalse(any(i['kind']=='lesson_material' for i in result.json['items']))
                self.assertIn('no-store',result.headers.get('Cache-Control',''))
        finally:
            with s.db() as c:
                c.execute('DELETE FROM studio_items WHERE id=?',(ident,))

    def test_note_and_recording_isolation(self):
        c = self.member()
        self.assertEqual(c.get('/api/studio/note-conversation?note_id=student_b-note').status_code, 404)
        self.assertEqual(c.get('/api/studio/shared-recording/student_b-vocab?audio=1').status_code, 404)

    def test_student_can_start_private_conversation(self):
        s=self.studio
        owner='student_first_message_test'
        path='/api/studio/direct-messages'
        with s.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      (owner,'First message test',owner+'@example.invalid','','unused',time.time(),1,s.POLICY_VERSION))
        try:
            member=self.member(owner)
            teacher=self.teacher()
            self.assertEqual(member.get(path).json['messages'],[])
            with patch('studio_request_context.throttled', return_value=False):
                self.assertEqual(self.post(s.app.test_client(),path,{'action':'send','text':'Not signed in'}).status_code,403)
                sent=self.post(member,path,{'action':'send','text':'Hello teacher','owner':'student_b'})
                self.assertEqual(sent.status_code,200)
                rows=teacher.get(path+'?owner='+owner).json['messages']
                self.assertEqual(len(rows),1)
                self.assertEqual(rows[0]['owner'],owner)
                self.assertEqual(rows[0]['sender'],'student')
                self.assertEqual(rows[0]['text'],'Hello teacher')
                self.assertFalse(rows[0]['teacher_read'])
                self.assertTrue(rows[0]['student_read'])
                self.assertFalse(any(m['id']==rows[0]['id'] for m in self.member('student_b').get(path+'?owner='+owner).json['messages']))
                directory=teacher.get(path).json['students']
                self.assertEqual(next(p['unread'] for p in directory if p['id']==owner),1)
                with s.db() as c:
                    self.assertIsNotNone(c.execute("SELECT 1 FROM teacher_notice_events WHERE id=?",('direct_message:'+rows[0]['id'],)).fetchone())
                self.assertEqual(self.post(teacher,path,{'action':'read','owner':owner,'ids':[rows[0]['id']]}).status_code,200)
                self.assertTrue(member.get(path).json['messages'][0]['teacher_read'])
                # Each side reacts to what it received, one reaction at a time. Read marks and notices stay as they were.
                react=lambda who,ident,mark: self.post(who,path,dict(action='react',owner=owner,id=ident,reaction=mark)).status_code
                before=member.get(path).json['messages'][0]
                with s.db() as c: notices=c.execute('SELECT COUNT(*) FROM teacher_notice_events').fetchone()[0]
                for mark in ('heart','like'):
                    self.assertEqual(react(teacher,before['id'],mark),200)
                    self.assertEqual(member.get(path).json['messages'][0],dict(before,reaction=mark))
                self.assertEqual(react(teacher,before['id'],'<b>'),400)
                self.assertEqual(react(teacher,before['id'],None),400)
                self.assertEqual(react(member,before['id'],'heart'),404)
                self.assertEqual(react(self.member('student_b'),before['id'],'heart'),404)
                self.assertEqual(react(s.app.test_client(),before['id'],'heart'),403)
                self.assertEqual(react(teacher,before['id'],''),200)
                self.assertEqual(member.get(path).json['messages'][0]['reaction'],'')
                with s.db() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM teacher_notice_events').fetchone()[0],notices)
                self.assertEqual(self.post(teacher,path,{'action':'send','owner':owner,'text':'Hello student'}).status_code,200)
                answer=member.get(path).json['messages'][-1]['id']
                self.assertEqual((react(teacher,answer,'heart'),react(member,answer,'heart')),(404,200))
                self.assertEqual(teacher.get(path+'?owner='+owner).json['messages'][-1]['reaction'],'heart')
                self.assertEqual([m['sender'] for m in member.get(path).json['messages']],['student','teacher'])
                # From the calendar, the message carries the lesson as it was when it was sent.
                with s.db() as c:
                    for ident,who in (('contact-lesson',owner),('contact-other','student_b')):
                        c.execute("INSERT INTO bookings(id,date,start,end,duration,amount,name,email,phone,focus,status,created,student_id) VALUES(?,'2030-01-07','20:00','20:50',50,0,'','','','','paid',?,?)",(ident,time.time(),who))
                about=dict(action='send',owner=owner,text='Can we start later?',booking='contact-lesson')
                self.assertEqual(self.post(teacher,path,about).status_code,200)
                self.assertEqual(self.post(teacher,path,dict(about,booking='contact-other')).status_code,404)
                self.assertEqual(self.post(member,path,dict(action='send',text='Sure',booking='contact-other')).status_code,200)
                with s.db() as c: c.execute("UPDATE bookings SET start='21:00',end='21:50' WHERE id='contact-lesson'")
                about=teacher.get(path+'?owner='+owner+'&booking=contact-lesson').json['lesson']
                self.assertEqual((about['start'],about['moved_from']),('21:00',dict(date='2030-01-07',start='20:00',end='20:50')))
                # A teacher's request lets the student move a lesson inside the usual limits, once.
                from datetime import timedelta
                soon=s.now()+timedelta(days=1)
                with s.db() as c:
                    c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created) VALUES('contact-pass',?,50,4,3,0,'paid',?)",(owner,time.time()))
                    c.execute("UPDATE bookings SET date=?,start=?,end='23:59',pass_order='contact-pass',pass_allocations='[[\"contact-pass\",1]]' WHERE id='contact-lesson'",(str(soon.date()),soon.strftime('%H:%M')))
                    import studio_booking_slots as rules
                    row=lambda: c.execute("SELECT * FROM bookings WHERE id='contact-lesson'").fetchone()
                    later=str(soon.date()+timedelta(days=5))
                    self.assertFalse(rules.changeable_to(c,row(),later))
                self.assertEqual(self.post(teacher,path,dict(action='send',owner=owner,text='제가 급한 일이 생겼어요.',booking='contact-lesson',request=True)).status_code,200)
                asked=member.get(path).json['messages'][-1]
                self.assertEqual((asked['lesson']['requested'],asked['change_open']),(True,True))
                self.assertTrue(member.get('/api/student/history').json['records'][0]['change_requested'])
                with s.db() as c:
                    self.assertTrue(rules.changeable_to(c,row(),later))
                    c.execute("UPDATE bookings SET start='00:00' WHERE id='contact-lesson'")
                    self.assertFalse(rules.reschedule_requested(c,row()))
                self.assertFalse(member.get(path).json['messages'][-1]['change_open'])
                with s.db() as c: c.execute("UPDATE bookings SET status='cancelled' WHERE id='contact-lesson'")
                self.assertEqual(self.post(teacher,path,dict(action='send',owner=owner,text='x',booking='contact-lesson',request=True)).status_code,409)
                self.assertTrue(teacher.get(path+'?owner='+owner+'&booking=contact-lesson').json['lesson']['cancelled'])
                self.assertNotIn('lesson',member.get(path+'?booking=contact-lesson').json)
                last=[m for m in member.get(path).json['messages'] if m['text'] in ('Can we start later?','Sure')]
                self.assertEqual(last[0]['lesson'],dict(id='contact-lesson',date='2030-01-07',start='20:00',end='20:50'))
                self.assertNotIn('lesson',last[1])
        finally:
            with s.db() as c:
                c.execute("DELETE FROM bookings WHERE id IN ('contact-lesson','contact-other')")
                c.execute("DELETE FROM pass_orders WHERE id='contact-pass'")
                c.execute("DELETE FROM teacher_notice_events WHERE id IN (SELECT 'direct_message:'||id FROM studio_items WHERE owner=? AND kind='direct_message')",(owner,))
                c.execute("DELETE FROM studio_items WHERE owner=?",(owner,))
                c.execute("DELETE FROM students WHERE id=?",(owner,))

    def test_teacher_can_message_several_students_privately_in_one_send(self):
        import json
        s=self.studio
        path='/api/studio/direct-messages'
        owners=['group_message_'+x for x in 'abc']
        def rows(owner):
            with s.db() as c: return s.studio_read(c,'direct_message',owner)
        with s.db() as c:
            for owner in owners+['trialguest_group']:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES(?,?,?,?,?,?,1)',
                          (owner,'Group Test',owner+'@example.com','','unused',time.time()))
            c.execute("INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES('group_unverified','No','group_unverified@example.com','','unused',?,0)",(time.time(),))
            c.execute("UPDATE students SET direct_message_notice=1 WHERE id LIKE 'group_message_%'")
        with patch.dict(s.settings.ATTEMPTS,clear=True):
            teacher=self.teacher()
            data=dict(action='send_many',owners=owners[:2],text='New address',request_id='first')
            self.assertEqual(self.post(teacher,path,data).status_code,200)
            # Retrying after a lost response must not deliver the message twice.
            self.assertEqual(self.post(teacher,path,data).status_code,200)
            for owner in owners[:2]:
                message,=rows(owner)
                self.assertEqual((message['text'],message['sender'],message['student_read']),('New address','teacher',False))
                self.assertFalse(any(other in json.dumps(message) for other in owners if other!=owner))
                self.assertNotIn('first',json.dumps(message))
                with s.db() as c:
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM content_notification_events WHERE kind='direct_message_notice' AND object_id=? AND student_id=?",(message['id'],owner)).fetchone()[0],1)
            self.assertEqual(rows(owners[2]),[])
            # One unavailable recipient stops the whole send.
            for bad,status in (([owners[2],'missing'],409),([owners[2],'trialguest_group'],409),([owners[2],'group_unverified'],409),
                               ([],400),([owners[2]]*2,400),(owners[2],400),([owners[2],1],400)):
                with self.subTest(bad=bad):
                    self.assertEqual(self.post(teacher,path,dict(data,owners=bad,request_id='bad')).status_code,status)
            self.assertEqual(self.post(teacher,path,dict(data,owners=[owners[2]],text=' ',request_id='blank')).status_code,400)
            self.assertEqual(rows(owners[2]),[])
            student=s.app.test_client()
            with student.session_transaction() as session: session.update(student_id=owners[0],student_version=0)
            self.assertNotEqual(self.post(student,path,dict(data,owners=[owners[2]],request_id='student')).status_code,200)
            self.assertEqual(rows(owners[2]),[])

    def test_direct_messages_open_in_pages_and_report_only_changes(self):
        s,path=self.studio,'/api/studio/direct-messages'
        def forget():
            with s.db() as c:
                for table,column in (('studio_items','owner'),('students','id')):
                    c.execute(f"DELETE FROM {table} WHERE {column} IN ('paged_a','paged_b')")
        self.addCleanup(forget)
        with s.db() as c:
            for owner in ('paged_a','paged_b'):
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,1,?)',
                          (owner,'Paged Test',owner+'@example.com','','unused',time.time(),s.POLICY_VERSION))
            for n in range(120):
                s.studio_save(c,'direct_message','paged_a',dict(sender='student',text=str(n),teacher_read=True),f'paged{n:03}')
            # Several share one second, so the order inside it must not lose or repeat any.
            c.execute("UPDATE studio_items SET created=1798000000+CAST(substr(id,6) AS INTEGER)/7 WHERE owner='paged_a'")
            s.studio_save(c,'direct_message','paged_b',dict(sender='student',text='other'),'pagedother')
        teacher,member=self.teacher(),s.app.test_client()
        with member.session_transaction() as session: session.update(student_id='paged_b',student_version=0)
        def get(client=teacher,**query): return client.get(path,query_string=dict(owner='paged_a',**query))
        self.assertEqual(len(get().json['messages']),120)
        self.assertNotIn('version',get().json)
        pages,before=[],{}
        while True:
            page=get(limit=50,**before).json
            pages=[m['text'] for m in page['messages']]+pages
            if not page['older']: break
            before=dict(before=page['messages'][0]['id'])
        self.assertEqual(pages,[str(n) for n in range(120)])
        for bad in (dict(limit=0),dict(limit=201),dict(limit='x'),dict(limit='')):
            self.assertEqual(get(**bad).status_code,400)
        # A member reaches only their own conversation, also through another one's message id.
        self.assertEqual([m['text'] for m in get(member,limit=50).json['messages']],['other'])
        self.assertEqual(get(member,limit=50,before='paged050').status_code,404)
        self.assertEqual(get(limit=50,before='pagedother').status_code,404)
        with patch.dict(s.settings.ATTEMPTS,clear=True):
            version=get(limit=50).json['version']
            self.assertEqual(get(limit=50,version=version).json,dict(unchanged=True))
            for change in (dict(action='react',id='paged119',reaction='heart'),dict(action='send',text='New')):
                self.assertEqual(self.post(teacher,path,dict(change,owner='paged_a')).status_code,200)
                page=get(limit=50,version=version).json
                self.assertNotEqual(page['version'],version);version=page['version']
            with patch('studio_conversations.REACTIONS_IN_FIVE_MINUTES',1):
                self.assertEqual(self.post(teacher,path,dict(action='react',id='paged119',reaction='',owner='paged_a')).status_code,429)
        # Every unread message is on the first page, so opening the conversation reads them all.
        with s.db() as c: c.execute("UPDATE studio_items SET payload=json_set(payload,'$.teacher_read',json('false')) WHERE id='paged030'")
        page=get(limit=50).json
        self.assertEqual((page['messages'][0]['id'],page['older']),('paged028',True))

    def test_direct_message_isolation(self):
        c = self.member()
        result = c.get('/api/studio/direct-messages?owner=student_b')
        self.assertEqual(result.status_code, 200)
        self.assertEqual([m['owner'] for m in result.json['messages']], ['student_a'])

    def test_accounting_control_access(self):
        for client in (self.member(),self.studio.app.test_client()):
            self.assertIn(client.get('/api/admin/accounting').status_code,(401,403))
            self.assertIn(self.post(client,'/api/admin/accounting/close-month',{}).status_code,(401,403))
        response=self.teacher().get('/api/admin/accounting')
        self.assertEqual(response.status_code,200)
        self.assertIn('no-store',response.headers.get('Cache-Control',''))
        for key in ('performance','exceptions','comparison','monthly_closes','flow'):
            self.assertIn(key,response.json)
        self.assertEqual(self.post(self.teacher(),'/api/admin/accounting/close-month',
            {'month':self.studio.now().strftime('%Y-%m'),'checks':{}}).status_code,400)

    def test_only_the_teacher_can_sign_in_to_payssam_again(self):
        import studio_payssam_connect as connect
        from studio_notification_state import invoice_notice_key, record_teacher_notice
        path = '/api/admin/payssam-connect'
        for client in (self.member(), self.studio.app.test_client()):
            self.assertEqual(client.get(path).status_code, 403)
            self.assertEqual(self.post(client, path, {'action': 'start'}).status_code, 403)
        teacher = self.teacher()
        self.assertFalse(teacher.get(path).json['available'])
        self.assertEqual(self.post(teacher, path, {'action': 'start'}).status_code, 409)
        with self.studio.db() as c:
            record_teacher_notice(c, invoice_notice_key('session', '20261230'), 'system_error', '', '로그인 만료', time.time())
            c.commit()
        self.assertTrue(teacher.get(path).json['needed'])
        notice = next(r for r in teacher.get('/api/studio/notification-center').json['items'] if '로그인 만료' in r['detail'])
        self.assertEqual(notice['target'], 'payssam_connect')
        with patch.object(connect, 'available', return_value=True), \
                patch.object(connect, 'start', return_value=dict(step='login', notice='', token='t')), \
                patch.object(connect, 'ask', return_value=dict(step='connected', notice='')) as ask:
            self.assertEqual(self.post(teacher, path, {'action': 'start'}).json['token'], 't')
            self.assertEqual(self.post(teacher, path, {'action': 'goto', 'token': 't'}).status_code, 400)
            ask.assert_not_called()
            done = self.post(teacher, path, {'action': 'login', 'token': 't', 'name': 'x', 'password': 'y'})
            self.assertEqual((done.json['step'], 'no-store' in done.headers['Cache-Control']), ('connected', True))
        self.assertFalse(teacher.get(path).json['needed'])

    def test_admin_only(self):
        for client in (self.member(), self.studio.app.test_client()):
            for path in ('/api/admin/passes','/api/admin/system-status','/api/admin/database/backups'):
                self.assertIn(client.get(path).status_code, (401,403))
            self.assertEqual(self.post(client,'/api/admin/database/restore-check',{}).status_code,403)
        response=self.teacher().get('/api/admin/system-status')
        self.assertEqual(response.status_code,200)
        self.assertIn('no-store',response.headers.get('Cache-Control',''))
        checks=response.json['checks']
        self.assertIn('missing_ledger',{item['key'] for item in checks})
        self.assertIn('pass_balance',{item['key'] for item in checks})
        self.assertIn('backup',{item['key'] for item in checks})
        self.assertTrue(all(set(item)=={'key','label','state','detail'} for item in checks))
        self.assertNotIn('student_a',response.get_data(as_text=True))
        self.assertNotIn('student_b',response.get_data(as_text=True))

    def test_conflicting_owner_cannot_overwrite(self):
        with self.studio.db() as c:
            with self.assertRaises(ValueError):
                self.studio.studio_save(c, 'lesson_material', 'student_a', {'text':'bad'}, 'student_b-material')
            self.assertEqual(self.studio.studio_read(c,'lesson_material','student_b')[0]['text'],'student_b secret')

    def test_pdf_study_access_and_persistence(self):
        import base64
        content=b'BT /F1 16 Tf 36 160 Td (Hello world) Tj ET'
        objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(content)).encode()+b' >>\nstream\n'+content+b'\nendstream']
        raw=b'%PDF-1.4\n'; offsets=[0]
        for i,obj in enumerate(objects,1):
            offsets.append(len(raw));raw+=str(i).encode()+b' 0 obj\n'+obj+b'\nendobj\n'
        xref=len(raw);raw+=b'xref\n0 6\n0000000000 65535 f \n'+b''.join(('%010d 00000 n \n'%n).encode() for n in offsets[1:])+b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+str(xref).encode()+b'\n%%EOF\n'
        ident='pdf-regression'
        with self.studio.db() as c:
            self.studio.studio_save(c,'lesson_material','student_a',{'title':'Test PDF','attachment':{'name':'test.pdf','data':base64.b64encode(raw).decode()}},ident)
        try:
            route='/api/studio/materials/'+ident+'/pdf-study?page=1'
            a=self.member()
            self.assertEqual(self.member('student_b').get(route).status_code,404)
            d=a.get(route)
            self.assertEqual(d.status_code,200,d.get_data(as_text=True))
            self.assertIn('Hello',' '.join(w['text'] for w in d.json['words']))
            saved={'revision':d.json['revision'],'marks':[0],'notes':[{'x':0.1,'y':0.2,'text':'Test note'}]}
            self.assertEqual(self.post(self.member('student_b'),route,saved).status_code,404)
            self.assertFalse(a.get('/api/studio/materials?id='+ident).json['item']['legacy_pdf_annotations'])
            self.assertEqual(self.post(a,route,saved).status_code,200)
            self.assertTrue(a.get('/api/studio/materials?id='+ident).json['item']['legacy_pdf_annotations'])
            self.assertEqual(self.member('student_b').get('/api/studio/materials?id='+ident).status_code,404)
            self.assertEqual(a.get(route).json['notes'],[dict(n,kind='note') for n in saved['notes']])
            self.assertEqual(a.get(route).json['marks'],[0])
            self.assertEqual(self.member('student_b').get(route+'&export=1').status_code,404)
            export=a.get(route+'&export=1')
            self.assertEqual(export.status_code,200,export.get_data(as_text=True))
            from pypdf import PdfReader
            from io import BytesIO
            result=base64.b64decode(export.json['data'])
            self.assertTrue(result.startswith(raw))
            self.assertEqual(len(PdfReader(BytesIO(result)).pages[0]['/Annots']),2)
        finally:
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE id=? OR (kind='pdf_study' AND owner='student_a')",(ident,))

    def test_restore_does_not_modify_live_database(self):
        name='blissful-daily-2026-12-14.sqlite3'
        path=self.studio.backup_directory()/name
        self.studio.database_snapshot(path)
        result=self.post(self.teacher(), '/api/admin/database/restore-check', {'name':name,'password':self.studio.ADMIN})
        self.assertEqual(result.status_code,200,result.get_data(as_text=True))
        self.assertEqual(result.json['counts']['students'],2)
        with self.studio.db() as c:
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='restore_drill_probe'").fetchone())

    def test_weekly_restore_evidence_and_teacher_access(self):
        s=self.studio
        name='blissful-weekly-2026-W50.sqlite3'
        path=s.backup_directory()/name
        s.database_snapshot(path)
        original=path.read_bytes()
        try:
            s.verify_weekly_restore(path)
            with s.db() as c:
                evidence=c.execute('SELECT state,checked_at FROM backup_restore_evidence WHERE name=?',(name,)).fetchone()
                self.assertEqual(evidence['state'],'passed')
                stamp=evidence['checked_at']
                self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='restore_drill_probe'").fetchone())
            with patch('studio_database_backups.isolated_restore_drill', side_effect=AssertionError('Do not repeat successful weekly drill')):
                s.verify_weekly_restore(path)
            with s.db() as c:
                self.assertEqual(c.execute('SELECT checked_at FROM backup_restore_evidence WHERE name=?',(name,)).fetchone()[0],stamp)
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(self.member().get('/api/admin/system-status').status_code,403)
            response=self.teacher().get('/api/admin/system-status')
            self.assertEqual(response.status_code,200)
            self.assertIn('restore_drill',{item['key'] for item in response.json['checks']})
        finally:
            with s.db() as c:
                c.execute('DELETE FROM backup_restore_evidence WHERE name=?',(name,))
            path.unlink(missing_ok=True)

    def test_automatic_backup_status_is_private_and_skips_verified_day(self):
        from datetime import datetime
        s=self.studio
        date=datetime(2026,12,18,3,0,tzinfo=s.KST)
        key='test-only-backup-key-not-for-production'
        headers={'Authorization':'Bearer '+key,'X-Booking-Request':'1'}
        client=s.app.test_client()
        route='/api/admin/database/automatic'
        folder=Path(self.temp.name)/'scheduler-regression-backups'
        with patch.multiple('studio_database_backups', BACKUP_KEY=key), \
                patch.multiple('studio_settings', STAGING=False, REVIEW_MODE=False), \
                patch('studio_request_context.now', return_value=date), \
                patch('studio_database_backups.backup_directory', side_effect=lambda **kw: folder):
            self.assertEqual(client.get(route).status_code,403)
            self.assertEqual(self.member().get(route).status_code,403)
            response=client.get(route,headers=headers)
            self.assertEqual(response.status_code,200,response.get_data(as_text=True))
            self.assertEqual(response.json,{'state':'pending','date':'2026-12-18'})
            self.assertIn('no-store',response.headers['Cache-Control'])
            self.assertFalse(folder.exists())
            folder.mkdir()
            daily,weekly=s.scheduled_backup_paths(folder,date.date())
            try:
                s.database_snapshot(daily)
                s.database_snapshot(weekly)
                self.assertEqual(client.get(route,headers=headers).json['state'],'pending')
                s.record_restore_evidence(weekly.name,'passed')
                before=daily.stat().st_mtime_ns,weekly.stat().st_mtime_ns
                with patch('studio_database_backups.run_daily_backup') as create:
                    self.assertEqual(client.get(route,headers=headers).json['state'],'ready')
                    create.assert_not_called()
                self.assertEqual(before,(daily.stat().st_mtime_ns,weekly.stat().st_mtime_ns))
                # A failed POST (even with today's files present) must trigger a retry.
                # The additional synthetic requests are not a test of rate limiting.
                with patch('studio_request_context.throttled',return_value=False):
                    with patch('studio_database_backups.run_daily_backup',side_effect=OSError('Insufficient space')):
                        self.assertEqual(client.post(route,headers=headers,json={}).status_code,503)
                    self.assertEqual(client.get(route,headers=headers).json['state'],'pending')
                    self.assertEqual(client.post(route,headers=headers,json={}).status_code,200)
                    self.assertEqual(client.get(route,headers=headers).json['state'],'ready')
                # With outside storage set up, the day is finished only when that copy arrived too.
                with patch('studio_offsite_backup.enabled',return_value=True), \
                        patch('studio_offsite_backup.upload',side_effect=[OSError('offline'),None]) as upload:
                    self.assertEqual(client.get(route,headers=headers).json['state'],'pending')
                    for expected in ('pending','ready'):
                        self.assertEqual(client.post(route,headers=headers,json={}).json['state'],'already_saved')
                        self.assertEqual(client.get(route,headers=headers).json['state'],expected)
                    self.assertEqual(upload.call_args.args,(daily,date.date()))
                    self.assertEqual(client.post(route,headers=headers,json={}).status_code,200)
                    self.assertEqual(upload.call_count,2)
                s.record_restore_evidence(weekly.name,'failed')
                self.assertEqual(client.get(route,headers=headers).json['state'],'pending')
            finally:
                with s.db() as c:
                    c.execute("DELETE FROM backup_restore_evidence WHERE name=? OR name LIKE 'offsite-%' OR name LIKE 'attempt-%'",(weekly.name,))
                daily.unlink(missing_ok=True)
                weekly.unlink(missing_ok=True)

    def test_retained_backup_verification_is_read_only(self):
        s=self.studio
        folder=Path(self.temp.name)
        good=folder/'valid-retained-backup.sqlite3'
        s.database_snapshot(good)
        original=good.read_bytes()
        s.verify_retained_backup(good)
        self.assertEqual(good.read_bytes(),original)
        damaged=folder/'damaged-retained-backup.sqlite3'
        damaged.write_bytes(b'invalid backup')
        with self.assertRaises(s.sqlite3.Error):
            s.verify_retained_backup(damaged)
        self.assertEqual(damaged.read_bytes(),b'invalid backup')
        missing=folder/'missing-retained-backup.sqlite3'
        with self.assertRaises(ValueError):
            s.verify_retained_backup(missing)
        self.assertFalse(missing.exists())

    def test_health_probe_is_read_only_and_detects_missing_db(self):
        s=self.studio
        client=s.app.test_client()
        self.assertEqual(client.get('/healthz').status_code,200)
        missing=Path(self.temp.name)/'missing-health.sqlite3'
        with patch('studio_settings.DB', str(missing)):
            self.assertEqual(client.get('/healthz').status_code,503)
            self.assertFalse(missing.exists())

    def test_intro_reader_keeps_monthly_ceiling_then_free_allowance_begins(self):
        from datetime import datetime
        s=self.studio
        owner='student_a'
        with s.db() as c:
            s.reader_usage(c,owner,'2026-12-15')
            s.reader_document_count(c,owner,'2026-12-15')
            c.execute("DELETE FROM tts_usage WHERE day LIKE '2026-12-%'")
            c.execute("DELETE FROM reader_document_usage")
        try:
            with patch('studio_request_context.now', return_value=datetime(2026,12,15,12,tzinfo=s.KST)):
                s.tts_reserve(owner,s.TTS_DAILY_STUDENT+1)
                for _ in range(s.READER_DAILY_DOCUMENTS+1):
                    self.assertTrue(s.reserve_reader_document(owner))
                usage=self.member(owner).get('/api/student/reader/usage').json
                self.assertTrue(usage['introductory_unlimited'])
                self.assertIsNone(usage['document_remaining'])
                self.assertEqual(usage['voice_remaining'],s.TTS_MONTHLY_TOTAL-s.TTS_DAILY_STUDENT-1)
                with self.assertRaises(ValueError):
                    s.tts_reserve(owner,s.TTS_MONTHLY_TOTAL)
            with patch('studio_request_context.now', return_value=datetime(2027,2,1,12,tzinfo=s.KST)):
                s.tts_reserve(owner,s.TTS_DAILY_STUDENT+1)
                usage=self.member(owner).get('/api/student/reader/usage').json
                self.assertEqual(usage['free_voice_remaining'],100000-s.TTS_DAILY_STUDENT-1)
                for _ in range(s.READER_DAILY_DOCUMENTS):
                    self.assertTrue(s.reserve_reader_document(owner))
                self.assertFalse(s.reserve_reader_document(owner))
                self.assertFalse(self.member(owner).get('/api/student/reader/usage').json['introductory_unlimited'])
        finally:
            with s.db() as c:
                c.execute("DELETE FROM tts_usage WHERE owner=? AND day IN ('2026-12-15','2027-02-01')",(owner,))
                c.execute("DELETE FROM reader_document_usage WHERE owner=?",(owner,))

    def test_core_launch_pronunciation_requires_separate_approval(self):
        s=self.studio
        client=self.member('student_a')
        route='/api/studio/pronunciation'
        with patch.multiple('studio_settings', CORE_LAUNCH=True), \
                patch.multiple('studio_speech_service', SPEECH_READY=True, SPEECH_REGION='koreacentral', PRONUNCIATION_PUBLIC_APPROVED=False), patch('studio_pronunciation_routes.urlopen') as external:
            self.assertFalse(client.get(route).json['enabled'])
            self.assertEqual(self.post(client,route,{'consent':True}).status_code,503)
            with patch('studio_speech_service.PRONUNCIATION_PUBLIC_APPROVED', True):
                self.assertTrue(client.get(route).json['enabled'])
                self.assertEqual(client.get(route).json['processing_location'],'대한민국 (koreacentral)')
                self.assertEqual(self.post(client,route,{'consent':False}).status_code,403)
                self.assertEqual(s.app.test_client().get(route).status_code,403)
                with patch('studio_speech_service.SPEECH_REGION', 'unknown-region'):
                    self.assertFalse(client.get(route).json['enabled'])
            external.assert_not_called()

    def test_public_tts_requires_commercial_approval_and_known_region(self):
        s=self.studio
        with patch.multiple('studio_settings', PUBLIC=True), \
                patch.multiple('studio_speech_service', SPEECH_REGION='koreacentral', TTS_PUBLIC_APPROVED=False):
            self.assertFalse(s.tts_public_allowed())
            with patch('studio_speech_service.TTS_PUBLIC_APPROVED', True):
                self.assertTrue(s.tts_public_allowed())
                with patch('studio_speech_service.SPEECH_REGION', 'unknown-region'):
                    self.assertFalse(s.tts_public_allowed())

    def test_core_launch_calendar_cannot_contact_external_provider(self):
        s=self.studio
        with patch.multiple('studio_settings', CORE_LAUNCH=True, STAGING=False, REVIEW_MODE=False, DEMO=False), \
                patch.multiple('studio_calendar_sync', GOOGLE_CALENDAR_ID='test', GOOGLE_CLIENT_ID='test', GOOGLE_CLIENT_SECRET='test', GOOGLE_REFRESH_TOKEN='test'), patch('studio_calendar_sync.google_access_token') as token:
            self.assertFalse(s.google_calendar_enabled())
            self.assertEqual(s.sync_google_calendar(),{'enabled':False,'synced':0})
            token.assert_not_called()

    def test_english_name_duplicate_requires_middle_initial_and_keeps_surname_private(self):
        s=self.studio
        owners=('student_a','student_b')
        data={'english_first_name':'Karen','english_last_name':'Park'}
        try:
            with patch('studio_request_context.throttled', return_value=False):
                first=self.post(self.member(owners[0]),'/api/student/english-name',data)
                self.assertEqual(first.status_code,200,first.json)
                self.assertEqual(first.json['student']['public_id'],'Karen P')
                second=self.member(owners[1])
                duplicate=self.post(second,'/api/student/english-name',dict(data,english_last_name='Parker'))
                self.assertEqual(duplicate.status_code,409)
                self.assertEqual(duplicate.json['field'],'english_middle_initial')
                self.assertEqual(self.post(second,'/api/student/english-name',dict(data,english_middle_initial='한글')).status_code,409)
                response=self.post(second,'/api/student/english-name',dict(data,english_middle_initial='hj'))
                self.assertEqual(response.status_code,200,response.json)
                self.assertEqual(response.json['student']['public_id'],'Karen HJ P')
                with s.db() as c:
                    for owner in owners:
                        c.execute('INSERT INTO board_comments(id,post_id,student_id,name,content,created) VALUES(?,?,?,?,?,?)',('name-test-'+owner,'name-test',owner,'legacy-name','test',time.time()))
                    rows=s.comment_rows(c,'name-test',None)
                    self.assertEqual([r['public_id'] for r in rows],['Karen P','Karen HJ P'])
                    self.assertNotIn('Park',str(rows))
                    self.assertNotIn('english_last_name',str(rows))
                    with self.assertRaises(ValueError):
                        s.choose_student_middle_initial(c,'Karen','Park','HJ')
                self.assertEqual(self.post(second,'/api/student/english-name',data).json['student']['public_id'],'Karen HJ P')
                self.assertEqual(self.post(s.app.test_client(),'/api/student/english-name',data).status_code,403)
        finally:
            with s.db() as c:
                c.execute("DELETE FROM board_comments WHERE post_id='name-test'")
                for owner in owners:
                    c.execute('UPDATE students SET english_first_name=NULL,english_last_name=NULL,english_middle_initial=NULL WHERE id=?',(owner,))

    def test_nickname_replaces_public_names_and_only_the_teacher_sees_who_it_is(self):
        s=self.studio
        keys=('nick_a','nick_b','nick_c')
        names=(('Mina','Han'),('Jiyoung','Lee'),(None,None))
        with s.db() as c:
            for key,(first,last) in zip(keys,names):
                c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",(key,'본명 '+key,key+'@example.invalid','','unused',time.time(),1,s.POLICY_VERSION,first,last))
            c.execute("INSERT INTO board_posts(id,title,content,category,created,updated,visibility) VALUES('nick-post','Title','Text','notice',?,?,'members')",(time.time(),time.time()))
        a,b,plain=(self.member(key) for key in keys)
        save=lambda client,value:self.post(client,'/api/student/nickname',dict(nickname=value))
        def comment(client):
            posts=client.get('/api/board').json['posts']
            return [x for p in posts if p['id']=='nick-post' for x in p['comments']]
        try:
            with patch('studio_request_context.throttled', return_value=False):
                with s.db() as c:
                    c.execute("INSERT INTO board_comments(id,post_id,student_id,name,content,created) VALUES('nick-comment','nick-post','nick_a','x','Hello',?)",(time.time(),))
                self.assertEqual([x['name'] for x in comment(b)],['Mina H'])
                # Unclear, look-alike and staff-like names are refused with a field the form can focus.
                for value in ('a','x'*31,'.mina.k','minak.','mi..nak','mina-k','mina!k','12345','<b>hi</b>','Мina','Teacher Kim','블리스풀 짱','ji young','Jiyoung L','Blissful',7,['Sunny']):
                    result=save(a,value)
                    self.assertEqual((result.status_code,result.json.get('field')),(409,'nickname'),value)
                result=save(a,'  햇살   Mina ')
                self.assertEqual(result.status_code,200,result.json)
                self.assertEqual(result.json['student']['nickname'],'햇살_mina')
                # A nickname from earlier rules may stay as it is, and changing it follows the new ones.
                with s.db() as c:c.execute("UPDATE students SET nickname='햇살 Mina' WHERE id='nick_a'")
                self.assertEqual(save(a,'햇살 Mina').json['student']['nickname'],'햇살 Mina')
                self.assertEqual(save(a,'Mina.Reads_2').json['student']['nickname'],'mina.reads_2')
                self.assertEqual(save(a,'햇살 Mina').json['student']['nickname'],'햇살_mina')
                # Another member cannot take it, however it is spaced or cased.
                for value in ('햇살mina','햇살.MINA','mina'):self.assertEqual(save(b,value).status_code,409,value)
                # Members see only the nickname. The teacher also sees the registered name.
                seen=comment(b)[0]
                self.assertEqual(seen['name'],'햇살_mina');self.assertNotIn('real_name',seen);self.assertNotIn('본명',str(comment(b)))
                self.assertEqual((comment(self.teacher())[0]['name'],comment(self.teacher())[0]['real_name']),('햇살_mina','본명 nick_a'))
                roster=self.teacher().get('/api/admin/student-roster').json['students']
                self.assertEqual({r['id']:r['nickname'] for r in roster if r['id'] in keys},{'nick_a':'햇살_mina','nick_b':None,'nick_c':None})
                # A member without an English name can use a nickname alone.
                self.assertEqual(save(plain,'Bookworm').status_code,200)
                # Clearing the nickname restores the English name.
                self.assertEqual(save(a,'').status_code,200)
                self.assertEqual([x['name'] for x in comment(b)],['Mina H'])
                self.assertEqual(save(plain,None).status_code,200)
                # Abuse is refused in its usual disguises, while ordinary names that contain such letters work.
                for value in ('시발','씨 발 놈','시1발','이 병신아','Fuck you','f u c k','fuuuck','b1tch','sh1t','s e x','big ass','A$$'):
                    self.assertEqual(save(plain,value).status_code,409,value)
                for value in ('Ashita','Cassie','Essex','Nigel','Yoshitaka','시원한 발걸음','보라 지우','Lee 2026'):
                    self.assertEqual(save(plain,value).status_code,200,value)
                # Only the teacher can remove a nickname, and only the one they saw. Nobody can take it again.
                remove=lambda client,value:self.post(client,'/api/admin/student-nickname/remove',dict(student_id='nick_c',nickname=value))
                self.assertEqual(remove(b,'lee_2026').status_code,403)
                self.assertEqual(remove(self.teacher(),'yoshitaka').status_code,409)
                self.assertEqual(remove(self.teacher(),'lee_2026').status_code,200)
                self.assertEqual(remove(self.teacher(),'lee_2026').status_code,409)
                for client in (plain,b):
                    refused=save(client,'lee2026');self.assertEqual(refused.status_code,409);self.assertIn('사용할 수 없게 한',refused.json['error'])
                self.assertEqual(save(plain,'Bookworm').status_code,200)
                self.assertEqual(save(plain,None).status_code,200)
                self.assertEqual(save(s.app.test_client(),'Nobody').status_code,403)
                self.assertEqual(save(self.teacher(),'Nobody').status_code,403)
                # Signing up later under a taken nickname asks for initials instead of repeating it.
                self.assertEqual(save(b,'Karen P').status_code,200)
                with s.db() as c,self.assertRaises(ValueError):s.choose_student_middle_initial(c,'Karen','Park','')
        finally:
            with s.db() as c:
                c.execute("DELETE FROM board_comments WHERE id='nick-comment'");c.execute("DELETE FROM board_posts WHERE id='nick-post'")
                c.executemany('DELETE FROM students WHERE id=?',[(key,) for key in keys])
                c.execute('DELETE FROM removed_nicknames')

    def test_registration_field_errors_do_not_expose_values(self):
        s=self.studio
        client=s.app.test_client()
        reg={'name':'Synthetic Student','email':'validation@example.invalid','phone':'01000000001','password':'Synthetic7!','birth_date':'1990-01-01','english_first_name':'Karen','english_last_name':'Park','consent':'on','policy_version':s.POLICY_VERSION}
        cases=[('email','invalid','email',400),('consent','','consent',400),
               ('policy_version','old-version','policy_version',409),('name','','name',400),
               ('phone','invalid','phone',400),('birth_date','2099-01-01','birth_date',400),
               ('english_first_name','123','english_first_name',400),('english_last_name','','english_last_name',400),('password','weak','password',400)]
        with patch('studio_request_context.throttled', return_value=False):
            for key,value,field,status in cases:
                with self.subTest(field=field):
                    response=self.post(client,'/api/student/register',dict(reg,**{key:value}))
                    self.assertEqual(response.status_code,status)
                    self.assertEqual(response.json['field'],field)
                    self.assertNotIn(reg['password'],str(response.json))
                    self.assertNotIn(reg['email'],str(response.json))
            response=self.post(client,'/api/student/register',reg)
            self.assertEqual(response.status_code,403)
            self.assertEqual(response.json['field'],'email_verification')

    def test_signup_takes_a_nickname_and_an_optional_phone(self):
        s=self.studio
        reg=dict(name='테스트',birth_date='1990-01-01',consent='on',policy_version=s.POLICY_VERSION,password='Synthetic7!')
        created=[]
        def register(email,**extra):
            client=s.app.test_client()
            with patch('studio_member_signup.email_verification.signup_grant',return_value={'email':email}):
                return client,self.post(client,'/api/student/register',{**reg,'email':email,**extra})
        try:
            with patch('studio_request_context.throttled',return_value=False), \
                 patch.object(s.settings,'SIGNUP_PHONE_VERIFICATION_REQUIRED',False):
                # The nickname is the only public name, so it is asked for. A refusal creates no account.
                for value,status in ((None,400),('  ',400),('12345',409),('Teacher Kim',409)):
                    _,refused=register('nick-join@example.invalid',nickname=value,phone='')
                    self.assertEqual((refused.status_code,refused.json['field']),(status,'nickname'),value)
                with s.db() as c:self.assertFalse(c.execute("SELECT 1 FROM students WHERE email='nick-join@example.invalid'").fetchone())
                # Two members may both leave the phone empty.
                for email,nickname in (('nick-join@example.invalid','Join Sunny'),('nick-two@example.invalid','join.two')):
                    client,joined=register(email,nickname=nickname,phone='')
                    self.assertEqual(joined.status_code,200,joined.json)
                    created.append(joined.json['student']['id'])
                    self.assertEqual(joined.json['student']['nickname'],nickname.lower().replace(' ','_'))
                    self.assertEqual((joined.json['student']['phone'],joined.json['student']['english_first_name']),('',None))
                    self.assertEqual(client.get('/api/student/me').json['student']['id'],created[-1])
                _,taken=register('nick-three@example.invalid',nickname='joinsunny')
                self.assertEqual((taken.status_code,taken.json['field']),(409,'nickname'))
                # A number that is entered is still checked, and is required once verification is on.
                _,wrong=register('nick-three@example.invalid',nickname='third',phone='123')
                self.assertEqual(wrong.json['field'],'phone')
                with patch.object(s.settings,'SIGNUP_PHONE_VERIFICATION_REQUIRED',True):
                    self.assertEqual(register('nick-three@example.invalid',nickname='third')[1].json['field'],'phone')
        finally:
            with s.db() as c:c.executemany('DELETE FROM students WHERE id=?',[(key,) for key in created])

    def test_restored_guest_phone_verification(self):
        s=self.studio
        isolated=str(Path(self.temp.name)/'guest-restored-sms.sqlite3')
        s.init_schema(isolated)
        data={'name':'Verified Guest','email':'guest@example.com','phone':'01000000004',
              'focus':'발음 연습','consent':True,'policy_version':s.POLICY_VERSION,'application':True}
        codes=[]
        def fake_send(phone,code):
            codes.append(code)
            return True
        with patch.multiple('studio_settings',DB=isolated,PUBLIC=True,STAGING=False,REVIEW_MODE=False,
                            GUEST_TRIAL_NO_SMS_ENABLED=False,GUEST_TRIAL_ENABLED=True,
                            SIGNUP_PHONE_VERIFICATION_REQUIRED=True), patch('studio_request_context.throttled', return_value=False), patch('studio_sms_delivery.send_solapi_sms', side_effect=fake_send):
            guest=s.app.test_client()
            config=guest.get('/api/config').json
            self.assertTrue(config['signupPhoneVerificationRequired'])
            self.assertTrue(config['guestTrialPhoneVerificationRequired'])
            self.assertTrue(config['guestTrialEnabled'])
            self.assertEqual(self.post(guest,'/api/guest-trial/start',data).status_code,503)
            self.assertEqual(self.post(guest,'/api/guest-trial/verify',{**data,'code':'123456'}).status_code,403)
            self.assertEqual(self.post(guest,'/api/guest-trial/send',data).status_code,200)
            wrong='000000' if codes[-1]!='000000' else '111111'
            self.assertEqual(self.post(guest,'/api/guest-trial/verify',{**data,'code':wrong}).status_code,403)
            result=self.post(guest,'/api/guest-trial/verify',{**data,'code':codes[-1]})
            self.assertEqual(result.status_code,200,result.json)
            account=result.json['student']
            self.assertEqual(account['phone_verified'],1)
            self.assertEqual(account['guest_contact_email'],data['email'])
            self.assertEqual(account['guest_focus'],data['focus'])
            other=s.app.test_client()
            self.assertEqual(self.post(other,'/api/guest-trial/verify',{**data,'code':codes[-1]}).status_code,403)

    def test_shared_guest_trial_application_validation(self):
        validate=self.studio.guest_trial_application_error
        self.assertIsNone(validate('guest@example.com',''))
        self.assertIsNone(validate('guest@example.com','a'*80))
        self.assertEqual(validate('guest@example.com','a'*81),'원하는 수업 내용을 80자 이내로 입력해 주세요.')
        for email in ('','not-an-email','guest@example.invalid','a'*201+'@example.com'):
            self.assertEqual(validate(email,''),'올바른 이메일 주소를 입력해 주세요.')

    def test_unverified_guest_trial_isolated_purchase_and_booking(self):
        from datetime import timedelta
        s=self.studio
        isolated=str(Path(self.temp.name)/'guest-no-sms.sqlite3')
        s.init_schema(isolated)
        with patch.multiple('studio_settings',DB=isolated,PUBLIC=True,STAGING=False,REVIEW_MODE=False,GUEST_TRIAL_NO_SMS_ENABLED=True,GUEST_TRIAL_ENABLED=False,BANK_ENABLED=True,BANK_ACCOUNT={'bank':'Test','account':'000','holder':'Test'}), patch('studio_request_context.throttled', return_value=False), patch.dict(os.environ,{'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}):
            self.assertEqual(self.bank_relay().status_code,200)
            guest=s.app.test_client()
            data={'name':'Guest Test','email':'guest@example.com','phone':'01000000003','focus':'발음 연습','consent':True,'policy_version':s.POLICY_VERSION}
            r=self.post(guest,'/api/guest-trial/start',data)
            self.assertEqual(r.status_code,200,r.json)
            owner=r.json['student']['id']
            self.assertEqual(r.json['student']['phone_verified'],0)
            self.assertEqual(r.json['student']['guest_contact_email'],data['email'])
            self.assertEqual(r.json['student']['guest_focus'],data['focus'])
            self.assertTrue(r.json['student']['email'].endswith('@guest.blissful.invalid'))
            with s.db() as c:
                self.assertIsNone(c.execute('SELECT 1 FROM trial_guest_phones WHERE student_id=?',(owner,)).fetchone())
            order={'duration':50,'quantity':1,'method':'bank','order_before_transfer':True,'depositor':'Guest Test','policy_version':s.POLICY_VERSION,'accept':True}
            purchase=self.post(guest,'/api/passes/purchase',order)
            self.assertEqual(purchase.status_code,200,purchase.json)
            other=s.app.test_client()
            fresh=self.post(other,'/api/guest-trial/start',data)
            self.assertEqual(fresh.status_code,200)
            self.assertNotEqual(fresh.json['student']['id'],owner)
            self.assertEqual(other.get('/api/student/history').json['records'],[])
            self.assertEqual(self.post(other,'/api/passes/purchase',order).status_code,409)
            teacher=self.teacher()
            confirm={'id':purchase.json['id'],'action':'confirm','amount':24000,'reference':'guest-test','verified':True}
            self.assertEqual(self.post(teacher,'/api/admin/bank-transfer',confirm).status_code,400)
            self.assertEqual(self.bank_relay([self.bank_deposit(purchase.json['id'],'Guest Test',24000)]).json['issued'],1)
            day=(s.now().date()+timedelta(days=2)).isoformat()
            slots=guest.get('/api/slots?date='+day+'&duration=50').json['slots']
            self.assertTrue(slots)
            booked=self.post(guest,'/api/book',{'date':day,'duration':50,'start':slots[0],'focus':'','lesson_mode':'in_person'})
            self.assertEqual(booked.status_code,200,booked.json)
            with s.db() as c:
                row=c.execute('SELECT email,focus FROM bookings WHERE student_id=?',(owner,)).fetchone()
                self.assertEqual((row['email'],row['focus']),(data['email'],data['focus']))
            self.assertEqual(other.get('/api/student/history').json['records'],[])

    def test_invited_student_workspace_claims_records_after_verified_signup(self):
        import re
        from datetime import timedelta
        s=self.studio
        isolated=str(Path(self.temp.name)/'invited-student.sqlite3')
        s.init_schema(isolated)
        s.init_workspace(isolated)
        s.install_teacher_notice_triggers(isolated)
        with patch.multiple('studio_settings',DB=isolated,MAIL_READY=True,BASE_URL='https://studio.example.com',PUBLIC=True,STAGING=False,REVIEW_MODE=False,SIGNUP_PHONE_VERIFICATION_REQUIRED=False), patch('studio_account_mail.deliver_email', return_value=True) as mail, patch('studio_request_context.throttled', return_value=False):
            teacher=self.teacher()
            client=s.app.test_client()
            email='invited@example.com'
            invite={'name':'Invited learner','email':email,'confirmed':True}
            self.assertEqual(self.post(client,'/api/admin/account-invitation',invite).status_code,403)
            sent=self.post(teacher,'/api/admin/account-invitation',invite)
            self.assertEqual(sent.status_code,200,sent.get_data(as_text=True))
            owner=sent.json['student_id']
            roster=teacher.get('/api/studio/workspace',headers={'X-Studio-Scope':'profile','X-Studio-Owner':owner}).json['students']
            row=next(r for r in roster if r['id']==owner)
            self.assertTrue(row['invited_pending'])
            self.assertEqual(row['email'],email)
            self.assertEqual(row['invitation_delivery'],'sent')
            self.assertEqual(client.get('/api/studio/workspace').status_code,401)
            self.assertEqual(self.post(client,'/api/student/login',{'email':email,'password':'anything'}).status_code,401)
            self.assertEqual(self.post(teacher,'/api/studio/action',{'action':'profile_note_add','owner':owner,'text':'Teacher private note'}).status_code,200)
            day=(s.now().date()+timedelta(days=2)).isoformat()
            times=teacher.get('/api/admin/manual-slots?date='+day+'&duration=25&owner='+owner).json['slots']
            self.assertTrue(times)
            booked=self.post(teacher,'/api/studio/action',{'action':'manual','owner':owner,'date':day,'start':times[0],'duration':25,'lesson_mode':'in_person'})
            self.assertEqual(booked.status_code,200,booked.get_data(as_text=True))
            with s.db() as c:
                booking=c.execute('SELECT id,pass_order,amount FROM bookings WHERE student_id=?',(owner,)).fetchone()
                self.assertIsNone(booking['pass_order'])
                self.assertEqual(booking['amount'],0)
                self.assertEqual(c.execute('SELECT COUNT(*) FROM pass_orders WHERE student_id=?',(owner,)).fetchone()[0],0)
            self.assertEqual(self.post(teacher,'/api/studio/action',{'action':'note','owner':owner,'booking':booking['id'],'text':'Lesson prepared for learner'}).status_code,200)
            reg={'name':'Registered learner','email':email,'phone':'01000000008','password':'Local-regression7!','birth_date':'1990-01-01','english_first_name':'Jane','english_last_name':'Doe','consent':'on','policy_version':s.POLICY_VERSION}
            self.assertEqual(self.post(client,'/api/student/register',reg).status_code,403)
            self.assertEqual(self.post(client,'/api/student/signup-email',{'email':email}).status_code,200)
            code=re.search(r'이메일 인증번호: ([0-9]{6})',mail.call_args.args[0].get_content()).group(1)
            self.assertEqual(self.post(client,'/api/student/signup-verify',{'email':email,'code':code}).status_code,200)
            created=self.post(client,'/api/student/register',reg)
            self.assertEqual(created.status_code,200,created.get_data(as_text=True))
            self.assertEqual(created.json['student']['id'],owner)
            # A new garden starts as 전체 공개, its owner is shown that, and a later choice always stays.
            garden=self.post(client,'/api/friends',dict(action='list')).json
            self.assertEqual(garden['audience'],'public')
            self.assertEqual(client.get('/api/studio/garden').json['audience'],'public')
            feed=lambda:[g['code'] for g in self.post(self.studio.app.test_client(),'/api/friends',dict(action='feed',seed=1)).json['items']]
            self.assertIn(garden['code'],feed())
            self.post(client,'/api/friends',dict(action='scope',audience='friends'))
            self.assertNotIn(garden['code'],feed())
            self.assertEqual(client.get('/api/studio/garden').json['audience'],'friends')
            self.post(client,'/api/friends',dict(action='scope',audience='private'))
            self.assertNotIn(garden['code'],feed())
            items=client.get('/api/studio/workspace').json
            self.assertEqual(items['students'],[])
            self.assertTrue(any(r['kind']=='note' and r['text']=='Lesson prepared for learner' for r in items['items']))
            self.assertFalse(any(r['kind']=='teacher_profile_note' for r in items['items']))
            self.assertTrue(any(r['id']==booking['id'] for r in client.get('/api/student/history').json['records']))
            row=next(r for r in teacher.get('/api/studio/workspace',headers={'X-Studio-Scope':'profile','X-Studio-Owner':owner}).json['students'] if r['id']==owner)
            self.assertFalse(row['invited_pending'])
            self.assertTrue(row['invitation_activated_at'])
            self.assertEqual(self.post(teacher,'/api/admin/account-invitation',invite).status_code,409)

    def test_one_student_roster_and_manual_booking_without_a_pass(self):
        from datetime import timedelta
        s=self.studio
        isolated=str(Path(self.temp.name)/'student-roster.sqlite3')
        s.init_schema(isolated)
        s.init_workspace(isolated)
        with patch.multiple('studio_settings',DB=isolated):
            teacher=self.teacher()
            route='/api/admin/student-roster'
            self.assertIn(s.app.test_client().get(route).status_code,(401,403))
            with s.db() as c:
                def add(ident,name,phone='',status='active',email='',verified=1):
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,enrollment_status) VALUES(?,?,?,?,?,?,?,?)',
                              (ident,name,email or ident+'@example.invalid',phone,'unused',1,verified,status))
                def private(ident,name,phone='',email=''):
                    add(ident,name,phone,email=ident+'@invite.blissful.invalid',verified=0)
                    c.execute("INSERT INTO student_invitations(student_id,email,created,delivery_state) VALUES(?,?,1,'private')",
                              (ident,email or ident+'@invite.blissful.invalid'))
                add('member','김하나','010-1111-2222')
                add('left','이둘','01033334444','withdrawn')
                add('paused','박셋',status='inactive')
                add('trialguest_old','김하나','+821011112222')
                private('copy','김 하나'.replace(' ',''),'+821011112222')
                private('mailcopy','다른 이름',email='MEMBER@example.invalid')
                private('sibling','김두리','010-1111-2222')
                private('returning','이둘','01033334444')
            rows=teacher.get('/api/studio/workspace').json['students']
            self.assertEqual({r['id'] for r in rows if r['duplicate']},{'trialguest_old','copy','mailcopy'})
            roster=teacher.get(route).json
            self.assertEqual({r['id'] for r in roster['students']}, {r['id'] for r in rows})
            self.assertFalse(any({'name','phone','email','birth_date'} & row.keys() for row in roster['students']))
            self.assertNotIn('students',teacher.get(route+'?revision='+roster['revision']).json)
            from studio_student_roster import listed_ids
            with s.db() as c:
                self.assertEqual(listed_ids(c),{'member','sibling','returning'})
            people=teacher.get('/api/studio/direct-messages').json['students']
            self.assertEqual({p['id'] for p in people},{'member','paused'})

            day=(s.now().date()+timedelta(days=2)).isoformat()
            slots='/api/admin/manual-slots?owner=member&date='+day+'&duration='
            time=teacher.get(slots+'50').json['slots'][0]
            booking=dict(action='manual',owner='member',date=day,start=time,duration=50,lesson_mode='in_person')
            # A pass is never skipped silently: the no-pass choice must be explicit.
            self.assertEqual(self.post(teacher,'/api/studio/action',booking).status_code,400)
            saved=self.post(teacher,'/api/studio/action',dict(booking,without_pass=True))
            self.assertEqual(saved.status_code,200,saved.get_data(as_text=True))
            with s.db() as c:
                row=c.execute("SELECT pass_order,pass_allocations,amount FROM bookings WHERE student_id='member'").fetchone()
                self.assertEqual(tuple(row),(None,'[]',0))
            granted=self.post(teacher,'/api/studio/action',dict(action='adjust',owner='member',duration=50,delta=1))
            self.assertEqual(granted.status_code,200,granted.get_data(as_text=True))
            self.assertEqual(teacher.get(slots+'25').json['slots'],[])
            later=teacher.get(slots+'50').json['slots'][-1]
            self.assertEqual(self.post(teacher,'/api/studio/action',dict(booking,start=later,without_pass=True)).status_code,400)
            self.assertEqual(self.post(teacher,'/api/studio/action',dict(booking,start=later)).status_code,200)
            with s.db() as c:
                self.assertEqual(c.execute("SELECT SUM(remaining) FROM pass_orders WHERE student_id='member'").fetchone()[0],0)

            # A late cancellation returns half a pass, so the teacher can add or remove halves.
            def adjust(delta):
                return self.post(teacher,'/api/studio/action',dict(action='adjust',owner='member',duration=50,delta=delta)).status_code
            def left():
                with s.db() as c: return c.execute("SELECT SUM(remaining) FROM pass_orders WHERE student_id='member'").fetchone()[0]
            self.assertEqual((adjust('1'),adjust('0.5'),left()),(200,200,1.5))
            self.assertEqual((adjust('-0.5'),left()),(200,1))
            self.assertEqual((adjust('0.5'),adjust('-1.5'),left()),(200,200,0))
            for wrong in ('0.25','-0.5','0','nan','inf',''):
                self.assertEqual((adjust(wrong),left()),(400,0),wrong)
            with s.db() as c:
                self.assertEqual([r[0] for r in c.execute("SELECT delta FROM pass_adjustments WHERE student_id='member' ORDER BY rowid")],[1,1,0.5,-0.5,0.5,-1.5])
                self.assertEqual(c.execute('SELECT COUNT(*) FROM pass_orders WHERE remaining<0 OR remaining>quantity').fetchone()[0],0)

            # A message goes with the adjustment, or neither is saved.
            told=dict(action='adjust',owner='member',duration=50,delta='-0.5',message='0.5회 정리했어요')
            messages='/api/studio/direct-messages?owner=member'
            before=len(teacher.get(messages).json['messages'])
            self.assertEqual(self.post(teacher,'/api/studio/action',told).status_code,400)
            self.assertEqual(len(teacher.get(messages).json['messages']),before)
            self.assertEqual(self.post(teacher,'/api/studio/action',dict(told,delta='0.5')).status_code,200)
            sent=teacher.get(messages).json['messages'][-1]
            self.assertEqual((sent['text'],sent['sender'],sent['passes']),('0.5회 정리했어요','teacher',dict(duration=50,delta=0.5,before=0,after=0.5)))
            self.assertEqual((self.post(teacher,'/api/studio/action',told).status_code,left()),(200,0))

            # A half left on a 50-minute pass books one 25-minute lesson and comes back as the same half.
            self.assertEqual((adjust('0.5'),left()),(200,0.5))
            import studio_operations
            with s.db() as c: before=studio_operations.financial_integrity(c)['invalid_booking_allocation']
            half=dict(booking,duration=25,start=teacher.get(slots+'25').json['slots'][-1])
            self.assertEqual(self.post(teacher,'/api/studio/action',dict(half,without_pass=True)).status_code,400)
            self.assertEqual(self.post(teacher,'/api/studio/action',half).status_code,200)
            self.assertEqual(left(),0)
            with s.db() as c:
                lesson=c.execute("SELECT id,pass_allocations FROM bookings WHERE student_id='member' AND duration=25").fetchone()
                self.assertEqual(json.loads(lesson['pass_allocations'])[0][1],0.5)
                health=studio_operations.financial_integrity(c)
                self.assertEqual((health['invalid_pass_units'],health['invalid_booking_allocation']),(0,before))
            cancelled=self.post(teacher,'/api/admin/booking-change',dict(id=lesson['id'],action='cancel'))
            self.assertEqual((cancelled.status_code,left()),(200,0.5))

    def test_signup_code_link_purchase_and_booking_flow(self):
        import re
        from datetime import timedelta
        s=self.studio
        isolated=str(Path(self.temp.name)/'signup-flow.sqlite3')
        s.init_schema(isolated)
        with patch.multiple('studio_settings',DB=isolated,MAIL_READY=True,CORE_LAUNCH=True,
                            SIGNUP_PHONE_VERIFICATION_REQUIRED=False,PUBLIC=True,STAGING=False,REVIEW_MODE=False,
                            BANK_ENABLED=True,BANK_ACCOUNT={'bank':'Test Bank','account':'000-000','holder':'Test'}), patch('studio_account_mail.deliver_email', return_value=True) as mail, patch('studio_settings.ATTEMPTS', s.defaultdict(s.deque)), patch.dict(os.environ,{'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}):
            self.assertEqual(self.bank_relay().status_code,200)
            client=s.app.test_client()
            teacher=self.teacher()
            email='flow@example.invalid'
            reg={'name':'Flow test','email':email,'phone':'01000000001','password':'Local-regression7!','birth_date':'1990-01-01','english_first_name':'Karen','english_last_name':'Park','consent':'on','policy_version':s.POLICY_VERSION}
            self.assertEqual(self.post(client,'/api/student/register',reg).status_code,403)
            sent=self.post(client,'/api/student/signup-email',{'email':email})
            self.assertEqual(sent.status_code,200,sent.get_data(as_text=True))
            message=mail.call_args.args[0].get_content()
            code=re.search(r'이메일 인증번호: ([0-9]{6})',message).group(1)
            token=re.search(r'#signup=([A-Za-z0-9_-]+)',message).group(1)
            wrong='000000' if code!='000000' else '111111'
            for _ in range(5):
                self.assertEqual(self.post(client,'/api/student/signup-verify',{'email':email,'code':wrong}).status_code,400)
            self.assertEqual(self.post(client,'/api/student/signup-verify',{'email':email,'code':code}).status_code,429)
            linked=self.post(client,'/api/student/signup-verify',{'token':token})
            self.assertEqual(linked.status_code,200,linked.get_data(as_text=True))
            self.assertEqual(client.get('/api/student/signup-status').json['email'],email)
            with client.session_transaction() as sess:
                proof=sess['signup_proof']
            with s.db() as c:
                expires=c.execute('SELECT expires FROM signup_tokens WHERE digest=?',(s.signup_digest(proof),)).fetchone()[0]
            replay=self.post(client,'/api/student/signup-verify',{'token':token})
            self.assertEqual(replay.status_code,200)
            self.assertEqual(replay.json['email'],email)
            with client.session_transaction() as sess:
                self.assertEqual(sess['signup_proof'],proof)
            with s.db() as c:
                self.assertEqual(c.execute('SELECT expires FROM signup_tokens WHERE digest=?',(s.signup_digest(proof),)).fetchone()[0],expires)
            stranger=s.app.test_client()
            self.assertEqual(self.post(stranger,'/api/student/signup-verify',{'token':token}).status_code,400)
            self.assertFalse(stranger.get('/api/student/signup-status').json['verified'])
            weak=self.post(client,'/api/student/register',dict(reg,password='Password123!'))
            self.assertEqual(weak.status_code,400)
            self.assertIn('비밀번호',weak.get_data(as_text=True) if '비밀번호' in weak.get_data(as_text=True) else str(weak.json))
            created=self.post(client,'/api/student/register',reg)
            self.assertEqual(created.status_code,200,created.get_data(as_text=True))
            self.assertEqual(self.post(client,'/api/student/signup-email',{'email':email}).status_code,409)
            self.assertEqual(mail.call_count,1)
            order=self.post(client,'/api/passes/purchase',{'duration':25,'quantity':4,'method':'bank','order_before_transfer':True,'depositor':'Flow test','policy_version':s.POLICY_VERSION,'accept':True})
            self.assertEqual(order.status_code,200,order.get_data(as_text=True))
            self.assertEqual(order.json['status'],'bank_pending')
            ident=order.json['id']
            confirm={'id':ident,'action':'confirm','amount':100000,'reference':'flow-test-reference','verified':True}
            self.assertEqual(self.post(teacher,'/api/admin/bank-transfer',confirm).status_code,400)
            deposit=self.bank_deposit(ident,'Flow test',100000)
            self.assertEqual(self.bank_relay([deposit]).json['issued'],1)
            self.assertEqual(self.bank_relay([deposit]).json['issued'],0)
            day=(s.now().date()+timedelta(days=2)).isoformat()
            slots=client.get('/api/slots?date='+day+'&duration=25').json['slots']
            self.assertTrue(slots)
            payload={'date':day,'duration':25,'start':slots[0],'focus':'Conversation','lesson_mode':'in_person'}
            booked=self.post(client,'/api/book',payload)
            self.assertEqual(booked.status_code,200,booked.get_data(as_text=True))
            self.assertEqual(booked.json['status'],'paid')
            self.assertEqual(self.post(client,'/api/book',payload).status_code,409)
            with s.db() as c:
                self.assertEqual(c.execute('SELECT remaining FROM pass_orders WHERE id=?',(ident,)).fetchone()[0],3)
            # A separate challenge also verifies that the code path succeeds and consumes the link.
            other=s.app.test_client()
            email2='code@example.invalid'
            self.assertEqual(self.post(other,'/api/student/signup-email',{'email':email2}).status_code,200)
            message=mail.call_args.args[0].get_content()
            code=re.search(r'이메일 인증번호: ([0-9]{6})',message).group(1)
            token=re.search(r'#signup=([A-Za-z0-9_-]+)',message).group(1)
            result=self.post(other,'/api/student/signup-verify',{'email':email2,'code':code})
            self.assertEqual(result.status_code,200,result.get_data(as_text=True))
            self.assertEqual(other.get('/api/student/signup-status').json['email'],email2)
            self.assertEqual(self.post(other,'/api/student/signup-verify',{'token':token}).status_code,400)

    def test_material_pagination_and_detail_isolation(self):
        import base64
        s=self.studio
        isolated=str(Path(self.temp.name)/'material-paging.sqlite3')
        s.init_schema(isolated)
        s.init_workspace(isolated)
        with patch('studio_settings.DB', isolated):
            with s.db() as c:
                for owner in ('student_a','student_b'):
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',(owner,owner,owner+'@example.invalid','','unused',time.time(),1,s.POLICY_VERSION))
                for i in range(12):
                    s.studio_save(c,'lesson_material','student_a',{'title':'Paged lesson '+str(i),'text':'Search content','rich':'<b>Full text</b>','attachment':{'name':'example.txt','data':base64.b64encode(b'test attachment').decode()}},'paged-'+str(i))
                s.studio_save(c,'lesson_material','student_b',{'title':'Private'},'other-material')
            member=self.member()
            r=member.get('/api/studio/materials')
            self.assertEqual(r.status_code,200)
            self.assertEqual((r.json['total'],r.json['pages'],len(r.json['items'])),(12,2,10))
            self.assertTrue(all('data' not in x['attachment'] and 'rich' not in x for x in r.json['items']))
            self.assertEqual(len(member.get('/api/studio/materials?page=2').json['items']),2)
            self.assertEqual(member.get('/api/studio/materials?q=Search+content').json['total'],12)
            self.assertEqual(member.get('/api/studio/materials?target=paged-0').json['page'],2)
            detail=member.get('/api/studio/materials?id=paged-0')
            self.assertEqual(detail.json['item']['attachment']['data'],base64.b64encode(b'test attachment').decode())
            self.assertEqual(member.get('/api/studio/materials?id=other-material').status_code,404)
            self.assertEqual(self.teacher().get('/api/studio/materials?owner=student_b&id=paged-0').status_code,404)
            self.assertEqual(self.teacher().get('/api/studio/materials?owner=student_a&id=paged-0').status_code,200)

    def test_storage_summary_is_admin_only_and_has_no_records(self):
        from collections import namedtuple
        usage = namedtuple('usage', 'total used free')
        path = '/api/admin/storage'
        with patch.object(self.studio.shutil, 'disk_usage', return_value=usage(1000, 860, 140)), \
                patch.dict(os.environ, {'RENDER_SERVICE_ID': 'srv-abcdefghij12'}):
            self.assertEqual(self.member().get(path).status_code, 403)
            result = self.teacher().get(path)
        self.assertEqual(result.headers['Cache-Control'], 'no-store')
        self.assertEqual(set(result.json), {'total_bytes', 'free_bytes', 'used_percent', 'warning',
                                            'database_bytes', 'backup_bytes', 'manage_url'})
        self.assertEqual((result.json['free_bytes'], result.json['warning']), (140, 'high'))
        self.assertTrue(result.json['manage_url'].endswith('/web/srv-abcdefghij12'))
        with patch.dict(os.environ, {'RENDER_SERVICE_ID': '"><script>'}):
            self.assertIsNone(self.teacher().get(path).json['manage_url'])

    def test_disk_warning_admin_only(self):
        from collections import namedtuple
        usage=namedtuple('Usage','total used free')
        # Count unavailable reserved blocks and apply the raw 80/90% thresholds.
        for free,expected in [(21,'watch'),(20,'high'),(11,'high'),(10,'critical')]:
            with self.subTest(free=free), patch.object(self.studio.shutil,'disk_usage',return_value=usage(100,69,free)):
                self.assertEqual(self.member().get('/api/admin/system-status').status_code,403)
                result=self.teacher().get('/api/admin/system-status')
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.json['disk']['warning'],expected)
                self.assertEqual(result.json['disk']['used_percent'],100-free)

    def test_retired_routes_not_registered(self):
        routes={r.rule for r in self.studio.app.url_map.iter_rules()}
        self.assertFalse(any(r.startswith('/api/admin/content-studio/') for r in routes))
        self.assertNotIn('/studio-advanced-editor',routes)
        self.assertIn('/api/studio/board-video/<ident>',routes)
        self.assertIn('/api/studio/content-video/<ident>',routes)
        self.assertIn('/api/admin/post-social/publish',routes)

    def test_registration_snapshot_failure_preserves_verified_email_and_allows_retry(self):
        import re
        s=self.studio
        isolated=str(Path(self.temp.name)/'signup-rollback.sqlite3')
        s.init_schema(isolated)
        email='signup-rollback@example.invalid'
        reg={'name':'Rollback test','email':email,'phone':'01000000003','password':'Local-regression7!','birth_date':'1990-01-01','english_first_name':'Karen','english_last_name':'Park','consent':'on','policy_version':s.POLICY_VERSION}
        with patch.multiple('studio_settings',DB=isolated,MAIL_READY=True,PUBLIC=True,STAGING=False,REVIEW_MODE=False,SIGNUP_PHONE_VERIFICATION_REQUIRED=False), patch('studio_account_mail.deliver_email', return_value=True) as mail, patch('studio_request_context.throttled', return_value=False):
            client=s.app.test_client()
            self.assertEqual(self.post(client,'/api/student/signup-email',{'email':email}).status_code,200)
            code=re.search(r'이메일 인증번호: ([0-9]{6})',mail.call_args.args[0].get_content()).group(1)
            self.assertEqual(self.post(client,'/api/student/signup-verify',{'email':email,'code':code}).status_code,200)
            with patch('studio_request_context.student', return_value=None):
                self.assertEqual(self.post(client,'/api/student/register',reg).status_code,503)
            with s.db() as c:
                self.assertIsNone(c.execute('SELECT id FROM students WHERE email=?',(email,)).fetchone())
            self.assertEqual(client.get('/api/student/signup-status').json['email'],email)
            self.assertEqual(self.post(client,'/api/student/register',reg).status_code,200)
            self.assertFalse(client.get('/api/student/signup-status').json['verified'])

    def test_new_signup_email_replaces_verified_address(self):
        import re
        s=self.studio
        isolated=str(Path(self.temp.name)/'signup-email-change.sqlite3')
        s.init_schema(isolated)
        with patch.multiple('studio_settings',DB=isolated,MAIL_READY=True,PUBLIC=True,STAGING=False,REVIEW_MODE=False,SIGNUP_PHONE_VERIFICATION_REQUIRED=False), patch('studio_account_mail.deliver_email', return_value=True) as mail, patch('studio_settings.ATTEMPTS', s.defaultdict(s.deque)):
            client=s.app.test_client()
            first='old-address@example.invalid'
            second='new-address@example.invalid'
            self.assertEqual(self.post(client,'/api/student/signup-email',{'email':first}).status_code,200)
            code=re.search(r'이메일 인증번호: ([0-9]{6})',mail.call_args.args[0].get_content()).group(1)
            self.assertEqual(self.post(client,'/api/student/signup-verify',{'email':first,'code':code}).status_code,200)
            self.assertEqual(client.get('/api/student/signup-status').json['email'],first)
            self.assertEqual(self.post(client,'/api/student/signup-email',{'email':second}).status_code,200)
            self.assertFalse(client.get('/api/student/signup-status').json['verified'])
            reg={'name':'Email test','email':first,'phone':'01000000002','password':'Local-regression7!','birth_date':'1990-01-01','english_first_name':'Karen','english_last_name':'Park','consent':'on','policy_version':s.POLICY_VERSION}
            self.assertEqual(self.post(client,'/api/student/register',reg).status_code,403)
            code=re.search(r'이메일 인증번호: ([0-9]{6})',mail.call_args.args[0].get_content()).group(1)
            self.assertEqual(mail.call_args.args[0]['To'],second)
            self.assertEqual(self.post(client,'/api/student/signup-verify',{'email':second,'code':code}).status_code,200)
            self.assertEqual(client.get('/api/student/signup-status').json['email'],second)
            self.assertEqual(self.post(client,'/api/student/register',reg).status_code,403)

    def delivered_core(self, client, html):
        import re
        match = re.search(r'<script id="studioCore" src="(/studio-assets/core-[a-f0-9]{64}\.js)"', html)
        self.assertIsNotNone(match)
        response = client.get(match.group(1))
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def test_sms_registration_evidence_rejects_conflicts_and_redacts_diagnostics(self):
        from studio_sms_evidence import registration_evidence
        accepted = {'statusCode':'2000','messageId':'fixture'}
        group = {'groupId':'fixture','count':{'total':1,'registeredSuccess':1,'registeredFailed':0}}
        for message_list in ([accepted], {'fixture':accepted}):
            ok, diagnostics = registration_evidence({'messageList':message_list,'failedMessageList':[]})
            self.assertTrue(ok)
            self.assertEqual(diagnostics[1],'2000')
        self.assertTrue(registration_evidence({'groupInfo':group,'failedMessageList':{}})[0])
        for payload in (
            {'messageList':[accepted], 'failedMessageList':[{'statusCode':'9999'}]},
            {'messageList':[accepted,accepted], 'groupInfo':group,'failedMessageList':[]},
            {'messageList':[dict(accepted,messageId='')], 'failedMessageList':[]},
            {'groupInfo':group},
            {'groupInfo':dict(group,count=dict(group['count'],sentFailed=1)), 'failedMessageList':[]},
            {'messageList':{'fixture':{'statusCode':'private-value','messageId':'private-id'}},
             'failedMessageList':[],'groupInfo':{'count':{'registeredFailed':'private-value'}}},
            {'groupInfo':'invalid','messageList':True,'failedMessageList':None}):
            ok, diagnostics = registration_evidence(payload)
            self.assertFalse(ok)
            self.assertNotIn('private-',repr(diagnostics))

    def test_versioned_scripts_follow_role_and_exclude_session_data(self):
        import gzip
        import hashlib
        import re
        guest = self.studio.app.test_client()
        member, teacher = self.member(), self.teacher()
        with teacher.session_transaction() as sess:
            sess.permanent = True
        for client, groups in [(guest, ['home']), (member, ['core']), (teacher, ['core','accounting'])]:
            page = client.get('/')
            self.assertEqual(page.headers['Cache-Control'], 'no-store')
            named = re.findall(r' src="(/studio-assets/(\w+)-([a-f0-9]+)\.js)"', page.get_data(as_text=True))
            # The page's own larger script blocks are cached files too, in their old places.
            own = [script for script in named if script[1].startswith('page')]
            self.assertEqual(bool(own), client is not guest)
            self.assertLess(len(page.data), 60_000 if client is guest else 260_000)
            scripts = [script for script in named if script not in own]
            self.assertEqual([group for _,group,_ in scripts], groups)
            links = re.findall(r'<link rel="preload" as="script" href="([^"]+)">', page.get_data(as_text=True))
            self.assertEqual(links, [url for url,_,_ in scripts])
            # The Reader and journal code is fetched early at low priority and runs after the first page.
            later = re.findall(r'<link rel="preload" as="script" fetchpriority="low" href="(/studio-assets/(study)-([a-f0-9]+)\.js)">', page.get_data(as_text=True))
            self.assertEqual(len(later), 0 if client is guest else 1)
            for url, _, digest in scripts + own + later:
                asset = client.get(url, headers={'Accept-Encoding':'gzip'})
                self.assertNotIn('Set-Cookie', asset.headers)
                self.assertIn('immutable', asset.headers['Cache-Control'])
                self.assertEqual(hashlib.sha256(gzip.decompress(asset.data)).hexdigest(), digest)
                self.assertEqual(asset.data, guest.get(url, headers={'Accept-Encoding':'gzip'}).data)
        # Speaking data and event handlers are private-screen work, never startup work.
        for client in (guest, member, teacher):
            html=client.get('/?page=home').get_data(as_text=True)
            speaking=re.search(r'data-speaking="(/studio-assets/speaking-([a-f0-9]{64})\.js)"',html)
            self.assertIsNotNone(speaking)
            self.assertNotIn('const StudioSpeakingExam',self.delivered_core(client,html))
            self.assertNotIn('window.studioSpeakingSimulation=Object.freeze',self.delivered_core(client,html))
            asset=client.get(speaking[1],headers={'Accept-Encoding':'gzip'})
            self.assertEqual(hashlib.sha256(gzip.decompress(asset.data)).hexdigest(),speaking[2])
            self.assertIn(b'const StudioSpeakingExam',gzip.decompress(asset.data))
            self.assertIn(b'window.studioSpeakingSimulation=Object.freeze',gzip.decompress(asset.data))
            self.assertIn('immutable',asset.headers['Cache-Control'])
            self.assertNotIn('Set-Cookie',asset.headers)
            self.assertNotIn('href="'+speaking[1]+'"',html)
        self.assertEqual(guest.get('/studio-assets/core-invalid.js').status_code, 404)
        self.assertIn('no-store', teacher.get('/api/student/me').headers['Cache-Control'])

    def test_member_styles_are_one_public_versioned_file(self):
        import gzip, hashlib, re
        guest = self.studio.app.test_client()
        for client in (guest, self.member(), self.teacher()):
            page = client.get('/?page=home')
            html = page.get_data(as_text=True)
            self.assertEqual(page.headers['Cache-Control'], 'no-store')
            self.assertNotIn('<style', html.split('</head>', 1)[0])
            url, digest = re.search(r'href="(/studio-assets/styles-([a-f0-9]{64})\.css)"', html).groups()
            asset = client.get(url, headers={'Accept-Encoding':'gzip'})
            self.assertEqual((asset.status_code, asset.mimetype), (200, 'text/css'))
            self.assertIn('immutable', asset.headers['Cache-Control'])
            self.assertNotIn('Set-Cookie', asset.headers)
            self.assertEqual(hashlib.sha256(gzip.decompress(asset.data)).hexdigest(), digest)
        for name in ('styles-'+'0'*64+'.css', 'styles-'+digest+'.js'):
            self.assertEqual(guest.get('/studio-assets/'+name).status_code, 404)

    def test_static_media_is_cached_and_unversioned_code_revalidates(self):
        guest = self.studio.app.test_client()
        for path, policy in (('garden/leaves.webp', 'public, max-age=86400'),
                             ('garden/leaves.webp?v=4', 'public, max-age=2592000'),
                             ('journal/rain.mp3', 'public, max-age=86400'),
                             ('studio-select-menu.js', 'no-cache'), ('index.html', 'no-store'),
                             ('missing.webp', 'no-store')):
            with self.subTest(path=path):
                response = guest.get('/static/'+path)
                self.assertEqual(response.headers['Cache-Control'], policy)
                response.close()
        first = guest.get('/static/studio-select-menu.js')
        again = guest.get('/static/studio-select-menu.js', headers={'If-None-Match': first.headers['ETag']})
        self.assertEqual((again.status_code, again.headers['Cache-Control']), (304, 'no-cache'))
        first.close()

    def test_note_files_load_on_demand_for_their_owner_only(self):
        s, note = self.studio, 'deferred-file-note'
        attachment = {'name': 'handout.pdf', 'data': 'UHJpdmF0ZQ=='}
        with s.db() as c:
            s.studio_save(c, 'note', 'student_a', {'title': 'File', 'text': 'body', 'attachment': attachment}, note)
            s.studio_save(c, 'teacher_lesson_note', 'student_a', {'text': 'private', 'attachment': attachment}, note+'-private')
        try:
            member, other, teacher = self.member(), self.member('student_b'), self.teacher()
            deferred = {'X-Studio-Attachments': 'deferred'}
            row = lambda r: next(x for x in r.json['items'] if x['id'] == note)
            for client in (member, teacher):
                self.assertEqual(row(client.get('/api/studio/workspace'))['attachment'], attachment)
                self.assertEqual(row(client.get('/api/studio/workspace', headers=deferred))['attachment'],
                                 {'name': 'handout.pdf', 'note_id': note})
                loaded = client.get('/api/studio/note-attachment?id='+note)
                self.assertEqual(loaded.json, {'attachment': attachment})
                self.assertIn('no-store', loaded.headers['Cache-Control'])
            self.assertEqual(other.get('/api/studio/note-attachment?id='+note).status_code, 404)
            self.assertEqual(member.get('/api/studio/note-attachment?id='+note+'-private').status_code, 404)
            self.assertEqual(teacher.get('/api/studio/note-attachment?id=student_a-note').status_code, 404)
            self.assertEqual(s.app.test_client().get('/api/studio/note-attachment?id='+note).status_code, 401)
        finally:
            with s.db() as c:
                c.execute('DELETE FROM studio_items WHERE id IN (?,?)', (note, note+'-private'))

    def test_saved_lesson_files_open_in_the_reader_without_a_second_upload(self):
        s = self.studio
        text = 'Synthetic lesson text.'
        attachment = {'name': 'handout.txt', 'data': base64.b64encode(text.encode()).decode()}
        refs = {'material_id': 'ref-material', 'note_id': 'ref-note', 'library_id': 'ref-template'}
        with s.db() as c:
            s.studio_save(c, 'lesson_material', 'student_a', {'title': 'M', 'attachment': attachment}, 'ref-material')
            s.studio_save(c, 'note', 'student_a', {'title': 'N', 'text': 'x', 'attachment': attachment}, 'ref-note')
            s.studio_save(c, 'teacher_material_template', 'teacher_material_library', {'title': 'T', 'attachment': attachment}, 'ref-template')
        try:
            member, other, teacher, guest = self.member(), self.member('student_b'), self.teacher(), s.app.test_client()
            throttled = patch('studio_request_context.throttled', return_value=False)
            throttled.start(); self.addCleanup(throttled.stop)
            deferred = {'X-Studio-Attachments': 'deferred'}
            detail = '/api/studio/materials?id=ref-material'
            # Older pages keep the full response; current ones get a name and a reference.
            self.assertEqual(member.get(detail).json['item']['attachment'], attachment)
            self.assertEqual(member.get(detail, headers=deferred).json['item']['attachment'],
                             {'name': 'handout.txt', 'material_id': 'ref-material'})
            self.assertEqual(teacher.get('/api/admin/material-library?id=ref-template', headers=deferred).json['item']['attachment'],
                             {'name': 'handout.txt', 'library_id': 'ref-template'})
            for client, base, allowed in ((member, 'student', ('material_id', 'note_id')), (teacher, 'admin', tuple(refs)), (other, 'student', ())):
                for field, ident in refs.items():
                    with self.subTest(base=base, field=field, allowed=field in allowed):
                        loaded = client.get('/api/studio/attachment', query_string={field: ident})
                        opened = self.post(client, f'/api/{base}/reader/document', dict(source={field: ident}, save=True))
                        if field in allowed:
                            self.assertEqual(loaded.json, {'attachment': attachment})
                            self.assertIn('no-store', loaded.headers['Cache-Control'])
                            self.assertEqual(opened.status_code, 200, opened.json)
                            self.assertEqual((opened.json['pages'][0]['text'], bool(opened.json['id'])), (text, True))
                        else:
                            self.assertEqual((loaded.status_code, opened.status_code), (404, 404))
            self.assertEqual(guest.get('/api/studio/attachment?material_id=ref-material').status_code, 403)
            self.assertEqual(self.post(guest, '/api/student/reader/document', dict(source={'material_id': 'ref-material'})).status_code, 403)
            for source in (None, 'ref-material', {}, {'kind': 'note'}, {'material_id': 3}, dict(refs)):
                self.assertEqual(self.post(member, '/api/student/reader/document', dict(source=source)).status_code, 400, source)
        finally:
            with s.db() as c:
                c.execute('DELETE FROM studio_items WHERE id IN (?,?,?)', tuple(refs.values()))
                c.execute("DELETE FROM reader_library WHERE filename='handout.txt'")

    def test_public_post_references_use_the_same_reader_visibility_rules(self):
        s = self.studio
        attachment = {'name': 'public-post-reference.txt', 'data': base64.b64encode(b'Synthetic public post.').decode()}
        ids = ('reader-public-post', 'reader-private-post')
        with s.db() as c:
            for ident, published in zip(ids, (True, False)):
                s.studio_save(c, 'daily_marketing', 'public_marketing',
                              {'title': 'Synthetic', 'published': published, 'attachment': attachment}, ident)
        try:
            member, teacher, guest = self.member(), self.teacher(), s.app.test_client()
            for client, role, ident, allowed in ((member, 'student', ids[0], True), (member, 'student', ids[1], False),
                                                  (teacher, 'admin', ids[1], True)):
                with self.subTest(role=role, ident=ident):
                    opened = self.post(client, f'/api/{role}/reader/document', dict(source={'daily_id': ident}, save=True))
                    self.assertEqual(opened.status_code, 200 if allowed else 404, opened.json)
            self.assertEqual(self.post(guest, '/api/student/reader/document', dict(source={'daily_id': ids[0]})).status_code, 403)
        finally:
            with s.db() as c:
                c.execute('DELETE FROM studio_items WHERE id IN (?,?)', ids)
                c.execute("DELETE FROM reader_library WHERE filename='public-post-reference.txt'")

    def test_a_document_opens_with_its_first_page_but_never_waits_for_recognition(self):
        import studio_reader_layouts as layouts
        s = self.studio
        rows = {'open-a': ('embedded', 1, 't'), 'open-ocr': ('ocr', 0, 't'), 'open-long': ('embedded', 1, 'x'*6001)}
        with s.db() as c:
            for ident, (source, position, text) in rows.items():
                c.execute("""INSERT INTO reader_library(id,owner,name,filename,digest,raw,pages,created,accessed,position_page)
                    VALUES(?,'student_a','d','d.pdf',?,X'00',?,1,1,?)""",
                    (ident.ljust(32, '0'), ident, json.dumps([dict(page=n, text=text, source=source) for n in (1, 2)]), position))
        try:
            member = self.member()
            opened = lambda ident, **more: self.post(member, '/api/reader/library',
                dict(action='open', id=ident.ljust(32, '0'), metadata_only=True, **more)).json
            drawn = lambda raw, page, ocr: dict(image='', words=[], page=page, source='embedded')
            with patch('studio_reader_layouts.pdf_page_layout', side_effect=drawn) as draw:
                self.assertNotIn('layout', opened('open-a'))
                self.assertEqual(opened('open-a', layout_page=0)['layout']['page'], 2)
                self.assertEqual(opened('open-a', layout_page=1)['layout']['page'], 1)
                self.assertEqual(draw.call_count, 2)
                for ident, page in (('open-ocr', 0), ('open-long', 0), ('open-a', 9), ('open-a', 'x'), ('open-a', True)):
                    result = opened(ident, layout_page=page)
                    self.assertIsNone(result['layout'], (ident, page))
                    self.assertEqual(len(result['pages']), 2)
                self.assertEqual(draw.call_count, 2)
            with patch('studio_reader_layouts.pdf_page_layout', side_effect=RuntimeError('busy')), patch.object(layouts.layouts, 'get', return_value=None):
                self.assertIsNone(opened('open-a', layout_page=0)['layout'])
        finally:
            with s.db() as c:
                c.execute("DELETE FROM reader_library WHERE digest LIKE 'open-%'")

    def test_drawn_pages_are_reused_only_after_an_access_check(self):
        from studio_reader_layouts import ReaderLayoutCache
        s, cache = self.studio, ReaderLayoutCache(limit=2500)
        drawn = lambda raw, page, ocr: dict(image='x'*1000, words=[], page=page, source='embedded')
        with s.db() as c:
            for ident, owner in (('drawn-a', 'student_a'), ('drawn-b', 'student_b')):
                c.execute("""INSERT INTO reader_library(id,owner,name,filename,digest,raw,pages,created,accessed)
                    VALUES(?,?,'d','d.pdf','same-file',X'00',?,1,1)""",
                    (ident, owner, json.dumps([dict(page=n, text='t', source='embedded') for n in (1, 2, 3)])))
        try:
            with patch('studio_reader_layouts.pdf_page_layout', side_effect=drawn) as draw:
                read = lambda owner, ident, page: cache.layout(s.db, owner, ident, page, 1)['page']
                self.assertEqual([read('student_a', 'drawn-a', 1), read('student_a', 'drawn-a', 1), read('student_b', 'drawn-b', 1)], [1, 1, 1])
                self.assertEqual(draw.call_count, 1)
                with self.assertRaises(LookupError):
                    read('student_b', 'drawn-a', 1)
                read('student_a', 'drawn-a', 2); read('student_a', 'drawn-a', 3)  # Pushes page 1 out.
                self.assertLessEqual(cache.size, 2500)
                read('student_a', 'drawn-a', 1)
                self.assertEqual(draw.call_count, 4)
            with patch('studio_reader_layouts.pdf_page_layout', return_value=dict(image='', words=[], source='ocr_unavailable')) as busy:
                empty = ReaderLayoutCache()
                for _ in range(2):
                    empty.layout(s.db, 'student_a', 'drawn-a', 1, 1)
                self.assertEqual(busy.call_count, 2)
        finally:
            with s.db() as c:
                c.execute("DELETE FROM reader_library WHERE digest='same-file'")

    def test_badge_and_material_notices_never_parse_attachments(self):
        with self.studio.db() as c:
            for sql in ("SELECT 1 FROM bookings b WHERE EXISTS (SELECT 1 FROM studio_items n WHERE n.kind='note' "
                        "AND n.owner=b.student_id AND CASE WHEN json_valid(n.payload) THEN json_extract(n.payload,'$.booking') END=+b.id)",
                        "SELECT id,created,CASE WHEN json_valid(payload) THEN json_extract(payload,'$.title') END AS title FROM studio_items "
                        "WHERE kind='lesson_material' AND owner='student_a' ORDER BY created DESC LIMIT 100"):
                plan = ' '.join(row['detail'] for row in c.execute('EXPLAIN QUERY PLAN '+sql))
                self.assertRegex(plan, r'studio_items_(note_booking|material_title)')

    def test_public_home_assets_are_small_cached_and_role_safe(self):
        import gzip, hashlib, re
        from studio_public_home import home_css
        guest = self.studio.app.test_client()
        html = guest.get('/').get_data(as_text=True)
        self.assertLess(len(html.encode()), 60_000)
        wide = '(width > 1100px), (width > 780px) and (height > 540px)'
        self.assertIn(f'media="{wide}" srcset="/static/home-banner-1900x140.webp"', html)
        self.assertIn(f'media="{wide}" href="/static/home-banner-1900x140.webp"', html)
        self.assertIn('media="(max-width:780px), (max-width:1100px) and (max-height:540px)" href="/blissful-footer-wordmark.webp"', html)
        self.assertIn('id="homeCalendar"', html)
        self.assertIn('id="guestTrialOpen"', html)
        for unused in ('id="teacherReaderPage"', 'id="myLessons"', 'id="accountingPage"', 'id="studentJournalPage"', 'id="studioCore"'):
            self.assertNotIn(unused, html)
        self.assertNotIn('Nanum+Gothic', html)
        for ext, budget in [('css', 80_000), ('js', 10_000)]:
            match = re.search(r'/studio-assets/home-([a-f0-9]{64})\.'+ext, html)
            self.assertIsNotNone(match)
            asset = guest.get(match[0], headers={'Accept-Encoding':'gzip'})
            self.assertEqual(asset.status_code, 200)
            self.assertIn('immutable',asset.headers['Cache-Control'])
            self.assertNotIn('Set-Cookie',asset.headers)
            self.assertLess(len(asset.data),budget)
            self.assertEqual(hashlib.sha256(gzip.decompress(asset.data)).hexdigest(),match[1])
            self.assertEqual(guest.get('/studio-assets/home-'+('0'*64)+'.'+ext).status_code,404)
        for path in ('/static/home-banner-1900x140.webp','/static/top-banner-1024.webp','/static/top-banner-1536.webp','/blissful-footer-wordmark.webp'):
            asset=guest.get(path)
            self.assertEqual(asset.status_code,200)
            self.assertEqual(asset.mimetype,'image/webp')
            self.assertIn('public',asset.headers['Cache-Control'])
        # Keep optional/negated selectors and responsive cascade; remove only
        # mandatory IDs that cannot exist on the public home.
        css=home_css('#private{color:red} #home,#private{color:blue} @media(max-width:500px){body:not(#private) #home{color:green}#private{display:none}}',{'home'})
        self.assertNotIn('color:red',css)
        self.assertNotIn('display:none',css)
        self.assertIn('#home{color:blue}',css)
        self.assertIn('body:not(#private) #home{color:green}',css)
        self.assertIn('id="studioCore"',guest.get('/?page=home').get_data(as_text=True))
        native=guest.get('/',headers={'User-Agent':'BlissfulStudioApp/1.0'})
        self.assertIn('id="studioCore"',native.get_data(as_text=True))
        self.assertIn('User-Agent',native.headers['Vary'])
        compact=home_css('.missing{color:red}.present,.missing{color:blue}body:not(.missing) .present{color:green}',set(),{'present'})
        self.assertNotIn('color:red',compact)
        self.assertIn('.present{color:blue}',compact)
        self.assertIn('body:not(.missing) .present{color:green}',compact)


    def test_direct_signup_initial_page(self):
        client=self.studio.app.test_client()
        page=client.get('/?page=signup')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.headers.get('Cache-Control'),'no-store')
        html=page.get_data(as_text=True)
        self.assertIn('<section id="authPage">',html)
        self.assertIn('<section class="hidden" id="account">',html)
        self.assertIn('<h1 id="authHeading">회원가입</h1>',html)
        self.assertIn('id="authStartupStatus" role="status"',html)
        html += self.delivered_core(client, html)
        self.assertIn("if(signupIntent){if(new URLSearchParams(location.hash.slice(1)).has('signup'))await handleAccountLink()",html)
        # Signup exits startup after optional UI initialization, before normal routing.
        self.assertIn("if(signupIntent){initializeOptionalStudioUi();return;}const initialQuery=",html)
        self.assertLess(html.index("if(signupIntent){initializeOptionalStudioUi();return;}const initialQuery="),html.index("if(!restorePolicyCart())restoreStoredCart()"))
        self.assertIn("document.addEventListener('DOMContentLoaded',()=>startStudioWithEntry()",html)
        home=client.get('/').get_data(as_text=True)
        self.assertIn('<section id="account">',home)
        login=client.get('/?page=login').get_data(as_text=True)
        self.assertIn('<section id="authPage">',login)
        self.assertIn('<h1 id="authHeading">로그인</h1>',login)

    def test_legacy_banner_urls_reuse_canonical_asset(self):
        client=self.studio.app.test_client()
        responses=[client.get('/static/'+name) for name in ('banner-wide.webp','banner-crop.webp','studio-banner.webp')]
        try:
            self.assertTrue(all(r.status_code==200 for r in responses))
            self.assertTrue(all(r.mimetype=='image/webp' for r in responses))
            self.assertEqual(responses[0].data,responses[1].data)
            self.assertEqual(responses[0].data,responses[2].data)
        finally:
            for response in responses: response.close()

    def test_home_calendar_server_current_month(self):
        from datetime import datetime
        s=self.studio
        with patch('studio_request_context.now', return_value=datetime(2026,12,14,23,55,tzinfo=s.KST)):
            html=s.app.test_client().get('/').get_data(as_text=True)
        self.assertIn('<b id="homeMonth">2026년 12월</b>',html)
        grid=html.split('id="homeCalendar">',1)[1].split('</div>',1)[0]
        self.assertEqual(grid.count('<button type="button"'),31)
        self.assertIn('class="day today active" disabled aria-label="2026-12-14"',grid)
        self.assertIn('class="day studio-public-holiday" disabled aria-label="2026-12-25"',grid)
        with patch('studio_request_context.now', return_value=datetime(2027,1,1,0,1,tzinfo=s.KST)):
            html=s.app.test_client().get('/').get_data(as_text=True)
        self.assertIn('<b id="homeMonth">2027년 1월</b>',html)

    def test_home_reviews_are_published_escaped_and_hidden_when_empty(self):
        s=self.studio
        client=s.app.test_client()
        rows=[dict(rating=5,text='<b>좋아요</b>',anonymous=False,gift_notice='이벤트 참여 후기'),
              dict(rating=5,text='익명',anonymous=True,gift_notice='')]
        with patch('studio_lesson_reviews.published_reviews',return_value=rows):
            html=client.get('/').get_data(as_text=True)
        section=html.split('id="homeReviews"',1)[1].split('</section>',1)[0]
        self.assertIn('&lt;b&gt;좋아요&lt;/b&gt;',section)
        self.assertIn('이벤트 참여 후기',section)
        self.assertNotIn('익명',section)
        with patch('studio_lesson_reviews.published_reviews',return_value=[]):
            html=client.get('/').get_data(as_text=True)
        self.assertNotIn('id="homeReviews"',html)
        self.assertNotIn('HOME_REVIEWS',html)

    def test_guest_home_calendar_real_available_slots(self):
        from datetime import datetime
        s=self.studio
        isolated=str(Path(self.temp.name)/'home-calendar-slots.sqlite3')
        s.init_schema(isolated)
        with patch('studio_settings.DB', isolated), patch('studio_request_context.now', return_value=datetime(2026,12,14,23,55,tzinfo=s.KST)):
            with s.db() as c:
                c.execute("INSERT INTO bookings(id,date,start,end,status) VALUES(?,?,?,?,?)",('blocked-test','2026-12-15','12:00','13:00','blocked'))
                c.execute("INSERT INTO bookings(id,date,start,end,status) VALUES(?,?,?,?,?)",('booked-test','2026-12-15','14:00','14:50','paid'))
            visitor=s.app.test_client()
            response=visitor.get('/api/slots?date=2026-12-14&duration=50&first_available=1')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json['date'],'2026-12-15')
            self.assertEqual(response.json['slots'],['13:00','15:00'])
            self.assertEqual(visitor.get('/api/slots?date=2026-12-15&duration=50').json['slots'],response.json['slots'])
            self.assertEqual(visitor.get('/api/slots?date=2026-12-14&duration=50').json['slots'],[])
            self.assertEqual(set(response.json),{'date','slots'})

    def test_same_day_cancel_only_until_start(self):
        from datetime import datetime
        s=self.studio
        isolated=str(Path(self.temp.name)/'same-day-change.sqlite3')
        s.init_schema(isolated);s.init_workspace(isolated)
        day,other='2026-12-15','2026-12-16'
        with patch('studio_settings.DB', isolated), patch('studio_request_context.now') as clock:
            clock.return_value=datetime(2026,12,15,8,0,tzinfo=s.KST)
            with s.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('student_a','A','a@example.invalid','','unused',time.time(),1,s.POLICY_VERSION))
                c.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at)
                             VALUES('pass','student_a',50,4,3,190000,'paid',?,?)""",
                          (clock.return_value.timestamp(),clock.return_value.timestamp()+30*86400))
                for ident,owner,start,end,order in (('mine','student_a','13:00','13:50','pass'),('taken','student_b','14:00','14:50',None)):
                    c.execute("""INSERT INTO bookings(id,date,start,end,duration,status,student_id,lesson_mode,lesson_location,pass_order)
                                 VALUES(?,?,?,?,50,'paid',?,'online','online',?)""",(ident,day,start,end,owner,order))
            client=self.member()
            def times(date): return client.get(f'/api/slots?date={date}&duration=50&reschedule=mine')
            def move(date,start): return self.post(client,'/api/student/change',dict(id='mine',action='reschedule',date=date,start=start,lesson_mode='online'))
            def stored():
                with s.db() as c: return tuple(c.execute("SELECT date,start,end FROM bookings WHERE id='mine'").fetchone())
            def quote(ident):
                return self.post(client,'/api/student/change',dict(id=ident,action='quote'))
            clock.return_value=datetime(2026,12,13,13,0,tzinfo=s.KST)
            early=quote('mine').json['quote']
            self.assertEqual(early['pass_returned'],1)
            clock.return_value=datetime(2026,12,14,23,59,tzinfo=s.KST)
            self.assertIn('15:00',times(day).json['slots'])
            self.assertFalse({'13:30','14:00','14:30'}&set(times(day).json['slots']))
            clock.return_value=datetime(2026,12,15,0,0,tzinfo=s.KST)
            for target in (day,other):
                self.assertEqual(times(target).status_code,403)
                self.assertEqual(move(target,'15:00').status_code,409)
            self.assertEqual(stored(),(day,'13:00','13:50'))
            def cancel(ident):
                return self.post(client,'/api/student/change',dict(id=ident,action='cancel'))
            clock.return_value=datetime(2026,12,15,12,59,59,tzinfo=s.KST)
            for stale in (early,dict(early,pass_returned=0.5,start='14:00')):
                self.assertEqual(self.post(client,'/api/student/change',dict(id='mine',action='cancel',quote=stale)).status_code,409)
            current=quote('mine').json['quote']
            self.assertEqual(current['pass_returned'],0.5)
            self.assertEqual(self.post(client,'/api/student/change',dict(id='mine',action='cancel',quote=current)).json['pass_returned'],0.5)
            self.assertEqual(cancel('mine').status_code,409)
            with s.db() as c:
                self.assertEqual(c.execute("SELECT remaining FROM pass_orders WHERE id='pass'").fetchone()[0],3.5)
                c.execute("UPDATE pass_orders SET remaining=1 WHERE id='pass'")
                for ident,start,end,units in [('half','15:00','15:25',0.5),('short','16:00','16:25',1),('started','17:00','17:25',1)]:
                    c.execute("""INSERT INTO bookings(id,date,start,end,duration,status,student_id,pass_order,pass_allocations)
                                 VALUES(?,?,?,?,25,'paid','student_a','pass',?)""",(ident,day,start,end,json.dumps([['pass',units]])))
            for ident in ('half','short'):
                self.assertEqual(quote(ident).json['quote']['pass_returned'],0)
                self.assertEqual(cancel(ident).json['pass_returned'],0)
            with s.db() as c:
                c.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at)
                             VALUES('long','student_a',100,4,2.5,380000,'paid',?,?)""",
                          (clock.return_value.timestamp(),clock.return_value.timestamp()+30*86400))
                for ident,start,end,n,units in [('long-class','18:00','19:40',100,1),('half-long','20:00','20:50',50,0.5)]:
                    c.execute("""INSERT INTO bookings(id,date,start,end,duration,status,student_id,pass_order,pass_allocations)
                                 VALUES(?,?,?,?,?,'paid','student_a','long',?)""",(ident,day,start,end,n,json.dumps([['long',units]])))
            for ident in ('long-class','half-long'):
                self.assertEqual(cancel(ident).json['pass_returned'],0.5)
            clock.return_value=datetime(2026,12,15,17,0,tzinfo=s.KST)
            self.assertEqual(quote('started').status_code,409)
            self.assertEqual(cancel('started').status_code,409)
            audited=[(e['booking_id'],e['pass_returned']) for e in client.get('/api/student/history').json['events'] if e['action']=='cancelled']
            self.assertCountEqual(audited,[('mine',0.5),('half',0),('short',0),('long-class',0.5),('half-long',0.5)])
            with s.db() as c:
                self.assertEqual(c.execute("SELECT remaining FROM pass_orders WHERE id='long'").fetchone()[0],3.5)
                self.assertEqual(c.execute("SELECT remaining FROM pass_orders WHERE id='pass'").fetchone()[0],1)

    def test_late_same_day_move_keeps_the_original_cancellation_terms(self):
        from datetime import datetime
        s=self.studio
        isolated=str(Path(self.temp.name)/'late-same-day-move.sqlite3')
        s.init_schema(isolated);s.init_workspace(isolated)
        day,other='2026-12-15','2026-12-16'
        at=lambda *when: datetime(2026,12,*when,tzinfo=s.KST)
        with patch('studio_settings.DB', isolated), patch('studio_request_context.now') as clock:
            clock.return_value=at(13,14,0)  # 46 hours before 12:00, 49 hours before 15:00.
            with s.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('student_a','A','a@example.invalid','','unused',time.time(),1,s.POLICY_VERSION))
                c.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at)
                             VALUES('pass','student_a',50,8,1,370000,'paid',?,?)""",(at(1,9).timestamp(),at(31,9).timestamp()))
            def lesson(ident,start,end):
                with s.db() as c:
                    c.execute("""INSERT INTO bookings(id,date,start,end,duration,status,student_id,lesson_mode,lesson_location,pass_order)
                                 VALUES(?,?,?,?,50,'paid','student_a','online','online','pass')""",(ident,day,start,end))
            client,teacher=self.member(),self.teacher()
            def move(ident,date,start):
                reply=self.post(client,'/api/student/change',dict(id=ident,action='reschedule',date=date,start=start,lesson_mode='online'))
                # The audit trigger uses the real clock. Record the synthetic one.
                with s.db() as c: c.execute("UPDATE booking_events SET created=? WHERE id=(SELECT MAX(id) FROM booking_events WHERE booking_id=?)",(clock.return_value.timestamp(),ident))
                return reply.status_code
            def cancel(ident): return self.post(client,'/api/student/change',dict(id=ident,action='cancel')).json['pass_returned']
            def late(ident): return next(r['late_change'] for r in client.get('/api/student/history').json['records'] if r['id']==ident)

            lesson('late','12:00','12:50')
            self.assertFalse(late('late'))
            self.assertEqual(move('late',day,'15:00'),200)
            self.assertTrue(late('late'))
            self.assertEqual(move('late',other,'13:00'),409)
            self.assertEqual(client.get(f'/api/slots?date={other}&duration=50&reschedule=late').status_code,403)
            self.assertEqual(move('late',day,'14:00'),200)  # Its own date stays open.
            self.assertEqual(move('late',day,'15:00'),200)
            self.assertEqual(cancel('late'),0.5)

            # A move made with 48 hours' notice keeps the full return.
            clock.return_value=at(13,11,0)
            lesson('early','12:00','12:50')
            self.assertEqual(move('early',day,'15:00'),200)
            self.assertFalse(late('early'))
            self.assertEqual(cancel('early'),1)

            # When the teacher then moves the lesson to another date, the new date starts afresh.
            clock.return_value=at(13,14,0)
            lesson('taught','12:00','12:50')
            self.assertEqual(move('taught',day,'15:00'),200)
            self.assertEqual(self.post(teacher,'/api/admin/booking-change',dict(id='taught',action='reschedule',date=other,start='15:00')).status_code,200)
            self.assertFalse(late('taught'))
            self.assertEqual(cancel('taught'),1)

            lesson('teacher-cancel','12:00','12:50')
            path='/api/admin/booking-change'
            proposed=self.post(teacher,path,dict(id='teacher-cancel',action='quote')).json['quote']
            self.assertEqual(proposed['pass_returned'],1)
            self.assertEqual(self.post(teacher,path,dict(id='teacher-cancel',action='cancel',quote=proposed)).json['returned_units'],1)
            events=teacher.get('/api/admin/booking-history?student_id=student_a').json['events']
            self.assertEqual([(e['actor'],e['pass_returned']) for e in events
                              if e['booking_id']=='teacher-cancel' and e['action']=='cancelled'],[('admin',1)])

    def block_studio(self, name):
        """A disposable database at 2026-12-25 12:00, with the teacher signed in."""
        from datetime import datetime
        s=self.studio
        isolated=str(Path(self.temp.name)/(name+'.sqlite3'))
        clock=patch('studio_request_context.now', return_value=datetime(2026,12,25,12,0,tzinfo=s.KST))
        clock.start();self.addCleanup(clock.stop)
        s.init_schema(isolated)
        database=patch('studio_settings.DB', isolated)
        database.start();self.addCleanup(database.stop)
        teacher,visitor=self.teacher(),s.app.test_client()
        def slots(day): return visitor.get(f'/api/slots?date={day}&duration=50').json['slots']
        def blocks(): return [r for r in teacher.get('/api/admin/records').json['records'] if r['status']=='blocked']
        return isolated,teacher,slots,blocks

    def availability(self, client, opening, scope, *times, **extra):
        return self.post(client,'/api/admin/availability',dict(extra,open=opening,scope=scope,times=[
            dict(date=day,start=start,end=end) for day,start,end in times]))

    def test_former_fixed_block_opens_and_never_returns(self):
        s=self.studio
        isolated,teacher,slots,blocks=self.block_studio('fixed-block')
        day='2027-01-05'
        self.assertEqual([(r['date'],r['start'],r['end'],r['block_source']) for r in blocks()],[(day,'19:00','22:00','fixed')])
        self.assertIn('18:00',slots(day))
        self.assertFalse({'18:30','19:00','21:00'}&set(slots(day)))
        self.assertEqual(self.availability(teacher,True,'date',(day,'19:00','22:00')).status_code,200)
        self.assertEqual(blocks(),[])
        self.assertLessEqual({'18:30','19:00','21:00'},set(slots(day)))
        s.init_schema(isolated)  # A restart must not restore it.
        self.assertEqual(blocks(),[])

    def test_one_date_opens_and_closes_without_touching_lessons(self):
        s=self.studio
        _,teacher,slots,blocks=self.block_studio('one-date')
        day,next_week='2027-01-04','2027-01-11'
        with s.db() as c:
            for ident,status,start,end in (('lesson','paid','15:00','15:50'),('payment','review','17:00','17:50')):
                c.execute('INSERT INTO bookings(id,date,start,end,status,student_id) VALUES(?,?,?,?,?,?)',(ident,day,start,end,status,'student_a'))
            before=[tuple(r) for r in c.execute("SELECT * FROM bookings WHERE status<>'blocked' ORDER BY id")]
        for start,end in (('14:30','16:00'),('17:00','18:00')):
            for opening in (True,False):
                self.assertEqual(self.availability(teacher,opening,'date',(day,start,end)).status_code,409)
        self.assertEqual(self.availability(teacher,False,'date',(day,'12:00','14:30'),reason='Dentist').status_code,200)
        self.assertEqual(self.availability(teacher,True,'date',(day,'12:30','13:30')).status_code,200)
        self.assertEqual([(r['start'],r['end'],r['reason'],r['block_source']) for r in blocks() if r['date']==day],
                         [('12:00','12:30','Dentist','manual'),('13:30','14:30','Dentist','manual')])
        self.assertEqual([t for t in slots(day) if t<'15:00'],['12:30'])
        # Outside regular hours, only this date is extended. 50 minutes need one continuous opening.
        self.assertEqual(self.availability(teacher,True,'date',(day,'09:00','10:00')).status_code,200)
        self.assertEqual([t for t in slots(day) if t<'12:00'],['09:00'])
        self.assertNotIn('09:00',slots(next_week))
        self.assertIn('12:00',slots(next_week))
        # A student can book the new time, and a closed one stays refused.
        with s.db() as c:
            self.assertTrue(s.within_hours(c,s.parse_date(day),540,590))
            self.assertFalse(s.within_hours(c,s.parse_date(day),570,620))
            self.assertEqual([tuple(r) for r in c.execute("SELECT * FROM bookings WHERE status<>'blocked' ORDER BY id")],before)

    def test_every_week_edits_regular_hours_and_keeps_exceptions_and_lessons(self):
        s=self.studio
        _,teacher,slots,blocks=self.block_studio('every-week')
        # Dec 29 has its own December hours; other Tuesdays follow the regular week.
        opened=self.availability(teacher,True,'week',('2027-01-12','10:00','11:00'))
        self.assertEqual(opened.status_code,200,opened.json)
        self.assertEqual(opened.json['kept'],['2026-12-29'])
        for day in ('2027-01-12','2027-01-19','2027-03-23'):
            self.assertIn('10:00',slots(day))
        for day in ('2026-12-29','2027-01-13'):
            self.assertNotIn('10:00',slots(day))
        with s.db() as c:
            c.execute("INSERT INTO bookings(id,date,start,end,status,student_id) VALUES('kept','2027-01-19','20:00','20:50','paid','student_a')")
        closed=self.availability(teacher,False,'week',('2027-01-12','20:00','22:00'))
        self.assertEqual([r['id'] for r in closed.json['lessons']],['kept'])
        self.assertEqual(slots('2027-01-26')[-1],'19:00')
        with s.db() as c:
            self.assertEqual(c.execute("SELECT status FROM bookings WHERE id='kept'").fetchone()[0],'paid')
        # The changed date itself follows the change even when it has its own hours.
        self.assertEqual(self.availability(teacher,False,'week',('2026-12-29','12:00','13:00')).status_code,200)
        self.assertEqual(slots('2026-12-29')[0],'13:00')
        self.assertEqual(slots('2027-02-02')[:2],['10:00','13:00'])

    def test_undo_restores_the_last_change_only(self):
        s=self.studio
        _,teacher,slots,blocks=self.block_studio('undo')
        day='2027-01-05'
        original,rows=slots(day),blocks()
        def undo(token): return self.post(teacher,'/api/admin/availability/undo',dict(undo=token))
        first=self.availability(teacher,True,'week',(day,'19:00','22:00')).json['undo']
        self.assertEqual(blocks(),[])
        self.assertEqual(undo(first).status_code,200)
        self.assertEqual((slots(day),blocks()),(original,rows))
        self.assertEqual(undo(first).status_code,409)
        first=self.availability(teacher,False,'date',(day,'12:00','13:00')).json['undo']
        second=self.availability(teacher,False,'week',(day,'13:00','14:00')).json['undo']
        self.assertEqual(undo(first).status_code,409)
        self.assertEqual(undo(second).status_code,200)
        self.assertEqual(slots(day)[0],'13:00')
        # A lesson booked after opening a time survives the undo.
        opened=self.availability(teacher,True,'date',(day,'19:00','22:00')).json['undo']
        with s.db() as c:
            c.execute("INSERT INTO bookings(id,date,start,end,status,student_id) VALUES('new',?,'20:00','20:50','paid','student_a')",(day,))
        self.assertEqual(undo(opened).status_code,200)
        with s.db() as c:
            self.assertEqual(c.execute("SELECT status FROM bookings WHERE id='new'").fetchone()[0],'paid')

    def test_location_and_embedded_schedule_follow_teacher_changes(self):
        import json,re
        s=self.studio
        _,teacher,slots,_=self.block_studio('location')
        day='2027-01-06'
        with s.db() as c:
            c.execute("INSERT INTO bookings(id,date,start,end,status,student_id,lesson_mode,lesson_location) VALUES('here',?,'15:00','15:50','paid','student_a','in_person','yeongdeungpo')",(day,))
        endpoint='/api/admin/availability/location'
        from studio_schedule import lesson_location
        paused=self.post(teacher,endpoint,dict(date=day,location='bangbae'))
        self.assertEqual(paused.status_code,400)
        self.assertIn('현재 예약을 받지 않습니다',paused.json['error'])
        # The rule for a restricted day still holds once the place is open again.
        for module in ('studio_time_blocks','studio_schedule'):
            reopened=patch(module+'.PAUSED_LOCATIONS',[]);reopened.start();self.addCleanup(reopened.stop)
        self.assertEqual([r['id'] for r in self.post(teacher,endpoint,dict(date=day,location='bangbae')).json['lessons']],['here'])
        with s.db() as c:
            self.assertEqual(lesson_location(c,day,'in_person','bangbae'),'bangbae')
            with self.assertRaisesRegex(ValueError,'방배'): lesson_location(c,day,'in_person','yeongdeungpo')
        self.assertEqual(self.post(teacher,endpoint,dict(date=day,location=None)).status_code,200)
        with s.db() as c: self.assertEqual(lesson_location(c,day,'in_person','yeongdeungpo'),'yeongdeungpo')
        self.assertEqual(slots(day)[0],'14:00')  # Only the location changed.
        self.assertEqual(self.post(teacher,endpoint,dict(date=day,location='busan')).status_code,400)
        self.availability(teacher,True,'date',(day,'09:00','10:00'))
        for client,path in ((s.app.test_client(),'/'),(teacher,'/?page=teacher')):
            html=client.get(path).get_data(as_text=True)
            data=json.loads(re.search(r'id="studioSchedule">(.*?)</script>',html,re.S).group(1))
            self.assertEqual(data['days'][day],dict(ranges=[[540,600],[840,1320]],location=None))
            self.assertNotIn('2026-12-15',data['days'])

    def test_public_hours_follow_the_regular_week(self):
        import json,re
        from datetime import datetime
        s=self.studio
        _,teacher,_,_=self.block_studio('public-hours')
        def shown():
            html=s.app.test_client().get('/').get_data(as_text=True)
            guide=re.search(r'<div class="home-hours-guide"[^>]*>(.*?)</div>',html,re.S).group(1)
            return re.findall(r'<span[^>]*>(.*?)</span>',guide)
        self.assertEqual(shown(),['2027년 1월부터 · KST','월·화·목 낮 12시 – 밤 10시','수·금 오후 2시 – 밤 10시','토–일 오전 11시 – 밤 10시'])
        # Open Wednesday and Friday from noon and close weekend evenings, every week.
        self.availability(teacher,True,'week',('2027-01-06','12:00','14:00'),('2027-01-08','12:00','14:00'))
        self.availability(teacher,False,'week',('2027-01-09','20:00','22:00'),('2027-01-10','20:00','22:00'))
        self.assertEqual(shown()[1:],['월–금 낮 12시 – 밤 10시','토–일 오전 11시 – 오후 8시'])
        self.availability(teacher,False,'week',('2027-01-04','13:00','14:30'))
        self.availability(teacher,False,'week',('2027-01-10','11:00','22:00'))
        self.assertEqual(shown()[1:],['월 낮 12시 – 오후 1시, 오후 2시 30분 – 밤 10시','화–금 낮 12시 – 밤 10시','토 오전 11시 – 오후 8시'])
        # One changed date is not a regular hour.
        before=shown()
        self.availability(teacher,True,'date',('2027-01-11','09:00','10:00'))
        self.assertEqual(shown(),before)
        with patch('studio_request_context.now', return_value=datetime(2027,1,4,12,0,tzinfo=s.KST)):
            self.assertEqual(shown()[0],'KST')
        import studio_search_pages as search_pages
        with patch.dict(search_pages.settings.BUSINESS,BUSINESS_ADDRESS='Example street'):
            hours=search_pages.seo_business_schema()['openingHoursSpecification']
        self.assertEqual([(h['dayOfWeek'],h['opens'],h['closes']) for h in hours],[
            (['Monday'],'12:00','13:00'),(['Monday'],'14:30','22:00'),
            (['Tuesday','Wednesday','Thursday','Friday'],'12:00','22:00'),(['Saturday'],'11:00','20:00')])

    def test_availability_requires_the_teacher_and_valid_times(self):
        s=self.studio
        _,teacher,_,_=self.block_studio('availability-access')
        good=('2027-01-05','12:00','13:00')
        for client in (self.member(),s.app.test_client()):
            self.assertEqual(client.get('/api/admin/availability').status_code,401)
            self.assertEqual(self.availability(client,True,'date',good).status_code,401)
            for path in ('location','undo'):
                self.assertEqual(self.post(client,'/api/admin/availability/'+path,{}).status_code,401)
        for times in ([],[('2027-01-05','12:15','13:00')],[('2027-01-05','13:00','12:00')],[('2026-12-01','12:00','13:00')],[('2027-06-01','12:00','13:00')]):
            self.assertEqual(self.availability(teacher,True,'date',*times).status_code,400)
        self.assertEqual(self.availability(teacher,'yes','date',good).status_code,400)
        self.assertEqual(self.availability(teacher,True,'month',good).status_code,400)

    def test_schema_order_migration_keeps_existing_rows_and_scans_columns_once(self):
        s=self.studio
        isolated=str(Path(self.temp.name)/'domain-schema.sqlite3')
        s.init_schema(isolated)
        with s.db(isolated) as c:
            stamp=time.time()
            c.execute("INSERT INTO students(id,name,email,password_hash,created) VALUES('schema-owner','Sample','schema@example.invalid','unused',?)", (stamp,))
            c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,display_number) VALUES('schema-pass','schema-owner',50,4,2,190000,'paid',?,'UNCHANGED')", (stamp,))
            c.execute("INSERT INTO bookings(id,student_id,date,start,end,duration,status,pass_order) VALUES('schema-booking','schema-owner','2026-12-15','12:00','12:50',50,'paid','schema-pass')")
            order_before=dict(c.execute("SELECT * FROM pass_orders WHERE id='schema-pass'").fetchone())
            booking_before=dict(c.execute("SELECT * FROM bookings WHERE id='schema-booking'").fetchone())
            trace=[]
            c.set_trace_callback(trace.append)
            s.schema_orders.pass_orders(c,s.new_order_display_number)
            c.set_trace_callback(None)
            for name in ('pass_orders','bookings'):
                self.assertEqual(sum(f'PRAGMA table_info({name})' in query for query in trace),1)
        s.init_schema(isolated)
        with s.db(isolated) as c:
            self.assertEqual(dict(c.execute("SELECT * FROM pass_orders WHERE id='schema-pass'").fetchone()),order_before)
            self.assertEqual(dict(c.execute("SELECT * FROM bookings WHERE id='schema-booking'").fetchone()),booking_before)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM booking_events WHERE booking_id='schema-booking'").fetchone()[0],1)

    def test_certificate_period_and_attendance_keep_member_scope(self):
        from datetime import datetime
        s=self.studio
        isolated=str(Path(self.temp.name)/'domain-certificate.sqlite3')
        s.init_schema(isolated)
        current=datetime(2026,12,14,12,tzinfo=s.KST)
        def stamp(day):
            return datetime(2026,12,day,tzinfo=s.KST).timestamp()
        with patch('studio_settings.DB', isolated), patch('studio_request_context.now', return_value=current), patch('studio_request_context.is_live_member_environment', return_value=True):
            with s.db() as c:
                for owner in ('cert-owner','cert-other'):
                    c.execute("INSERT INTO students(id,name,email,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,1,?)",(owner,owner,owner+'@example.invalid','unused',stamp(1),s.POLICY_VERSION))
                for ident,owner,start,end,amount in [('one','cert-owner',1,5,190000),('two','cert-owner',6,10,190000),('other','cert-other',1,10,190000),('test','cert-owner',1,10,1)]:
                    c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,validity_start_at,expires_at) VALUES(?,?,50,4,2,?,'paid',?,?,?)",(ident,owner,amount,stamp(start),stamp(start),stamp(end)))
                    c.execute("INSERT INTO accounting_payments VALUES(?,?,'Card',1)",(ident,stamp(start)))
                c.execute("INSERT INTO bookings(id,student_id,date,start,end,duration,status,pass_order) VALUES('attended','cert-owner','2026-12-03','12:00','12:50',50,'paid','one')")
                c.execute("INSERT INTO bookings(id,student_id,date,start,end,duration,status,pass_order) VALUES('absent','cert-owner','2026-12-07','12:00','12:50',50,'no_show','two')")
            member=self.member('cert-owner')
            path='/api/student/certificates'
            self.assertEqual({row['id'] for row in member.get(path).json['orders']},{'one','two'})
            self.assertEqual(member.get(path+'?order=other').status_code,404)
            period=path+'?start=2026-12-01&end=2026-12-10&attendance=1'
            response=member.get(period)
            self.assertEqual(response.status_code,200,response.json)
            self.assertIn('no-store',response.headers['Cache-Control'])
            self.assertEqual((response.json['registered_count'],response.json['attended'],response.json['absent'],response.json['minutes']),(2,1,1,50))
            self.assertEqual(member.get(path+'?order=one&subject=other&subject_detail=').status_code,400)
            with s.db() as c:
                c.execute("UPDATE pass_orders SET expires_at=? WHERE id='one'",(stamp(4),))
            self.assertEqual(member.get(period).status_code,400)


    def social_browser(self, provider='google', **options):
        from urllib.parse import parse_qs, urlsplit
        s=self.studio
        env={f'{provider.upper()}_LOGIN_CLIENT_{k}':'synthetic-'+k for k in ('ID','SECRET')}
        self.enterContext(patch.dict(os.environ,env))
        self.enterContext(patch.multiple(s.settings, PUBLIC=True, BASE_URL='https://localhost',
                                        MAIL_FROM='test@example.com', SIGNUP_PHONE_VERIFICATION_REQUIRED=False))
        self.enterContext(patch.dict(s.settings.ATTEMPTS,clear=True))
        client=s.app.test_client()
        path=f'/api/student/social/{provider}/'
        response=self.post(client,path+'start',options)
        self.assertEqual(response.status_code,200)
        self.assertNotIn('synthetic-SECRET',response.get_data(as_text=True))
        q=parse_qs(urlsplit(response.json['url']).query)
        self.assertEqual(q['redirect_uri'],['https://localhost'+path+'callback'])
        if provider=='google':
            self.assertEqual(q['scope'],['openid email'])
            self.assertEqual(q['code_challenge_method'],['S256'])
        return client,path+'callback?code=synthetic&state='+q['state'][0]

    def social_result(self, client, path, profile):
        with patch('studio_social_providers.read_json', side_effect=[{'access_token':'temporary'},profile]) as fetch:
            response=client.get(path)
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(fetch.call_args.kwargs['bearer'],'temporary')
            self.assertEqual(response.status_code,302)
            self.assertNotIn('temporary',str(response.headers))
            self.assertEqual(response.headers['Cache-Control'],'no-store')
            return response.location

    def test_social_callback_state_is_single_use_and_bound_to_browser_and_provider(self):
        s=self.studio
        self.assertNotIn('google',s.app.test_client().get('/api/config').json['socialProviders'])
        client,path=self.social_browser(target='https://outside.example',remember_login=True)
        with patch('studio_social_providers.read_json') as provider:
            for browser,url in [(s.app.test_client(),path),(client,path+'wrong'),(client,path.replace('/google/','/naver/'))]:
                self.assertIn('failed',browser.get(url).location)
            self.assertIn('cancelled',client.get(path+'&error=access_denied').location)
            self.assertIn('failed',client.get(path).location)
            provider.assert_not_called()
        self.assertNotIn('google',self.teacher().get('/api/config').json['socialProviders'])
        self.assertEqual(self.post(self.teacher(),'/api/student/social/google/start',{}).status_code,404)
        with patch.object(s.settings,'STAGING',True):
            self.assertEqual(s.social_auth.providers.credentials('google')[0],'synthetic-ID')
            with s.app.test_request_context('/'):
                self.assertEqual(s.social_auth.providers.available(),[])
        client,path=self.social_browser()
        with s.db() as c:
            c.execute('UPDATE student_social_flows SET expires=0 WHERE subject IS NULL')
        with patch('studio_social_providers.read_json') as provider:
            self.assertIn('failed',client.get(path).location)
            provider.assert_not_called()

    def test_social_login_returns_to_the_new_or_original_studio_address_only(self):
        from urllib.parse import parse_qs, urlsplit
        s=self.studio
        self.social_browser()
        new,old='https://blissful-english-studio.com','https://blissful-english.onrender.com'
        path='/api/student/social/google/'
        # Before the switch, the new address must not offer an unregistered callback.
        for base,origins in ((old,(old,)),(new,(new,old))):
            with patch.object(s.settings,'BASE_URL',base):
                for origin in (new,old,'https://outside.example',new+'.evil.test'):
                    with self.subTest(base=base,origin=origin):
                        client=s.app.test_client()
                        offered=client.get('/api/config',base_url=origin).json['socialProviders']
                        started=client.post(path+'start',json={},headers={'X-Booking-Request':'1'},base_url=origin)
                        if origin not in origins:
                            self.assertEqual(offered,[])
                            self.assertEqual(started.status_code,404)
                            continue
                        self.assertEqual(offered,['google'])
                        q=parse_qs(urlsplit(started.json['url']).query)
                        self.assertEqual(q['redirect_uri'],[origin+path+'callback'])
                        with patch('studio_social_providers.read_json',side_effect=[{'access_token':'temporary'},
                                {'sub':'address-'+origin,'email':'address@gmail.com','email_verified':True}]) as fetch:
                            done=client.get(path+'callback?code=synthetic&state='+q['state'][0],base_url=origin)
                        self.assertNotIn('failed',done.location)
                        # The token exchange must repeat the exact authorized callback.
                        self.assertEqual(fetch.call_args_list[0].kwargs['data']['redirect_uri'],origin+path+'callback')

    def test_search_pages_use_the_configured_studio_address(self):
        s=self.studio
        with patch.object(s.settings,'BASE_URL','https://blissful-english-studio.com'):
            # Neither address may point search engines to the original one.
            client=s.app.test_client()
            for page in ('/','/robots.txt','/sitemap.xml','/public/about'):
                with self.subTest(page=page):
                    base='https://blissful-english.onrender.com' if page=='/robots.txt' else 'https://blissful-english-studio.com'
                    text=client.get(page,base_url=base).get_data(as_text=True)
                    self.assertIn('https://blissful-english-studio.com/',text)
                    self.assertNotIn('onrender.com',text)
            with patch.dict(os.environ,{'GOOGLE_SITE_VERIFICATION':'original-address-token'}):
                home=client.get('/').get_data(as_text=True)
            for token in ('original-address-token','Nf5rUzb3Rac7t0h2aEfGRaODDL8HD_gYQWtvxD6d4Xo',
                          '93f2ee8e3f5c473a3f549068199b8c0d641fd4d4','7e6d68b220ffb42035e6d8a9a0acb516f84991d2'):
                self.assertEqual(home.count('content="'+token+'"'),1)

    def test_original_address_moves_everyone_but_keeps_callers_and_unfinished_returns(self):
        s=self.studio
        new,old='https://blissful-english-studio.com','https://blissful-english.onrender.com'
        with patch.object(s.settings,'BASE_URL',new):
            guest=s.app.test_client()
            for path in ('/','/?page=login&next=a%26b','/home-screen','/public/about','/public/journal/%ED%95%9C','/sitemap.xml','/rss.xml','/policy/privacy'):
                with self.subTest(moved=path):
                    r=guest.get(path,base_url=old)
                    self.assertEqual((r.status_code,r.headers['Location']),(301,new+path))
                    self.assertNotIn('X-Robots-Tag',r.headers)
                    # Browsers must not keep the move, so that it can be undone.
                    self.assertEqual(r.headers['Cache-Control'],'no-store')
                    self.assertNotEqual(guest.get(path,base_url=new).status_code,301)
            for path in ('/healthz','/robots.txt','/api/config','/favicon.ico','/blissful-studio-icon-192.png','/service-worker.js',
                         '/payment/fail','/payment/success','/calendar/subscription/unknown.ics','/api/student/social/google/callback'):
                with self.subTest(kept=path):
                    r=guest.get(path,base_url=old)
                    self.assertNotEqual(r.status_code,301)
                    self.assertFalse(r.headers.get('Location','').startswith(new))
            self.assertNotEqual(guest.post('/api/student/login',json={},headers={'X-Booking-Request':'1'},base_url=old).status_code,301)
            verifier={'User-Agent':'Mozilla/5.0 (compatible; Google-Site-Verification/1.0)'}
            self.assertEqual(guest.get('/',base_url=old,headers=verifier).status_code,200)
            for host in ('https://outside.example',old+'.evil.test'):
                self.assertNotEqual(guest.get('/public/about',base_url=host).status_code,301)
            for role in ({'student_id':'member'},{'teacher':True}):
                with self.subTest(role=role):
                    member=s.app.test_client()
                    with member.session_transaction(base_url=old) as state: state.update(role)
                    r=member.get('/?page=my-lessons',base_url=old)
                    self.assertEqual((r.status_code,r.headers['Location']),(301,new+'/?page=my-lessons'))
                    for returning in ('/?result=failed','/?page=signup&social=continue'):
                        self.assertEqual(member.get(returning,base_url=old).status_code,200)
                        self.assertEqual(guest.get(returning,base_url=old).status_code,301)
        # Without a different configured address there is nowhere to move, and never a loop.
        for base in (old,'','http://blissful-english-studio.com'):
            with patch.object(s.settings,'BASE_URL',base):
                self.assertNotEqual(s.app.test_client().get('/public/about',base_url=old).status_code,301)

    def test_social_same_verified_email_preserves_account_and_stable_subject(self):
        s=self.studio
        with s.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,session_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('social-returning','Member','returning@gmail.com','',s.password_hash('Demo-password81!'),time.time(),1,4))
            s.studio_save(c,'note','social-returning',{'text':'original'},'social-keep')
        client,path=self.social_browser(target='my-lessons',remember_login=True)
        profile={'sub':'returning','email':'Returning@GMAIL.com','email_verified':True}
        self.assertEqual(self.social_result(client,path,profile),'/?page=my-lessons')
        with client.session_transaction() as sess:
            self.assertEqual(sess['student_id'],'social-returning')
            self.assertEqual(sess['student_version'],4)
            self.assertIn('remember_token',sess)
        with s.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM students WHERE email='returning@gmail.com'").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT owner FROM studio_items WHERE id='social-keep'").fetchone()[0],'social-returning')
        another,path=self.social_browser(target='//outside.example')
        self.assertEqual(self.social_result(another,path,dict(profile,email='other@gmail.com')),'/?page=my-lessons')
        self.assertEqual(another.get('/api/student/me').json['student']['id'],'social-returning')
        conflict,path=self.social_browser()
        self.assertIn('failed',self.social_result(conflict,path,dict(profile,sub='different')))
        self.assertIsNone(conflict.get('/api/student/me').json['student'])
        self.assertEqual(self.post(client,'/api/student/social/unlink',{'provider':'google','password':'wrong'}).status_code,403)
        self.assertTrue(self.post(client,'/api/student/social/unlink',{'provider':'google','password':'Demo-password81!'}).json['ok'])
        self.assertIsNone(another.get('/api/student/me').json['student'])

    def test_social_first_signup_consent_email_and_phone_are_still_enforced(self):
        s=self.studio
        client,path=self.social_browser('kakao')
        profile={'id':102938,'kakao_account':{'email':'studio-test@kakao.com','is_email_valid':True,'is_email_verified':True}}
        self.assertIn('signup',self.social_result(client,path,profile))
        proof=client.get('/api/student/me').json['social']
        self.assertTrue(proof['verified'])
        reg=dict(email=proof['email'],name='테스트',english_first_name='Riley',english_last_name='Hamilton',
                 birth_date='1990-01-01',phone='01047954321',consent='on',policy_version=s.POLICY_VERSION,social_ticket=proof['ticket'])
        def register(**extra):
            return self.post(client,'/api/student/register',{**reg,**extra})
        self.assertEqual(register(consent='').json['field'],'consent')
        self.assertEqual(register(email='unrelated@example.com').json['field'],'email_verification')
        self.assertEqual(register(social_ticket='fake').status_code,409)
        with patch.object(s.settings,'SIGNUP_PHONE_VERIFICATION_REQUIRED',True):
            self.assertEqual(register().json['field'],'code')
        member=register().json['student']
        self.assertEqual(member['email'],reg['email'])
        self.assertTrue(client.get('/api/student/social/accounts').json['needsPassword'])
        self.assertNotIn('password_hash',member)
        with s.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM student_social_flows WHERE digest=?',(proof['ticket'],)).fetchone()[0],0)
            c.execute("UPDATE students SET password_hash=? WHERE id=?",(s.password_hash('Synthetic-test84!'),member['id']))
        self.assertEqual(self.post(client,'/api/student/withdraw',dict(password='Synthetic-test84!',confirm=True)).status_code,200)
        with s.db() as c:
            self.assertFalse(c.execute('SELECT 1 FROM student_social_accounts WHERE student_id=?',(member['id'],)).fetchone())

    def test_social_unverified_match_needs_fresh_mail_code_first_then_auto_links(self):
        import re
        s=self.studio
        address='social-match@example.com'
        with s.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES(?,?,?,?,?,?,1)',
                      ('social-email','Test',address,'','unused',time.time()))
        for name,profile in [('naver',{'resultcode':'00','response':{'id':'a','email':address}}),
                            ('google',{'sub':'b','email':address,'email_verified':True}),
                            ('kakao',{'id':77,'kakao_account':{'email':address,'is_email_verified':False}})]:
            client,path=self.social_browser(name)
            self.assertIn('signup',self.social_result(client,path,profile))
            me=client.get('/api/student/me').json
            self.assertIsNone(me['student'])
            self.assertFalse(me['social']['verified'])
            endpoint='/api/student/social/email'
            body={'ticket':me['social']['ticket'],'email':address}
            with patch('studio_account_mail.deliver_email',return_value=True) as deliver:
                self.assertTrue(self.post(client,endpoint,body).json['ok'])
                code=re.search(r'[0-9]{6}',deliver.call_args.args[0].get_content()).group()
                self.assertEqual(self.post(client,endpoint,body).status_code,429)
            wrong=str((int(code)+1)%1000000).zfill(6)
            self.assertEqual(self.post(client,endpoint,dict(body,code=wrong)).status_code,400)
            self.assertEqual(self.post(s.app.test_client(),endpoint,dict(body,code=code)).status_code,409)
            self.assertEqual(self.post(client,endpoint,dict(body,code=code)).json['target'],'my-lessons')
            self.assertEqual(client.get('/api/student/me').json['student']['id'],'social-email')
            self.assertEqual(self.post(client,endpoint,dict(body,code=code)).status_code,409)
        self.assertEqual(set(client.get('/api/student/social/accounts').json['providers']),{'google','naver','kakao'})
        returning,path=self.social_browser('naver')
        self.assertEqual(self.social_result(returning,path,{'resultcode':'00','response':{'id':'a'}}),'/?page=my-lessons')
        self.assertEqual(returning.get('/api/student/me').json['student']['id'],'social-email')


if __name__ == '__main__':
    unittest.main()

