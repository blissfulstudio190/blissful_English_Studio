"""Stories, the question of the day and the members' page: who may see what, and for how long."""
import base64
from io import BytesIO
import json
import time

from tests.test_launch_readiness import LaunchReadiness as Fixture


class StoriesAndQuestions(Fixture):
    def setUp(self):
        super().setUp()
        with self.studio.db() as c:
            for table in ('friend_messages', 'friend_pairs', 'garden_comments', 'garden_water', 'stories', 'daily_answers', 'daily_questions',
                          'daily_question_goal', 'community_reports', 'shared_notes', 'site_notification_dismissals'):
                c.execute('DELETE FROM ' + table)
            c.execute("DELETE FROM studio_items WHERE owner IN ('student_a','student_b') AND kind IN ('vocab','scrap','mistake')")
        self.a, self.b, self.guest = self.member(), self.member('student_b'), self.studio.app.test_client()
        self.t = self.teacher()
        self.one, self.two = (self.call(x, 'friends', 'list')['code'] for x in (self.a, self.b))
        for x in (self.a, self.b):
            self.call(x, 'friends', 'scope', audience='public')

    def call(self, client, path, action, status=200, **extra):
        response = self.post(client, '/api/' + path, dict(action=action, **extra))
        self.assertEqual(response.status_code, status, response.data)
        return response.json

    def neighbors(self):
        self.call(self.a, 'friends', 'request', code=self.two)
        self.call(self.b, 'friends', 'accept', code=self.one)

    def stories(self, client):
        return [s for g in self.call(client, 'stories', 'list')['groups'] for s in g['stories'] if s['kind'] != 'question']

    def notices(self, client, target):
        return [r for r in client.get('/api/studio/notification-center').json['items'] if r['target'] == target]

    def test_question_opens_answers_only_after_ones_own_and_waters_once(self):
        ask = lambda client, action, status=200, **extra: self.call(client, 'daily-question', action, status, **extra)
        ask(self.guest, 'today', 403)
        first = ask(self.a, 'today')
        self.assertFalse(first['answered'])
        self.assertNotIn('answers', first)
        self.assertNotIn('counts', first)
        for bad in (dict(), dict(choice=9), dict(choice=True), dict(text='x' * 201), dict(text='Hi', audience='all'), dict(choice='1')):
            ask(self.a, 'answer', 400, **bad)
        ask(self.b, 'answer', text='Only for you.', audience='teacher')
        mine = ask(self.a, 'answer', choice=1)
        self.assertEqual((mine['answered'], mine['choice'], mine['counts'][1], mine['total'], mine['answers']), (True, 1, 1, 2, []))
        ask(self.a, 'answer', choice=2)
        self.assertEqual(ask(self.a, 'today')['choice'], 1)
        water = self.call(self.a, 'friends', 'waterers')['people']
        self.assertEqual([(p['name'], p['times']) for p in water], [('오늘의 질문', 1)])
        self.assertEqual(self.notices(self.a, 'waterers'), [])
        # The teacher reads every line, with its writer. Members see only what was opened to them.
        seen = ask(self.t, 'today')['answers']
        self.assertEqual([(x['text'], x['audience']) for x in seen], [('Only for you.', 'teacher')])
        ask(self.t, 'heart', id=seen[0]['id'], liked=True)
        self.assertEqual(self.notices(self.b, 'daily_question')[0]['detail'], 'Only for you.')
        ask(self.a, 'heart', 404, id=seen[0]['id'], liked=True)
        ask(self.a, 'erase', 404, id=seen[0]['id'])
        ask(self.b, 'erase', id=seen[0]['id'])
        self.assertEqual(ask(self.t, 'today')['total'], 2)

    def test_hidden_names_blocks_and_the_shared_goal(self):
        ask = lambda client, action, status=200, **extra: self.call(client, 'daily-question', action, status, **extra)
        self.assertEqual(ask(self.a, 'today')['goal'], 5)
        ask(self.a, 'week', 403)
        ask(self.b, 'save', 403, goal=1)
        ask(self.t, 'save', goal=2)
        ask(self.b, 'answer', text='A secret line', audience='hidden')
        d = ask(self.a, 'answer', choice=0)
        self.assertEqual([(x['name'], x['text']) for x in d['answers']], [('이름 숨김', 'A secret line')])
        self.assertTrue(d['party'])
        self.assertTrue(self.a.get('/api/studio/garden').json['party'])
        self.assertNotEqual(ask(self.t, 'today')['answers'][0]['name'], '이름 숨김')
        ask(self.a, 'report', id=d['answers'][0]['id'], reason='abuse')
        report = self.call(self.t, 'friends', 'reports')['items'][0]
        self.assertEqual((report['kind'], report['text']), ('answer', 'A secret line'))
        self.call(self.t, 'friends', 'decide', kind='answer', target=report['target'], remove=True)
        self.assertEqual(ask(self.a, 'today')['answers'], [])
        self.assertEqual(ask(self.a, 'today')['total'], 2)

    def test_teacher_edits_only_unanswered_days(self):
        ask = lambda client, action, status=200, **extra: self.call(client, 'daily-question', action, status, **extra)
        week = ask(self.t, 'week')
        today = next(d for d in week['days'] if d['day'] == week['today'])
        new = dict(day=today['day'], q='Tea or juice?', ko='', starter='I like', choices=[['🍵', 'Tea'], ['🧃', 'Juice']])
        ask(self.t, 'save', days=[new])
        self.assertEqual(ask(self.a, 'today')['q'], 'Tea or juice?')
        for bad in (dict(new, q=''), dict(new, choices=[['', 'One']]), dict(new, day='2020-01-01'), dict(new, choices='x'), None):
            ask(self.t, 'save', 400, days=[bad])
        ask(self.a, 'answer', choice=1)
        ask(self.t, 'save', 409, days=[dict(new, q='Changed?')])
        self.assertFalse(next(d for d in ask(self.t, 'week')['days'] if d['day'] == today['day'])['editable'])

    def test_stories_follow_their_audience_and_end_after_a_day(self):
        from studio_items import studio_save
        self.call(self.guest, 'stories', 'list', 403)
        groups = self.call(self.a, 'stories', 'list')['groups']
        self.assertEqual([(g['name'], g['stories'][0]['kind']) for g in groups], [('스튜디오', 'question')])
        with self.studio.db() as c:
            word = studio_save(c, 'vocab', 'student_b', dict(expression='bloom', meaning='꽃이 피다', folder='secret'))
            c.commit()
        self.call(self.a, 'stories', 'post', 400, kind='word', item=word)
        for bad in (dict(kind='weather', weather='x'), dict(kind='weather', weather=[]), dict(kind='choice', choice=99), dict(kind='note', text='Hi'),
                    dict(kind='answer'), dict(kind='blank', blank=0, text=''), dict(kind='zzz'), dict(kind='photo', word='sea', photo='data:image/jpeg;base64,AAAA')):
            self.call(self.b, 'stories', 'post', 400, **bad)
        self.call(self.b, 'stories', 'post', kind='word', item=word)
        self.call(self.b, 'stories', 'post', kind='garden', audience='members')
        self.assertEqual([s['kind'] for s in self.stories(self.a)], ['garden'])
        self.neighbors()
        shown = self.stories(self.a)
        self.assertEqual([s['kind'] for s in shown], ['word', 'garden'])
        self.assertEqual(shown[0]['payload'], dict(expression='bloom', meaning='꽃이 피다'))
        self.assertNotIn('reactions', shown[0])
        self.assertEqual([s['kind'] for s in self.stories(self.t)], ['garden'])
        # One quiet reaction reaches the owner; there is no number of viewers anywhere.
        ident = shown[0]['id']
        self.call(self.a, 'stories', 'react', 400, id=ident, emoji='💩')
        self.call(self.a, 'stories', 'react', id=ident, emoji='👏')
        self.assertEqual([r['emoji'] for r in self.stories(self.b)[0]['reactions']], ['👏'])
        self.assertIn('👏', self.notices(self.b, 'stories')[0]['detail'])
        self.call(self.a, 'stories', 'delete', 403, id=ident)
        self.call(self.a, 'friends', 'block', code=self.two)
        self.assertEqual((self.stories(self.a), self.stories(self.b)[0]['id']), ([], ident))
        self.call(self.a, 'friends', 'unblock', code=self.two)
        with self.studio.db() as c:
            c.execute('UPDATE stories SET expires=?', (time.time() - 1,))
        self.assertEqual(self.stories(self.b), [])
        self.call(self.b, 'stories', 'react', 404, id=ident, emoji='👏')
        self.call(self.t, 'stories', 'post', kind='weather', weather='sunny')
        with self.studio.db() as c:
            self.assertEqual(c.execute("SELECT (SELECT COUNT(*) FROM stories WHERE owner='student_b')+(SELECT COUNT(*) FROM story_reactions)').fetchone()[0], 0)

    def test_photo_story_drops_location_and_stays_with_its_viewers(self):
        from PIL import Image
        picture, exif = Image.new('RGB', (2000, 1000), '#88aacc'), Image.Exif()
        exif[0x010F] = 'SecretCamera'
        out = BytesIO()
        picture.save(out, 'JPEG', exif=exif)
        self.assertIn(b'SecretCamera', out.getvalue())
        photo = 'data:image/jpeg;base64,' + base64.b64encode(out.getvalue()).decode()
        self.call(self.b, 'stories', 'post', kind='photo', word='peaceful', photo=photo, audience='members')
        ident = self.stories(self.a)[0]['id']
        got = self.a.get('/api/stories/photo?id=' + ident)
        self.assertNotIn(b'SecretCamera', got.data)
        self.assertEqual(Image.open(BytesIO(got.data)).size, (1280, 640))
        self.assertEqual(self.guest.get('/api/stories/photo?id=' + ident).status_code, 404)
        # A reported one waits out of sight for the teacher, then goes for good.
        self.call(self.a, 'stories', 'report', id=ident, reason='privacy')
        with self.studio.db() as c:
            c.execute('UPDATE stories SET expires=?', (time.time() - 1,))
        self.assertEqual(self.stories(self.a), [])
        self.assertEqual(self.a.get('/api/stories/photo?id=' + ident).status_code, 404)
        self.assertEqual(self.t.get('/api/stories/photo?id=' + ident).status_code, 200)
        self.call(self.t, 'friends', 'decide', kind='story', target=ident, remove=True)
        self.assertEqual(self.t.get('/api/stories/photo?id=' + ident).status_code, 404)

    def test_choice_votes_and_teacher_story(self):
        self.call(self.t, 'stories', 'post', kind='choice', choice=0)
        story = self.stories(self.a)[0]
        self.assertNotIn('votes', story)
        self.call(self.a, 'stories', 'vote', 400, id=story['id'], choice=2)
        self.call(self.a, 'stories', 'vote', id=story['id'], choice=1)
        self.call(self.a, 'stories', 'vote', id=story['id'], choice=0)
        self.assertEqual(self.stories(self.a)[0]['votes'], [0, 1])
        self.call(self.a, 'stories', 'report', 400, id=story['id'], reason='spam')

    def test_profile_shelf_together_days_and_comment_marks(self):
        from studio_items import studio_save
        with self.studio.db() as c:
            studio_save(c, 'vocab', 'student_a', dict(expression='steady', meaning='꾸준한'))
            for day in ('2026-01-01', '2026-01-02', '2026-01-03'):
                c.execute('INSERT INTO garden_water VALUES(?,?,?)', ('student_a', day, 'student_b'))
                if day != '2026-01-03':
                    c.execute('INSERT INTO garden_water VALUES(?,?,?)', ('student_b', day, 'student_a'))
            c.commit()
        visit = self.call(self.b, 'friends', 'visit', code=self.one)
        self.assertEqual((visit['together'], visit['notes']['vocab']), (2, []))
        self.call(self.a, 'shared-notes', 'audience', kind='vocab', audience='members')
        self.assertEqual(self.call(self.b, 'friends', 'visit', code=self.one)['notes']['vocab'][0]['expression'], 'steady')
        guest = self.call(self.guest, 'friends', 'visit', code=self.one)
        self.assertFalse({'notes', 'journals', 'together'} & set(guest))
        for text in ('First', 'Second'):
            self.call(self.b, 'friends', 'comment', code=self.one, text=text)
        second = self.call(self.a, 'friends', 'comments', code=self.one)['comments'][1]['id']
        self.call(self.b, 'friends', 'pin', 403, code=self.one, id=second, on=True)
        self.call(self.a, 'friends', 'like', code=self.one, id=second, on=True)
        rows = self.call(self.a, 'friends', 'pin', code=self.one, id=second, on=True)['comments']
        self.assertEqual([(r['text'], r['likes'], r['pinned']) for r in rows], [('Second', 1, True), ('First', 0, False)])
        self.call(self.guest, 'friends', 'like', 403, code=self.one, id=second, on=True)
        self.call(self.a, 'friends', 'uncomment', code=self.one, id=second)
        with self.studio.db() as c:
            self.assertEqual(c.execute('SELECT (SELECT COUNT(*) FROM garden_comment_likes)+(SELECT COUNT(*) FROM garden_comment_pins)').fetchone()[0], 0)

    def test_open_reports_move_to_the_wider_table_once(self):
        from studio_garden_reports import report_schema
        with self.studio.db() as c:
            c.execute('CREATE TABLE IF NOT EXISTS garden_reports(kind TEXT,target TEXT,reporter TEXT,reported TEXT,reason TEXT,excerpt TEXT,created REAL,resolved REAL,PRIMARY KEY(kind,target,reporter))')
            c.execute("INSERT INTO garden_reports VALUES('message','thread','student_a','student_b','spam','Words',1,NULL)")
            for _ in range(2):
                report_schema(c)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM garden_reports').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT excerpt FROM community_reports').fetchone()[0], 'Words')
            c.execute('DROP TABLE garden_reports')

    def test_every_question_in_the_pool_fits_its_card(self):
        from studio_daily_question import POOL
        self.assertEqual(len(POOL), 30)
        self.assertEqual(len({p[0] for p in POOL}), 30)
        for entry in POOL:
            self.assertEqual(len(entry), 7)
            self.assertTrue(all(len(text) <= 60 for _, text in entry[2:6]), entry)


# Only the shared fixture is reused here; its own tests run in their file.
for name in [n for n in dir(Fixture) if n.startswith('test_')]:
    setattr(StoriesAndQuestions, name, None)
del Fixture
