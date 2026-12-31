"""Stories, the question of the day and the members' page: who may see what, and for how long."""
import base64
from io import BytesIO
import json
import time
from unittest.mock import patch

from tests.test_launch_readiness import LaunchReadiness as Fixture


class StoriesAndQuestions(Fixture):
    def setUp(self):
        super().setUp()
        with self.studio.db() as c:
            for table in ('friend_messages', 'friend_pairs', 'member_follows', 'garden_comments', 'garden_water', 'stories', 'daily_answers', 'daily_questions',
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

    def follow(self):
        self.call(self.a, 'friends', 'request', code=self.two)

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
        # 오늘의 질문 has no screen, so nothing about it is announced.
        self.assertEqual(self.notices(self.b, 'daily_question'), [])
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

    def test_the_learning_flow_shows_a_member_only_their_own(self):
        """Words to try, the entries behind a grown plant and the week belong to one member; only numbers can be shared."""
        import datetime
        import json
        import studio_request_context as context
        self.a.get('/api/diary/community?page=1')
        sunday = context.now().replace(year=2027, month=1, day=10, hour=12)
        with patch.object(context, 'now', lambda: sunday), self.studio.db() as c:
            for ident, owner, words in (('v1', 'student_a', 'look forward to'), ('v2', 'student_a', '사과'), ('v3', 'student_b', 'break the ice')):
                c.execute("INSERT INTO studio_items(id,owner,kind,created,payload) VALUES(?,?,'vocab',?,?)", (ident, owner, sunday.timestamp(), json.dumps(dict(expression=words, meaning=''))))
            # 97 steps by the end of 2026, then two learning days of the new rule finish the first plant.
            c.executemany("INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES('student_a','2026-12-01','read',?,1)", [(format(i, '064x'),) for i in range(97)])
            c.executemany("INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES('student_a',?,'read',?,1)", [(day, format(500 + i, '064x')) for i, day in enumerate(('2027-01-04', '2027-01-05', '2027-01-08'))])
            for owner, day, text in (('student_a', '2026-11-30', 'Before the seed.'), ('student_a', '2027-01-05', 'The day it bloomed.'), ('student_a', '2027-01-08', 'A new seed.'), ('student_b', '2027-01-05', 'Not yours.')):
                c.execute('INSERT INTO private_diary(owner,day,original,updated,completed_at) VALUES(?,?,?,?,?)', (owner, day, text, day, day))
            c.commit()
            get = lambda client, path: client.get('/api/learning/flow/' + path)
            for path in ('words', 'week', 'plant?cycle=0'):
                self.assertEqual(get(self.guest, path).status_code, 403)
            self.assertEqual([row['expression'] for row in get(self.a, 'words').json['items']], ['look forward to'])
            # An entry from before the first learning day still belongs to the first plant.
            self.assertEqual([j['line'] for j in get(self.a, 'plant?cycle=0').json['journals']], ['Before the seed.', 'The day it bloomed.'])
            self.assertEqual(get(self.a, 'plant?cycle=0').json['to'], '2027-01-05')
            for path in ('plant?cycle=1', 'plant?cycle=-1', 'plant?cycle=x', 'plant', 'nothing'):
                self.assertEqual(get(self.a, path).status_code, 404)
            self.assertEqual(get(self.b, 'plant?cycle=0').status_code, 404)
            week = get(self.a, 'week').json
            self.assertEqual([week[k] for k in ('start', 'end', 'journals', 'words', 'days', 'shown')], ['2027-01-04', '2027-01-10', 2, 2, 3, True])
            self.assertEqual(week['grown'], 7)
            self.assertIn('pot_cycles', self.call(self.a, 'friends', 'visit', code=self.a.get('/api/studio/garden').json['code']))
            self.call(self.a, 'stories', 'post', kind='week', audience='friends')
            shared = c.execute("SELECT payload FROM stories WHERE owner='student_a' AND kind='week'").fetchone()[0]
            for hidden in ('look forward', 'bloomed', 'pot_cycles'):
                self.assertNotIn(hidden, shared)
            self.call(self.b, 'stories', 'post', 400, kind='week', audience='friends')
        with patch.object(context, 'now', lambda: sunday + datetime.timedelta(days=2)):
            self.assertFalse(self.a.get('/api/learning/flow/week').json['shown'])
            self.call(self.a, 'stories', 'post', 400, kind='week', audience='friends')

    def test_a_saved_word_counts_only_when_it_was_written(self):
        """The browser says which words were used; the server reads the entry and the member's own list."""
        import json
        from studio_learning_flow import credit_used_words
        import studio_request_context as context
        self.a.get('/api/learning/flow/words')
        today = context.now().date()
        with self.studio.db() as c:
            for ident, owner in (('u1', 'student_a'), ('u2', 'student_a'), ('u3', 'student_b')):
                c.execute("INSERT INTO studio_items(id,owner,kind,created,payload) VALUES(?,?,'vocab',1,?)", (ident, owner, json.dumps(dict(expression=dict(u1='run into', u2='give up', u3='run into')[ident], meaning=''))))
            text = 'I ran into Mina.'
            self.assertEqual(credit_used_words(c, 'student_a', ['u1', 'u1', 'u2', 'u3', 7, 'none'], text, today), 1)
            self.assertEqual(credit_used_words(c, 'student_a', ['u1'], text, today), 0)
            self.assertEqual(credit_used_words(c, 'student_a', 'u1', text, today), 0)
            self.assertEqual([tuple(r) for r in c.execute('SELECT item_id,stage FROM vocab_review_schedule')], [('u1', 1)])

    def test_stories_follow_their_audience_and_end_after_a_day(self):
        from studio_items import studio_save
        self.call(self.guest, 'stories', 'list', 403)
        # The studio keeps no circle of its own: nothing shared means an empty row, for the teacher too.
        for client in (self.a, self.t):
            self.assertEqual(self.call(client, 'stories', 'list')['groups'], [])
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
        self.follow()
        shown = self.stories(self.a)
        self.assertEqual([s['kind'] for s in shown], ['word', 'garden'])
        self.assertEqual(shown[0]['payload'], dict(expression='bloom', meaning='꽃이 피다'))
        self.assertNotIn('viewers', shown[0])
        self.assertEqual([s['kind'] for s in self.stories(self.t)], ['garden'])
        # Only the owner learns who looked. Looking twice, or at one's own, adds nobody.
        ident = shown[0]['id']
        looked = lambda: [(v['name'], v['emoji']) for v in self.stories(self.b)[0]['viewers']]
        self.assertEqual(looked(), [])
        for client in (self.a, self.a, self.b):
            self.call(client, 'stories', 'seen', id=ident)
        self.call(self.guest, 'stories', 'seen', 403, id=ident)
        self.call(self.t, 'stories', 'seen', 404, id=ident)
        self.assertEqual([emoji for _, emoji in looked()], [''])
        self.assertEqual(self.notices(self.b, 'stories'), [])
        self.call(self.a, 'stories', 'react', 400, id=ident, emoji='💩')
        self.call(self.a, 'stories', 'react', id=ident, emoji='👏')
        self.assertEqual([emoji for _, emoji in looked()], ['👏'])
        self.assertIn('👏', self.notices(self.b, 'stories')[0]['detail'])
        self.call(self.a, 'stories', 'delete', 403, id=ident)
        self.call(self.a, 'friends', 'block', code=self.two)
        self.assertEqual((self.stories(self.a), self.stories(self.b)[0]['id'], looked()), ([], ident, []))
        self.call(self.a, 'friends', 'unblock', code=self.two)
        with self.studio.db() as c:
            c.execute('UPDATE stories SET expires=?', (time.time() - 1,))
        self.assertEqual(self.stories(self.b), [])
        self.call(self.b, 'stories', 'react', 404, id=ident, emoji='👏')
        self.call(self.t, 'stories', 'post', kind='weather', weather='sunny')
        with self.studio.db() as c:
            self.assertEqual(c.execute("SELECT (SELECT COUNT(*) FROM stories WHERE owner='student_b')+(SELECT COUNT(*) FROM story_reactions)+(SELECT COUNT(*) FROM story_views)").fetchone()[0], 0)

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

    def test_a_garden_wears_the_sky_of_the_writing_it_may_show(self):
        from studio_diary_schema import ensure_diary_schema
        from studio_garden_writing import chosen_line, hook, matching_sky, preview, sentences
        for text, shown in (('The bus driver remembered my name.', 'The bus driver remembered…'),
                            ('I said no, and nobody was angry.', 'I said no, and nobody was…'),
                            ('She doesn’t like coffee.', 'She doesn’t like…'), ('It was quiet.', 'It was…'),
                            ('I turned my phone off for the first time.', 'I turned my phone…'),
                            ('I walked alone at night.', 'I walked alone…'), ('Hi', ''), ('', ''),
                            ('오늘은 친구를 만나서 정말 즐거웠다.', '오늘은 친구를 만나서 정말…')):
            self.assertEqual(hook(text), shown)
        self.assertLess(len(hook('word ' * 200)), 92)
        # The bubble starts at the chosen sentence and holds what two or three phone lines hold.
        self.assertEqual(preview('First. I hope to grow a little.\nIt takes time.', 'I hope to grow a little.'), 'I hope to grow a little. It takes time.')
        self.assertEqual((preview('Hi', 'Hi'), preview('', '')), ('', ''))
        self.assertEqual(preview('I hope to grow a little every day, like the plant on my desk.', 'I hope to grow a little every day, like the plant on my desk.', 'Growing'), 'I hope to grow a little every day, like the…')
        for long in ('word ' * 200, '오늘은 친구를 만났다. ' * 20, 'a ' + 'b' * 500, 'b' * 500 + ' a'):
            shown = preview(long, sentences(long)[0])
            self.assertTrue(shown.endswith('…') and len(shown) <= 73, shown)
        self.assertEqual(chosen_line('One here now. A longer second sentence.', 'Gone.'), 'A longer second sentence.')
        self.assertTrue(matching_sky('We had dinner together.', 'x').startswith('sunset'))
        for plain in ('It was not night.', 'I felt so sad and lonely.', ''):
            self.assertTrue(matching_sky(plain, 'x').startswith('day'), plain)
        today = self.studio.now().date().isoformat()

        def write(owner, day, text, audience):
            with self.studio.db() as c:
                c.execute('INSERT INTO private_diary(owner,day,original,updated,completed_at) VALUES(?,?,?,?,?)', (owner, day, text, day, day))
                if audience:
                    c.execute('INSERT INTO diary_sharing VALUES(?,?,?,?)', (owner, day, audience, day))

        def clean():
            with self.studio.db() as c:
                for table in ('private_diary', 'diary_sharing', 'garden_lines', 'garden_looks'):
                    c.execute('DELETE FROM ' + table)
        with self.studio.db() as c:
            ensure_diary_schema(c)
        clean()
        self.addCleanup(clean)
        visit = lambda client, code=None, status=200, action='visit', **extra: self.call(client, 'friends', action, status, code=code or self.one, **extra)
        # A private entry changes nothing that anyone sees.
        write('student_a', today, 'I walked alone at night. The moon was close.', None)
        seen = visit(self.b)
        self.assertEqual((seen['look'], seen['journal']), ({'sky': 'soft'}, None))
        visit(self.b, status=404, action='read')
        write('student_a', '2026-01-02', 'We cooked dinner together. Nobody burned the rice.', 'public')
        seen = visit(self.b)
        self.assertTrue(seen['look']['sky'].startswith('sunset'))
        self.assertEqual(seen['journal']['hook'], 'We cooked dinner together. Nobody burned the rice.')
        self.assertNotIn('text', seen['journal'])
        self.assertEqual(self.a.get('/api/studio/garden').json['writing_sky'], seen['look']['sky'])
        # Without an account there is no name, no journal, and no colour that comes from one.
        guest = visit(self.guest)
        self.assertEqual(guest['look'], {'sky': 'soft'})
        self.assertNotIn('journal', guest)
        visit(self.guest, status=403, action='read')
        # The reader gets the text; only the writer gets the choice of line.
        read = visit(self.b, action='read')
        self.assertIn('Nobody burned the rice.', read['text'])
        self.assertNotIn('lines', read)
        visit(self.b, status=400, action='line', line='Nobody burned the rice.')
        visit(self.a, status=400, action='line', line='Not in my journal.')
        self.assertEqual(visit(self.a, action='line', line='Nobody burned the rice.')['hook'], 'Nobody burned the rice.')
        self.assertEqual(visit(self.b)['journal']['hook'], 'Nobody burned the rice.')
        # A background the member chose stays. Following the writing is one of the choices.
        for sky in ('soft', 'day-1'):
            self.post(self.a, '/api/studio/garden', {'look': {'sky': sky}})
            self.assertEqual(visit(self.b)['look'], {'sky': sky})
        self.post(self.a, '/api/studio/garden', {'look': {'sky': 'writing'}})
        self.assertTrue(visit(self.b)['look']['sky'].startswith('sunset'))
        self.call(self.a, 'friends', 'scope', audience='private')
        visit(self.b, status=403, action='read')


# Only the shared fixture is reused here; its own tests run in their file.
for name in [n for n in dir(Fixture) if n.startswith('test_')]:
    setattr(StoriesAndQuestions, name, None)
del Fixture
