import os
import time
import json
from io import BytesIO
from urllib.error import HTTPError
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import patch
from flask import Flask, request, session
import studio_request_context as context
from studio_diary_social import comment_item, feed_item
from studio_diary import register_diary


class DiaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = self.temp.name + '/test.sqlite'
        self.sql = []
        @contextmanager
        def db():
            c = sqlite3.connect(self.path, isolation_level=None)
            c.row_factory = sqlite3.Row
            c.set_trace_callback(self.sql.append)
            try:
                yield c
            finally:
                c.close()
        self.db = db
        with db() as c:
            c.execute('CREATE TABLE students(id TEXT PRIMARY KEY,english_first_name TEXT,english_last_name TEXT,english_middle_initial TEXT,name TEXT,nickname TEXT,nickname_key TEXT)')
            c.executemany('INSERT INTO students(id) VALUES(?)',[('alice',),('bob',)])
        app = Flask(__name__)
        app.testing = True
        register_diary(app,db,lambda: request.headers.get('X-Test-Member'),lambda: datetime(2026,12,15,12), teacher_allowed=lambda: request.headers.get('X-Test-Teacher')=='1')
        self.client = app.test_client()
        self.env = patch.dict(os.environ, {'DIARY_AI_APPROVED':'0'})
        self.env.start()
        self.addCleanup(self.env.stop)
        # Existing quota tests exercise normal operation outside the introductory window.
        normal=patch('studio_writing_correction.learning_intro_active',return_value=False)
        normal.start()
        self.addCleanup(normal.stop)

    def get(self, owner='alice'):
        return self.client.get('/api/student/diary',headers={'X-Test-Member':owner})

    def post(self, owner='alice', **data):
        return self.client.post('/api/student/diary',json=data,headers={'X-Test-Member':owner})

    def publish(self, owner='alice', day='2026-12-15', visibility='public', consent=True):
        item=next(x for x in self.get(owner).json['items'] if x['day']==day)
        return self.post(owner, action='publish', day=day, visibility=visibility,
                         share_consent=consent, updated=item['updated'])

    def legacy_teacher_share(self, owner='alice', day='2026-12-15'):
        # Simulate an upgraded database. The retired table grants no access.
        with self.db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS diary_teacher_sharing(owner TEXT, day TEXT, shared_at TEXT)")
            c.execute('DELETE FROM diary_sharing WHERE owner=? AND day=?', (owner,day))
            c.execute('INSERT INTO diary_teacher_sharing VALUES(?,?,?)',
                      (owner,day,'2026-12-15T12:00:00'))

    def photo(self, owner='alice', size=(1440,1080), color='#336699', form='JPEG'):
        import base64
        from PIL import Image
        data=BytesIO();Image.new('RGB',size,color).save(data,form)
        return self.client.post('/api/student/diary/photo',json=dict(image=base64.b64encode(data.getvalue()).decode()),headers={'X-Test-Member':owner} if owner else {})

    def test_shared_writing_service_uses_explicit_ports_without_a_route(self):
        # Use the real shared budget store without a Flask request context or a provider call.
        import logging
        from studio_diary_schema import ensure_diary_schema
        from studio_writing_correction import WritingCorrectionService
        from studio_diary_correction_store import correction_usage
        service = WritingCorrectionService(self.db, ensure_diary_schema,
                                           logging.getLogger('test.writing'),
                                           lambda status=200, **data: (status, data))
        today = '2026-12-15'
        claims = {}
        with patch('studio_writing_correction.urlopen') as send:
            for key in (today, 'vocab:synthetic', 'note:synthetic'):
                with self.db() as c:
                    ensure_diary_schema(c)
                    c.execute('BEGIN IMMEDIATE')
                    token, error = service.reserve_correction(c, 'alice', key, today)
                    self.assertIsNone(error)
                    self.assertTrue(token)
                    claims[key] = token
            with self.db() as c:
                c.execute('BEGIN IMMEDIATE')
                token, error = service.reserve_correction(c, 'alice', today, today)
                self.assertIsNone(token)
                self.assertEqual(error[0], 409)
                c.rollback()
                self.assertEqual(tuple(correction_usage(c, 'alice', today)), (3, 3, 0))
            status, _ = service.correction_failure('alice', 'note:synthetic', today,
                                                   claims['note:synthetic'], OSError('fixture'))
            self.assertEqual(status, 502)
            with self.db() as c:
                self.assertEqual(tuple(correction_usage(c, 'alice', today)), (2, 2, 1))
                self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_correction_requests').fetchone()[0], 2)
            send.assert_not_called()

    def test_stored_journal_photos_open_only_for_their_writer_and_readers_of_the_shared_version(self):
        self.assertEqual(self.photo(None).status_code,403)
        self.assertEqual(self.photo(form='PNG').status_code,400)
        self.assertEqual(self.photo(size=(2400,900)).status_code,400)
        self.assertEqual(self.client.post('/api/student/diary/photo',json=dict(image='x'),headers={'X-Test-Member':'alice'}).status_code,400)
        first,second,other=(self.photo().json,self.photo().json,self.photo('bob').json)
        self.assertEqual((first['width'],first['height']),(1440,1080))
        def opens(url,member=None):
            answer=self.client.get(url,headers={'X-Test-Member':member} if member else {})
            if answer.status_code==200:
                self.assertEqual((answer.mimetype,answer.headers['Cache-Control']),('image/jpeg','private, no-store'))
            return answer.status_code
        self.assertEqual([opens(first['src'],who) for who in ('alice','bob',None)],[200,404,403])
        html=lambda *photos:['<p>Hello.</p>'+''.join(f'<img src="{p["src"]}" data-journal-photo="wide" width="9" onerror="x()">' for p in photos),'']
        # Another member's photo cannot be put in an entry, and only the server's own size is kept.
        saved=self.post(action='save',day='2026-12-15',original='Hello.',rich=html(first,other)).json['item']['rich'][0]
        self.assertIn(f'<img src="{first["src"]}" width="1440" height="1080"',saved)
        self.assertNotIn(other['src'],saved);self.assertNotIn('onerror',saved)
        def shared():return self.client.get('/api/diary/community?day=2026-12-15',headers={'X-Test-Member':'bob'}).json['items']
        def share(rich,visibility='public'):
            item=self.get().json['items'][0]
            return self.post(action='publish',day='2026-12-15',visibility=visibility,share_consent=True,updated=item['updated'],manual_review=True,rich_presentation=rich)
        # Shared as plain text, the photo stays private.
        self.assertEqual(share(False).status_code,200);key=shared()[0]['post_key'];ident=first['src'][-32:]
        link=lambda photo:f'/api/diary/community/journal-photo?post={key}&id={photo["src"][-32:]}'
        self.assertNotIn('journal_rich',shared()[0]);self.assertEqual(opens(link(first),'bob'),404)
        self.assertEqual(share(True).status_code,200)
        self.assertIn(link(first).replace('&','&amp;'),shared()[0]['journal_rich'][0]);self.assertNotIn('/api/student/',shared()[0]['journal_rich'][0])
        self.assertEqual([opens(link(first),who) for who in ('bob',None)],[200,200])
        self.assertEqual([opens(link(x),'bob') for x in (second,other)],[404,404])
        # An edit in progress changes neither what readers see nor which photo they may open.
        self.post(action='save',day='2026-12-15',original='Hello.',rich=html(second))
        self.assertEqual([opens(link(x),'bob') for x in (first,second)],[200,404])
        self.assertEqual(share(True).status_code,200)
        self.assertEqual([opens(link(x),'bob') for x in (first,second)],[404,200])
        self.assertEqual(share(True,'member_only').status_code,200)
        self.assertEqual(opens(link(second)),404)
        self.assertEqual(self.post(action='publish',day='2026-12-15',visibility='private').status_code,200)
        self.assertEqual([opens(link(second),who) for who in ('bob','alice')],[404,404]);self.assertEqual(opens(second['src'],'alice'),200)
        # Undo can bring a photo back for a day. After that, one that no entry shows is removed.
        self.assertEqual(opens(first['src'],'alice'),200)
        with self.db() as c:c.execute("UPDATE diary_photos SET created='2026-12-01T00:00:00'")
        self.post(action='save',day='2026-12-15',original='Hello again.',rich=html(second))
        self.assertEqual([opens(x['src'],'alice') for x in (first,second)],[404,200])
        # A photo in two entries outlives the first of them, and goes with the last.
        self.post(action='save',day='2026-12-14',original='Hello.',rich=html(second))
        self.post(action='delete',day='2026-12-15');self.assertEqual(opens(second['src'],'alice'),200)
        self.post(action='delete',day='2026-12-14');self.assertEqual(opens(second['src'],'alice'),404)
        with self.db() as c:
            c.execute("DELETE FROM students WHERE id='bob'")
            self.assertEqual([c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ('diary_photos','diary_photo_uses')],[0,0])

    def test_photos_that_no_entry_uses_are_limited(self):
        from studio_diary_photos import MAX_UNUSED
        self.assertEqual([self.photo(size=(20,20)).status_code for _ in range(MAX_UNUSED+1)],[200]*MAX_UNUSED+[429])
        self.assertEqual(self.photo('bob',size=(20,20)).status_code,200)

    def test_members_only_requires_explicit_consent_and_authenticates_every_read(self):
        import base64
        from PIL import Image
        from studio_diary_search import SEARCH_POLICY, search_publications

        buffer = BytesIO()
        Image.new('RGB',(3,3),'green').save(buffer,format='PNG')
        image = base64.b64encode(buffer.getvalue()).decode()
        song = dict(track='morning', start=2, length=10)
        card = dict(layout='lined', font='serif', ratio='square', photo='fit')
        row = self.post(action='save', original='Members entry', image=image,
                        design=dict(card, mood='happy', **song)).json['item']
        args = dict(action='publish', visibility='member_only', manual_review=True,
                    share_consent=True, updated=row['updated'], search_policy=SEARCH_POLICY,
                    card_design=card, music=song)
        self.assertEqual(self.post(**dict(args, share_consent=False)).status_code,403)
        self.assertEqual(self.post(**dict(args, updated='stale')).status_code,409)
        self.assertEqual(self.post(**dict(args, visibility='members_typo')).status_code,400)
        self.assertEqual(self.get().json['items'][0]['visibility'],'private')
        feed = '/api/diary/community'
        bob = {'X-Test-Member':'bob'}
        alice = {'X-Test-Member':'alice'}
        teacher = {'X-Test-Teacher':'1'}
        self.assertEqual(self.post(**args).status_code,200)
        saved = self.get().json['items'][0]
        self.assertEqual(saved['visibility'],'member_only')
        self.assertTrue(saved['share_music'])
        self.assertEqual(self.client.get(feed).json['items'],[])
        self.assertEqual(self.client.get(feed+'?day='+row['day']).json['items'],[])
        with self.db() as c:
            self.assertEqual(search_publications(c,row['day']),[])
        for headers in (bob,alice,teacher):
            item, = self.client.get(feed+'?day='+row['day'],headers=headers).json['items']
            self.assertEqual(item['visibility'],'member_only')
            self.assertEqual(item['corrected'],'Members entry')
            self.assertEqual(item['card_design'],card)
            self.assertEqual(item['music'],song)
            self.assertFalse({'search_path','feedback','original','mood','owner'} & item.keys())
            self.assertEqual(item['can_delete'],headers==alice)
            self.assertEqual(self.client.get(item['image_url'],headers=headers).status_code,200)
        key = item['post_key']
        thread = feed+'/comments?post='+key
        for url in (thread,item['image_url']):
            self.assertEqual(self.client.get(url).status_code,404)
        message = dict(post=key, text='Members comment')
        self.assertEqual(self.client.post(feed+'/comments',json=message).status_code,403)
        self.assertEqual(self.client.post(feed+'/comments',headers=bob,json=message).status_code,200)
        self.assertEqual(self.client.get(thread,headers=alice).json['comments'][0]['text'],message['text'])
        self.assertEqual(self.client.post(feed+'/delete',headers=bob,json=dict(post=key)).status_code,404)
        self.assertEqual(self.publish().status_code,200)
        self.assertEqual(self.client.get(feed).json['items'][0]['visibility'],'public')
        self.assertEqual(self.client.get(thread).json['comments'],[])
        self.assertEqual(len(self.client.get(thread,headers=bob).json['comments']),1)
        self.assertEqual(self.publish(visibility='member_only').status_code,200)
        self.assertEqual(self.client.post(feed+'/delete',headers=alice,json=dict(post=key)).status_code,200)
        self.assertEqual(self.get().json['items'][0]['visibility'],'private')
        for url in (thread,item['image_url']):
            self.assertEqual(self.client.get(url,headers=bob).status_code,404)
        with self.db() as c:
            for table in ('diary_member_comments','diary_member_publications'):
                self.assertEqual(c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],0)

    def test_post_likes_follow_the_audience_and_end_with_the_post(self):
        alice, bob = {'X-Test-Member':'alice'}, {'X-Test-Member':'bob'}
        feed, url = '/api/diary/community', '/api/diary/community/like'
        self.post(action='save', original='A small joy.')
        self.assertEqual(self.publish(visibility='member_only').status_code, 200)
        key = self.client.get(feed, headers=bob).json['items'][0]['post_key']
        like = dict(post=key, liked=True)
        self.assertEqual(self.client.post(url, json=like).status_code, 403)
        for bad in (dict(like, liked='yes'), dict(like, post='x'), [key]):
            self.assertEqual(self.client.post(url, headers=bob, json=bad).status_code, 400)
        self.assertEqual(self.client.post(url, headers=bob, json=dict(like, post='0'*64)).status_code, 404)
        for _ in range(2):
            self.assertEqual(self.client.post(url, headers=bob, json=like).json, dict(liked=True, likes=1))
        for headers, liked in ((bob, True), (alice, False)):
            item, = self.client.get(feed, headers=headers).json['items']
            self.assertEqual((item['likes'], item['liked'], item['comments']), (1, liked, 0))
        self.client.post(feed+'/comments', headers=bob, json=dict(post=key, text='Lovely.'))
        self.assertEqual(self.client.get(feed, headers=alice).json['items'][0]['comments'], 1)
        # Made public later, a members-only comment stays out of the visitor count.
        self.assertEqual(self.publish().status_code, 200)
        self.assertEqual(self.client.get(feed).json['items'][0]['comments'], 0)
        self.assertEqual(self.client.post(url, headers=bob, json=dict(like, liked=False)).json['likes'], 0)
        self.client.post(url, headers=bob, json=like)
        self.assertEqual(self.publish(visibility='private').status_code, 200)
        self.assertEqual(self.client.post(url, headers=bob, json=like).status_code, 404)
        with self.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_post_likes').fetchone()[0], 0)

    def test_reports_reach_the_teacher_and_end_with_their_target(self):
        from studio_diary_reports_schema import report_notices
        alice, bob, teacher = {'X-Test-Member':'alice'}, {'X-Test-Member':'bob'}, {'X-Test-Teacher':'1'}
        feed = '/api/diary/community'
        url, queue, thread = feed+'/report', feed+'/reports', feed+'/comments'
        def send(path, data, headers, status=200):
            response = self.client.post(path, json=data, headers=headers)
            self.assertEqual(response.status_code, status, response.json)
            return response.json
        def notices():
            with self.db() as c:
                return list(report_notices(c, set()))
        self.assertEqual(notices(), [])
        self.post(action='save', original='A small joy.')
        self.publish(visibility='member_only')
        key = self.client.get(feed, headers=bob).json['items'][0]['post_key']
        report = dict(post=key, reason='spam')
        send(url, report, {}, 403)
        send(url, report, teacher, 403)
        send(url, report, alice, 400)
        for bad in ([key], dict(post=key), dict(report, reason='x'), dict(report, reason=[]), dict(report, comment=1)):
            send(url, bad, bob, 400)
        send(url, dict(report, comment='missing'), bob, 404)
        for _ in range(2):
            self.assertEqual(send(url, report, bob), {'ok':True})
        for headers in ({}, alice, bob):
            self.assertEqual(self.client.get(queue, headers=headers).status_code, 403)
            send(queue, dict(post=key, action='remove'), headers, 403)
        item, = self.client.get(queue, headers=teacher).json['items']
        self.assertEqual((item['post'], item['comment'], item['text'], item['count'], item['reasons']),
                         (key, '', 'A small joy.', 1, ['광고·도배']))
        self.assertNotIn('bob', json.dumps(item))
        notice, = notices()
        self.assertEqual((notice['target'], notice['read']), ('board', False))
        self.assertGreater(notice['created'], 0)
        send(queue, dict(post=key, action='x'), teacher, 400)
        self.assertEqual(send(queue, dict(post=key, action='keep'), teacher)['items'], [])
        self.assertEqual(notices(), [])
        # A new report reopens a kept post. A comment is reported and deleted on its own.
        send(url, dict(report, reason='abuse'), bob)
        comment = send(thread, dict(post=key, text='Buy this.'), bob)['comments'][0]['id']
        send(url, dict(report, comment=comment), bob, 400)
        send(url, dict(report, comment=comment), alice)
        self.assertEqual(len(self.client.get(queue, headers=teacher).json['items']), 2)
        left, = send(queue, dict(post=key, comment=comment, action='remove'), teacher)['items']
        self.assertEqual((left['comment'], left['reasons']), ('', ['욕설·비방']))
        self.assertEqual(self.client.get(thread+'?post='+key, headers=alice).json['comments'], [])
        # Taking a post down leaves the writer's private journal in place.
        self.assertEqual(send(queue, dict(post=key, action='remove'), teacher)['items'], [])
        self.assertEqual(self.client.get(feed, headers=bob).json['items'], [])
        entry, = self.get().json['items']
        self.assertEqual((entry['original'], entry['visibility']), ('A small joy.', 'private'))
        with self.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_reports').fetchone()[0], 0)

    def test_report_limit_and_account_deletion(self):
        bob = {'X-Test-Member':'bob'}
        self.post(action='save', original='A small joy.')
        self.publish()
        key = self.client.get('/api/diary/community', headers=bob).json['items'][0]['post_key']
        send = lambda: self.client.post('/api/diary/community/report', headers=bob, json=dict(post=key, reason='other')).status_code
        self.assertEqual(send(), 200)
        with self.db() as c:
            c.executemany("INSERT INTO diary_reports VALUES('alice','old',?,'bob','other','2026-12-15T09:00:00','x')",
                          [(str(n),) for n in range(19)])
        self.assertEqual(send(), 429)
        with self.db() as c:
            c.execute("DELETE FROM students WHERE id='bob'")
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_reports').fetchone()[0], 0)

    def test_author_photos_are_for_signed_in_members_only(self):
        import base64
        photo = 'data:image/jpeg;base64,'+base64.b64encode(b'jpeg').decode()
        app = Flask(__name__)
        register_diary(app, self.db, lambda: request.headers.get('X-Test-Member'), lambda: datetime(2026,12,15,12),
                       author_photos=lambda c, owners: {o: photo for o in owners if o == 'alice'})
        client = app.test_client()
        for owner in ('alice', 'bob'):
            self.post(owner, action='save', original='Hello from '+owner)
            self.assertEqual(self.publish(owner).status_code, 200)
        feed = '/api/diary/community'
        self.assertFalse(any('author_photo' in item for item in client.get(feed).json['items']))
        items = {i['corrected']: i for i in client.get(feed, headers={'X-Test-Member':'bob'}).json['items']}
        self.assertNotIn('author_photo', items['Hello from bob'])
        url = items['Hello from alice']['author_photo']
        self.assertEqual(client.get(url).status_code, 404)
        shown = client.get(url, headers={'X-Test-Member':'bob'})
        self.assertEqual((shown.data, shown.mimetype, shown.headers['Cache-Control']), (b'jpeg', 'image/jpeg', 'private, no-store'))
        self.assertEqual(client.get(feed+'/photo?post='+items['Hello from bob']['post_key'], headers={'X-Test-Member':'bob'}).status_code, 404)

    def test_search_titles_never_fall_back_to_the_approved_prompt(self):
        from studio_diary_search import SEARCH_POLICY, search_publications

        day = '2026-12-15'
        question = 'What changed your mind today?'
        prompt = dict(day=day, action='approve', topic=question, example='A conversation.')
        self.assertEqual(self.client.post('/api/admin/diary/topic', json=prompt,
                                          headers={'X-Test-Teacher':'1'}).status_code, 200)
        for title, free, shared_title in (('', False, ''), ('A second look', False, 'A second look'),
                                          ('', True, 'Free writing')):
            with self.subTest(title=title, free=free):
                row = self.post(action='save', day=day, title=title, free_topic=free,
                                original='I listened to my friend.').json['item']
                self.assertEqual(row['topic_title'], shared_title or question)
                published = self.post(action='publish', day=day, visibility='public',
                                      share_consent=True, search_policy=SEARCH_POLICY, updated=row['updated'])
                self.assertEqual(published.status_code, 200)
                for suffix in ('', '?day=' + day):
                    feed = self.client.get('/api/diary/community' + suffix).json
                    self.assertEqual(feed['topic']['topic'], question)
                    post, = feed['items']
                    self.assertEqual(post['topic_title'], shared_title or question)
                with self.db() as c:
                    result, = search_publications(c, day, post['post_key'])
                self.assertEqual(result['title'], shared_title)

    def test_search_publication_requires_current_explicit_public_choice(self):
        from studio_diary_search import SEARCH_POLICY, search_publications

        day = '2026-12-15'
        item = self.post(action='save', day=day, original='Shared text.').json['item']
        args = dict(action='publish', day=day, visibility='public', share_consent=True,
                    updated=item['updated'])
        self.assertEqual(self.post(**args).status_code, 200)
        feed = self.client.get('/api/diary/community').json['items'][0]
        self.assertNotIn('search_path', feed)
        with self.db() as c:
            self.assertEqual(search_publications(c, day), [])
        self.assertEqual(self.post(**dict(args, search_policy=SEARCH_POLICY,
                                          share_consent=False)).status_code, 403)
        self.assertEqual(self.post(**dict(args, search_policy=SEARCH_POLICY)).status_code, 200)
        feed = self.client.get('/api/diary/community').json['items'][0]
        self.assertEqual(feed['search_path'], '/public/journal/'+feed['post_key'])
        with self.db() as c:
            self.assertEqual(len(search_publications(c, day)), 1)
        self.assertEqual(self.post(**dict(args, visibility='member_only',
                                         search_policy=SEARCH_POLICY)).status_code, 200)
        with self.db() as c:
            self.assertEqual(search_publications(c, day), [])
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_search_publications').fetchone()[0], 0)
        self.assertEqual(self.post(**dict(args, search_policy=SEARCH_POLICY)).status_code, 200)
        self.assertEqual(self.post(action='save', day=day, original='Changed shared journal.').status_code, 200)
        # Editing keeps the audience. Search keeps the saved text until the next 게시하기.
        with self.db() as c:
            found = search_publications(c, day, feed['post_key'])[0]['content']
        self.assertNotEqual(found, 'Changed shared journal.')
        edited = self.get().json['items'][0]['updated']
        self.assertEqual(self.post(**dict(args, search_policy=SEARCH_POLICY, updated=edited)).status_code, 200)
        with self.db() as c:
            self.assertEqual(search_publications(c, day, feed['post_key'])[0]['content'], 'Changed shared journal.')
        self.assertEqual(self.post(action='publish', day=day, visibility='private').status_code, 200)
        with self.db() as c:
            self.assertEqual(search_publications(c, day), [])
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_search_publications').fetchone()[0], 0)

    def test_manual_review_keeps_public_text_student_authored(self):
        from studio_diary_search import SEARCH_POLICY, search_publications
        day = '2026-12-15'
        draft = self.post(action='save', original='I has a book.').json['item']
        args = dict(action='publish', day=day, visibility='public', share_consent=True,
                    updated=draft['updated'], search_policy=SEARCH_POLICY)
        self.assertEqual(self.post(**args).status_code, 200)
        result = {'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'corrected':'I have a book.','feedback':'[필수 교정] has → have'})}]}]}
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-key'}), \
                patch('studio_writing_correction.urlopen', return_value=BytesIO(json.dumps(result).encode())):
            self.assertEqual(self.post(action='correct', consent=True, manual_review=True,
                                       updated=draft['updated']).status_code, 200)
        row = self.get().json['items'][0]
        self.assertEqual((row['original'], row['corrected']), ('I has a book.', 'I have a book.'))
        shared = self.client.get('/api/diary/community').json['items'][0]
        self.assertEqual(shared['corrected'], 'I has a book.')
        with self.db() as c:
            self.assertEqual(search_publications(c, day, shared['post_key'])[0]['content'], 'I has a book.')
        # A new explicit publication uses the student's saved original; unsharing cleans the marker.
        self.assertEqual(self.post(**dict(args, manual_review=True)).status_code, 200)
        self.assertEqual(self.client.get('/api/diary/community').json['items'][0]['corrected'], 'I has a book.')
        self.post(action='publish', visibility='private', day=day, manual_review=True)
        with self.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_manual_publications').fetchone()[0], 0)
        # The existing legacy API contract still supports previously selected corrected content.
        self.assertEqual(self.post(**args).status_code, 200)
        self.assertEqual(self.client.get('/api/diary/community').json['items'][0]['corrected'], 'I have a book.')

    def test_matching_text_does_not_replace_entry_feedback_on_topic_change(self):
        day = '2026-12-15'
        self.post(action='save', original='Same.')
        self.post(action='save', original='Same.', entry_id=day+'~'+'a'*32)
        with self.db() as c:
            c.execute("UPDATE private_diary SET corrected='Mine.',feedback='First.' WHERE day=?", (day,))
            c.execute("UPDATE private_diary SET corrected='Other.',feedback='Second.',updated='2099' WHERE day<>?", (day,))
        result = self.post(action='save', original='Same.', free_topic=True).json['item']
        self.assertEqual((result['corrected'], result['feedback']), ('Mine.', 'First.'))

    def test_legacy_card_migration_and_display_preview_are_non_destructive(self):
        with self.db() as c:
            c.execute("""CREATE TABLE diary_designs (
                owner TEXT, day TEXT, layout TEXT, font TEXT, ratio TEXT, photo TEXT,
                free_topic INTEGER, PRIMARY KEY(owner,day))""")
            c.execute("INSERT INTO diary_designs VALUES('alice','2026-12-15','paper','serif','square','fit',1)")
        self.post(action='save', original='Private.', free_topic=True)
        before = self.get().json['items'][0]
        self.assertEqual(before['design'], dict(layout='plain', font='serif', ratio='square', photo='fit'))
        preview = self.post(action='preview', day=before['day']).json
        self.assertTrue(preview['display_name'])
        self.assertNotIn('Private.', str(preview))
        self.assertEqual(self.get().json['items'][0], before)
        self.assertEqual(self.client.get('/api/diary/community').json['items'], [])

    def test_apple_catalog_sanitizes_metadata_and_shares_only_a_song_reference(self):
        import studio_journal_music as music
        self.addCleanup(music._cache.clear)
        self.addCleanup(music._calls.clear)
        headers={'X-Test-Member':'alice'}
        route='/api/diary/music'
        self.assertEqual(self.client.get(route+'?q=Artist').status_code,403)
        self.assertEqual(self.client.get(route+'?ids=https://example.org').status_code,400)
        row=dict(kind='song',trackId=12345678,trackName='Song',artistName='Artist',
                 previewUrl='https://example.org/audio',artworkUrl100='https://example.org/cover')
        response=BytesIO(json.dumps({'results':[row, row]}).encode())
        with patch('studio_journal_music.urlopen',return_value=response) as provider:
            data=self.client.get(route+'?q=Artist',headers=headers).json
            self.assertEqual(data['items'],[dict(track='apple:12345678',title='Song',artist='Artist',art='')])
            self.client.get(route+'?q=Artist',headers=headers)
            provider.assert_called_once()
            self.assertTrue(provider.call_args.args[0].full_url.startswith('https://itunes.apple.com/search?'))
        design=dict(layout='lined',font='serif',ratio='square',photo='fit',track='apple:12345678')
        for invalid in (dict(design,track='apple:../track'),dict(design,start=0,length=5)):
            self.assertEqual(self.post(action='save',original='Hello.',design=invalid).status_code,400)
        row=self.post(action='save',original='Hello.',design=design).json['item']
        self.assertEqual(row['design'],design)
        clip={'track':design['track']}
        self.assertEqual(self.post(action='publish',visibility='public',share_consent=True,
                                   music=clip,updated=row['updated']).status_code,200)
        self.assertEqual(self.client.get('/api/diary/community').json['items'][0]['music'],clip)

    def test_genre_charts_preserve_order_and_filter_regional_songs(self):
        import studio_journal_music as music
        self.addCleanup(music._cache.clear)
        self.addCleanup(music._calls.clear)
        headers={'X-Test-Member':'alice'}
        route='/api/diary/music?'
        self.assertEqual(self.client.get(route+'genre=jazz').status_code,403)
        def entry(key,name):
            return {'id':{'attributes':{'im:id':key}},'im:name':{'label':name},
                    'im:artist':{'label':'Singer'},'link':[{'href':'https://example.org/preview'}]}
        entries=[entry('71234','Z'),entry('71234','Duplicate'),entry('bad','Invalid'),entry('51234','A')]
        def regional(key,genre):
            return dict(kind='songs',id=key,name='Song',artistName='Artist',genres=[dict(genreId=genre)])
        regional_rows=[regional('11111','11'),regional('22222','51'),regional('33333','14')]
        def response(data):
            return BytesIO(json.dumps(dict(feed=data)).encode())
        with patch('studio_journal_music.urlopen',side_effect=[response(dict(entry=entries)),
                response(dict(results=regional_rows)),response(dict(results=regional_rows))]) as provider:
            music._cache.clear()
            for _ in range(2):
                data=self.client.get(route+'q=Jazz&genre=jazz',headers=headers).json
                self.assertTrue(data['ranked'])
                self.assertEqual([s['title'] for s in data['items']],['Z','A'])
                self.assertNotIn('preview',str(data))
            provider.assert_called_once()
            self.assertTrue(provider.call_args.args[0].full_url.endswith('/genre=11/json'))
            for region,track in [('kr','apple:22222'),('us','apple:33333')]:
                data=self.client.get(route+f'chart={region}&genre={region}',headers=headers).json
                self.assertEqual([s['track'] for s in data['items']],[track])
        with patch('studio_journal_music._catalog',return_value=[]) as catalog:
            data=self.client.get(route+'q=Jazz',headers=headers).json
            self.assertFalse(data['ranked'])
            self.assertIn('search?term=Jazz',catalog.call_args.args[0])

    def test_trending_requires_author_and_does_not_call_provider_on_read(self):
        route = '/api/diary/music?chart=trending'
        with patch('studio_diary_trending.fetch_json') as fetch:
            self.assertEqual(self.client.get(route).status_code, 403)
            response = self.client.get(route, headers={'X-Test-Member':'alice'})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers['Cache-Control'], 'private, no-store')
            data = response.json
            self.assertEqual(len(data['items']), 20)
            self.assertEqual([s['title'] for s in data['items'][:4]],
                             ['Love Options','All I Want for Christmas Is You','Love is Blind','Last Christmas'])
            self.assertEqual(set(data['dates']), {'kr', 'billboard'})
            fetch.assert_not_called()

    def test_trending_refresh_daily_weekly_duplicates_retry_and_restart(self):
        from pathlib import Path
        from unittest.mock import Mock
        import studio_diary_trending as charts
        from studio_journal_music import _songs
        cache = Path(self.temp.name) / 'journal-charts.json'
        def refresh(day, hour=9):
            charts.refresh(cache, datetime(2026, 12, day, hour, tzinfo=charts._KST), catalog, _songs)
        kr = [dict(kind='songs', id=str(76000+i), name=f'Track {i}', artistName='Singer') for i in range(25)]
        hot = [dict(song=f'Track {i}', artist='Singer', this_week=i+1) for i in range(10)]
        source, stamp = {'date':'2026-12-19','data':hot}, {}
        def provider(url):
            if url == charts._HOT_100:
                return source
            self.assertEqual(url, charts._KR)
            return {'feed':dict(stamp, results=kr)}
        def resolve(url):
            from urllib.parse import parse_qs, urlsplit
            title = parse_qs(urlsplit(url).query)['term'][0].removesuffix(' Singer')
            i = int(title.split()[-1])
            return [dict(title=title, artist='Cover', track='apple:11111'),
                    dict(title=title, artist='Singer', track='apple:'+str(76000+i))]
        catalog = Mock(side_effect=resolve)
        with patch.object(charts, 'fetch_json', side_effect=provider) as fetch:
            refresh(22)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(charts.snapshot(cache)['dates'], {'kr':'2026-12-22','billboard':'2026-12-19'})
            refresh(22, 19)
            refresh(23, 8)
            self.assertEqual(fetch.call_count, 2)
            catalog.assert_not_called()
            source['date'] = '2026-12-26'
            refresh(23)
            data = charts.snapshot(cache)
            self.assertEqual(data['dates'], {'kr':'2026-12-23','billboard':'2026-12-26'})
            self.assertEqual([s['track'] for s in data['items'][:4]],
                             ['apple:76010','apple:76000','apple:76011','apple:76001'])
            self.assertEqual(len({s['track'] for s in data['items']}), 20)
            self.assertEqual(catalog.call_count, 10)
            # An empty response cannot erase yesterday's chart, even across reads.
            saved = kr[:]
            kr.clear()
            refresh(24)
            self.assertEqual(charts.snapshot(cache), data)
            kr.extend(saved)
            refresh(24, 10)
            self.assertEqual(charts.snapshot(cache), data)
            refresh(24, 12)
            self.assertEqual(charts.snapshot(cache)['dates']['kr'], '2026-12-24')
            self.assertEqual(catalog.call_count, 10)
            # Apple stamps the feed like an email, in UTC. 23:32 is already the next day in Korea.
            stamp['updated'] = 'Wed, 23 Dec 2026 23:32:56 +0000'
            self.assertEqual(charts._feed_day(stamp['updated']).isoformat(), '2026-12-24')
            # Stale or malformed data on one side must not freeze both sides.
            stamp['updated'] = 'Thu, 24 Dec 2026 23:32:56 +0000'
            source['date'] = '2026-12-05'
            refresh(25)
            self.assertEqual(charts.snapshot(cache)['dates'], {'kr':'2026-12-25','billboard':'2026-12-26'})
            cache.write_text('{bad json')
            self.assertEqual(charts.snapshot(cache), charts.snapshot())

    def test_retired_music_catalog_is_unavailable_and_cannot_be_attached(self):
        from studio_journal_tracks import music_clip, valid_music
        route = '/api/diary/open-music'
        track = 'open:12345678-1234-4321-8765-123456789abc'
        clip = dict(track=track, start=10, length=15)
        for headers in ({}, {'X-Test-Member': 'alice'}):
            self.assertEqual(self.client.get(route+'?q=jazz', headers=headers).status_code, 404)
            self.assertEqual(self.client.get(route+'?ids='+track, headers=headers).status_code, 404)
            self.assertEqual(self.client.post(route+'/verify', json={'track':track}, headers=headers).status_code, 404)
        self.assertFalse(valid_music(clip))
        self.assertIsNone(music_clip(track, 10, 15))
        design = dict(layout='lined', font='serif', ratio='square', photo='fit', **clip)
        self.assertEqual(self.post(action='save', original='Hello.', design=design).status_code, 400)
        row = self.post(action='save', original='Hello.').json['item']
        self.assertEqual(self.post(action='design', design=design).status_code, 400)
        self.assertEqual(self.post(action='publish', visibility='public', share_consent=True,
                                   music=clip, updated=row['updated']).status_code, 400)
        self.assertEqual(self.client.get('/api/diary/community').json['items'], [])
        self.assertFalse(any('diary_open_music' in sql for sql in self.sql))

    def test_studio_tracks_match_assets_and_can_be_shared_as_clips(self):
        from pathlib import Path
        from studio_journal_tracks import TRACKS, valid_music
        import re
        root=Path(__file__).resolve().parents[1]
        script=(root/'frontend/js/journal-music.js').read_text(encoding='utf-8')
        lengths={k:int(v) for k,v in re.findall(r"^  (\w+):\{genre:.*?seconds:(\d+),wave:'[a-f0-9]{76}'",script,re.M)}
        self.assertEqual(lengths,TRACKS)
        for key,seconds in TRACKS.items():
            self.assertTrue(valid_music(dict(track=key,start=seconds-15,length=15)))
            self.assertFalse(valid_music(dict(track=key,start=seconds-14,length=15)))
        for key in ['lasttram','blueink','palmlane','tangerine','nightbus','postcards','smallhours',
                    'glassriver','lilac','starlit','footpath','paperboat','cornerseat','oatmilk']:
            self.assertIn(key,TRACKS)
            self.assertGreater((root/'static/journal'/(key+'.mp3')).stat().st_size,10000)
        song=dict(track='palmlane',start=3,length=15)
        saved=self.post(action='save',original='A seaside walk',design=dict(layout='lined',font='serif',ratio='square',photo='fit',**song)).json['item']
        result=self.post(action='publish',visibility='public',share_consent=True,music=song,updated=saved['updated'])
        self.assertEqual(result.status_code,200)
        self.assertEqual(self.client.get('/api/diary/community').json['items'][0]['music'],song)

    def test_studio_full_catalog_and_custom_range(self):
        import csv
        from pathlib import Path
        from studio_journal_tracks import TRACKS, valid_music
        root=Path(__file__).resolve().parents[1]
        script=(root/'frontend/js/journal-music.js').read_text(encoding='utf-8')
        with (root/'static/journal/credits.csv').open(encoding='utf-8') as f:
            records=list(csv.DictReader(f))
        legacy={'spring','winter','variation1','variation25'}
        self.assertEqual(len(TRACKS.keys()-legacy),301)
        self.assertEqual(len(records),281)
        self.assertEqual(len({r['source'] for r in records}),281)
        self.assertEqual(len({r['id'] for r in records}),281)
        for old in legacy:
            self.assertEqual(TRACKS[old],45)
            self.assertGreater(TRACKS[old+'full'],45)
            self.assertIn("replacement:'"+old+"full'",script)
            self.assertTrue((root/'static/journal'/(old+'full.mp3')).is_file())
        # This artist's licence asks for the credit line, and the recording is served from here.
        self.assertIn("title:'Signs To Nowhere',artist:'Shane Ivers',credit:'https://www.silvermansound.com'",script)
        self.assertGreater((root/'static/journal/signstonowhere.mp3').stat().st_size,1000000)
        streams=[]
        for r in records:
            key=r['id']
            self.assertEqual(TRACKS[key],int(r['seconds']))
            if not key.startswith('usuan'):
                continue
            self.assertTrue(r['source'].startswith('https://incompetech.com/music/royalty-free/mp3-royaltyfree/'))
            self.assertEqual(r['license'],'https://creativecommons.org/licenses/by/4.0/')
            if r['spotify_streams_2026_08_25']:
                streams.append(int(r['spotify_streams_2026_08_25']))
                self.assertIn('streams:'+str(streams[-1])+',',script.split('  '+key+':{',1)[1].splitlines()[0])
        self.assertEqual(len(streams),101)
        self.assertEqual(streams,sorted(streams,reverse=True))
        clip=dict(track='usuan1100772',start=64,length=54)
        for bad in [dict(clip,length=0),dict(clip,length=-1),dict(clip,length=True),
                    dict(clip,length=1.5),dict(clip,start=-1),dict(clip,length=9999)]:
            self.assertFalse(valid_music(bad))
        saved=self.post(action='save',original='Music',design=dict(layout='lined',font='serif',ratio='square',photo='fit',**clip)).json['item']
        self.assertEqual(self.post(action='publish',visibility='public',share_consent=True,music=clip,updated=saved['updated']).status_code,200)
        self.assertEqual(self.client.get('/api/diary/community').json['items'][0]['music'],clip)

    def test_a_chosen_song_is_shared_with_its_journal_and_never_exposes_design(self):
        clip = dict(track='winter', start=20, length=15)
        design = dict(layout='airmail', font='serif', ratio='square', photo='fit', mood='happy', **clip)
        entry = self.post(action='save', original='A day.', design=design).json['item']
        def feed():
            return self.client.get('/api/diary/community').json['items']
        def publish(music, scope='public'):
            return self.post(action='publish', share_consent=True, visibility=scope,
                             updated=entry['updated'], music=music)
        # Choosing a song is agreeing to share it (owner request, December 31, 2026). Nothing leaves a private journal.
        self.assertEqual(feed(), [])
        self.publish()
        self.assertEqual(feed()[0]['music'], clip)
        for bad in (dict(clip, track='https://example.org'), dict(clip, start=True), dict(clip, length=90),
                    dict(clip, mood='happy'), 'winter'):
            self.assertEqual(publish(bad).status_code, 400)
        self.assertEqual(publish(clip, 'teacher_only').status_code, 400)
        self.assertEqual(publish(dict(clip, start=19)).status_code, 409)
        self.assertEqual(publish(clip).status_code, 200)
        self.assertTrue(self.get().json['items'][0]['share_music'])
        self.assertEqual(feed()[0]['music'], clip)
        self.assertFalse({'design','mood','music_id','music_start','music_length'} & feed()[0].keys())
        self.post(action='design', design=dict(design, layout='lined'))
        self.assertEqual(feed()[0]['music'], clip)
        self.post(action='design', design=dict(design, start=12))
        # Another clip waits for the writer to save.
        self.assertEqual(feed()[0]['music'], clip)
        self.assertEqual(publish(clip).status_code, 409)
        self.assertEqual(publish(dict(clip, start=12)).status_code, 200)
        self.publish(visibility='private')
        self.assertEqual(feed(), [])
        self.post(action='design', design=dict(design, start=11))
        self.assertNotIn('share_music', self.get().json['items'][0])
        self.assertEqual(feed(), [])
        self.publish()
        self.assertEqual(feed()[0]['music'], dict(clip, start=11))
        # A song left out under the earlier rule stays out until its writer saves the journal again.
        with self.db() as c:
            c.execute('UPDATE diary_designs SET share_music=0')
        self.post(action='design', design=dict(design, start=11, layout='lined'))
        self.assertNotIn('music', feed()[0])
        self.publish()
        self.assertEqual(feed()[0]['music'], dict(clip, start=11))
        self.post(action='design', design={k: v for k, v in design.items() if k not in clip})
        self.assertEqual(feed()[0]['music'], dict(clip, start=11))
        self.publish()
        self.assertNotIn('music', feed()[0])

    def test_only_reviewed_card_and_song_reach_the_public_board(self):
        card = dict(layout='wildflower', font='serif', ratio='post', photo='fill',
                    align='left', zoom=120, x=0, y=100)
        song = dict(track='apple:12345678')
        design = dict(card, mood='rainy', **song)
        entry = self.post(action='save', original='My garden.', design=design).json['item']

        def publish(appearance, scope='public', music=None):
            return self.post(action='publish', visibility=scope, share_consent=True,
                             updated=entry['updated'], card_design=appearance, music=music)

        def feed():
            return self.client.get('/api/diary/community').json['items']

        for invalid in (design, dict(card, mood='happy'), dict(card, **song), dict(card, x=False), 'bad'):
            self.assertEqual(publish(invalid).status_code, 400)
        self.assertEqual(publish(card, 'teacher_only').status_code, 400)
        self.assertEqual(publish(dict(card, font='monospace')).status_code, 409)
        self.assertEqual(feed(), [])
        self.assertEqual(publish(card, music=song).status_code, 200)
        shared = feed()[0]
        self.assertEqual(shared['card_design'], card)
        self.assertEqual(shared['music'], song)
        for private in ('published_card', 'mood', 'design', 'feedback'):
            self.assertNotIn(private, shared)

        # An autosave in another tab is not consent to change the public card.
        self.post(action='design', design=dict(design, layout='airmail'))
        self.assertEqual(publish(card, music=song).status_code, 409)
        self.assertEqual(feed()[0], shared)
        self.post(action='design', design=dict(design, track='morning'))
        self.assertEqual(feed()[0]['music'], song)
        self.assertEqual(feed()[0]['card_design'], card)
        self.publish(visibility='member_only')
        self.assertEqual(feed(), [])
        self.publish()  # Legacy clients do not opt into a public card.
        self.assertNotIn('card_design', feed()[0])
        self.assertEqual(feed()[0]['music'], dict(track='morning'))
        self.assertEqual(self.get().json['items'][0]['design']['mood'], 'rainy')

    def test_editing_and_sharing_again_keeps_the_journal_order(self):
        clip = dict(track='morning', start=2, length=10)
        card = dict(layout='lined', font='serif', ratio='square', photo='fit')
        day = '2026-12-15'
        first, second = day+'~'+'f'*32, day+'~'+'a'*32

        def write(text, when, entry_id=None, member='alice', music=None):
            entry = self.post(member, action='save', day=when, entry_id=entry_id or when, original=text,
                              design=dict(card, **(music or {}))).json['item']
            response = self.post(member, action='publish', day=when, entry_id=entry_id or when, visibility='public',
                                 share_consent=True, updated=entry['updated'], card_design=card, music=music)
            self.assertEqual(response.status_code, 200)

        def feed():
            return [x['corrected'] for x in self.client.get('/api/diary/community').json['items']]

        def mine():
            return [x['original'] for x in self.get().json['items']]

        write('First today.', day, first)
        write('Second today.', day, second)
        write('Yesterday.', '2026-12-14')
        write('Bob today.', day, member='bob')
        self.assertEqual(feed(), ['Bob today.', 'Second today.', 'First today.', 'Yesterday.'])
        self.assertEqual(mine(), ['Second today.', 'First today.', 'Yesterday.'])

        # Every edit takes the entry off the board until it is shared again, later than the others.
        write('Yesterday, edited.', '2026-12-14')
        write('First, edited.', day, first)
        with self.db() as c:
            c.execute("UPDATE diary_sharing SET shared_at='2099' WHERE day IN (?,?)", ('2026-12-14', first))
            c.execute("UPDATE private_diary SET updated='2099' WHERE day IN (?,?)", ('2026-12-14', first))
        self.assertEqual(feed(), ['Bob today.', 'Second today.', 'First, edited.', 'Yesterday, edited.'])
        self.assertEqual(mine(), ['Second today.', 'First, edited.', 'Yesterday, edited.'])
        write('Yesterday, edited.', '2026-12-14', music=clip)
        self.assertEqual(feed()[-1], 'Yesterday, edited.')
        self.assertEqual(self.client.get('/api/diary/community').json['items'][-1]['music'], clip)

    def test_reviewed_mood_uses_the_post_audience_and_saved_snapshot(self):
        card = dict(layout='wildflower', font='serif', ratio='square', photo='fit')
        design = dict(card, mood='acoustic')
        entry = self.post(action='save', original='Cozy morning', design=design).json['item']
        feed = '/api/diary/community'
        member = {'X-Test-Member': 'bob'}

        def publish(scope, appearance):
            return self.post(action='publish', visibility=scope, share_consent=True,
                             updated=entry['updated'], card_design=appearance,
                             rich_presentation=True, manual_review=True)

        self.assertEqual(self.client.get(feed, headers=member).json['items'], [])
        # Older editors never showed mood in their preview.
        self.assertEqual(publish('public', card).status_code, 200)
        self.assertNotIn('mood', self.client.get(feed).json['items'][0]['card_design'])
        self.assertEqual(publish('member_only', design).status_code, 200)
        self.assertEqual(self.client.get(feed).json['items'], [])
        self.assertEqual(self.client.get(feed, headers=member).json['items'][0]['card_design'], design)
        self.assertEqual(publish('public', design).status_code, 200)
        self.assertEqual(self.client.get(feed).json['items'][0]['card_design'], design)
        self.assertEqual(publish('public', dict(card, mood='invalid')).status_code, 400)
        self.assertEqual(publish('public', dict(design, track='morning')).status_code, 400)
        self.assertEqual(self.post(action='design', design=dict(card, mood='angry')).status_code, 200)
        self.assertEqual(publish('public', design).status_code, 409)
        self.assertEqual(self.client.get(feed).json['items'][0]['card_design'], design)
        self.assertEqual(self.post(action='design', design=card).status_code, 200)
        self.assertEqual(publish('public', card).status_code, 200)
        self.assertNotIn('mood', self.client.get(feed).json['items'][0]['card_design'])
        self.assertEqual(self.publish(visibility='private').status_code, 200)
        self.assertEqual(self.client.get(feed, headers=member).json['items'], [])

    def test_private_moods_round_trip_and_clear(self):
        self.post(action='save',original='A walk by the river.')
        appearance=dict(layout='wildflower',font='serif',ratio='square',photo='fit')
        for mood in ('happy','excited','proud','worship','hopeful','inspired','calm','acoustic','relaxed',
                     'curious','thoughtful','nostalgic','tired','anxious','stressed','sad','lonely','angry','rainy'):
            with self.subTest(mood=mood):
                design=dict(appearance,mood=mood)
                self.assertEqual(self.post(action='design',design=design).status_code,200)
                self.assertEqual(self.get().json['items'][0]['design'],design)
        self.assertEqual(self.post(action='design',design=appearance).status_code,200)
        self.assertEqual(self.get().json['items'][0]['design'],appearance)

    def test_private_card_preserves_legacy_versions_feedback_and_sharing(self):
        day = '2026-12-15'
        design = dict(layout='airmail', font='serif', ratio='square', photo='fit', track='grace', start=3, length=10,
                      mood='calm', align='center', zoom=120, x=0, y=100)
        self.post(action='save', original='I has tea.', rich=['<b>I has tea.</b>', ''])
        with self.db() as c:
            c.execute("UPDATE private_diary SET corrected='I have tea.',feedback='Use have.'")
        for visibility in ('teacher_only', 'public'):
            if visibility=='teacher_only':
                self.legacy_teacher_share()
            else:
                self.assertEqual(self.publish(visibility=visibility).status_code,200)
            before = self.get().json['items'][0]
            design['layout'] = 'lined' if visibility == 'public' else 'airmail'
            self.assertEqual(self.post(action='design', design=design).status_code, 200)
            self.assertEqual(self.get().json['items'][0], dict(before, design=design))
            self.assertEqual(self.post('bob', action='design', design=design).status_code, 404)
            if visibility == 'public':
                shared = self.client.get('/api/diary/community').json['items'][0]
                self.assertNotIn('original', shared)
            else:
                self.assertEqual(self.client.get('/api/admin/diary/shared',headers={'X-Test-Teacher':'1'}).status_code,404)
                self.assertEqual(before['visibility'], 'private')
                continue
            self.assertNotIn('design', shared)
            self.assertNotIn('feedback', shared)
        self.post(action='delete',day=day)
        self.assertNotIn('design', self.post(action='save', original='New.').json['item'])

    def test_free_topic_and_design_are_entry_scoped_and_validated(self):
        day = '2026-12-15'
        design = dict(layout='wildflower', font='sans-serif', ratio='portrait', photo='fill')
        self.post(action='save', original='First.')
        with self.db() as c:
            c.execute("INSERT INTO diary_topics VALUES(?,'Daily prompt','','','')", (day,))
        key = day + '~' + 'a'*32
        draft = dict(action='save', entry_id=key, original='Second.')
        for bad in (None, {}, dict(design, zoom=201), dict(design, x=True), dict(design, y=-1),
                    dict(design, mood="unknown"), dict(design, align=""), dict(design, start=0,length=5), dict(design,track='morning',start=12,length=5),
                    dict(design,track='breeze',start=True,length=10), dict(design,track='moonlight',length=10),
                    dict(design, track='https://example.org/track'), dict(design, layout='<img>'), dict(design, text='secret')):
            self.assertEqual(self.post(**draft, design=bad).status_code, 400)
        self.assertEqual(self.post(**draft, free_topic='false').status_code, 400)
        self.assertEqual(len(self.get().json['items']),1)
        self.post(**draft, design=design, free_topic=True)
        item = self.post(**draft).json['item']
        self.assertEqual(item['design'], design)
        self.assertTrue(item['free_topic'])
        self.assertEqual(item['topic_title'], 'Free writing')
        other = next(x for x in self.get().json['items'] if x['entry_id']==day)
        self.assertNotIn('design', other)
        self.assertEqual(other['topic_title'], 'Daily prompt')
        self.assertEqual(self.post(**draft, free_topic=False).json['item']['topic_title'], 'Daily prompt')

    def test_journal_constant_reads_and_owner_metadata(self):
        from datetime import timedelta
        self.get()
        with self.db() as c:
            c.execute("INSERT INTO diary_images VALUES('student','bob','2026-12-15',zeroblob(1024),7)")
            c.execute("INSERT INTO diary_recordings VALUES('other','bob','2026-12-15','',zeroblob(1024),'')")
            for i in range(100):
                day = (datetime(2026,12,15) - timedelta(days=i)).date().isoformat()
                c.execute("INSERT INTO private_diary(owner,day,original,updated) VALUES('alice',?,'entry','')", (day,))
                c.execute("INSERT INTO diary_topics VALUES(?,'topic','','','')", (day,))
                if i + 1 in (1, 30, 100):
                    self.sql.clear()
                    items = self.get().json['items']
                    reads = [q for q in self.sql if q.strip().upper().startswith(('SELECT','WITH'))]
                    self.assertEqual(len(reads), 1)
                    self.assertEqual(len(items), i + 1)
                    self.assertEqual(items[-1]['day'], day)
                    self.assertEqual(items[0]['topic_title'], 'topic')
                    self.assertEqual(items[0]['recording_count'], 0)
                    self.assertNotIn('image_url', items[0])

    def test_shared_photo_metadata_reads_are_constant_and_private(self):
        from datetime import timedelta
        self.get()
        with self.db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS diary_teacher_sharing(owner TEXT, day TEXT, shared_at TEXT)")
            for i in range(20):
                day = (datetime(2026, 12, 15) - timedelta(days=i)).date().isoformat()
                c.execute("INSERT INTO private_diary(owner,day,original,updated) VALUES('alice',?,'Public entry','')", (day,))
                c.execute("INSERT INTO diary_sharing VALUES('alice',?,'public',?)", (day, day))
                c.execute("INSERT INTO diary_images VALUES('student','alice',?,zeroblob(64),?)", (day,i))
                c.execute("INSERT INTO private_diary(owner,day,original,updated) VALUES('bob',?,'Teacher-only entry','')", (day,))
                c.execute("INSERT INTO diary_teacher_sharing VALUES('bob',?,?)", (day, day))
                c.execute("INSERT INTO diary_images VALUES('student','bob',?,zeroblob(64),?)", (day,i))
        for path, headers, expected in [
            ('/api/diary/community', {}, 'Public entry'),
            ('/api/diary/community', {'X-Test-Teacher':'1'}, 'Public entry'),
        ]:
            self.sql.clear()
            response = self.client.get(path, headers=headers)
            self.assertEqual(response.status_code, 200)
            items = response.json['items']
            self.assertEqual(len(items), 20)
            self.assertEqual({item.get('original', item.get('corrected')) for item in items}, {expected})
            self.assertEqual({item['image_position'] for item in items}, set(range(20)))
            self.assertTrue(all('image_url' in item and 'image' not in item for item in items))
            reads = [query for query in self.sql if query.lstrip().upper().startswith('SELECT')
                     and 'diary_images' in query]
            # One query for all student photos; the community additionally
            # joins the day's topic metadata, never a per-post image lookup.
            self.assertEqual(len(reads), 2 if path == '/api/diary/community' else 1)
            student_reads = [query for query in reads if "'student'" in query]
            self.assertEqual(len(student_reads), 1)
            self.assertNotIn('image.image', student_reads[0])

    def test_inflight_correction_charges_once_and_releases_after_failure(self):
        self.post(action='save', original='An example.')
        def overlapping(*args, **kwargs):
            with self.client.application.test_client() as client:
                second = client.post('/api/student/diary', json=dict(action='correct', consent=True),
                                     headers={'X-Test-Member':'alice'})
                self.assertEqual(second.status_code, 409)
            raise OSError('offline')
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'fixture'}), \
                patch('studio_writing_correction.urlopen', side_effect=overlapping) as send:
            self.assertEqual(self.post(action='correct', consent=True).status_code, 502)
            self.assertEqual(send.call_count, 1)
        with self.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_correction_requests').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT uses FROM diary_ai_usage').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT uses FROM diary_ai_failed_calls').fetchone()[0], 1)

    def test_late_correction_leaves_edited_entry_untouched(self):
        original, edited = 'I has a book.', 'I read every morning.'
        self.assertEqual(self.post(action='save', original=original).status_code, 200)

        def edit_before_response(req, timeout):
            self.assertEqual(json.loads(req.data)['input'], original)
            other_tab = self.client.application.test_client()
            saved = other_tab.post('/api/student/diary', headers={'X-Test-Member': 'alice'},
                                   json={'action': 'save', 'original': edited})
            self.assertEqual(saved.status_code, 200)
            text = json.dumps({'corrected': 'I have a book.', 'feedback': 'Use have.'})
            result = {'status': 'completed', 'output': [
                {'type': 'message', 'content': [{'type': 'output_text', 'text': text}]}
            ]}
            return BytesIO(json.dumps(result).encode())

        with patch.dict(os.environ, {'DIARY_AI_APPROVED': '1', 'OPENAI_API_KEY': 'fixture'}), \
                patch('studio_writing_correction.urlopen', side_effect=edit_before_response) as send:
            response = self.post(action='correct', consent=True)
        send.assert_called_once()
        self.assertEqual(response.status_code, 409)
        item, = self.get().json['items']
        self.assertEqual((item['original'], item['corrected'], item['feedback']), (edited, '', ''))
        with self.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_correction_requests').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_correction_cache').fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT uses FROM diary_ai_usage WHERE owner='alice'").fetchone()[0], 1)

    def stream_events(self, *events):
        return BytesIO(b''.join(b'event: x\ndata: ' + json.dumps(event).encode() + b'\n\n' for event in events))

    def streamed(self, *, end='response.completed', status='completed', pieces=None):
        text = json.dumps({'corrected': 'I have a "book".\nIt is 책 \U0001f600.', 'feedback': '[필수 교정] has → have'})
        pieces = pieces or [text[i:i + 3] for i in range(0, len(text), 3)]
        return self.stream_events(*[{'type': 'response.output_text.delta', 'delta': piece} for piece in pieces],
            {'type': end, 'response': {'status': status, 'usage': {'input_tokens': 10, 'output_tokens': 20}, 'output': [
                {'type': 'message', 'content': [{'type': 'output_text', 'text': text}]}]}})

    def correct_live(self, answer):
        self.assertEqual(self.post(action='save', original='I has a book.').status_code, 200)
        with patch.dict(os.environ, {'DIARY_AI_APPROVED': '1', 'OPENAI_API_KEY': 'fixture'}), \
                patch('studio_correction_stream.SEND_SECONDS', 0), \
                patch('studio_writing_correction.urlopen', side_effect=answer) as send:
            response = self.post(action='correct', consent=True, stream=True)
            response.get_data()
        return response, send

    def test_live_correction_sends_text_then_the_saved_result(self):
        response, send = self.correct_live(lambda req, timeout: self.streamed())
        self.assertTrue(json.loads(send.call_args.args[0].data)['stream'])
        self.assertEqual((response.status_code, response.mimetype), (200, 'application/x-ndjson'))
        rows = [json.loads(line) for line in response.get_data(as_text=True).splitlines()]
        corrected = 'I have a "book".\nIt is 책 \U0001f600.'
        self.assertGreater(len(rows), 4)
        self.assertEqual(''.join(row['text'] for row in rows[:-1]), corrected)
        self.assertEqual([row['done'] for row in rows[:-1]], [False] * (len(rows) - 2) + [True])
        self.assertEqual(rows[-1], {'status': 200, 'result': {'corrected': corrected, 'feedback': '[필수 교정] has → have'}})
        self.assertEqual(self.get().json['items'][0]['corrected'], corrected)

    def test_live_correction_is_saved_when_the_writer_leaves(self):
        self.assertEqual(self.post(action='save', original='I has a book.').status_code, 200)
        with patch.dict(os.environ, {'DIARY_AI_APPROVED': '1', 'OPENAI_API_KEY': 'fixture'}), \
                patch('studio_writing_correction.urlopen', side_effect=lambda req, timeout: self.streamed()):
            response = self.client.post('/api/student/diary', headers={'X-Test-Member': 'alice'}, buffered=False,
                                        json=dict(action='correct', consent=True, stream=True))
            next(iter(response.response))
            response.close()
            for _ in range(100):
                if self.get().json['items'][0]['corrected']:
                    break
                time.sleep(.02)
        self.assertTrue(self.get().json['items'][0]['corrected'].startswith('I have a'))

    def test_live_correction_failures_return_the_use(self):
        text = '{"corrected":"I have'
        cut = lambda req, timeout: self.stream_events({'type': 'response.output_text.delta', 'delta': text})
        incomplete = lambda req, timeout: self.streamed(end='response.incomplete', status='incomplete')
        for answer, sent in ((OSError('offline'), False), (cut, True), (incomplete, True)):
            with self.subTest(sent=sent, answer=answer):
                response, _ = self.correct_live(answer)
                self.assertEqual(response.status_code, 200 if sent else 502)
                last = json.loads(response.get_data(as_text=True).splitlines()[-1]) if sent else {'status': 502, 'result': response.json}
                self.assertEqual(last['status'], 502)
                self.assertIn('차감되지 않았습니다', last['result']['error'])
                self.assertEqual(self.get().json['items'][0]['corrected'], '')
                with self.db() as c:
                    self.assertEqual(c.execute("SELECT uses FROM diary_ai_usage WHERE owner='alice'").fetchone()[0], 0)
                    self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_correction_requests').fetchone()[0], 0)

    def test_private_and_delete(self):
        self.assertEqual(self.client.get('/api/student/diary').status_code,403)
        self.assertEqual(self.post(action='save',original='My private text').status_code,200)
        self.assertEqual(self.get().json['items'][0]['original'],'My private text')
        self.assertEqual(self.get('bob').json['items'],[])
        self.post('bob',action='delete')
        self.assertEqual(len(self.get().json['items']),1)
        self.assertEqual(self.get().headers['Cache-Control'],'private, no-store')
        with self.db() as c:
            c.execute("DELETE FROM students WHERE id='alice'")
            self.assertEqual(c.execute('SELECT COUNT(*) FROM private_diary').fetchone()[0],0)

    def test_validation_and_disabled_ai(self):
        for text in ('', 'x'*2001, None):
            self.assertEqual(self.post(action='save',original=text).status_code,400)
        for day in ('2026-02-30','2026-12-16'):
            self.assertEqual(self.post(action='save',day=day,original='Test').status_code,400)
        self.assertEqual(self.post(action='save',original='Hello').status_code,200)
        self.assertEqual(self.post(action='save',original='x'*2000).status_code,200)
        self.assertFalse(self.get().json['ai_enabled'])
        self.assertEqual(self.post(action='correct',consent=True).status_code,503)

    def test_stale_saved_revision_cannot_request_correction(self):
        item = self.post(action='save', original='I has a book.').json['item']
        with self.db() as c:
            c.execute("UPDATE private_diary SET original=?,updated=? WHERE owner='alice' AND day=?",
                      ('A different draft.', '2026-12-15T12:01:00', item['day']))
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'fixture'}), \
                patch('studio_writing_correction.urlopen') as send:
            self.assertTrue(self.get().json['ai_enabled'])
            response = self.post(action='correct', day=item['day'], entry_id=item['entry_id'],
                                 consent=True, updated=item['updated'])
            self.assertEqual(response.status_code, 409)
            send.assert_not_called()
        self.assertEqual(self.get().json['items'][0]['original'], 'A different draft.')
        with self.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_ai_usage').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_correction_requests').fetchone()[0], 0)

    def test_reuses_proofread_settings_and_preserves_original(self):
        self.post(action='save', original='I has a book.')
        result = {'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'corrected':'I have a book.','feedback':'I와 have를 사용해요.'})}]}]}
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-key',
                                     'OPENAI_PROOFREAD_MODEL':'configured-proofread-model'}):
            with patch('studio_writing_correction.urlopen', return_value=BytesIO(json.dumps(result).encode())) as send:
                self.assertEqual(self.post(action='correct').status_code,403)
                self.assertEqual(self.post(action='correct',consent=True).status_code,200)
                self.assertEqual(self.post(action='correct',consent=True).status_code,200)
                self.assertEqual(send.call_count,1)
                req=send.call_args.args[0]
                self.assertEqual(req.full_url,'https://api.openai.com/v1/responses')
                payload=json.loads(req.data)
                self.assertEqual(payload['model'],'configured-proofread-model')
                self.assertEqual(payload['input'],'I has a book.')
                self.assertFalse(payload['store'])
        row=self.get().json['items'][0]
        self.assertEqual(row['original'],'I has a book.')
        self.assertEqual(row['corrected'],'I have a book.')
        self.post(action='save',original='New original.')
        self.assertEqual(self.get().json['items'][0]['corrected'],'')

    def test_introductory_month_waives_both_diary_daily_caps(self):
        result={'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'corrected':'Hello.','feedback':'OK'})}]}]}
        self.post(action='save',original='A fresh entry.')
        with self.db() as c:
            c.execute("INSERT INTO diary_ai_usage VALUES('alice','2026-12-15',200)")
        with patch('studio_writing_correction.learning_intro_active',return_value=True), patch.dict(os.environ,{'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-key'}), patch('studio_writing_correction.urlopen',return_value=BytesIO(json.dumps(result).encode())):
            self.assertEqual(self.post(action='correct',consent=True).status_code,200)
        with self.db() as c:
            self.assertEqual(c.execute("SELECT uses FROM diary_ai_usage WHERE owner='alice'").fetchone()[0],201)

    def test_introductory_dates_and_budget_thresholds(self):
        from datetime import date
        from studio_ai_budget import learning_intro_active, record_openai_usage
        import studio_paid_services as paid
        self.assertFalse(learning_intro_active(date(2026,12,14)))
        self.assertTrue(learning_intro_active(date(2026,12,15)))
        self.assertTrue(learning_intro_active(date(2027,1,31)))
        self.assertFalse(learning_intro_active(date(2027,2,1)))
        with self.db() as c:
            c.execute('CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,detail TEXT,created REAL)')
            paid.save_limit(c,'openai',100,1.0)
            paid.save_limit(c,'azure_voice',100,1.0)
            c.execute('CREATE TABLE IF NOT EXISTS tts_usage(owner TEXT, day TEXT, chars INTEGER NOT NULL, PRIMARY KEY(owner,day))')
            c.execute("INSERT INTO tts_usage VALUES('budget','2026-12-15',60000)")
            with self.subTest('thresholds'):
                record_openai_usage(c,'2026-12-15','gpt-4.1-mini',{'usage':{'input_tokens':2000000,'output_tokens':0}})
                self.assertEqual(c.execute('SELECT COUNT(*) FROM teacher_notice_events').fetchone()[0],1)
                record_openai_usage(c,'2026-12-15','gpt-4.1-mini',{'usage':{'input_tokens':500000,'output_tokens':0}})
                paid.warn(c,'azure_voice','2026-12-15')
                paid.warn(c,'azure_voice','2026-12-15')
                self.assertEqual(c.execute('SELECT COUNT(*) FROM teacher_notice_events').fetchone()[0],5)
                self.assertEqual(c.execute('SELECT nanodollars FROM studio_openai_cost').fetchone()[0],1000000000)

    def test_monthly_openai_limit_blocks_corrections_without_a_request(self):
        from studio_ai_budget import charge_openai
        with self.db() as c:
            charge_openai(c,'2026-12-15',90000000000)
            c.commit()
        self.assertEqual(self.post(action='save',original='Hello there').status_code,200)
        with patch('studio_writing_correction.openai_allowed',wraps=__import__('studio_ai_budget').openai_allowed) as check, \
             patch.dict(os.environ,{'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-key'}), patch('studio_writing_correction.urlopen') as send:
            blocked=self.post(action='correct',consent=True)
        self.assertEqual((blocked.status_code,blocked.json['code']),(429,'openai_monthly_limit'))
        self.assertIn('다음 달',blocked.json['error'])
        check.assert_called_once()
        send.assert_not_called()

    def test_daily_limit_and_provider_failure(self):
        result = {'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'corrected':'Hello.','feedback':'OK'})}]}]}
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-key'}):
            with patch('studio_writing_correction.urlopen', side_effect=lambda *a, **k: BytesIO(json.dumps(result).encode())) as send:
                for n in range(1,11):
                    day=f'2026-12-{n:02d}'
                    self.assertEqual(self.post(action='save',day=day,original=f'Hello {n}').status_code,200)
                    self.assertEqual(self.post(action='correct',day=day,consent=True).status_code,200)
                self.post(action='save',original='Hello again')
                blocked=self.post(action='correct',consent=True)
                self.assertEqual(blocked.status_code,429)
                self.assertEqual(blocked.json['code'],'diary_personal_limit')
                self.assertEqual(send.call_count,10)
                self.assertEqual(self.post(action='correct',day='2026-12-01',consent=True).status_code,200)
                self.assertEqual(send.call_count,10)
            self.post('bob',action='save',original='Hi')
            with patch('studio_writing_correction.urlopen',side_effect=OSError('offline')):
                self.assertEqual(self.post('bob',action='correct',consent=True).status_code,502)
            self.assertEqual(self.get('bob').json['items'][0]['corrected'],'')
            self.assertEqual(self.get('bob').json['items'][0]['original'],'Hi')

    def test_failed_correction_restores_quota_and_logs_safe_provider_code(self):
        self.post(action='save',original='nice to meet tu.')
        result = {'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'corrected':'Nice to meet you.','feedback':'철자를 고쳤어요.'})}]}]}
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-secret'}):
            for _ in range(3):
                exc = HTTPError('https://api.openai.com/v1/responses',429,'private error',{},
                    BytesIO(b'{"error":{"code":"insufficient_quota","message":"private detail"}}'))
                with patch('studio_writing_correction.urlopen',side_effect=exc), self.assertLogs(level='WARNING') as logs:
                    self.assertEqual(self.post(action='correct',consent=True).status_code,502)
                log=' '.join(logs.output)
                self.assertIn('HTTP 429; code=insufficient_quota',log)
                for private in ('test-secret','nice to meet tu.','private detail'):
                    self.assertNotIn(private,log)
            with self.db() as c:
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_usage').fetchone()[0],0)
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_failed_calls').fetchone()[0],3)
            with patch('studio_writing_correction.urlopen',return_value=BytesIO(json.dumps(result).encode())):
                self.assertEqual(self.post(action='correct',consent=True).status_code,200)
            self.assertEqual(self.get().json['items'][0]['corrected'],'Nice to meet you.')
            self.post('bob',action='save',original='Hello')
            with self.db() as c:
                c.execute('UPDATE diary_ai_failed_calls SET uses=199')
            with patch('studio_writing_correction.urlopen') as send:
                blocked=self.post('bob',action='correct',consent=True)
                self.assertEqual(blocked.status_code,429)
                self.assertEqual(blocked.json['code'],'diary_studio_limit')
                send.assert_not_called()

    def test_provider_429_diagnostics_are_allowlisted_and_no_retry(self):
        self.post(action='save',original='Private diary text')
        from email.message import Message
        cases=[
            ({'error':{'code':None,'type':'insufficient_quota','message':'private upstream text'}},'quota_or_billing','insufficient_quota'),
            ({'error':{'code':'rate_limit_exceeded','type':'requests'}},'rate_limit','requests'),
            ({'error':{'code':'private code','type':'private type'}},'unknown','unknown'),
            (['malformed envelope'],'unknown','unknown'),
        ]
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-secret'}):
            for body,reason,category in cases:
                headers=Message()
                headers['Retry-After']='60'
                headers['x-ratelimit-remaining-requests']='0'
                headers['x-ratelimit-remaining-tokens']='private header'
                headers['Authorization']='Bearer secret header'
                exc=HTTPError('https://api.openai.com/v1/responses',429,'private error',headers,
                    BytesIO(json.dumps(body).encode()))
                with patch('studio_writing_correction.urlopen',side_effect=exc) as send, self.assertLogs(level='WARNING') as logs:
                    response=self.post(action='correct',consent=True)
                    self.assertEqual(response.status_code,502)
                    send.assert_called_once()
                log=' '.join(logs.output)
                self.assertIn('type='+category,log)
                self.assertIn('reason='+reason,log)
                self.assertIn("'retry-after': 60",log)
                self.assertIn("'x-ratelimit-remaining-requests': 0",log)
                for private in ('test-secret','Private diary text','private upstream text',
                                'private code','private type','private header','secret header'):
                    self.assertNotIn(private,log)
                self.assertNotIn(reason,response.json['error'])
            with self.db() as c:
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_usage').fetchone()[0],0)
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_failed_calls').fetchone()[0],len(cases))

    def test_provider_retry_once_with_quota_accounting(self):
        from email.message import Message
        result={'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'corrected':'Hello.','feedback':'OK'})}]}]}
        def failure(status=429,code=None,retry_after='3'):
            headers=Message()
            headers['Retry-After']=retry_after
            return HTTPError('https://api.openai.com/v1/responses',status,'private error',headers,
                BytesIO(json.dumps({'error':{'code':code}}).encode()))
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-key'}):
            self.post(action='save',original='hello')
            with patch('studio_writing_correction.urlopen',side_effect=[failure(code='rate_limit_exceeded'),BytesIO(json.dumps(result).encode())]) as send, patch('studio_writing_correction.time.sleep') as sleep:
                self.assertEqual(self.post(action='correct',consent=True).status_code,200)
                self.assertEqual(send.call_count,2)
                sleep.assert_called_once_with(3)
            with self.db() as c:
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_usage').fetchone()[0],1)
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_failed_calls').fetchone()[0],1)
            self.post(action='save',original='another sentence')
            with patch('studio_writing_correction.urlopen',side_effect=[failure(),failure(503)]) as send, patch('studio_writing_correction.time.sleep') as sleep:
                response=self.post(action='correct',consent=True)
                self.assertEqual(response.status_code,502)
                self.assertEqual(response.json['code'],'diary_provider_busy')
                self.assertEqual(send.call_count,2)
                sleep.assert_called_once()
            with self.db() as c:
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_usage').fetchone()[0],1)
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_failed_calls').fetchone()[0],3)
                c.execute('UPDATE diary_ai_failed_calls SET uses=198')
            self.post(action='save',original='third sentence')
            with patch('studio_writing_correction.urlopen',side_effect=failure(503)) as send, patch('studio_writing_correction.time.sleep'):
                self.assertEqual(self.post(action='correct',consent=True).status_code,502)
                send.assert_called_once()
            with self.db() as c:
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_usage').fetchone()[0],1)
                self.assertEqual(c.execute('SELECT uses FROM diary_ai_failed_calls').fetchone()[0],199)

    def test_saved_correction_reuse_is_private_and_survives_edits(self):
        original='I has a book.'
        result={'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'corrected':'I have a book.','feedback':'Use have.'})}]}]}
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-key'}):
            with patch('studio_writing_correction.urlopen', side_effect=lambda *a, **k: BytesIO(json.dumps(result).encode())) as send:
                self.post(action='save',original=original)
                self.assertEqual(self.post(action='correct',consent=True).status_code,200)
                self.assertEqual(self.get().json['items'][0]['feedback'],'Use have.')
                self.post(action='save',original='A different sentence.')
                self.assertEqual(self.get().json['items'][0]['corrected'],'')
                restored=self.post(action='save',original=original).json['item']
                self.assertEqual(restored['corrected'],'I have a book.')
                self.assertEqual(restored['feedback'],'Use have.')
                copied=self.post(action='save',day='2026-12-14',original=original).json['item']
                self.assertEqual(copied['corrected'],'I have a book.')
                self.assertEqual(send.call_count,1)
                self.assertEqual(self.post('bob',action='save',original=original).json['item']['corrected'],'')
                self.post(action='delete')
                self.post(action='delete',day='2026-12-14')
                self.assertEqual(self.post(action='save',original=original).json['item']['corrected'],'')
                with self.db() as c:
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM diary_correction_cache WHERE owner='alice'").fetchone()[0],0)
                    self.assertEqual(c.execute("SELECT uses FROM diary_ai_usage WHERE owner='alice'").fetchone()[0],1)

    def test_comparison_survives_editing_and_stays_private(self):
        self.post(action='save',original='I has a book.')
        with self.db() as c:
            c.execute("UPDATE private_diary SET corrected='I have a book.',feedback='Use have.' WHERE owner='alice'")
        item=lambda: self.get().json['items'][0]
        self.assertNotIn('comparison',item())
        self.assertEqual(self.post(action='comparison',comparison={'kept':['1:2:has']}).status_code,200)
        expected=dict(original='I has a book.',corrected='I have a book.',feedback='Use have.',kept=['1:2:has'])
        self.assertEqual(item()['comparison'],expected)
        # Text sent by the browser never becomes the stored correction.
        edited=self.post(action='save',original='I has a book. New line.',
                         comparison={'kept':[],'corrected':'Injected.'}).json['item']
        self.assertEqual(edited['corrected'],'')
        self.assertEqual(edited['comparison'],dict(expected,kept=[]))
        for value in ({}, [], {'kept':'x'}, {'kept':[1]}, {'kept':['x'*2101]}, {'kept':['x']*401}):
            self.assertEqual(self.post(action='comparison',comparison=value).status_code,400,value)
        self.assertEqual(self.post(action='comparison').status_code,400)
        self.assertEqual(self.post('bob',action='comparison',comparison={'kept':[]}).status_code,404)
        self.assertEqual(self.get('bob').json['items'],[])
        self.assertEqual(self.post(action='save',original='A new story.').json['item'].get('comparison'),None)
        # With no correction there is nothing to compare.
        self.post(action='save',original='A newer story.',comparison={'kept':[]})
        self.assertNotIn('comparison',item())
        for removal in ('entry','student'):
            self.post(action='save',original='Third text.')
            with self.db() as c:
                c.execute("UPDATE private_diary SET corrected='The third text.' WHERE owner='alice'")
            self.post(action='comparison',comparison={'kept':[]})
            self.assertIn('comparison',item())
            if removal=='entry': self.post(action='delete')
            with self.db() as c:
                if removal=='student': c.execute("DELETE FROM students WHERE id='alice'")
                self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_comparisons').fetchone()[0],0)

    def test_topic_photo_projection_and_approval_remain_scoped(self):
        self.get()
        day='2026-12-15'
        admin='/api/admin/diary/topic'
        headers={'X-Test-Teacher':'1'}
        with self.db() as c:
            c.execute("INSERT INTO diary_topic_drafts VALUES(?, 'Draft', 'Hint', 'Example.', '')",(day,))
            c.execute("INSERT INTO diary_images VALUES('draft','',?,zeroblob(64),7)",(day,))
        self.assertIsNone(self.client.get('/api/student/diary/topic',headers={'X-Test-Member':'alice'}).json['topic'])
        self.sql.clear()
        draft=self.client.get(admin+'?day='+day,headers=headers).json['draft']
        self.assertEqual(draft['image_position'],7)
        self.assertIn('scope=draft',draft['image_url'])
        reads=[q for q in self.sql if q.lstrip().upper().startswith('SELECT') and 'diary_images' in q]
        self.assertEqual(len(reads),2)  # one metadata query each for draft and approved
        self.assertTrue(all('i.image,' not in q for q in reads))
        approved=self.client.post(admin,json=dict(day=day,action='approve',topic='Draft',hint='Hint',example='Example.'),headers=headers)
        self.assertEqual(approved.status_code,200)
        self.assertIsNone(approved.json['draft'])
        public=self.client.get('/api/student/diary/topic',headers={'X-Test-Member':'alice'}).json['topic']
        self.assertEqual(public['image_position'],7)
        self.assertNotIn('/admin/',public['image_url'])
        self.assertEqual(self.client.get(public['image_url']).data,bytes(64))

    def test_daily_topics_teacher_only_scheduling_and_approval(self):
        student_headers={'X-Test-Member':'alice'}
        teacher_headers={'X-Test-Teacher':'1'}
        path='/api/admin/diary/topic'
        student_path='/api/student/diary/topic'
        self.assertIsNone(self.client.get(student_path,headers=student_headers).json['topic'])
        payload={'day':'2026-12-15','topic':'What made you happy?','hint':'오늘 기뻤던 일','example':'I enjoyed my lunch.'}
        self.assertEqual(self.client.post(path,json=payload,headers=student_headers).status_code,403)
        self.assertEqual(self.client.get(path,headers=student_headers).status_code,403)
        self.assertEqual(self.client.get(student_path).status_code,403)
        topics=[dict(topic='Question '+str(i),hint='주제',example='Example '+str(i)) for i in range(7)]
        response={'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':json.dumps({'topics':topics})}]}]}
        with patch.dict(os.environ,{'OPENAI_API_KEY':'test-key'}):
            with patch('studio_diary.urlopen',return_value=BytesIO(json.dumps(response).encode())) as send:
                self.assertEqual(self.client.post(path,json={'action':'generate','day':'2026-12-15'},headers=teacher_headers).status_code,200)
                self.assertEqual(send.call_count,1)
        self.assertIsNone(self.client.get(student_path,headers=student_headers).json['topic'])
        for i in range(7):
            day='2026-12-'+str(15+i)
            draft=self.client.get(path+'?day='+day,headers=teacher_headers).json['draft']
            self.assertEqual(draft['topic'],topics[i]['topic'])
        self.assertEqual(self.client.post(path,json=payload,headers=teacher_headers).status_code,200)
        for member in ('alice','bob'):
            topic=self.client.get(student_path,headers={'X-Test-Member':member}).json['topic']
            self.assertEqual(topic['source'],'teacher')
            self.assertEqual(topic['example'],payload['example'])
        future=dict(payload,day='2026-12-16')
        self.assertEqual(self.client.post(path,json=future,headers=teacher_headers).status_code,200)
        self.assertEqual(self.client.get(student_path+'?day=2026-12-16',headers=student_headers).status_code,400)
        self.assertEqual(self.client.get(path+'?day=2026-12-16',headers=teacher_headers).json['topic']['source'],'teacher')
        # Only the English prompt is required.
        self.assertEqual(self.client.post(path,json=dict(day=payload['day'],topic='Only this'),headers=teacher_headers).status_code,200)
        only=self.client.get(student_path,headers=student_headers).json['topic']
        self.assertEqual((only['topic'],only['hint'],only['example']),('Only this','',''))
        self.assertEqual(self.client.post(path,json=dict(payload,action='delete'),headers=teacher_headers).status_code,200)
        self.assertIsNone(self.client.get(student_path,headers=student_headers).json['topic'])

    def test_month_topics_save_together_and_keep_examples_and_photos(self):
        path='/api/admin/diary/topics/month'
        teacher={'X-Test-Teacher':'1'}
        self.assertEqual(self.client.get(path,headers={'X-Test-Member':'alice'}).status_code,403)
        self.assertEqual(self.client.post(path,json={'items':[]},headers={'X-Test-Member':'alice'}).status_code,403)
        self.assertEqual(self.client.get(path+'?month=2026-13',headers=teacher).status_code,400)
        self.get()
        with self.db() as c:
            c.execute("INSERT INTO diary_topics VALUES('2027-03-01','Old','옛 설명','Kept example.','')")
            c.execute("INSERT INTO diary_images VALUES('topic','','2027-03-01',zeroblob(64),3)")
            c.execute("INSERT INTO diary_topic_drafts VALUES('2027-03-02','Draft','초안','Draft example.','')")
            c.execute("INSERT INTO diary_images VALUES('draft','','2027-03-02',zeroblob(32),0)")
        listed=self.client.get(path+'?month=2027-03',headers=teacher).json
        self.assertEqual([(x['day'],x['status']) for x in listed['items']],[('2027-03-01','published'),('2027-03-02','draft')])
        items=[dict(day='2027-03-01',topic='New',hint='새 설명'),dict(day='2027-03-02',topic='Draft',hint='초안'),
               dict(day='2030-01-31',topic='Far ahead')]
        saved=self.client.post(path,json=dict(month='2027-03',items=items),headers=teacher)
        self.assertEqual(saved.status_code,200)
        self.assertEqual({x['status'] for x in saved.json['items']},{'published'})
        with self.db() as c:
            self.assertEqual(tuple(c.execute("SELECT topic,hint,example FROM diary_topics WHERE day='2027-03-01'").fetchone()),('New','새 설명','Kept example.'))
            self.assertEqual(c.execute("SELECT example FROM diary_topics WHERE day='2027-03-02'").fetchone()[0],'Draft example.')
            self.assertEqual(c.execute("SELECT COUNT(*) FROM diary_topic_drafts").fetchone()[0],0)
            self.assertEqual([tuple(x) for x in c.execute("SELECT day,length(image) FROM diary_images WHERE scope='topic' ORDER BY day")],[('2027-03-01',64),('2027-03-02',32)])
            self.assertEqual(c.execute("SELECT topic FROM diary_topics WHERE day='2030-01-31'").fetchone()[0],'Far ahead')
        # Long prompts keep every character, from the list and from the single-date editor.
        long=dict(topic='q'*1000,hint='가'*1000)
        self.assertEqual(self.client.post(path,json=dict(month='2027-05',items=[dict(day='2027-05-01',**long)]),headers=teacher).status_code,200)
        one='/api/admin/diary/topic'
        self.assertEqual(self.client.post(one,json=dict(day='2027-05-02',action='approve',example='An example.',**long),headers=teacher).status_code,200)
        for day in ('2027-05-01','2027-05-02'):
            kept=self.client.get(one+'?day='+day,headers=teacher).json['topic']
            self.assertEqual((kept['topic'],kept['hint']),(long['topic'],long['hint']))
        for extra in (dict(topic='q'*1001),dict(hint='가'*1001)):
            self.assertEqual(self.client.post(one,json=dict(day='2027-05-03',action='approve',example='An example.',**{**long,**extra}),headers=teacher).status_code,400)
        # One invalid date rejects the whole save.
        bad=[dict(day='2027-03-05',topic='Fine'),dict(day='2027-03-06',topic='x'*1001)]
        self.assertEqual(self.client.post(path,json=dict(items=bad),headers=teacher).status_code,400)
        for items in ([dict(day='2027-03-05',topic='')],[dict(day='2027-02-30',topic='x')],[dict(day='2027-03-05',topic='a')]*2,'x',None):
            self.assertEqual(self.client.post(path,json=dict(items=items),headers=teacher).status_code,400)
        # Editing a reflection from the list changes two fields and keeps the rest, published or drafted.
        reflection=dict(title='A Letter of Joy',quote='Rejoice always.')
        for day,action in (('2027-04-01','approve'),('2027-04-02','save_draft')):
            made=self.client.post('/api/admin/diary/topic',headers=teacher,json=dict(
                day=day,action=action,topic='Joy?',hint='기쁨',example='A reading.',reflection=reflection))
            self.assertEqual(made.status_code,200)
        edited=self.client.post(path,headers=teacher,json=dict(month='2027-04',items=[
            dict(day='2027-04-01',topic='New joy?',hint='새 기쁨'),dict(day='2027-04-02',topic='Joy again?',hint='기쁨')]))
        self.assertEqual(edited.status_code,200)
        for day,topic in (('2027-04-01','New joy?'),('2027-04-02','Joy again?')):
            kept=self.client.get('/api/admin/diary/topic?day='+day,headers=teacher).json['topic']
            self.assertEqual((kept['topic'],kept['example'],kept['reflection']),(topic,'A reading.',reflection))
        gone=self.client.post(path,json=dict(month='2027-03',items=[dict(day='2027-03-01',delete=True)]),headers=teacher)
        self.assertEqual([x['day'] for x in gone.json['items']],['2027-03-02'])
        with self.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM diary_images WHERE day='2027-03-01'").fetchone()[0],0)

    def test_photo_frames_and_notebook_papers_are_allowlisted(self):
        import base64
        from PIL import Image
        from studio_diary_design import valid_design
        from studio_diary_rich import clean_diary_rich
        buf=BytesIO();Image.new('RGB',(8,8),'teal').save(buf,'PNG')
        img='<img src="data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()+'" data-journal-photo="wide" data-journal-frame="%s">'
        self.assertIn('data-journal-frame="tape"',clean_diary_rich([img%'tape',''])[0])
        self.assertNotIn('data-journal-frame',clean_diary_rich([img%'evil',''])[0])
        base=dict(font='serif',ratio='square',photo='fit')
        for layout in ('lined','grid','dotted','ringnote','wildflower','eucalyptus','sunset','night','airmail','news','craft','pool','sea','aurora','snow','cherry','track'):
            self.assertTrue(valid_design(dict(base,layout=layout)))
        self.assertFalse(valid_design(dict(base,layout='unknown')))

    def test_retired_papers_open_on_plain_paper_and_keep_everything_else(self):
        from studio_diary_design import RETIRED_LAYOUTS, OPTIONS
        self.assertFalse(RETIRED_LAYOUTS & set(OPTIONS['layout']))
        design=dict(layout='lined',font='serif',ratio='square',photo='fit',mood='happy',track='morning')
        saved=self.post(action='save',original='An older entry',design=design).json['item']
        card={k:v for k,v in design.items() if k not in ('track','mood')}
        self.assertEqual(self.post(action='publish',visibility='public',share_consent=True,updated=saved['updated'],
                                   card_design=card,manual_review=True).status_code,200)
        with self.db() as c:
            c.execute("UPDATE diary_designs SET layout='botanical',published_card=REPLACE(published_card,'lined','botanical')")
        self.assertEqual(self.get().json['items'][0]['design'],dict(design,layout='plain'))
        self.assertEqual(self.client.get('/api/diary/community').json['items'][0]['card_design'],dict(card,layout='plain'))
        # A page left open across the update can still save.
        self.assertEqual(self.post(action='design',day=saved['day'],entry_id=saved.get('entry_id'),design=dict(design,layout='kraft')).status_code,200)
        self.assertEqual(self.get().json['items'][0]['design']['layout'],'plain')

    def test_tapes_stretch_and_memo_writing_is_bounded_plain_text(self):
        from studio_diary_rich import clean_diary_rich, MEMOS
        import re
        from pathlib import Path
        def clean(sticker,attrs):
            return clean_diary_rich([f'<span data-journal-sticker="{sticker}" {attrs}></span>',''])[0]
        long_tape='data-journal-placement="500,300,600,0,12000,2"'
        self.assertIn(long_tape,clean('tape-sage',long_tape))
        self.assertNotIn('placement',clean('bear',long_tape))
        for ratio in (999,25001):
            self.assertNotIn('placement',clean('tape-sage',long_tape.replace('12000',str(ratio))))
        note=clean('memo-yellow','data-journal-note="&lt;b&gt;Hi&quot; onclick=&quot;x"')
        self.assertIn('data-journal-note="&lt;b&gt;Hi&quot; onclick=&quot;x"',note)
        self.assertIn('data-journal-note="'+'a'*60+'"',clean('memo-yellow','data-journal-note="'+'a'*500+'"'))
        self.assertNotIn('note',clean('bear','data-journal-note="Hi"'))
        placed='data-journal-placement="500,1000,180,0,1000,2" data-journal-set data-journal-big'
        self.assertIn('data-journal-big="" data-journal-set=""',clean('bear',placed))
        self.assertNotIn('data-journal-set',clean('bear','data-journal-set'))
        # A sticker beside the writing keeps only a bounded share of the page.
        self.assertIn('data-journal-wrap=""',clean('bear','data-journal-wrap'))
        self.assertIn('data-journal-wrap="410"',clean('bear','data-journal-wrap="410"'))
        for bad in ('49','901','9999','1;color:red'):
            self.assertIn('data-journal-wrap=""',clean('bear',f'data-journal-wrap="{bad}"'))
        self.assertNotIn('data-journal-wrap',clean('bear','data-journal-wrap="410" data-journal-placement="500,300,200,0,1000,2"'))
        source=(Path(__file__).resolve().parents[1]/'frontend/js/journal-placement.js').read_text(encoding='utf-8')
        memos=source[source.index('const journalMemos={'):].split('}')[0]
        self.assertEqual(set(re.findall(r"'?([a-z-]+)'?:\d+",memos)),set(MEMOS))

    def test_feed_marks_entries_written_from_the_daily_topic(self):
        feed='/api/diary/community?page=1'
        self.assertEqual(self.post(action='save',day='2026-12-15',original='Shared entry').status_code,200)
        self.assertEqual(self.publish().status_code,200)
        first=self.client.get(feed).json['items'][0]
        self.assertNotIn('uses_topic',first)
        with self.db() as c:
            c.execute("INSERT OR REPLACE INTO diary_topics(day,topic,hint,example,updated) VALUES(?,?,?,?,?)",(first['day'],'Daily prompt','','',''))
        self.assertIs(self.client.get(feed).json['items'][0]['uses_topic'],True)
        with self.db() as c:
            c.execute("INSERT OR REPLACE INTO diary_titles(owner,day,title) SELECT owner,day,'My title' FROM private_diary")
        self.assertNotIn('uses_topic',self.client.get(feed).json['items'][0])

    def test_sticker_catalog_matches_the_server_allowlist(self):
        import re
        from pathlib import Path
        from studio_diary_rich import JOURNAL_STICKERS
        source=(Path(__file__).resolve().parents[1]/'frontend/js/journal-placement.js').read_text(encoding='utf-8')
        packs=source[source.index('const journalStickerPacks='):source.index('const journalStickerCategories=')]
        self.assertEqual(set(re.findall(r"\['([a-z-]+)','",packs)),set(JOURNAL_STICKERS))

    def test_original_or_corrected_text_is_shared_and_visibility_is_revocable(self):
        feed='/api/diary/community'
        self.assertEqual(self.post(action='save',original='Before edit private').status_code,200)
        self.assertEqual(self.get().json['items'][0]['visibility'],'private')
        self.assertEqual(self.client.get(feed).json['items'],[])
        self.assertEqual(self.post(action='save',original='Before edit public',visibility='public').status_code,403)
        self.assertEqual(self.post(action='save',original='Before edit public').status_code,200)
        self.assertEqual(self.publish(consent=False).status_code,403)
        self.assertEqual(self.publish().status_code,200)
        original=self.client.get(feed).json['items'][0]
        self.assertEqual(original['corrected'],'Before edit public')
        self.assertEqual(self.client.get('/api/diary/community/comments?post='+original['post_key']).status_code,200)
        self.assertEqual(self.publish(visibility='private').status_code,200)
        self.assertEqual(self.post('bob',action='save',original='Before edit members').status_code,200)
        self.assertEqual(self.client.get(feed).json['items'],[])
        self.assertEqual(self.client.get(feed,headers={'X-Test-Member':'alice'}).json['items'],[])
        with self.db() as c:
            c.execute("UPDATE private_diary SET corrected='After edit public',feedback='PRIVATE FEEDBACK' WHERE owner='alice'")
            c.execute("UPDATE private_diary SET corrected='After edit members',feedback='PRIVATE FEEDBACK' WHERE owner='bob'")
        self.assertEqual(self.client.get(feed).json['items'],[])
        self.assertEqual(self.publish(consent=False).status_code,403)
        self.assertEqual(self.publish().status_code,200)
        self.legacy_teacher_share('bob')
        own=self.get().json['items'][0]
        self.assertEqual(own['original'],'Before edit public')
        self.assertEqual(own['corrected'],'After edit public')
        guest=self.client.get(feed)
        self.assertEqual(guest.headers['Cache-Control'],'private, no-store')
        self.assertEqual([x['corrected'] for x in guest.json['items']],['After edit public'])
        member=self.client.get(feed,headers={'X-Test-Member':'alice'}).json['items']
        self.assertEqual({x['corrected'] for x in member},{'After edit public'})
        for item in member:
            self.assertEqual(set(item),{'day','corrected','visibility','shared_at','display_name','topic_title','post_key','can_delete','edit_entry_id','likes','liked','comments'})
            self.assertTrue(item['can_delete'])
            self.assertEqual(item['edit_entry_id'],item['day'])
        self.assertEqual(self.post(action='save',original='Before edit public revised').status_code,200)
        # A shared journal stays shared while it is edited, and readers keep the saved text (owner request, December 31, 2026).
        self.assertEqual(self.get().json['items'][0]['visibility'],'public')
        kept,=self.client.get(feed).json['items']
        self.assertEqual((kept['corrected'],kept['post_key']),('After edit public',original['post_key']))
        self.assertEqual(self.publish().status_code,200)
        self.assertEqual(self.client.get(feed).json['items'][0]['corrected'],'Before edit public revised')
        self.assertEqual(self.publish(visibility='private').status_code,200)
        self.assertEqual(self.client.get(feed).json['items'],[])
        with self.db() as c:
            c.execute("UPDATE private_diary SET corrected='After edit revised' WHERE owner='alice'")
        self.assertEqual(self.post(action='save',original='Before edit public revised',visibility='private').status_code,200)
        self.assertEqual(self.get().json['items'][0]['corrected'],'After edit revised')
        self.assertEqual(self.client.get(feed).json['items'],[])
        self.assertEqual(self.post('bob',action='delete').status_code,200)
        self.assertEqual(self.client.get(feed,headers={'X-Test-Member':'alice'}).json['items'],[])


    def test_public_post_delete_only_own_entry_keeps_private_journal(self):
        feed='/api/diary/community'
        deletion=feed+'/delete'
        alice={'X-Test-Member':'alice'}
        bob={'X-Test-Member':'bob'}
        teacher={'X-Test-Teacher':'1'}
        self.post(action='save',original='Alice original')
        self.post('bob',action='save',original='Bob original')
        with self.db() as c:
            c.execute("UPDATE private_diary SET corrected='Alice corrected',feedback='Private feedback' WHERE owner='alice'")
        self.assertEqual(self.publish().status_code,200)
        self.assertEqual(self.publish('bob').status_code,200)
        saved=self.client.post('/api/student/diary',json=dict(action='save',original='Teacher original'),headers=teacher)
        self.assertEqual(saved.status_code,200)
        self.assertEqual(self.client.post('/api/student/diary',json=dict(action='publish',visibility='public',share_consent=True,updated=saved.json['item']['updated']),headers=teacher).status_code,200)
        for viewer, own in (({},None),(alice,'Alice corrected'),(bob,'Bob original'),(teacher,'Teacher original')):
            items=self.client.get(feed,headers=viewer).json['items']
            self.assertEqual([row['corrected'] for row in items if row['can_delete']], [own] if own else [])
            self.assertTrue(all('owner' not in row for row in items))
            self.assertEqual([row['corrected'] for row in items if 'edit_entry_id' in row], [own] if own else [])
        posts={row['corrected']:row['post_key'] for row in self.client.get(feed).json['items']}
        key=posts['Alice corrected']
        self.assertEqual(self.client.post(deletion,json={'post':key}).status_code,403)
        for identity in (bob,teacher):
            self.assertEqual(self.client.post(deletion,json={'post':key},headers=identity).status_code,404)
        self.assertEqual(self.client.post(deletion,json={'post':[]},headers=alice).status_code,400)
        self.assertEqual(self.client.post(deletion,json={'post':key},headers=alice).status_code,200)
        self.assertEqual(self.client.post(deletion,json={'post':key},headers=alice).status_code,404)
        self.assertEqual({row['corrected'] for row in self.client.get(feed).json['items']},{'Bob original','Teacher original'})
        entry=self.get().json['items'][0]
        self.assertEqual((entry['visibility'],entry['original'],entry['corrected'],entry['feedback']),('private','Alice original','Alice corrected','Private feedback'))
        self.assertEqual(self.client.get(feed+'/comments?post='+key).status_code,404)
        self.assertEqual(self.client.post(deletion,json={'post':posts['Teacher original']},headers=teacher).status_code,200)
        self.assertEqual(self.client.get('/api/student/diary',headers=teacher).json['items'][0]['visibility'],'private')

    def test_teacher_diary_public_and_private(self):
        path='/api/student/diary'
        feed='/api/diary/community'
        headers={'X-Test-Teacher':'1'}
        saved=self.client.post(path,json={'action':'save','original':'Teacher private draft'},headers=headers)
        self.assertEqual(saved.status_code,200)
        self.assertEqual(self.client.get(feed).json['items'],[])
        self.assertEqual(self.get('alice').json['items'],[])
        publish={'action':'publish','visibility':'public','updated':saved.json['item']['updated']}
        self.assertEqual(self.client.post(path,json=publish,headers=headers).status_code,403)
        self.assertEqual(self.client.post(path,json=dict(publish,share_consent=True),headers=headers).status_code,200)
        item=self.client.get(feed).json['items'][0]
        self.assertEqual(item['display_name'],'Blissful')
        self.assertEqual(item['corrected'],'Teacher private draft')
        comments='/api/diary/community/comments'
        data={'post':item['post_key'],'action':'add','text':'Welcome!'}
        result=self.client.post(comments,json=data,headers=headers)
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json['comments'][0]['display_name'],'Blissful')
        self.assertEqual(self.client.post(comments,json=dict(data,text='Thank you!'),headers={'X-Test-Member':'alice'}).status_code,200)
        self.assertEqual(self.client.post(path,json={'action':'publish','visibility':'private'},headers=headers).status_code,200)
        self.assertEqual(self.client.get(feed).json['items'],[])
        self.assertEqual(self.client.get(comments+'?post='+item['post_key']).status_code,404)

    def test_shared_diary_name_collision_rules(self):
        with self.db() as c:
            c.execute("UPDATE students SET english_first_name='Emma',english_last_name='Kim' WHERE id='alice'")
            c.execute("UPDATE students SET english_first_name='Grace',english_last_name='Lee' WHERE id='bob'")
        self.post(action='save',original='Private draft')
        with self.db() as c:
            c.execute("UPDATE private_diary SET corrected='Edited text' WHERE owner='alice'")
        self.assertEqual(self.publish().status_code,200)
        feed='/api/diary/community'
        def label():
            return self.client.get(feed).json['items'][0]['display_name']
        self.assertEqual(label(),'Emma')
        with self.db() as c:
            c.execute("UPDATE students SET english_first_name='emma',english_last_name='Lee' WHERE id='bob'")
        self.assertEqual(label(),'Emma K')
        with self.db() as c:
            c.execute("UPDATE students SET english_last_name='Kang' WHERE id='bob'")
            c.execute("UPDATE students SET english_middle_initial='HJ' WHERE id='alice'")
        self.assertEqual(label(),'Emma HJ K')
        with self.db() as c:c.execute("UPDATE students SET name='Private',nickname='Sunny',nickname_key='sunny' WHERE id='alice'")
        self.assertEqual(label(),'Sunny')
        self.assertNotIn('real_name',self.client.get(feed).json['items'][0])
        # An existing nickname is never repeated by another member's first name.
        with self.db() as c:
            c.execute("UPDATE students SET nickname=NULL,nickname_key=NULL WHERE id='alice'")
            c.execute("UPDATE students SET english_first_name='Grace',nickname='Emma',nickname_key='emma' WHERE id='bob'")
        self.assertEqual(label(),'Emma K')
        self.assertNotIn('owner',self.client.get(feed).json['items'][0])

    def test_teacher_only_sharing_is_not_visible_to_members(self):
        import hashlib
        self.post(action='save',original='Private draft')
        self.assertEqual(self.publish(visibility='teacher_only',consent=False).status_code,400)
        self.assertEqual(self.publish(visibility='teacher_only').status_code,400)
        self.assertEqual(self.get().json['items'][0]['visibility'],'private')
        self.legacy_teacher_share()
        self.assertEqual(self.get().json['items'][0]['visibility'],'private')
        feed='/api/diary/community'
        teacher='/api/admin/diary/shared'
        headers={'X-Test-Member':'bob'}
        teacher_headers={'X-Test-Teacher':'1'}
        self.assertEqual(self.client.get(feed,headers=headers).json['items'],[])
        self.assertEqual(self.client.get(feed).json['items'],[])
        for identity in (headers, {}, teacher_headers):
            self.assertEqual(self.client.get(teacher,headers=identity).status_code,404)
            self.assertEqual(self.client.get(teacher+'/image?post='+'a'*64,headers=identity).status_code,404)
        key=hashlib.sha256(b'diary-post:alice:2026-12-15').hexdigest()
        self.assertEqual(self.client.get('/api/diary/community/comments?post='+key,headers=headers).status_code,404)
        self.assertEqual(self.client.get('/api/diary/community/image?post='+key,headers=headers).status_code,404)
        self.assertEqual(self.publish(visibility='public').status_code,200)
        self.assertEqual(self.get().json['items'][0]['visibility'],'public')
        self.assertEqual(self.client.get(feed).json['items'][0]['corrected'],'Private draft')
        self.assertEqual(self.client.get(teacher,headers=teacher_headers).status_code,404)
        self.assertEqual(self.publish(visibility='private').status_code,200)
        self.assertEqual(self.client.get(teacher,headers=teacher_headers).status_code,404)
        with self.db() as c:
            c.execute("UPDATE private_diary SET corrected='Edited diary' WHERE owner='alice'")
            c.execute("INSERT INTO diary_sharing VALUES('alice','2026-12-15','member_only','2026-12-15T12:00:00')")
        self.assertEqual(self.get().json['items'][0]['visibility'],'private')
        self.assertEqual(self.client.get(feed,headers=headers).json['items'],[])
        self.assertEqual(self.client.get(teacher,headers=teacher_headers).status_code,404)

    def test_community_date_search_preserves_order_and_visibility(self):
        self.post(action='save',day='2026-12-14',original='Earlier draft')
        self.post(action='save',day='2026-12-15',original='New draft')
        self.post('bob',action='save',day='2026-12-14',original='Member draft')
        with self.db() as c:
            c.execute("UPDATE private_diary SET corrected=original||' edited'")
        self.assertEqual(self.publish(day='2026-12-14').status_code,200)
        self.assertEqual(self.publish(day='2026-12-15').status_code,200)
        self.legacy_teacher_share('bob','2026-12-14')
        with self.db() as c:
            c.execute("UPDATE diary_sharing SET shared_at='2026-12-14T09:00:00' WHERE day='2026-12-14'")
            c.execute("UPDATE diary_sharing SET shared_at='2026-12-15T09:00:00' WHERE day='2026-12-15'")
        feed='/api/diary/community'
        self.assertEqual([r['day'] for r in self.client.get(feed).json['items']],['2026-12-15','2026-12-14'])
        self.assertEqual([r['corrected'] for r in self.client.get(feed+'?day=2026-12-14').json['items']],['Earlier draft edited'])
        member=self.client.get(feed+'?day=2026-12-14',headers={'X-Test-Member':'alice'}).json['items']
        self.assertEqual({r['corrected'] for r in member},{'Earlier draft edited'})
        self.assertEqual(self.client.get(feed+'?day=2026-12-16').status_code,400)

    def test_multiple_same_day_entries_keep_content_sharing_and_recordings_separate(self):
        import base64
        import wave
        from PIL import Image
        day='2026-12-15'
        first=day+'~'+'a'*32
        second=day+'~'+'b'*32
        picture=BytesIO()
        Image.new('RGB',(4,4),'red').save(picture,format='PNG')
        image=base64.b64encode(picture.getvalue()).decode()
        self.assertEqual(self.post(action='save',day=day,original='Legacy').status_code,200)
        self.assertEqual(self.post(action='save',day=day,entry_id=first,title='Morning',original='Morning entry',image=image).status_code,200)
        saved=self.post(action='save',day=day,entry_id=second,title='Evening',original='Evening entry')
        self.assertEqual(saved.status_code,200)
        self.assertEqual(saved.json['item']['entry_id'],second)
        self.assertEqual(self.post(action='save',day=day,entry_id=second,title='Evening',original='Evening edited').status_code,200)
        self.assertEqual(self.post(action='save',day=day,entry_id='2026-12-14~'+'a'*32,original='Wrong day').status_code,400)
        self.assertEqual(self.post(action='save',day=day,entry_id='bad',original='Invalid').status_code,400)
        def entries():
            return {x['entry_id']:x for x in self.get().json['items']}
        current=entries()
        self.assertEqual(set(current),{day,first,second})
        self.assertEqual({x['day'] for x in current.values()},{day})
        self.assertEqual(current[first]['original'],'Morning entry')
        self.assertEqual(current[second]['original'],'Evening edited')
        self.assertEqual(current[day]['original'],'Legacy')
        self.assertEqual(self.client.get(current[first]['image_url'],headers={'X-Test-Member':'alice'}).status_code,200)
        self.assertEqual(self.client.get(current[first]['image_url'],headers={'X-Test-Member':'bob'}).status_code,404)
        self.assertNotIn('image_url',current[second])
        audio=BytesIO()
        with wave.open(audio,'wb') as wav:
            wav.setparams((1,2,16000,0,'NONE','not compressed'))
            wav.writeframes(bytes(320))
        headers={'X-Test-Member':'alice'}
        recordings='/api/student/diary/recordings'
        response=self.client.post(recordings,headers=headers,json=dict(action='save',day=day,entry_id=first,consent=True,reference='Morning',audio=base64.b64encode(audio.getvalue()).decode()))
        self.assertEqual(response.status_code,200,response.json)
        ident=response.json['items'][0]['id']
        self.assertEqual(self.client.get(recordings+'?day='+day+'&entry_id='+second,headers=headers).json['items'],[])
        self.assertEqual(self.client.post(recordings,headers=headers,json=dict(action='delete',day=day,entry_id=second,id=ident)).status_code,404)
        self.assertEqual(entries()[first]['recording_count'],1)
        for key in (first,second):
            item=entries()[key]
            self.assertEqual(self.post(action='publish',day=day,entry_id=key,visibility='public',share_consent=True,updated=item['updated']).status_code,200)
        feed='/api/diary/community?day='+day
        posts=self.client.get(feed).json['items']
        self.assertEqual({p['corrected'] for p in posts},{'Morning entry','Evening edited'})
        self.assertEqual({p['day'] for p in posts},{day})
        self.assertEqual(len({p['post_key'] for p in posts}),2)
        self.assertTrue(all('edit_entry_id' not in post for post in posts))
        owned=self.client.get(feed,headers=headers).json['items']
        self.assertEqual({p['corrected']:p['edit_entry_id'] for p in owned},{'Morning entry':first,'Evening edited':second})
        morning=next(p for p in posts if p['corrected']=='Morning entry')
        evening=next(p for p in posts if p['corrected']=='Evening edited')
        comments='/api/diary/community/comments'
        self.assertEqual(self.client.post(comments,headers=headers,json=dict(post=morning['post_key'],action='add',text='First comment')).status_code,200)
        self.assertEqual(self.client.get(comments+'?post='+evening['post_key']).json['comments'],[])
        self.legacy_teacher_share(day=second)
        self.assertEqual([x['corrected'] for x in self.client.get(feed).json['items']],['Morning entry'])
        self.assertEqual(self.client.get('/api/admin/diary/shared',headers={'X-Test-Teacher':'1'}).status_code,404)
        self.assertEqual(entries()[second]['original'],'Evening edited')
        self.assertEqual(self.post('bob',action='delete',day=day,entry_id=first).status_code,200)
        self.assertIn(first,entries())
        self.assertEqual(self.post(action='delete',day=day,entry_id=first).status_code,200)
        self.assertEqual(set(entries()),{day,second})
        self.assertEqual(self.client.get('/api/student/diary/recordings/audio?id='+ident,headers=headers).status_code,404)
        self.assertEqual(self.client.get(comments+'?post='+morning['post_key']).status_code,404)
        self.assertEqual(entries()[second]['visibility'],'private')

    def test_save_and_delete(self):
        self.post(action='save',original='Hello')
        self.post(action='save',original='Changed')
        self.assertEqual([r['original'] for r in self.get().json['items']],['Changed'])
        self.assertEqual(self.post(action='delete').status_code,200)
        self.assertEqual(self.get().json['items'],[])

    def test_diary_rich_formatting_is_private_and_sanitized(self):
        rich=['<b>Hello</b> <i style="color:#aabbcc;background-color:#fff1a8" onclick="bad()">world</i><img src="https://example.invalid/x">','']
        saved=self.post(action='save',original='Hello world',rich=rich)
        self.assertEqual(saved.status_code,200)
        html=saved.json['item']['rich'][0]
        self.assertIn('<b>Hello</b>',html)
        self.assertIn('background-color:#fff1a8',html)
        self.assertNotIn('onclick',html)
        self.assertNotIn('<img',html)
        self.assertEqual(self.get().json['items'][0]['rich'][0],html)
        self.assertEqual(self.get('bob').json['items'],[])
        self.assertEqual(self.post(action='save',original='Hello world',rich=['x']).status_code,400)
        self.assertEqual(self.post(action='save',original='New text').status_code,200)
        self.assertIsNone(self.get().json['items'][0]['rich'])

    def test_journal_inline_decorations_are_safe_and_require_explicit_publication(self):
        from PIL import Image
        import base64
        f=BytesIO()
        Image.new('RGB',(8,8),'#abcdee').save(f,format='PNG')
        src='data:image/png;base64,'+base64.b64encode(f.getvalue()).decode()
        rich=['Hello <span data-journal-sticker="bounce" data-journal-placement="780,650,240,15,1000,2" onclick="evil()"></span> world'
              +f'<img src="{src}" data-journal-photo="left" data-journal-placement="300,600,400,30,1333,1" onerror="evil()">'
              +'<img src="https://example.invalid/x" data-journal-photo="wide">'
              +'<span data-journal-sticker="unknown"></span>', '']
        design={'layout':'sunset','font':'serif','ratio':'post','photo':'fit'}
        response=self.post(action='save',original='Hello world',rich=rich,design=design)
        self.assertEqual(response.status_code,200)
        item=response.json['item']
        self.assertEqual(item['original'],'Hello world')
        clean=item['rich'][0]
        self.assertIn('data-journal-sticker="bounce"',clean)
        self.assertIn('data-journal-photo="left"',clean)
        self.assertIn('data-journal-placement="780,650,240,15,1000,2"',clean)
        self.assertIn('data-journal-placement="300,600,400,30,1333,1"',clean)
        for unwanted in ('onclick','onerror','example.invalid','unknown'):
            self.assertNotIn(unwanted,clean)
        self.assertEqual(self.get('bob').json['items'],[])
        self.assertEqual(self.client.get('/api/diary/community').json['items'],[])
        kwargs=dict(action='publish',visibility='member_only',share_consent=True,
                    updated=item['updated'],card_design=design,manual_review=True)
        self.assertEqual(self.post(**kwargs).status_code,200)
        feed='/api/diary/community'
        self.assertNotIn('journal_rich',self.client.get(feed,headers={'X-Test-Member':'bob'}).json['items'][0])
        self.assertEqual(self.post(**kwargs,rich_presentation=True).status_code,200)
        self.assertEqual(self.client.get(feed).json['items'],[])
        shared=self.client.get(feed,headers={'X-Test-Member':'bob'}).json['items'][0]
        self.assertEqual(shared['journal_rich'],item['rich'])
        self.assertEqual(shared['card_design']['layout'],'sunset')
        self.assertEqual(self.post(**{**kwargs,'manual_review':False},rich_presentation=True).status_code,400)
        self.assertEqual(self.post(action='save',original='Updated',rich=['Updated','']).status_code,200)
        kept,=self.client.get(feed,headers={'X-Test-Member':'bob'}).json['items']
        self.assertEqual((kept['corrected'],kept['journal_rich'],kept['visibility']),(shared['corrected'],item['rich'],'member_only'))
        self.assertEqual(self.client.get(feed).json['items'],[])

    def test_readers_keep_the_saved_journal_until_its_writer_saves_again(self):
        import base64
        from PIL import Image
        from studio_diary_community import latest_shared, recent_shared, shared_story
        def picture(color):
            buffer=BytesIO();Image.new('RGB',(3,3),color).save(buffer,format='PNG')
            return base64.b64encode(buffer.getvalue()).decode()
        clip=dict(track='winter',start=20,length=15)
        design=dict(layout='lined',font='serif',ratio='square',photo='fit',**clip)
        feed='/api/diary/community'
        self.post(action='save',original='Saved words.',title='Saved title',rich=['<b>Saved words.</b>',''],image=picture('red'),design=design)
        def share(visibility='public'):
            row=self.get().json['items'][0]
            self.assertEqual(self.post(action='publish',visibility=visibility,share_consent=True,manual_review=True,
                                       rich_presentation=visibility!='private',updated=row['updated']).status_code,200)
        def readers():
            item,=self.client.get(feed).json['items']
            photo=self.client.get(item['image_url']).data if 'image_url' in item else None
            with self.db() as c:
                day='2026-12-15'
                near=latest_shared(c,['alice'],'bob',day)['alice'];story=shared_story(c,item['post_key'],'alice','bob',day)
                return (item['corrected'],item['topic_title'],item.get('journal_rich'),item.get('music'),photo,near['text'],near['title'],
                        story['text'],story['title'],story.get('music'),recent_shared(c,'alice','bob',day)[0]['title'])
        share()
        saved=readers()
        self.assertEqual(saved[:4],('Saved words.','Saved title',['<b>Saved words.</b>',''],clip))
        # Words, title, picture and song of an edit in progress stay with the writer.
        for words in ('Half a sent','Half a sentence typed'):
            self.post(action='save',original=words,title='New title',rich=[words,''],image=picture('blue'),design=dict(design,start=5))
            self.assertEqual(readers(),saved)
        self.post(action='design',design=dict(design,track='morning',start=2,length=10))
        self.assertEqual(readers(),saved)
        mine=self.get().json['items'][0]
        self.assertEqual((mine['original'],mine['custom_title'],mine['visibility']),('Half a sentence typed','New title','public'))
        share()
        fresh=readers()
        self.assertEqual(fresh[:4],('Half a sentence typed','New title',['Half a sentence typed',''],dict(track='morning',start=2,length=10)))
        self.assertNotEqual(fresh[4],saved[4])
        # A picture added or taken off waits for the save too.
        self.post(action='save',original='Third',image='')
        self.assertEqual(readers(),fresh)
        share();self.assertIsNone(readers()[4])
        self.post(action='save',original='Third',image=picture('red'))
        self.assertIsNone(readers()[4])
        # Nothing of a kept version outlives the sharing or the entry.
        for end in (lambda:share('private'),lambda:self.post(action='delete')):
            end()
            with self.db() as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_saved_versions').fetchone()[0],0)
                self.assertEqual(c.execute("SELECT COUNT(*) FROM diary_images WHERE scope='shared'").fetchone()[0],0)
            self.assertEqual(self.client.get(feed).json['items'],[])
            self.post(action='save',original='Again');share();self.post(action='save',original='Again, edited',image=picture('red'))

    def test_inline_sticker_sizes_are_bounded_and_exclusive_with_free_placement(self):
        from studio_diary_rich import clean_diary_rich
        def clean(value,extra=''):
            mark=f'<span data-journal-sticker="flower" data-journal-size="{value}" {extra}></span>'
            return clean_diary_rich(['',mark])[1]
        for size in (44,72,120):
            self.assertIn(f'data-journal-size="{size}"',clean(size))
        for value in ('',43,121,'93px','99.9','3e2','88; color:red'):
            self.assertNotIn('data-journal-size',clean(value))
        for placement in ('100,500,80,45','100,500,210,15,1000,2'):
            result=clean(50,f'data-journal-placement="{placement}"')
            self.assertIn(placement,result)
            self.assertNotIn('data-journal-size',result)

    def test_new_sport_stickers_and_flow_modes_are_allowlisted(self):
        from studio_diary_rich import clean_diary_rich, JOURNAL_STICKERS
        from pathlib import Path
        ids = [name for name in JOURNAL_STICKERS if name.startswith('sport-')]
        self.assertEqual(len(ids), 16)
        root = Path(__file__).resolve().parents[1]
        for id in ids:
            self.assertTrue((root / 'static/journal/art' / (id + '.webp')).is_file())
        def clean(extra):
            return clean_diary_rich([f'Before <span data-journal-sticker="sport-freestyle" {extra}></span> after',''])[0]
        for side in ('left','center','right'):
            flow=side+',260,15,500'
            self.assertIn(f'data-journal-flow="{flow}"', clean(f'data-journal-flow="{flow}"'))
        for bad in ('left,49,0,0','center,901,0,0','right,260,360,0','left,260,0,1001','left,260,0,0; color:red'):
            self.assertNotIn('data-journal-flow',clean(f'data-journal-flow="{bad}"'))
        placement='500,500,200,0,1000,1'
        value=clean(f'data-journal-placement="{placement}" data-journal-header="" data-journal-mode="overlay" data-journal-flow="center,260,0,500"')
        self.assertIn('data-journal-header=""',value)
        self.assertIn('data-journal-mode="overlay"',value)
        self.assertNotIn('data-journal-flow',value)
        self.assertNotIn('data-journal-mode',clean('data-journal-mode="malicious"'))
        self.assertNotIn('data-journal-header',clean('data-journal-header=""'))

    def test_journal_inline_media_budget_across_rich_fragments(self):
        from studio_diary_rich import clean_diary_rich
        from PIL import Image
        import base64
        f=BytesIO(); Image.new('RGB',(2,2)).save(f,format='PNG')
        image='<img data-journal-photo="wide" src="data:image/png;base64,'+base64.b64encode(f.getvalue()).decode()+'">'
        sticker='<span data-journal-sticker="bear"></span>'
        sanitized=clean_diary_rich([image*2+sticker*20,image*2+sticker*20])
        self.assertEqual(''.join(sanitized).count('data-journal-photo'),3)
        self.assertEqual(''.join(sanitized).count('data-journal-sticker'),30)
        with self.assertRaises(ValueError):
            clean_diary_rich(['a'*480001,''])


class JournalSocialTests(unittest.TestCase):
    """No booking, payment, Reader or lesson tables required."""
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
                   id='comment', text='Hi', created='time', likes=2, liked=0, comments=1)
        for viewer in (None, 'b', 'a'):
            item = feed_item(row, viewer, 'A')
            self.assertEqual(item.pop('edit_entry_id', None), row['day'] if viewer == 'a' else None)
            self.assertEqual(item['can_delete'], viewer == 'a')
            self.assertEqual(set(item), {'day','corrected','visibility','shared_at','topic_title',
                                         'display_name','can_delete','post_key','likes','liked','comments'})
            comment = comment_item(row, viewer, 'A', moderator=False)
            self.assertEqual(comment['can_delete'], viewer == 'a')
            self.assertEqual(set(comment), {'id','display_name','text','created','likes','liked','can_delete'})
        self.assertTrue(comment_item(row, 'mod', 'A', moderator=True)['can_delete'])


if __name__=='__main__':
    unittest.main()
