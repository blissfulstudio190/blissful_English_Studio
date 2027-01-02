"""Customer centre automatic answers with a mocked provider and a disposable database."""
import json
import os
import tempfile
import time
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

PATH = '/api/studio/contact'


def provider(route, reply=''):
    text = json.dumps(dict(route=route, reply=reply))
    return BytesIO(json.dumps(dict(stop_reason='end_turn', usage=dict(input_tokens=4000, output_tokens=80), content=[
        dict(type='thinking', thinking='', signature='x'), dict(type='text', text=text)])).encode())


class ContactAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234',
            'CONTACT_AI_APPROVED': '1', 'ANTHROPIC_API_KEY': 'mock'}, clear=True)
        cls.env.start()
        import app as studio
        import studio_contact_agent as agent
        cls.studio, cls.agent = studio, agent
        studio.app.config.update(TESTING=True)

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.temp.cleanup()

    def setUp(self):
        with self.studio.db() as c:
            for table in ('studio_items', 'students', 'pass_orders', 'card_invoice_jobs', 'teacher_notice_events'):
                c.execute('DELETE FROM ' + table)
            c.execute('DROP TABLE IF EXISTS contact_ai_daily')
            c.execute('DROP TABLE IF EXISTS studio_service_usage')
            for owner in ('alice', 'bob'):
                c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                             VALUES(?,?,?,?,?,?,1,?)""", (owner, owner, owner + '@example.invalid', '01012345678',
                                                          'unused', time.time(), self.studio.POLICY_VERSION))
        limit = patch('studio_request_context.throttled', return_value=False)
        limit.start()
        self.addCleanup(limit.stop)

    def client(self, owner=None, teacher=False):
        client = self.studio.app.test_client()
        if owner or teacher:
            with client.session_transaction() as sess:
                sess.update(dict(teacher=True) if teacher else
                            dict(student_id=owner, student_version=0, review_scope=False))
        return client

    def post(self, client, **data):
        return client.post(PATH, json=data, headers={'X-Booking-Request': '1'})

    def ask(self, client, route, reply='', **data):
        with patch.object(self.agent, 'urlopen', return_value=provider(route, reply)) as call:
            response = self.post(client, **dict(dict(action='new', title='문의', text='질문이에요', ai=True), **data))
        self.assertEqual(response.status_code, 200, response.data)
        return response.json.get('item'), call

    def order(self, ident, owner='alice', method='card', status=None, age=60, state=None, remaining=0, **job):
        now = time.time()
        with self.studio.db() as c:
            c.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,payment_method)
                         VALUES(?,?,50,4,?,190000,?,?,?)""",
                      (ident, owner, remaining, status or method + '_pending', now - age, method))
            if state:
                import studio_card_invoices as cards
                student = c.execute('SELECT id,name,phone FROM students WHERE id=?', (owner,)).fetchone()
                code = 'CODE' + ident
                binding = cards._reference(ident, student, 50, 4, 190000, '01012345678', code)
                cards.queue.enqueue(c, ident, binding, now - age, '01012345678', provider='playwright', invoice_code=code)
                c.execute('UPDATE card_invoice_jobs SET state=?,sent_at=? WHERE order_id=?',
                          (state, now if state == 'sent' else None, ident))

    def test_short_contact_link_opens_existing_customer_centre(self):
        for client in (self.client(), self.client('alice')):
            for path in ('/contact', '/contact/', '/contact?next=https://example.invalid'):
                response = client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.headers['Location'], '/?page=home&entry=contactCenterOpen')
                self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertEqual(self.client().head('/contact').status_code, 302)

    def test_public_link_aliases_keep_existing_role_specific_destinations(self):
        destinations = {'/booking': '/#booking', '/pricing': '/?page=home&entry=homePrices',
                        '/trial': '/?page=trial', '/signup': '/?page=signup',
                        '/login': '/?page=login', '/about': '/?page=about'}
        for path, destination in destinations.items():
            self.assertEqual(self.client().get(path).headers['Location'], destination)
        self.assertEqual(self.client('alice').get('/booking').headers['Location'], '/?page=booking')
        self.assertEqual(self.client('alice').get('/pricing').headers['Location'], '/?page=passes')
        with patch('studio_home_routes.settings.REVIEW_MODE', True):
            self.assertEqual(self.client().get('/contact').status_code, 404)

    def test_public_link_only_preserves_allowlisted_acquisition_and_optout(self):
        client = self.client()
        expected = '/?page=home&entry=contactCenterOpen'
        self.assertEqual(client.get('/contact?from=kakao&email=private%40example.invalid&entry=admin').headers['Location'],
                         expected + '&utm_source=kakao&utm_medium=social')
        self.assertEqual(client.get('/contact?utm_source=google_maps&utm_medium=referral&analytics=off').headers['Location'],
                         expected + '&utm_source=google_maps&utm_medium=referral&analytics=off')
        self.assertEqual(client.get('/contact?utm_source=private%40example.invalid').headers['Location'], expected)
        self.assertEqual(client.get('/booking?from=instagram').headers['Location'], '/?utm_source=instagram&utm_medium=social#booking')

    def test_official_kakao_route_validates_destination_never_forwards_query(self):
        from studio_contact_channels import DEFAULT_KAKAO_CHAT_URL, public_contact_text
        with patch('studio_contact_channels.settings.PUBLIC', True):
            for client in (self.client(), self.client('alice')):
                response = client.get('/kakao?email=private%40example.invalid&next=https://evil.example')
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.headers['Location'], DEFAULT_KAKAO_CHAT_URL)
                self.assertEqual(response.headers['Referrer-Policy'], 'no-referrer')
                self.assertIn('no-store', response.headers['Cache-Control'])
            for invalid in ('', 'http://pf.kakao.com/_wrong/chat', 'https://pf.kakao.com.evil.example/_x/chat',
                            'https://pf.kakao.com/_x/chat?token=private'):
                with patch.dict(os.environ, KAKAO_CHANNEL_CHAT_URL=invalid):
                    self.assertEqual(self.client().get('/kakao').headers['Location'], '/?page=home&entry=contactCenterOpen')
            with patch('studio_contact_channels.settings.CONTACT','Kakao: blissful_English'):
                self.assertNotIn('blissful_English',public_contact_text())

    def test_public_question_is_answered_and_only_the_enquiry_is_sent(self):
        client = self.client('alice')
        item, call = self.ask(client, 'answer', '50분 4회권은 190,000원이고 유효기간은 6주예요.')
        self.assertEqual((item['replies'][0]['author'], item['replies'][0]['text'][:3]), ('ai', '50분'))
        sent = call.call_args[0][0].data.decode()
        self.assertEqual(json.loads(json.loads(sent)['messages'][0]['content']), dict(title='문의', text='질문이에요'))
        for private in ('alice', '01012345678', 'example.invalid'):
            self.assertNotIn(private, sent)
        self.assertEqual(call.call_args[0][0].full_url, 'https://api.anthropic.com/v1/messages')
        with self.studio.db() as c:
            self.assertEqual(c.execute("SELECT nano FROM studio_service_usage WHERE service='claude'").fetchone()[0], 440000)
        self.assertEqual(client.get(PATH).json['items'][0]['replies'][0]['author'], 'ai')
        self.assertEqual(self.client('bob').get(PATH).json['items'], [])

    def test_all_faq_prompts_answer_locally_in_both_languages(self):
        with patch.object(self.agent,'urlopen') as provider_call:
            for key,translations in self.agent.FAQ.items():
                for lang,(_,prompt,*lines) in translations.items():
                    with self.subTest(topic=key,language=lang):
                        actual,answer=self.agent.quick_answer(prompt)
                        self.assertEqual(actual,key)
                        self.assertEqual(answer,'\n\n'.join(lines).format(**self.agent.POLICY))
                        self.assertNotIn('{',answer)
            item=self.post(self.client('alice'),action='new',title='취소',ai=True,text='당일에 취소하면 수강권이 돌아오나요?').json['item']
            self.assertEqual(item['replies'][0]['author'],'faq')
            provider_call.assert_not_called()

    def test_faq_and_session_chat_handoff(self):
        guest = self.client()
        item, call = self.ask(guest, 'answer', name='Guest', email='guest@example.com', chat=True,
                              text='예약변경 어떻게해요?')
        call.assert_not_called()
        reply = item['replies'][0]
        self.assertEqual(reply['author'], 'faq')
        self.assertIn('예약된 수업', reply['text'])
        self.assertIn('48시간', reply['text'])
        self.assertNotIn('고객센터', reply['text'])
        self.assertEqual(self.client().get(PATH).json['items'], [])
        self.assertEqual(guest.get(PATH).json['items'], [item])
        self.assertEqual(self.post(self.client(), action='person', id=item['id']).status_code, 404)
        self.assertTrue(self.post(guest, action='person', id=item['id']).json['item']['needs_person'])
        teacher = self.client(teacher=True)
        self.assertEqual(teacher.get(PATH).json['items'][0]['replies'][0]['text'],reply['text'])
        with patch('studio_contact_routes.send_contact_reply_email',return_value='sent') as send:
            self.post(teacher, action='reply', id=item['id'], text='답변')
            send.assert_called_once_with('guest@example.com','답변',False)
        saved=guest.get(PATH).json['items'][0]
        self.assertFalse(saved.get('needs_person'))
        self.assertEqual(saved['replies'][-1]['text'],'답변')
        self.assertNotIn('contact_email',saved)
        self.assertEqual(self.client('alice').get(PATH).json['items'],[])

    def test_english_faq_and_nonmatching_personal_request(self):
        client=self.client('alice')
        item,call=self.ask(client,'answer',text='How do I change my booking?')
        call.assert_not_called()
        self.assertIn('48 hours',item['replies'][0]['text'])
        item,call=self.ask(client,'person',text='예약 변경해 주세요')
        call.assert_called_once()
        self.assertTrue(item['needs_person'])

    def test_member_handoff_and_reply_notice_open_the_right_chat(self):
        from studio_notice_feed import append_studio_messages
        client=self.client('alice')
        self.order('active',status='paid',remaining=3)
        item,call=self.ask(client,'passes',language='en',text='잔여 횟수가 궁금해요')
        self.assertIn('3 left',item['replies'][0]['text'])
        self.assertIn('selected English',json.loads(call.call_args[0][0].data)['system'])
        self.post(client,action='person',id=item['id'])
        with self.studio.db() as c:
            rows=[]
            append_studio_messages(c,rows,True,None,{}, {'contact:'+item['id']})
            self.assertEqual((rows[0]['note_id'],rows[0]['read']),(item['id'],False))
        with patch('studio_contact_routes.send_contact_reply_email',return_value='sent') as send:
            self.post(self.client(teacher=True),action='reply',id=item['id'],text='Here is your reply.')
            send.assert_called_once_with('alice@example.invalid','Here is your reply.',True)
        with self.studio.db() as c:
            rows=[]
            append_studio_messages(c,rows,False,'alice',{},set())
            self.assertEqual([row['note_id'] for row in rows],[item['id']])

    def test_published_prices_and_rules_reach_the_provider(self):
        facts = self.agent.knowledge()
        for value in ('190,000원', '24,000원', '48시간', '영등포구청역', '환불'):
            self.assertIn(value, facts)
        self.assertNotIn('<', facts)

    def test_nothing_is_sent_without_the_explicit_choice_or_approval(self):
        for data, env in ((dict(ai=False), {}), (dict(ai='true'), {}), (dict(ai=True), {'CONTACT_AI_APPROVED': ''})):
            with self.subTest(data=data, env=env), patch.dict(os.environ, env):
                item, call = self.ask(self.client('alice'), 'answer', '네', **data)
                call.assert_not_called()
                self.assertFalse(item and item['replies'])

    def test_invented_figures_links_and_failures_go_to_a_person(self):
        client = self.client('alice')
        for reply in ('특별가 99,000원이에요.', '유효기간은 20주예요.', 'https://example.com 을 보세요.', ''):
            with self.subTest(reply=reply):
                item, _ = self.ask(client, 'answer', reply)
                self.assertEqual((item['replies'], item['needs_person']), ([], True))
        with patch.object(self.agent, 'urlopen', side_effect=OSError('down')):
            response = self.post(client, action='new', title='문의', text='질문', ai=True)
        self.assertEqual((response.status_code, response.json['item']['needs_person']), (200, True))
        self.assertEqual(len(client.get(PATH).json['items']), 5)

    def test_direct_referrals_stay_with_customer_support(self):
        client = self.client('alice')
        for text in ('관리자에게 문의해 주세요.', '강사님께 직접 연락해 주세요.', 'Contact your teacher.', '고객센터에 문의해 주세요.', 'Please contact support.'):
            item, _ = self.ask(client, 'answer', text)
            self.assertTrue(item['needs_person'])
            self.assertEqual(item['replies'], [])

    def test_limits_stop_requests_but_keep_the_enquiry(self):
        client = self.client('alice')
        with patch.object(self.agent, 'PERSONAL_DAILY_LIMIT', 1):
            self.ask(client, 'answer', '네')
            item, call = self.ask(client, 'answer', '네')
        call.assert_not_called()
        self.assertTrue(item['needs_person'])
        with patch.object(self.agent.paid, 'allowed', return_value=False):
            self.ask(self.client('bob'), 'answer', '네')[1].assert_not_called()

    def test_exhausted_credit_alerts_the_operator_and_keeps_the_enquiry(self):
        failure = HTTPError('https://api.anthropic.com', 400, 'Bad Request', {},
                            BytesIO(b'{"error":{"message":"Your credit balance is too low"}}'))
        with patch.object(self.agent, 'urlopen', side_effect=failure):
            item = self.post(self.client('alice'), action='new', title='문의', text='질문', ai=True).json['item']
        self.assertTrue(item['needs_person'])
        with self.studio.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM teacher_notice_events WHERE detail LIKE 'Claude API%'").fetchone()[0], 1)

    def test_refused_or_cut_answers_go_to_a_person(self):
        for reason in ('refusal', 'max_tokens'):
            result = BytesIO(json.dumps(dict(stop_reason=reason, content=[])).encode())
            with self.subTest(reason=reason), patch.object(self.agent, 'urlopen', return_value=result):
                item = self.post(self.client('alice'), action='new', title='문의', text='질문', ai=True).json['item']
                self.assertTrue(item['needs_person'])

    def test_a_person_can_be_requested_only_by_the_asker(self):
        guest = self.client()
        item, _ = self.ask(guest, 'answer', '네, 가능해요.', name='손님', email='guest@example.com')
        for stranger in (self.client(), self.client('bob')):
            self.assertEqual(self.post(stranger, action='person', id=item['id']).status_code, 404)
        self.assertTrue(self.post(guest, action='person', id=item['id']).json['item']['needs_person'])
        with self.studio.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM teacher_notice_events WHERE detail='직접 답변 요청'").fetchone()[0], 1)
        teacher = self.client(teacher=True)
        self.assertTrue(teacher.get(PATH).json['items'][0]['needs_person'])
        with patch('studio_contact_routes.send_contact_reply_email', return_value='sent') as send:
            self.post(teacher, action='reply', id=item['id'], text='답변')
        send.assert_called_once_with('guest@example.com', '답변', False)
        self.assertNotIn('needs_person', teacher.get(PATH).json['items'][0])

    def test_guests_never_see_account_records(self):
        self.order('a1', state='sent')
        for route in ('invoice', 'deposit', 'passes'):
            item, _ = self.ask(self.client(), route, name='손님', email='guest@example.com')
            self.assertEqual((item['replies'], item['needs_person']), ([], True))

    def test_account_replies_use_only_the_owners_records(self):
        self.order('b1', owner='bob', state='sent')
        item, _ = self.ask(self.client('alice'), 'invoice')
        self.assertIn('카드 주문이 없어요', item['replies'][0]['text'])
        item, _ = self.ask(self.client('bob'), 'invoice')
        self.assertIn('끝자리 5678', item['replies'][0]['text'])
        self.assertNotIn('can_resend', item)
        self.order('b2', owner='bob', method='bank')
        self.assertIn('5~10분', self.ask(self.client('bob'), 'deposit')[0]['replies'][0]['text'])
        with self.studio.db() as c:
            c.execute("UPDATE pass_orders SET created=created-3600 WHERE id='b2'")
        self.assertTrue(self.ask(self.client('bob'), 'deposit')[0]['needs_person'])
        self.order('b3', owner='bob', method='bank', status='paid', remaining=3)
        self.assertIn('50분 수강권 3회', self.ask(self.client('bob'), 'passes')[0]['replies'][0]['text'])

    def test_failed_invoice_is_resent_once_and_uncertain_ones_never(self):
        client = self.client('alice')
        with patch('studio_card_invoices.automatic', return_value=True), patch('studio_invoice_resend.wake') as wake:
            self.order('a1', state='review')
            self.assertTrue(self.ask(client, 'invoice')[0]['needs_person'])
            self.order('a2', state='failed', age=30)
            item, _ = self.ask(client, 'invoice')
            self.assertTrue(item['can_resend'])
            self.assertNotIn('resend_order', item)
            self.assertEqual(self.post(self.client('bob'), action='resend', id=item['id']).status_code, 404)
            self.assertEqual(self.post(self.client(), action='resend', id=item['id']).status_code, 403)
            result = self.post(client, action='resend', id=item['id']).json['item']
            self.assertIn('다시 보내고 있어요', result['replies'][-1]['text'])
            wake.assert_called_once()
            self.assertEqual(self.post(client, action='resend', id=item['id']).status_code, 404)
            with self.studio.db() as c:
                self.assertEqual(tuple(c.execute("SELECT state,resends FROM card_invoice_jobs WHERE order_id='a2'").fetchone()), ('queued', 1))
                c.execute("UPDATE card_invoice_jobs SET state='failed' WHERE order_id='a2'")
            self.assertTrue(self.ask(client, 'invoice')[0]['needs_person'])

    def test_combined_order_is_named_in_full_and_resent_as_one_invoice(self):
        import studio_card_invoices as cards
        import studio_order_items as order_items
        client = self.client('alice')
        items = order_items.requested([dict(duration=25, quantity=2), dict(duration=50, quantity=1)])
        self.order('a1')
        with self.studio.db() as c:
            c.execute("UPDATE pass_orders SET duration=25,quantity=2,amount=110000 WHERE id='a1'")
            order_items.remember(c, 'a1', items)
            student = c.execute("SELECT id,name,phone FROM students WHERE id='alice'").fetchone()
            binding = cards._reference('a1', student, 25, 2, 110000, '01012345678', 'CODEa1')
            cards.queue.enqueue(c, 'a1', binding, time.time() - 60, '01012345678', provider='playwright', invoice_code='CODEa1')
            c.execute("UPDATE card_invoice_jobs SET state='failed' WHERE order_id='a1'")
        with patch('studio_card_invoices.automatic', return_value=True), patch('studio_invoice_resend.wake') as wake:
            item, _ = self.ask(client, 'invoice')
            self.assertIn('25분 × 2회 + 50분 × 1회 (110,000원)', item['replies'][0]['text'])
            self.assertTrue(item['can_resend'])
            self.assertIn('다시 보내고 있어요', self.post(client, action='resend', id=item['id']).json['item']['replies'][-1]['text'])
            wake.assert_called_once()

    def test_resend_is_rechecked_when_pressed(self):
        client = self.client('alice')
        with patch('studio_card_invoices.automatic', return_value=True), patch('studio_invoice_resend.wake') as wake:
            self.order('a1', state='failed')
            item, _ = self.ask(client, 'invoice')
            with self.studio.db() as c:
                c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id='a1'")
            result = self.post(client, action='resend', id=item['id']).json['item']
            self.assertTrue(result['needs_person'])
            wake.assert_not_called()
            # A person's reply withdraws the offer, so it cannot follow a manual send.
            self.order('a2', state='failed', age=10)
            item, _ = self.ask(client, 'invoice')
            self.assertTrue(item['can_resend'])
            self.post(self.client(teacher=True), action='reply', id=item['id'], text='직접 보냈어요')
            self.assertEqual(self.post(client, action='resend', id=item['id']).status_code, 404)


    def kakao_post(self, utterance='AI 문의: 수강료가 얼마예요?', callback='https://skill.kakao.com/callback/one',
                   bot='blissful-bot', key='x' * 40, **extra):
        return self.client().post('/api/studio/contact/kakao', json={
            'bot': {'id': bot}, 'userRequest': {'utterance': utterance, 'callbackUrl': callback,
                'user': {'id': 'private-kakao-id'}, **extra}},
            headers={'X-Booking-Request': '1', 'X-Blissful-Kakao-Key': key})

    def kakao_config(self, host='skill.kakao.com'):
        import studio_kakao_contact as kakao
        delay = patch.object(kakao, 'MIN_CALLBACK_DELAY', 0)
        delay.start()
        self.addCleanup(delay.stop)
        return patch.dict(os.environ, {'KAKAO_CONTACT_ENABLED': '1', 'KAKAO_CONTACT_SECRET': 'x' * 40,
            'KAKAO_CONTACT_BOT_ID': 'blissful-bot', 'KAKAO_CONTACT_CALLBACK_HOST': host})

    def assert_kakao_format(self, data):
        """Limits from Kakao's published skill response format."""
        outputs = data['template']['outputs']
        self.assertTrue(1 <= len(outputs) <= 3)
        for output in outputs:
            card, text = output.get('textCard'), output.get('simpleText')
            self.assertTrue(bool(card) != bool(text))
            if text:
                self.assertLessEqual(len(text['text']), 1000)
            else:
                self.assertLessEqual(len(card['description']), 400)
                self.assertLessEqual(len(card['buttons']), 3)
                self.assertTrue(all(len(button['label']) <= 14 for button in card['buttons']))
        self.assertLessEqual(len(data['template'].get('quickReplies', [])), 10)
        # Karen must stay reachable from every message the adapter produces.
        self.assertIn({'action': 'operator', 'label': '상담 연결'}, outputs[-1]['textCard']['buttons'])

    def test_kakao_uses_existing_agent_and_shared_guest_limit(self):
        import studio_kakao_contact as kakao
        with self.kakao_config(), patch.object(kakao, 'start_worker', side_effect=kakao.worker), \
                patch.object(kakao, 'send_callback', return_value=True) as callback, \
                patch.object(self.agent, 'urlopen', return_value=provider('answer', '50분 4회권은 190,000원이에요.')) as call:
            result = self.kakao_post()
            self.assertEqual(result.status_code, 200)
            self.assertTrue(result.json['useCallback'])
            self.assertIn('190,000원', str(callback.call_args[0][1]))
            self.assertNotIn('private-kakao-id', call.call_args[0][0].data.decode())
            self.assertEqual(self.client('alice').get(PATH).json['items'], [])
            saved = self.client(teacher=True).get(PATH).json['items'][0]
            self.assertEqual((saved['source'], saved['kakao_delivery']), ('kakao', 'sent'))
            self.assertTrue(saved['owner'].startswith('guest:'))
            self.assert_kakao_format(callback.call_args[0][1])
            # A retry keeps waiting for the first answer, without a second charge or delivery.
            self.assertTrue(self.kakao_post().json['useCallback'])
            call.assert_called_once()
            callback.assert_called_once()
            with self.studio.db() as c:
                self.assertEqual(c.execute("SELECT uses FROM contact_ai_daily WHERE owner='guest'").fetchone()[0], 1)

    def test_kakao_rejects_untrusted_or_unconsented_requests(self):
        import studio_kakao_contact as kakao
        with patch.object(kakao, 'start_worker') as work:
            self.assertEqual(self.kakao_post().status_code, 503)
            with self.kakao_config():
                self.assertEqual(self.kakao_post(key='wrong').status_code, 403)
                self.assertEqual(self.kakao_post(bot='other').status_code, 403)
                for data in (dict(utterance='수강료'), dict(utterance='AI 문의: test@example.com'),
                             dict(callback='https://skill.kakao.com.evil.test/callback'),
                             dict(callback='https://skill.kakao.com@evil.test/callback'),
                             dict(callback='http://skill.kakao.com/callback')):
                    with self.subTest(data=data):
                        result = self.kakao_post(**data)
                        self.assertFalse(result.json.get('useCallback'))
            work.assert_not_called()
            self.assertEqual(self.client(teacher=True).get(PATH).json['items'], [])

    def test_kakao_fixed_answers_and_handoff_need_no_provider_or_callback(self):
        import studio_kakao_contact as kakao
        with self.kakao_config(host=''), patch.object(kakao, 'start_worker') as work:
            for text, expected in (('수업 취소', '예약 취소'), ('AI 문의: 수업 취소', '예약 취소'),
                                   ('Cancel a lesson', 'returns no credit'), ('상담원 연결해 주세요', 'Karen'),
                                   ('Can I talk to a human?', 'Karen'), ('AI question: speak with Karen', 'Karen')):
                with self.subTest(text=text):
                    data = self.kakao_post(text, callback=None).json
                    self.assertIn(expected, str(data))
                    self.assertNotIn('useCallback', data)
                    self.assert_kakao_format(data)
            for entry in self.agent.FAQ.values():
                for label, prompt, *_ in entry.values():
                    for text in (label, prompt):
                        data = self.kakao_post(text, callback=None).json
                        self.assertNotIn('Claude', str(data), text)
                        self.assert_kakao_format(data)
            work.assert_not_called()
            self.assertEqual(self.client(teacher=True).get(PATH).json['items'], [])

    def test_kakao_one_tap_consent_repeats_only_safe_questions(self):
        import studio_kakao_contact as kakao
        with self.kakao_config(), patch.object(kakao, 'start_worker') as work:
            for text, message in (('수강료가 얼마예요?', 'AI 문의: 수강료가 얼마예요?'),
                                  ('How much is a lesson?', 'AI question: How much is a lesson?')):
                data = self.kakao_post(text).json
                self.assert_kakao_format(data)
                button = data['template']['outputs'][0]['textCard']['buttons'][0]
                self.assertEqual((button['action'], button['messageText']), ('message', message))
            for text in ('제 번호는 010-1234-5678', 'AI 문의: 010-1234-5678', 'a@example.com', '', 'AI 문의:', '가' * 201):
                data = self.kakao_post(text).json
                self.assert_kakao_format(data)
                self.assertNotIn('messageText', str(data['template']['outputs']), text)
            work.assert_not_called()
            self.assertTrue(self.kakao_post(message).json['useCallback'])
            work.assert_called_once()
        kakao.WORKERS.release()

    def test_kakao_unconfirmed_callback_host_is_reported_without_the_url(self):
        import studio_kakao_contact as kakao
        with self.kakao_config(host=''), patch.object(kakao, 'start_worker') as work, \
                self.assertLogs(self.studio.app.logger, 'WARNING') as logs:
            data = self.kakao_post(callback='https://new.kakao.com/one-use-token').json
            self.assertNotIn('useCallback', data)
            self.assert_kakao_format(data)
            work.assert_not_called()
        self.assertIn('new.kakao.com', str(logs.output))
        self.assertNotIn('one-use-token', str(logs.output))

    def test_kakao_busy_workers_and_exhausted_quota_offer_a_person(self):
        import studio_kakao_contact as kakao
        with self.kakao_config(), patch.object(kakao, 'start_worker', side_effect=kakao.worker), \
                patch.object(kakao, 'send_callback', return_value=True) as callback, \
                patch.object(self.agent, 'urlopen') as provider_call:
            with patch.object(self.agent, 'GUEST_DAILY_LIMIT', 0):
                self.assertTrue(self.kakao_post().json['useCallback'])
            self.assert_kakao_format(callback.call_args[0][1])
            self.assertIn('상담 연결', str(callback.call_args[0][1]))
            kakao.WORKERS.acquire(); kakao.WORKERS.acquire()
            try:
                busy = self.kakao_post(callback='https://skill.kakao.com/callback/two').json
            finally:
                kakao.WORKERS.release(); kakao.WORKERS.release()
            self.assert_kakao_format(busy)
            self.assertNotIn('useCallback', busy)
            provider_call.assert_not_called()
            # A refused request leaves no record, so the same question can be asked again.
            self.assertEqual(len(self.client(teacher=True).get(PATH).json['items']), 1)

    def test_kakao_callback_waits_until_kakao_has_our_first_response(self):
        import studio_kakao_contact as kakao
        with patch.object(kakao.agent, 'answer', return_value=None), patch.object(kakao, 'mark_delivery'), \
                patch.object(kakao, 'send_callback', return_value=True), patch.object(kakao.time, 'sleep') as sleep:
            kakao.WORKERS.acquire()
            kakao.worker('x', 'https://skill.kakao.com/x', time.monotonic(), self.studio.app.logger)
            self.assertGreater(sleep.call_args[0][0], 1.5)

    def test_kakao_long_answers_are_split_not_truncated(self):
        import studio_kakao_contact as kakao
        text = '가' * self.agent.ANSWER_LIMIT
        data = kakao.reply(text)
        self.assert_kakao_format(data)
        self.assertEqual(''.join(o['simpleText']['text'] for o in data['template']['outputs'] if 'simpleText' in o), text)

    def test_kakao_account_questions_never_read_student_data(self):
        import studio_kakao_contact as kakao
        with self.kakao_config(), patch.object(kakao, 'start_worker', side_effect=kakao.worker), \
                patch.object(kakao, 'send_callback', return_value=True) as callback, \
                patch.object(self.agent, 'urlopen', return_value=provider('passes')), \
                patch.dict(self.agent.ACCOUNT_REPLIES, {'passes': lambda *_: self.fail('guest read account data')}):
            self.assertTrue(self.kakao_post(utterance='AI 문의: 내 남은 수강권').json['useCallback'])
            self.assertIn('공식 홈페이지에 로그인', str(callback.call_args[0][1]))
            self.assertTrue(self.client(teacher=True).get(PATH).json['items'][0]['needs_person'])

    def test_kakao_failed_callback_is_not_marked_delivered(self):
        import studio_kakao_contact as kakao
        with self.kakao_config(), patch.object(kakao, 'start_worker', side_effect=kakao.worker), \
                patch.object(kakao, 'send_callback', return_value=False), \
                patch.object(self.agent, 'urlopen', return_value=provider('answer', '안녕하세요.')):
            self.assertTrue(self.kakao_post().json['useCallback'])
            saved = self.client(teacher=True).get(PATH).json['items'][0]
            self.assertEqual(saved['kakao_delivery'], 'failed_or_uncertain')
            self.assertTrue(saved['needs_person'])


if __name__ == '__main__':
    unittest.main()
