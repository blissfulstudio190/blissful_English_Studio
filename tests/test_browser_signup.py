"""Browser regression: real DOM and Flask routes, disposable DB and no external mail."""
import os
import re
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from studio_sources import learning_tools_source
from unittest.mock import patch
from zoneinfo import ZoneInfo
from werkzeug.serving import make_server
from playwright.sync_api import expect, sync_playwright

UI_CONTROLS = (Path(__file__).resolve().parents[1] / 'frontend/js/ui-controls.js').read_text()


STUDIO_DATES = (Path(__file__).resolve().parents[1] / 'frontend/js/studio-dates.js').read_text()


def checkout_rules(js):
    workspace=(Path(__file__).resolve().parents[1]/'frontend/js/trial-booking.js').read_text()
    return (js[js.index('function studentPassOrders('):js.index('const paymentNoticeSeen=')]+
            js[js.index('function tossEnabled('):js.index('function renderCheckoutExistingBankOrder(')]+
            js[js.index('function trialNeedsPhone('):js.index('function defaultCheckoutPaymentMethod(')]+
            workspace[workspace.index('function isTrialPass('):workspace.index('function syncTrialAvailability(')])


class BrowserSignup(unittest.TestCase):
    def _student_directory(self, browser, orders=(), ledgers=None):
        from datetime import date
        from urllib.parse import parse_qs, urlsplit
        from studio_assets import public_scripts, public_styles, startup_shell

        shell = startup_shell(date(2026, 12, 21), (), 'teacher')
        assets = {f'/studio-assets/{key}-{digest}.js': body
                  for key, (digest, body, _) in public_scripts().items()}
        assets[f'/studio-assets/styles-{public_styles()[0]}.css'] = public_styles()[1]
        ledgers = {} if ledgers is None else ledgers

        roster = [dict(id=key, name=name, nickname='별_'+key, email=key+'@example.invalid', created=1700000000)
                  for key, name in [('a', '테스트 가'), ('b', '테스트 나')]]
        actions = []
        responses = {
            '/api/config': dict(demo=True, business=[]),
            '/api/student/me': dict(teacher=True, student=None),
            '/api/studio/workspace': dict(students=roster, items=[], adjustments=[]),
            '/api/admin/records': dict(records=[]),
            '/api/admin/passes': dict(orders=orders),
            '/api/admin/manual-slots': dict(slots=['15:00']),
            '/api/admin/review-gifts': {'students': [dict(gifts=[], reviews=[])]},
            '/api/admin/student-learning': dict(garden={}, items=[]),
            '/api/admin/booking-history': dict(events=[]),
        }

        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            if url.path == '/':
                return route.fulfill(content_type='text/html; charset=utf-8', body=shell)
            if url.path in assets:
                return route.fulfill(body=assets[url.path],
                                     content_type='text/css' if url.path.endswith('.css') else 'application/javascript')
            if url.path == '/api/admin/accounting/student':
                owner = parse_qs(url.query)['owner'][0]
                return route.fulfill(json=ledgers.get(owner, dict(entries=[], payments=[], excluded_payments=[])))
            if url.path in ('/api/studio/action', '/api/admin/accounting/entry'):
                data = route.request.post_data_json
                actions.append(data)
                if url.path == '/api/admin/accounting/entry' and data.get('student_id') in ledgers:
                    ledger = ledgers[data['student_id']]
                    ledger['entries'].append(dict(data, id='manual', description='Sample payment'))
                if actions[-1].get('delta') == '-1':
                    return route.fulfill(status=400, json={'error': 'Not enough unused passes.'})
                return route.fulfill(json={'ok': True})
            if url.path.startswith('/api/'):
                return route.fulfill(json=responses.get(url.path, dict(items=[], rows=[], messages=[], notifications=[])))
            return route.fulfill(status=204)

        page = browser.new_page(service_workers='block')
        page.route('**/*', serve)
        page.goto('https://studio.test/?page=students')
        expect(page.locator('#adminStudentList .directory-name-link')).to_have_count(2)
        return page, actions

    def test_pass_adjustment_uses_displayed_student_from_both_entry_points(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page, actions = self._student_directory(browser)
            page.locator('#adminStudentList .directory-name-link').filter(has_text='별_a').click()
            page.locator('[data-student-tab="payments"]').click()
            page.locator('#adminStudentDetails').get_by_role('button', name='수강권 조정').click()
            dialog = page.locator('#adminPassAdjustDialog')
            form = dialog.locator('#adjustForm')
            expect(dialog.locator('#adminPassAdjustOwner')).to_contain_text('테스트 가')
            form.locator('[name=duration]').select_option('50')
            for value, accepted in [('0.5', True), ('-0.5', True), ('0.3', False), ('1', True)]:
                form.locator('[name=delta]').fill(value)
                self.assertEqual(form.evaluate('f=>f.checkValidity()'), accepted, value)
            classification = form.locator('[name=financial_state]')
            expect(classification).to_be_enabled()
            classification.select_option('pending')
            form.locator('[name=reason]').fill('50분 1회 수강권')
            form.locator('[name=message]').fill('수강권 1회 넣어 드렸어요!')
            for width, height in [(1280, 800), (320, 720), (844, 390), (390, 844)]:
                page.set_viewport_size(dict(width=width, height=height))
                self.assertTrue(dialog.evaluate('el=>el.scrollWidth<=el.clientWidth+1'))
                note, message = (form.locator(f'[name={name}]').bounding_box() for name in ('reason', 'message'))
                self.assertAlmostEqual(note['x'], message['x'], delta=1)
                self.assertAlmostEqual(note['width'], message['width'], delta=1)
            # Simulate a blank legacy selection and two submits before the response.
            form.evaluate("""form=>{
                const old=document.getElementById('extraStudent');
                if(old)old.selectedIndex=-1;
                form.requestSubmit();form.requestSubmit();
            }""")
            expect(dialog).to_be_hidden()
            expect(page.locator('#extraStatus')).to_have_text('수강권을 조정하고 메시지를 보냈습니다.')
            self.assertEqual(actions, [dict(action='adjust', owner='a', duration='50', delta='1', reason='50분 1회 수강권', message='수강권 1회 넣어 드렸어요!', financial_state='pending')])
            page.wait_for_function("!document.getElementById('adjustForm').dataset.saving")

            page.locator('[data-student-tab="booking"]').click()
            page.locator('#adminStudentDetails').get_by_role('button', name='수동 예약').click()
            page.locator('#adminPassAdjustOpen').click()
            expect(form.locator('[name=delta]')).to_have_value('')
            form.locator('[name=delta]').fill('-1')
            page.evaluate("extraOwner='b'")
            form.locator('button[type=submit]').click()
            expect(dialog.locator('#adminPassAdjustStatus')).to_contain_text('다시 선택')
            expect(form.locator('[name=delta]')).to_have_value('-1')
            self.assertEqual(len(actions), 1)

            # Closing during a pending write must not hide a rejection or retry the write.
            page.keyboard.press('Escape')
            page.evaluate("view('extras',false,{studentOwner:'b'});selectStudentManagementTab('manual')")
            expect(page.locator('#manualOwner')).to_contain_text('테스트 나')
            page.locator('#adminPassAdjustOpen').click()
            expect(dialog.locator('#adminPassAdjustOwner')).to_contain_text('테스트 나')
            form.locator('[name=duration]').select_option('100')
            form.locator('[name=delta]').fill('-1')
            expect(classification).to_be_disabled()
            expect(classification).to_be_hidden()
            form.evaluate("f=>{f.requestSubmit();f.closest('dialog').close()}")
            expect(page.locator('#extraStatus')).to_have_text('Not enough unused passes.')
            self.assertEqual(actions[1:], [dict(action='adjust', owner='b', duration='100', delta='-1', reason='', message='')])

    def test_review_management_omits_descriptions_and_keeps_actions(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page, _ = self._student_directory(browser)
            gifts, reviews = [], []
            student = dict(id='a', name='테스트 가', email='a@example.invalid', created=1700000000)
            page.route('**/api/admin/review-gifts', lambda route: route.fulfill(json=dict(students=gifts)))
            page.route('**/api/studio/workspace', lambda route: route.fulfill(
                json=dict(students=[student], items=reviews, adjustments=[])))
            page.evaluate("view('reviews')")
            panel = page.locator('#reviewModeration')
            expect(panel).to_be_visible()
            page.evaluate('loadReviews()')
            expect(panel.locator('h2')).to_have_count(2)
            expect(panel.locator('p, details')).to_have_count(0)
            shots = os.environ.get('STUDIO_SHOTS')
            if shots:
                page.set_viewport_size(dict(width=390, height=844))
                page.screenshot(path=shots + '/empty.png')

            reviews.append(dict(id='r', owner='a', kind='review', rating=5, state='pending',
                                text='좋은 수업이었습니다.', created=1700000000))
            gifts.append(dict(owner='a', name='테스트 가', phone='', reviews=[], groups=[['r']], gifts=[
                dict(id='g1', status='selected', drink='아메리카노', approved_at=1700000000),
                dict(id='g2', status='sent', drink='아메리카노', approved_at=1700000000, sent_at=1700000000)]))
            page.evaluate('loadReviews()')
            for name in ('Publish', 'Hide', '기프티콘 지급 승인', '발송 완료 처리', '수신 확인 기록'):
                expect(panel.get_by_role('button', name=name, exact=True)).to_be_visible()
            for width, height in ((320, 740), (390, 844), (844, 390), (1280, 900)):
                page.set_viewport_size(dict(width=width, height=height))
                self.assertTrue(panel.evaluate('el=>el.scrollWidth<=el.clientWidth+1'), width)
            if shots:
                page.set_viewport_size(dict(width=390, height=844))
                page.screenshot(path=shots + '/filled.png', full_page=True)

    def test_booking_picker_keeps_passes_and_submission_with_selected_student(self):
        orders = [dict(id='pass-b', student_id='b', amount=190000, status='demo',
                       created=1700000000, duration=50, quantity=4, remaining=1)]
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page, actions = self._student_directory(browser, orders)
            # A failed history panel must not block booking or expose another student's passes.
            page.route('**/api/admin/booking-history*',
                       lambda route: route.fulfill(status=503, json={'error': 'History unavailable'}))
            page.evaluate("openManagedStudent('a','manual')")
            expect(page.locator('#adminStudentDetails')).to_contain_text('History unavailable')
            expect(page.locator('#manualOwner')).to_contain_text('테스트 가')
            # A student without passes can still be booked, explicitly without one.
            form = page.locator('#manualForm')
            expect(page.locator('#manualDurations button')).to_have_count(3)
            expect(page.locator('#manualDurations')).to_contain_text('수강권 없이')
            page.locator('#manualDurations .duration-50').click()
            expect(form.locator('[name=duration]')).to_have_value('50')
            expect(form.locator('button[type=submit]')).to_have_text('Reserve without pass')
            page.locator('#manualSlots button[data-time="15:00"]').click()
            shots = os.environ.get('STUDIO_ROSTER_SHOTS')
            for width in (1280, 390, 320):
                page.set_viewport_size(dict(width=width, height=844))
                self.assertLessEqual(form.evaluate('f=>f.scrollWidth-f.clientWidth'), 1)
                if shots:
                    form.screenshot(path=f'{shots}/manual-{width}.png')
            page.set_viewport_size(dict(width=1280, height=720))
            form.evaluate('f=>f.requestSubmit()')
            expect(page.locator('#extraStatus')).to_have_text('Saved successfully.')
            self.assertEqual([actions[0][k] for k in ('action', 'owner', 'duration', 'without_pass')],
                             ['manual', 'a', '50', True])
            actions.clear()

            page.evaluate('openTeacherBookingPicker()')
            picker = page.locator('#teacherStudentPicker')
            picker.locator('input[type=search]').fill('테스트 나')
            picker.get_by_role('button', name='별_b').click()
            expect(page.locator('#manualOwner')).to_contain_text('테스트 나')
            expect(page.locator('#manualDurations button')).to_have_count(1)
            form = page.locator('#manualForm')
            expect(form.locator('[name=duration]')).to_have_value('50')
            page.locator('#manualSlots button[data-time="15:00"]').click()
            page.evaluate("extraOwner='a'")
            form.evaluate('f=>f.requestSubmit()')
            expect(page.locator('#extraStatus')).to_contain_text('다시 선택')
            self.assertEqual(actions, [])

            page.evaluate("openManagedStudent('b','manual')")
            page.locator('#manualSlots button[data-time="15:00"]').click()
            form.evaluate('f=>{f.requestSubmit();f.requestSubmit()}')
            expect(page.locator('#extraStatus')).to_have_text('Saved successfully.')
            self.assertEqual(len(actions), 1)
            self.assertEqual([actions[0][k] for k in ('action', 'owner', 'duration', 'start')],
                             ['manual', 'b', '50', '15:00'])
            self.assertIs(actions[0]['without_pass'], False)

    def test_lesson_note_student_list_matches_default_student_directory(self):
        people = [
            dict(id='b', name='테스트 나'),
            dict(id='z', name='Zoe', enrollment_status='active'),
            dict(id='a', name='테스트 가'),
            dict(id='m', name='amy'),
            dict(id='pending', name='Pending', invited_at=1, invited_pending=1, invitation_delivery='sent'),
            dict(id='private', name='Private', invited_at=1, invited_pending=1, invitation_delivery='private'),
            dict(id='joined', name='Joined', invited_at=1, invited_pending=0, invitation_delivery='sent'),
            dict(id='inactive', name='Inactive', enrollment_status='inactive'),
            dict(id='withdrawn', name='Withdrawn', enrollment_status='withdrawn'),
            dict(id='copy', name='Zoe', invited_at=1, invited_pending=1, invitation_delivery='private', duplicate=True),
        ]
        roster = [dict(dict(nickname='별_'+p['id'],email=p['id']+'@example.invalid', created=1700000000), **p) for p in people]
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page, _ = self._student_directory(browser)
            page.route('**/api/studio/workspace*', lambda route: route.fulfill(
                json=dict(students=roster, items=[], adjustments=[])))
            page.evaluate('loadExtras()')
            names = page.locator('#adminStudentList .directory-name-link')
            expect(names).to_have_count(6)
            directory = names.all_text_contents()
            self.assertEqual(set(directory), {'별_a', '별_b', '별_z', '별_m', '별_private', '별_joined'})

            page.evaluate("view('teacherNotesPage')")
            notes = page.locator('#teacherNotesBody')
            notes.get_by_role('button', name='학생별').click()
            picker = notes.locator('.teacher-picker-students button')
            expect(picker).to_have_text(directory)
            notes.get_by_role('searchbox').fill('Withdrawn')
            expect(picker).to_have_count(0)

            # Manual booking reads the same roster, searches it and follows later changes.
            page.evaluate('openTeacherBookingPicker()')
            dialog = page.locator('#teacherStudentPicker')
            choices = dialog.locator('.teacher-picker-students button')
            search = dialog.get_by_role('searchbox', name='학생 닉네임 검색')
            expect(choices).to_have_text(directory)
            search.fill('테스트')
            expect(choices).to_have_text(['별_a', '별_b'])
            changed = [p for p in roster if p['id'] != 'a'] + [
                dict(id='new', name='테스트 다', nickname='별_new', email='new@example.invalid', created=1700000001)]
            page.route('**/api/admin/student-roster*', lambda route: route.fulfill(
                json=dict(revision='two', students=changed)))
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            expect(choices).to_have_text(['별_b', '별_new'])
            expect(search).to_have_value('테스트')
            for width in (1280, 390, 320):
                page.set_viewport_size(dict(width=width, height=800))
                self.assertLessEqual(dialog.evaluate('d=>d.scrollWidth-d.clientWidth'), 1)
            shots = os.environ.get('STUDIO_ROSTER_SHOTS')
            if shots:
                page.set_viewport_size(dict(width=390, height=844))
                page.screenshot(path=shots + '/picker.png')
            # No name is dropped from a long roster, and the last one can be reached.
            search.fill('')
            page.unroute('**/api/admin/student-roster*')
            page.route('**/api/admin/student-roster*', lambda route: route.fulfill(json=dict(
                revision='three', students=[dict(id=f's{n}', name=f'Student {n:03}') for n in range(130)])))
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            expect(choices).to_have_count(130)
            choices.last.scroll_into_view_if_needed()
            expect(choices.last).to_be_in_viewport()
            page.unroute('**/api/admin/student-roster*')
            page.route('**/api/admin/student-roster*', lambda route: route.fulfill(
                json=dict(revision='two', students=changed)))
            page.keyboard.press('Escape')

            # An open Students list follows the same change.
            page.evaluate("view('extras')")
            expect(names).to_have_count(6)
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            expect(names.filter(has_text='별_new')).to_have_count(1)
            expect(names.filter(has_text='별_a')).to_have_count(0)
            page.locator('#adminEnrollmentFilter').select_option('all')
            expect(page.locator('#adminStudentList')).to_contain_text('중복')

    def test_member_ledger_keeps_owner_on_submit_and_allows_unlinked_general_entries(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page, actions = self._student_directory(browser)
            page.evaluate("openManagedStudent('a','payments')")
            details = page.locator('#adminStudentDetails')
            details.get_by_role('button', name='수동 결제 등록').click()
            form = page.locator('#acctForm')
            member = form.locator('[name=student_id]')
            expect(member).to_have_value('a')
            expect(member).to_be_disabled()
            expect(member.locator('option')).to_have_text('테스트 가')
            page.evaluate("extraOwner='b'")
            form.evaluate("f=>{f.elements.amount.value='24000';f.requestSubmit()}")
            expect(page.locator('#acctFormStatus')).to_contain_text('다시 선택')
            self.assertEqual(actions, [])
            page.evaluate("document.getElementById('acctDialog').close()")

            page.evaluate("openManagedStudent('b','payments')")
            details.get_by_role('button', name='수동 환불 기록').click()
            expect(member).to_have_value('b')
            expect(member).to_be_disabled()
            form.evaluate("f=>{f.elements.amount.value='24000';f.requestSubmit();f.requestSubmit()}")
            expect(page.locator('#extraStatus')).to_have_text('거래 내역을 저장했습니다.')
            self.assertEqual(len(actions), 1)
            self.assertEqual([actions[0][k] for k in ('kind', 'student_id', 'amount')], ['refund', 'b', 24000])

            page.evaluate("currentStudioView='accountingPage';acctOpen('sale')")
            expect(member).to_be_enabled()
            expect(member).to_have_value('')
            expect(member.locator('option')).to_have_count(3)

    def test_member_ledger_dialogs_work_while_accounting_is_hidden(self):
        order = dict(id='pending', student_id='b', amount=24000, duration=50,
                     quantity=1, remaining=0, status='card_pending', created=1797685200)
        payment = dict(id='purchase:earlier', order='earlier', kind='purchase', name='테스트 나',
                       day='2026-11-01', amount=190000, method='Card')
        ledger = dict(entries=[], payments=[payment], excluded_payments=[])
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page, writes = self._student_directory(browser, [order], {'b': ledger})
            page.locator('.student-directory-name').filter(has_text='별_b').click()
            page.locator('[data-student-tab="payments"]').click()
            card = page.locator('.admin-purchases-card')
            expect(card.locator('.acct-transaction-record')).to_contain_text('₩190,000')
            # The rest of the directory and any in-progress booking must stay mounted.
            requests = []
            page.on('request', lambda r: requests.append(r.url))
            dialog = page.locator('#acctDialog')
            for kind, label, width in [('sale', '+ 수동 결제 등록', 1366), ('refund', '+ 수동 환불 기록', 320)]:
                page.set_viewport_size(dict(width=width, height=720))
                card.get_by_role('button', name=label).click()
                expect(page.locator('#accountingPage')).to_be_hidden()
                expect(dialog).to_be_visible()
                expect(dialog.locator('[name=kind]')).to_have_value(kind)
                expect(dialog.locator('[name=student_id]')).to_have_value('b')
                self.assertTrue(dialog.evaluate('d=>d.matches(":modal") && d.contains(document.activeElement)'))
                self.assertLessEqual(dialog.evaluate('d=>d.scrollWidth-d.clientWidth'), 1)
                if kind == 'sale':
                    dialog.locator('[name=amount]').fill('24000')
                    dialog.locator('[type=submit]').click()
                    expect(card.locator('.acct-editable-row').filter(has_text='Sample payment')).to_be_visible()
                else:
                    page.keyboard.press('Escape')
                expect(dialog).to_be_hidden()
            self.assertEqual([(e['student_id'], e['kind'], e['amount']) for e in writes],
                             [('b', 'sale', 24000)])
            for endpoint in ('studio/workspace', 'admin/records', 'admin/passes'):
                self.assertNotIn('https://studio.test/api/' + endpoint, requests)
            expect(card).to_contain_text('카드결제 대기')
            expect(card).to_contain_text('잔여 0회')
            card.locator('.acct-transaction-record').get_by_role('button', name='Edit', exact=True).click()
            correction = page.locator('#acctCorrectionDialog')
            expect(correction).to_be_visible()
            expect(correction.locator('[name=amount]')).to_have_value('190000')
            correction.locator('#acctCorrectionClose').click()
            expect(correction).to_be_hidden()
            card.get_by_role('button', name='+ 수동 결제 등록').click()
            expect(dialog).to_be_visible()
            page.evaluate("view('about')")
            expect(page.locator('#about')).to_be_visible()
            expect(page.locator('dialog:modal')).to_have_count(0)
            self.assertEqual(len(writes), 1)

    def test_member_ledger_distinguishes_a_saved_entry_from_a_failed_refresh(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page, actions = self._student_directory(browser)
            page.evaluate("openManagedStudent('a','payments')")
            expect(page.locator('#memberLedgerRows')).to_contain_text('등록된 거래 내역이 없습니다.')
            page.route('**/api/admin/accounting/student?*',
                       lambda r: r.fulfill(status=503, json={'error': 'Ledger unavailable'}))
            page.get_by_role('button', name='수동 결제 등록').click()
            page.locator('#acctForm [name=amount]').fill('24000')
            page.locator('#acctForm [type=submit]').click()
            expect(page.locator('#acctDialog')).to_be_hidden()
            expect(page.locator('#extraStatus')).to_contain_text('변경은 완료됐지만')
            expect(page.locator('#memberLedgerRows')).to_contain_text('Ledger unavailable')
            self.assertEqual(len(actions), 1)

    def test_connected_booking_checkout_and_profile_actions(self):
        """Exercise the real compact page styles, including icons added after navigation."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        member = dict(id='sample', name='Sample', guest_trial=False)
        order = dict(id='sample-order', status='bank_pending', payment_method='bank', amount=190000,
                     student_id=member['id'], duration=50, quantity=4, remaining=0, created=1797728400)
        reads = {
            '/api/config': dict(business=[], bankTransferEnabled=True, bankAutoEnabled=True,
                                bankAccount=dict(bank='Sample', holder='Example', account='000')),
            '/api/student/me': dict(student=None, teacher=False),
            '/api/student/passes': dict(orders=[order]),
        }

        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test' or route.request.method != 'GET':
                return route.abort()
            if url.path == '/':
                return route.fulfill(body=load_studio_page(), content_type='text/html; charset=utf-8')
            if url.path.startswith('/api/'):
                return route.fulfill(json=reads.get(url.path, dict(items=[], orders=[], slots=[], records=[],
                                                                   notifications=[], events=[], materials=[], garden={})))
            return route.abort()

        with sync_playwright() as pw, pw.chromium.launch(executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None) as browser:
            page = browser.new_page(service_workers='block')
            page.route('**/*', serve)

            def check_row(selector, count, widths, equal_width=True):
                controls = page.locator(selector)
                expect(controls).to_have_count(count)
                # The controls can be in the page a moment before their section shows.
                expect(controls.first).to_be_visible()
                for width in widths:
                    with self.subTest(width=width, selector=selector):
                        page.set_viewport_size(dict(width=width, height=390 if width == 844 else 850))
                        boxes = controls.evaluate_all("""items=>items.map(item=>{
                            const b=item.getBoundingClientRect(), s=getComputedStyle(item);
                            const text=document.createRange();
                            text.selectNodeContents(item);
                            return {x:b.left,right:b.right,y:b.top,w:b.width,h:b.height,font:s.fontSize,
                              closes:item.hasAttribute('data-close-mark'),
                              inside:b.left>=0 && b.right<=innerWidth+1 && item.scrollWidth<=item.clientWidth+1,
                              lines:new Set([...text.getClientRects()].map(r=>Math.round(r.top))).size};
                        })""")
                        for index, box in enumerate(boxes):
                            self.assertTrue(box['inside'], boxes)
                            self.assertEqual(box['lines'], 1, boxes)
                            self.assertGreaterEqual(box['h'], 44, boxes)
                            # A close button is one ✕; its hidden name has no size.
                            if not box['closes']:
                                self.assertEqual(box['font'], boxes[0]['font'], boxes)
                            for prop in (('y', 'h', 'w') if equal_width else ('y', 'h')):
                                self.assertAlmostEqual(box[prop], boxes[0][prop], delta=1, msg=boxes)
                            if index:
                                self.assertAlmostEqual(box['x'] - boxes[index-1]['right'], 8, delta=1, msg=boxes)

            page.goto('https://studio.test/')
            page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
            page.evaluate("view('about')")
            check_row('.about-price-actions button', 2, [320, 360, 390], equal_width=False)
            page.evaluate("view('account')")
            check_row('.trial-links button', 3, [768, 844], equal_width=False)

            reads['/api/student/me']['student'] = member
            page.goto('https://studio.test/?page=booking')
            page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
            expect(page.locator('#bookingBuyPass')).to_be_visible()
            expect(page.locator('#pay')).to_be_disabled()
            # Without a pass, buying one is the only action shown.
            check_row('.booking-action-dock button:not(.hidden)', 1, [320, 390, 1440])
            page.evaluate("showBookingSuccess({date:'2026-12-28',start:'15:00',duration:50,lesson_mode:'online'},1,false)")
            check_row('#bookingSuccessDialog button', 2, [320, 390, 1440], equal_width=False)
            page.evaluate("clearBookingSuccess();beginPassCheckout({n:50,q:4})")
            check_row('.checkout-existing-actions button', 3, [320, 360, 390, 1440])
            page.evaluate("view('purchaseHistory')")
            check_row('#passOrders .history-actions button', 2, [320, 390, 1440])
            page.evaluate("selectProfilePane('voice')")
            check_row('#profileSpeechSettings .compact-voice-row button', 2, [320, 390, 1440])

    def test_back_releases_modals_in_hidden_pages_and_learning_tabs(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        reads = {
            '/api/config': dict(business=[]),
            '/api/student/me': dict(student=None, teacher=False),
            '/api/reviews': dict(reviews=[]),
            '/api/slots': dict(slots=['20:00']),
            '/api/learning/overview': dict(tasks=[dict(id='task', text='Example task', done=False)]),
        }

        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test' or route.request.method != 'GET':
                return route.abort()
            if url.path == '/':
                return route.fulfill(body=load_studio_page(), content_type='text/html; charset=utf-8')
            if url.path.startswith('/api/'):
                return route.fulfill(json=reads.get(url.path, dict(items=[], slots=[], records=[], orders=[],
                                                                   materials=[], notifications=[], garden={})))
            return route.abort()

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(service_workers='block')
            page.route('**/*', serve)
            for member, cases in [
                (None, [('about', 'reviews', '#reviewPerksOpen', '#reviewPerksDialog')]),
                (dict(id='sample', name='Sample', guest_trial=False),
                 [(previous, 'myLessons', '#learningTaskList [data-action-icon=calendar]',
                   '#learningTaskDeadlineDialog') for previous in ('about', 'studentMaterialsPage')]),
            ]:
                reads['/api/student/me']['student'] = member
                page.goto('https://studio.test/')
                page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
                for previous, current, trigger, dialog in cases:
                    with self.subTest(previous=previous, current=current):
                        page.evaluate('id=>view(id)', previous)
                        page.evaluate("id=>view(id,false,{learningTab:'journey'})", current)
                        page.locator(trigger).click()
                        # To-do settings open under their task instead of over the page.
                        modal = dialog != '#learningTaskDeadlineDialog'
                        expect(page.locator(dialog + (':modal' if modal else ':not(:modal)'))).to_be_visible()
                        page.go_back()
                        expect(page.locator('#' + previous)).to_be_visible()
                        # A hidden modal still makes the entire destination inert.
                        expect(page.locator('dialog:modal')).to_have_count(0)

    def test_same_day_cancellation_only(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        def lesson(ident, date, start, end):
            return dict(id=ident, student_id='sample', date=date, start=start, end=end, duration=50, status='paid',
                        lesson_mode='online', lesson_location='online', pass_order='pass')
        records = [lesson('soon', '2026-12-15', '15:00', '15:50'), dict(lesson('late', '2026-12-15', '12:00', '12:25'), duration=25),
                   lesson('later', '2026-12-22', '15:00', '15:50')]
        reads = {
            '/api/config': dict(business=[],contactAI=True),
            '/api/student/me': dict(student=dict(id='sample', name='Sample', guest_trial=False), teacher=False),
            '/api/student/history': dict(records=records, events=[]),
            '/api/slots': dict(slots=['17:00']),
        }
        sent, asked, enquiries = [], [], []

        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            if url.path.startswith('/static/'):
                asset = Path(__file__).resolve().parents[1] / url.path[1:]
                if asset.is_file():
                    return route.fulfill(path=asset)
            if url.path == '/api/studio/contact' and route.request.method=='POST':
                data=route.request.post_data_json
                enquiries.append(data)
                return route.fulfill(json=dict(ok=True,item=dict(id='question',title=data['title'],text=data['text'],
                    replies=[dict(author='ai',text='수업 당일에는 시작 전까지 취소만 가능합니다.',created=1797260402)])))
            if url.path == '/api/student/change':
                data=route.request.post_data_json
                if data['action']=='quote':
                    row=next(r for r in records if r['id']==data['id'])
                    quote={k:row[k] for k in ('id','date','start','duration')}
                    return route.fulfill(json=dict(ok=True,quote=dict(quote,pass_returned=0 if row['duration']==25 else 0.5)))
                sent.append(data)
                reads['/api/student/history']['events']=[
                    dict(action='cancelled',actor='student',created=1797260402,new_date='2026-12-15',
                         new_start='15:00',new_end='15:50',pass_returned=0.5),
                    dict(action='cancelled',actor='student',created=1797260401,new_date='2026-12-15',
                         new_start='12:00',new_end='12:25',pass_returned=0)]
                return route.fulfill(json=dict(ok=True, pass_returned=0.5))
            if url.path == '/':
                return route.fulfill(body=load_studio_page(), content_type='text/html; charset=utf-8')
            if url.path == '/api/slots':
                asked.append(url.query)
            if url.path.startswith('/api/'):
                return route.fulfill(json=reads.get(url.path, dict(items=[], slots=[], records=[], orders=[],
                                                                   materials=[], notifications=[], garden={})))
            return route.abort()

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            for width in (320, 390, 844, 1440):
                with self.subTest(width=width):
                    page = browser.new_page(viewport=dict(width=width, height=390 if width==844 else 900), service_workers='block')
                    page.clock.install(time='2026-12-14T14:59:00Z')  # 23:59 in Seoul
                    page.route('**/*', serve)
                    page.goto('https://studio.test/?page=booking')
                    page.wait_for_function('sessionReady&&!!window.studentJournal')
                    page.evaluate("(async()=>{view('student');await loadHistory();selectBookingPane('upcoming')})()")
                    if width == 320:
                        page.add_style_tag(content='html{font-size:125%!important}')
                    changes = page.locator('.reservation-actions').get_by_role('button', name='예약 변경', exact=True)
                    expect(changes).to_have_count(3)
                    expect(changes.nth(1)).to_be_enabled()
                    page.clock.fast_forward(61000)
                    expect(changes.nth(0)).to_be_disabled()
                    expect(changes.nth(1)).to_be_disabled()
                    expect(changes.nth(2)).to_be_enabled()
                    cancel = page.locator('.reservation-actions').get_by_role('button', name='예약 취소', exact=True)
                    expect(cancel.nth(1)).to_be_enabled()
                    preview = os.environ.get('SAME_DAY_PREVIEW')
                    if preview:
                        changes.nth(1).scroll_into_view_if_needed()
                        page.locator('#upcomingCard').screenshot(path=f'{preview}/same-day-{width}.png')
                    support=page.locator('#learningToolsDialog')
                    before=len(enquiries)
                    page.locator('.reservation-actions').nth(1).get_by_role('button',name='도움이 필요하세요?').click()
                    expect(support).to_be_visible()
                    expect(support.locator('textarea')).to_have_value('50분 수업의 예약 변경과 취소 기준을 알고 싶어요.')
                    self.assertEqual(len(enquiries),before)
                    if preview:
                        support.screenshot(path=f'{preview}/booking-support-{width}.png')
                    support.get_by_role('button',name='동의하고 AI 상담 시작',exact=True).click()
                    expect(support).to_contain_text('수업 당일에는 시작 전까지 취소만 가능합니다.')
                    self.assertEqual(enquiries[-1],dict(action='new',chat=True,ai=True,title='예약 문의',text='50분 수업의 예약 변경과 취소 기준을 알고 싶어요.'))
                    page.locator('#learningToolsClose').click()
                    prompts = []
                    def confirm(dialog):
                        prompts.append(dialog.message)
                        if len(prompts)==1:
                            dialog.dismiss()
                        else:
                            dialog.accept()
                    page.on('dialog', confirm)
                    with page.expect_event('dialog'):
                        cancel.nth(0).click()
                    self.assertIn('수강권은 반환되지 않습니다.',prompts[0])
                    cancel.nth(1).click()
                    page.wait_for_function("!!document.body.innerText.includes('취소되었습니다')")
                    self.assertIn('0.5회',prompts[1])
                    self.assertEqual(sent[-1],dict(id='soon',action='cancel',quote=dict(
                        id='soon',date='2026-12-15',start='15:00',duration=50,pass_returned=0.5)))
                    self.assertFalse(any('reschedule=soon' in query for query in asked))
                    page.evaluate("view('profile');selectProfilePane('bookingHistory')")
                    history=page.locator('#bookingHistorySection')
                    expect(history).to_contain_text('수강권 0.5회 반환')
                    expect(history).to_contain_text('수강권 0회 반환')
                    if preview:
                        history.screenshot(path=f'{preview}/booking-history-{width}.png')
                    page.evaluate('config.contactAI=false')
                    history.get_by_text('고객센터 문의하기').click()
                    expect(support.get_by_role('button',name='상담원에게 문의')).to_be_visible()
                    expect(support.get_by_role('button',name='AI 상담')).to_have_count(0)
                    page.close()

    def test_month_grid_preserves_booking_and_teacher_actions(self):
        js = Path(__file__).resolve().parents[1] / 'frontend/js'
        def fragment(file, start, end):
            source = (js / file).read_text()
            return source[source.index(start):source.index(end, source.index(start))]
        booking = fragment('booking-and-account.js', 'function renderCal(){', 'let slotWatchMode=')
        manual = fragment('rich-text.js', 'function renderManualCalendar(){', 'function renderManualDurations(')
        holidays = fragment('teacher-booking-actions.js', 'function holidayName(', 'function areaName(')
        teacher = fragment('teacher-calendar-workspace.js', 'function drawAdminCalendar(){', 'async function openCalendarNote(')
        attendance = fragment('teacher-booking-actions.js', 'const ATTENDANCE=', 'async function markStudentAttendance(')
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(timezone_id='America/Toronto')
            page.clock.set_fixed_time('2028-02-27T16:00:00Z')  # Feb 28 in Seoul
            page.set_content("""
                <script type="application/json" id="studioSchedule">{"holidays":{"2028-02-29":"Holiday"}}</script>
                <b id="homeMonth"></b><button id="homePrev"></button><button id="homeNext"></button>
                <div id="homeCalendar"></div><div id="homeSlots"></div><p id="homeSlotHint"></p><b id="homeSlotTitle"></b>
                <b id="month"></b><button id="prev"></button><button id="next"></button>
                <div id="calendar"></div><p id="bookingCalendarMessage"></p>
                <form id="manualForm"><input name="date" value="2028-02-28"><b id="manualMonth"></b>
                <button id="manualPrev"></button><button id="manualNext"></button><div id="manualCalendar"></div></form>
                <b id="adminMonthLabel"></b><div id="adminCalendarGrid"></div>""")
            page.add_script_tag(content=STUDIO_DATES + UI_CONTROLS + (js / 'home-calendar.js').read_text())
            page.add_script_tag(content="""
                const $=s=>document.querySelector(s),today=()=>'2028-02-28',pretty=d=>d;
                const dateKey=d=>[d.getFullYear(),d.getMonth()+1,d.getDate()].map(x=>String(x).padStart(2,'0')).join('-');
                const homeLimit=()=>new Date(2028,4,28),dateAvailability=()=>'Open',slotWatchMode=true;
                const studioSchedule={holidays:{'2028-02-29':'Holiday'}};
                const hm=String,teacherBookingName=r=>r.id,lessonModeLabel=()=>'Online';
                let admin=true,editing=null,adminMonthDate=new Date(2028,1,1),year=2028,month=1,selected=today(),start='09:00';
                let manualYear,manualMonth,opened='',refreshes=0;
                const adminCalendarRows=['11:00','09:00','10:00'].map((start,i)=>({
                    start,id:start,date:'2028-02-29',status:i===2?'cancelled':'paid',student_id:'sample'
                }));
                adminCalendarRows.push({start:'12:00',end:'12:30',id:'block',date:'2028-02-29',status:'blocked'});
                let weekDay='';const blockSourceLabel=()=>'직접 닫음';
                function openWeekAt(day){weekDay=day}
                function tapWeekLesson(r){opened=r.id}
                function refreshManualSlots(){refreshes++}
                function renderSlots(){} function summary(){}
                window.studioHomeCalendar.connect({isGuest:()=>false,getSlots:async()=>({slots:[]})});
                window.studioHomeCalendar.reset();
            """ + attendance + holidays + booking + manual + teacher + """
                renderCal();renderManualCalendar();drawAdminCalendar();
            """)
            for grid in ('homeCalendar','calendar','manualCalendar','adminCalendarGrid'):
                cells=page.locator('#'+grid+' > *')
                blanks=1 if grid=='adminCalendarGrid' else 2  # The teacher's weeks start on Monday.
                expect(cells).to_have_count(7+blanks+29)  # Tuesday start, leap year
                expect(cells.first).to_have_text('월' if blanks==1 else '일')
                for i in range(blanks):
                    expect(cells.nth(7+i)).to_be_empty()
                self.assertTrue(cells.last.evaluate('e=>e.matches(".studio-public-holiday") || !!e.querySelector(".studio-public-holiday")'))
            for grid in ('homeCalendar','calendar','manualCalendar'):
                days=page.locator('#'+grid+' .day')
                expect(days.nth(26)).to_be_disabled()
                expect(days.nth(27)).to_have_attribute('aria-pressed','true')
                expect(days.last).to_have_attribute('type','button')
                days.last.click()
                expect(days.last).to_have_attribute('aria-pressed','true')
            self.assertEqual(page.evaluate('[selected,start,refreshes]'),['2028-02-29','',1])
            expect(page.locator('#manualForm input')).to_have_value('2028-02-29')
            last=page.locator('.admin-cal-day').last
            expect(last.locator('.admin-cal-event')).to_have_count(3)
            expect(last.locator('.admin-cal-event.blocked')).to_contain_text('Blocked')
            last.locator('button.admin-cal-event').first.click()
            self.assertEqual(page.evaluate('opened'),'09:00')
            last.locator('.admin-cal-event.blocked').click()
            self.assertEqual(page.evaluate('weekDay'),'2028-02-29')
            page.evaluate("weekDay=''")
            last.get_by_role('button',name='+',exact=True).click()
            self.assertEqual(page.evaluate('weekDay'),'2028-02-29')

    def test_admin_password_manager_only_after_verified_login(self):
        """Exercise real form and navigation; mock the OS/browser credential prompt."""
        import re
        root=Path(__file__).resolve().parents[1]
        markup=(root/'frontend/pages/teacher-calendar.html').read_text(encoding='utf-8')
        form=re.search(r'<form id="loginForm"[\s\S]*?</form>',markup).group(0)
        source=(root/'frontend/js/sms-verification.js').read_text(encoding='utf-8')
        handler=source[source.index('function supportsAdminPasswordSaving()'):source.index("if(!window.studioIndependentAuth)$('#teacherLogout')")]
        harness="""
        const $=s=>document.querySelector(s);let local=false,student=null;
        const config={review:false};
        async function browserPushSubscription(){return null;}
        async function api(path,data){
          await recordAdminFlow({event:'authenticate',path,data});
          if(window.scenario==='invalid')throw Error('Invalid password');
          return {ok:true};
        }
        Object.defineProperty(window,'PasswordCredential',{configurable:true,value:
          scenario==='unsupported'?undefined:class{constructor(data){Object.assign(this,data)}}});
        Object.defineProperty(navigator,'credentials',{configurable:true,value:{
          async store(credential){
            await recordAdminFlow({event:'store',id:credential.id,password:credential.password});
            if(scenario==='declined')throw Error('Declined');
          }
        }});
        """
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for scenario in ('saved','declined','unchecked','unsupported','invalid'):
                    with self.subTest(scenario=scenario):
                        context=browser.new_context()
                        page=context.new_page()
                        events=[]
                        page.expose_function('recordAdminFlow',lambda event:events.append(event))
                        page.route('https://studio.example/**',lambda route:route.fulfill(
                            content_type='text/html',body='<body>Dashboard</body>'))
                        page.goto('https://studio.example/admin-login')
                        page.set_content(form+'<p id="loginError"></p>')
                        page.evaluate('(mode)=>{window.scenario=mode}',scenario)
                        page.add_script_tag(content=harness+handler)
                        self.assertEqual(page.locator('form').get_attribute('method'),'post')
                        self.assertEqual(page.locator('#adminPasswordAccount').get_attribute('autocomplete'),'username')
                        self.assertEqual(page.locator('#adminKey').get_attribute('autocomplete'),'current-password')
                        self.assertEqual(page.locator('#rememberAdminPassword').is_visible(),scenario!='unsupported')
                        self.assertFalse(page.locator('#rememberAdminPassword').is_checked())
                        if scenario not in ('unchecked','unsupported'):
                            page.locator('#rememberAdminPassword').check()
                        page.locator('#adminKey').fill('synthetic-test-password')
                        page.locator('button[type=submit]').click()
                        if scenario=='invalid':
                            page.get_by_text('Invalid password').wait_for()
                            self.assertTrue(page.url.endswith('/admin-login'))
                        else:
                            page.wait_for_url('https://studio.example/?page=admin')
                        self.assertEqual(events[0],{'event':'authenticate','path':'admin/login','data':{
                            'password':'synthetic-test-password','switch_student':True,'push_endpoint':None}})
                        stored=[event for event in events if event['event']=='store']
                        self.assertEqual(stored,[{'event':'store','id':'blissful-admin','password':'synthetic-test-password'}]
                                         if scenario in ('saved','declined') else [])
                        self.assertEqual(page.evaluate('localStorage.length + sessionStorage.length'),0)
                        context.close()
            finally:
                browser.close()

    def test_analytics_real_frame_navigation_and_exclusion_without_google(self):
        """Use real Chromium DOM/history, but intercept every network request."""
        # Load source assignments without importing deployment settings; the
        # signup fixtures later initialize their own disposable environment.
        import ast
        root=Path(__file__).resolve().parents[1]
        source_path=root/'studio_analytics.py'
        names={'GA_SOURCE','GA_SHARED_JS','GA_CLIENT_JS','GA_FRAME_JS'}
        assignments=[node for node in ast.parse(source_path.read_text()).body
                     if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name)
                     and node.targets[0].id in names]
        namespace={'Path':Path,'__file__':str(source_path)}
        exec(compile(ast.Module(body=assignments,type_ignores=[]),str(source_path),'exec'),namespace)
        GA_CLIENT_JS,GA_FRAME_JS=namespace['GA_CLIENT_JS'],namespace['GA_FRAME_JS']
        tag_requests = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            try:
                context = browser.new_context()
                # Only this disposable, fully mocked context acts as a normal visitor.
                context.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>false}); if(window===window.top && !localStorage.getItem('blissful.analytics.consent.v1')) localStorage.setItem('blissful.analytics.consent.v1','yes');")
                page = context.new_page()
                def route(request_route):
                    url = request_route.request.url
                    if url.startswith('https://www.googletagmanager.com/gtag/js?'):
                        tag_requests.append(url)
                        request_route.fulfill(content_type='text/javascript',body='window.__mockAnalyticsLoaded=true;')
                    elif url == 'https://studio.example/analytics-frame':
                        request_route.fulfill(content_type='text/html',body='<html><head><script>'+GA_FRAME_JS+'</script></head><body></body></html>')
                    elif url.startswith('https://studio.example/'):
                        request_route.fulfill(content_type='text/html',body='<html><body><footer></footer><script>'+GA_CLIENT_JS+"window.blissfulAnalytics.view('account');</script></body></html>")
                    else:
                        request_route.abort()
                page.route('**/*',route)
                page.goto('https://studio.example/?utm_source=naver&utm_medium=organic')
                page.wait_for_function("document.querySelector('iframe')?.contentWindow?.__mockAnalyticsLoaded===true")
                frame=page.frames[1]
                self.assertEqual(frame.url,'https://studio.example/?utm_source=naver&utm_medium=organic')
                self.assertEqual(len(tag_requests),1)
                page.evaluate("window.blissfulAnalytics.view('myLessons',{signed:true,learningTab:'lessons'}); window.blissfulAnalytics.learningTab('lessons'); window.blissfulAnalytics.learningTab('vocab');")
                page.wait_for_function("document.querySelector('iframe').contentWindow.dataLayer.filter(c=>c[0]==='event'&&c[1]==='page_view').length===3")
                events=frame.evaluate("Array.from(dataLayer).filter(c=>c[0]==='event'&&c[1]==='page_view').map(c=>c[2].page_location)")
                self.assertEqual(events,['https://studio.example/?utm_source=naver&utm_medium=organic','https://studio.example/?page=learning&tab=lessons','https://studio.example/?page=learning&tab=vocab'])
                self.assertEqual(len(tag_requests),1)
                page.evaluate('window.blissfulAnalytics.excludeTestBrowser()')
                self.assertEqual(page.locator('iframe').count(),0)
                page.reload()
                self.assertEqual(page.locator('iframe').count(),0)
                self.assertEqual(len(tag_requests),1)
            finally:
                browser.close()

    def test_notification_preferences_mobile_channels_and_setup_reason(self):
        import re
        from studio_page import ROOT,load_studio_page
        source=load_studio_page()
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',source))
        teacher=re.search(r'<details id="teacherQaPrefs"[\s\S]*?</form>\s*</details>',source).group(0)
        student=re.search(r'<section[^>]+id="profileNotifications"[\s\S]*?</form>[\s\S]*?</section>\s*</section>',source).group(0)
        runtime=(ROOT/'frontend/js/lesson-questions.js').read_text(encoding='utf-8')
        runtime=runtime[runtime.index('const teacherNoticeKinds='):runtime.index('function openTeacherMessageLink()')]
        shared=(ROOT/'frontend/js/preferences-and-pwa.js').read_text(encoding='utf-8')
        shared=shared[shared.index('function isStudioNativeApp()'):shared.index('async function updatePushDeviceStatus()')]
        harness="""const $=s=>document.querySelector(s);let local=false;
        const config={pushEnabled:false};function qaIdentity(){return 'teacher';}
        const state={preferences:{},emailConfigured:false,emailReady:false,pushReady:false,devices:0};
        const calls=[];
        async function api(path,data){
          calls.push(path);
          if(path==='admin/question-push' && data?.endpoint==='fixture')return {...state,devices:data.disconnect?0:1};
          if(path!=='admin/question-notifications')throw Error('Unexpected provider call');
          if(data)state.preferences=data.preferences;return state;
        }
        """
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (320,430,900):
                    page=browser.new_page(viewport={'width':width,'height':850})
                    # Eligible students reach the channel grid directly from Settings → Notifications.
                    page.set_content(styles+'<main class="wrap"><section id="teacherProfile">'+teacher+'</section><section id="profile" data-active-pane="notifications">'+student+'</section></main>')
                    page.evaluate("""() => {
                        document.querySelector('#teacherQaPrefs').open=true;
                        document.querySelector('#profileNotifications').hidden=false;
                        document.querySelector('#notificationCard').hidden=false;
                    }""")
                    self.assertTrue(page.locator('#profileNotifications h3').first.is_visible())
                    self.assertTrue(page.locator('#teacherQaPrefs').is_visible())
                    self.assertTrue(page.locator('#notificationCard').is_visible())
                    self.assertEqual(page.locator('#teacherQaPrefs .notice-channel-grid').count(),1)
                    self.assertEqual(page.locator('#teacherQaPrefs details.studio-feature-description').count(),0)
                    self.assertEqual(page.locator('#notificationCard .notice-channel-grid').count(),4)
                    for grid in page.locator('.notice-channel-grid').all():
                        self.assertTrue(grid.is_visible())
                        self.assertTrue(grid.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        # Measure each matrix in one browser call so all channel sizes
                        # and breakpoint-sensitive labels come from the same frame.
                        cells=grid.evaluate('''e=>[...e.querySelectorAll(':scope > label')].map(label=>{
                            const visible=node=>node.getClientRects().length>0&&getComputedStyle(node).visibility==='visible';
                            const input=label.querySelector('input');
                            return [visible(label),label.getBoundingClientRect().height,
                                    input.getBoundingClientRect().width,visible(label.querySelector('.notice-channel-label'))];
                        })''')
                        self.assertTrue(cells)
                        for visible,height,control_width,caption_visible in cells:
                            self.assertTrue(visible)
                            self.assertGreaterEqual(height,40)
                            self.assertGreaterEqual(control_width,16)
                            self.assertEqual(caption_visible,width<=600)
                    if width==320:
                        page.add_script_tag(content=harness+shared+runtime)
                        page.evaluate('loadTeacherQaPrefs()')
                        self.assertIn('이메일 수신 주소가 설정되지 않았습니다.',page.locator('#teacherQaDevice').inner_text())
                        self.assertIn('휴대폰 알림 발송 설정이 필요합니다.',page.locator('#teacherQaDevice').inner_text())
                        page.locator('#teacherQaConnect').click()
                        self.assertIn('서버의 휴대폰 알림 발송 설정',page.locator('#teacherQaStatus').inner_text())
                        page.locator('[name=purchase_email]').check()
                        page.locator('#teacherQaSave').click()
                        self.assertEqual(page.locator('#teacherQaStatus').inner_text(),'알림 설정을 저장했습니다.')
                        self.assertTrue(page.evaluate('state.preferences.purchase_email'))
                        self.assertEqual(page.evaluate('Object.keys(state.preferences).length'),30)
                        # Device mutations return readiness and leave unsaved channel edits intact.
                        page.evaluate("""() => {
                            calls.length=0;
                            connectBrowserPush=async()=>({toJSON:()=>({endpoint:'fixture'})});
                            window.browserPushSubscription=async()=>({endpoint:'fixture'});
                        }""")
                        page.locator('[name=purchase_email]').uncheck()
                        page.locator('#teacherQaConnect').click()
                        self.assertIn('1개', page.locator('#teacherQaDevice').inner_text())
                        page.locator('#teacherQaDisconnect').click()
                        self.assertIn('0개', page.locator('#teacherQaDevice').inner_text())
                        self.assertFalse(page.locator('[name=purchase_email]').is_checked())
                        self.assertEqual(page.evaluate('calls'), ['admin/question-push', 'admin/question-push'])
                    page.close()
            finally:
                browser.close()

    def test_teacher_notification_session_recovery(self):
        import re
        from studio_page import ROOT, load_studio_page
        panel = re.search(r'<details id="teacherQaPrefs"[\s\S]*?</form>\s*</details>', load_studio_page()).group()
        js = (ROOT / 'frontend/js/lesson-questions.js').read_text(encoding='utf-8')
        js = js[js.index('const teacherNoticeKinds='):js.index('function openTeacherMessageLink()')]
        harness = """
        const $ = s => document.querySelector(s);
        const local = false, qaIdentity = () => 'teacher';
        const prefs = 'admin/question-notifications', me = 'student/me', calls = [];
        const state = {devices:2, pushReady:false, preferences:{}};
        let failures = 0, role = 'teacher', unrelated = false;
        async function api(path, data) {
          calls.push(path);
          if (path === me) {
            if (role === 'offline') throw Error('연결 오류');
            return {teacher:role === 'teacher', student:role === 'student' ? {id:'fixture'} : null};
          }
          if (path !== prefs) throw Error('Unexpected request');
          if (failures-- > 0) {
            const error = Error(unrelated ? 'Invalid request.' : 'Teacher sign-in required.');
            error.httpStatus = 403;
            throw error;
          }
          if (data) state.preferences = data.preferences;
          return state;
        }
        """
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'])
            try:
                page = browser.new_page()
                page.set_content(panel)
                page.locator('#teacherQaPrefs > summary').click()
                page.add_script_tag(content=harness + js)
                status, login = page.locator('#teacherQaStatus'), page.locator('#teacherQaLogin')
                device, save = page.locator('#teacherQaDevice'), page.locator('#teacherQaSave')
                retry = page.locator('#teacherQaRetry')
                prefs, me = 'admin/question-notifications', 'student/me'
                page.evaluate('failures=1; loadTeacherQaPrefs()')
                self.assertEqual(page.evaluate('calls'), [prefs, me, prefs])
                self.assertEqual(status.inner_text(), '')
                self.assertFalse(login.is_visible())
                self.assertIn('2개', device.inner_text())
                page.locator('[name=question_push]').check()
                page.evaluate('calls.length=0; failures=1')
                save.click()
                self.assertTrue(page.evaluate('state.preferences.question_push'))
                self.assertEqual(page.evaluate('calls'), [prefs, me, prefs])
                self.assertFalse(login.is_visible())

                for role in ('guest', 'student', 'offline', 'teacher'):
                    page.evaluate("r=>{role=r; failures=2; calls.length=0; return loadTeacherQaPrefs()}", role)
                    expired = role in ('guest', 'student')
                    self.assertEqual(login.is_visible(), expired)
                    self.assertEqual(retry.is_visible(), not expired)
                    self.assertTrue(save.is_disabled())
                    self.assertEqual(device.inner_text(), '')
                    self.assertEqual(page.evaluate('calls'), [prefs, me, prefs] if role == 'teacher' else [prefs, me])
                self.assertEqual(login.get_attribute('href'), '/admin-login')
                page.evaluate("unrelated=true; failures=1; calls.length=0")
                retry.click()
                self.assertEqual(page.evaluate('calls'), [prefs])
                self.assertFalse(login.is_visible())
                self.assertEqual(status.inner_text(), 'Invalid request.')
                retry.click()
                self.assertEqual(status.inner_text(), '')
                self.assertTrue(save.is_enabled())
                self.assertIn('2개', device.inner_text())

                # A denied read completing after a newer successful read cannot replace it.
                page.evaluate("""async () => {
                  const normal = api;
                  let rejectFirst;
                  api = () => new Promise((_, reject) => {rejectFirst=reject});
                  const earlier = loadTeacherQaPrefs();
                  api = normal;
                  await loadTeacherQaPrefs();
                  rejectFirst(Object.assign(Error('Teacher sign-in required.'), {httpStatus:403}));
                  await earlier;
                }""")
                self.assertEqual(status.inner_text(), '')
                self.assertTrue(save.is_enabled())
                self.assertFalse(login.is_visible())
            finally:
                browser.close()

    def test_shared_browser_push_registration_uses_existing_subscription(self):
        source=(Path(__file__).resolve().parents[1]/'frontend/js/preferences-and-pwa.js').read_text(encoding='utf-8')
        helper=source[source.index('function isStudioNativeApp()'):source.index('async function updatePushDeviceStatus()')]
        # Stub browser interfaces: no permission dialogs, network or real subscriptions.
        harness="""{
        let permission='granted',existing={endpoint:'existing'},registered=0,subscribed=0,asked=0;
        const Notification={requestPermission:async()=>{asked++;return permission}};
        const window={isSecureContext:true,PushManager:function(){},Notification};
        const reg={pushManager:{getSubscription:async()=>existing,subscribe:async opts=>{
          if(!opts.userVisibleOnly||!(opts.applicationServerKey instanceof Uint8Array))throw Error('invalid options');
          subscribed++;return {endpoint:'new'};
        }}};
        const navigator={serviceWorker:{register:async()=>{registered++;return reg},ready:Promise.resolve(reg)}};
        """+helper+"""
        globalThis.checkPush=async()=>{
          const config={pushEnabled:true,pushPublicKey:'eA'};
          const existingResult=await connectBrowserPush(config);
          existing=null;
          const newResult=await connectBrowserPush(config);
          permission='denied';
          let blocked=false,disabled=false;
          try{await connectBrowserPush(config)}catch(e){blocked=e.message.includes('알림을 허용')}
          try{await connectBrowserPush({pushEnabled:false})}catch(e){disabled=e.message.includes('서버의 휴대폰 알림')}
          navigator.userAgent='Mozilla/5.0 BlissfulStudioApp/1.0';
          let nativeBlocked=false;
          try{await connectBrowserPush(config)}catch(e){nativeBlocked=e.message.includes('앱 푸시 알림은 준비 중')}
          return {existing:existingResult.endpoint,new:newResult.endpoint,blocked,disabled,nativeBlocked,registered,subscribed,asked};
        };
        }"""
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.add_script_tag(content=harness)
                self.assertEqual(page.evaluate('checkPush()'), {
                    'existing':'existing','new':'new','blocked':True,'disabled':True,'nativeBlocked':True,
                    'registered':2,'subscribed':1,'asked':3,
                })
            finally:
                browser.close()

    def test_slot_watch_checkbox_spacing_in_narrow_booking_panel(self):
        import re
        from studio_page import load_studio_page
        source=load_studio_page()
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',source))
        panel=re.search(r'<section id="slotWatchPanel"[\s\S]*?</section>',source).group(0)
        runtime=(Path(__file__).resolve().parents[1]/'frontend/js/booking-and-account.js').read_text(encoding='utf-8')
        logic=runtime[runtime.index('let slotWatchMode='):runtime.index("$('#slotWatchToggle').onclick=")]
        harness="""const $=s=>document.querySelector(s);
        let student={id:'synthetic'},admin=false,editing=false,config={},selected='2027-01-02',duration=50;
        const notificationValue=(student,key)=>!!student[key],setStudioNotice=()=>{};
        """+logic
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (140,260,340,440):
                    page=browser.new_page(viewport={'width':600,'height':800})
                    page.set_content(styles+'<main class="wrap"><div style="width:'+str(width)+'px">'+panel+'</div></main>')
                    page.add_script_tag(content=harness)
                    page.evaluate('syncSlotWatch()')
                    self.assertEqual(page.locator('#slotWatchTitle').inner_text(),'빈자리 알림')
                    self.assertEqual(page.locator('#slotWatchToggle').inner_text(),'알림신청')
                    self.assertFalse(page.locator('#slotWatchSaved').is_visible())
                    page.evaluate("slotWatchMode=true;slotWatchChoice={date:selected,start:'20:00',duration};$('#slotWatchEmail').checked=true;syncSlotWatch()")
                    self.assertEqual(page.locator('#slotWatchToggle').inner_text(),'일반 예약')
                    self.assertEqual(page.locator('#slotWatchSave').inner_text(),'저장')
                    self.assertTrue(page.locator('#slotWatchSave').is_enabled())
                    channels=page.locator('#slotWatchPanel .notification-channels')
                    for label in channels.locator('label').all():
                        check=label.locator('input').bounding_box()
                        text=label.locator('span').bounding_box()
                        self.assertGreaterEqual(text['x'],check['x']+check['width']+4)
                        self.assertAlmostEqual(check['y']+check['height']/2,text['y']+text['height']/2,delta=3)
                        self.assertAlmostEqual(check['width'],17,delta=1)
                    self.assertTrue(channels.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                    self.assertGreaterEqual(page.locator('#slotWatchSave').bounding_box()['height'],42)
                    page.close()
            finally:
                browser.close()

    def test_pass_expiry_session_recovery_without_reason(self):
        source=(Path(__file__).resolve().parents[1]/'frontend/js/booking-and-account.js').read_text(encoding='utf-8')
        helper=STUDIO_DATES
        helper+=source[source.index('function passExpiryDate(r)'):source.index('let refundTarget=null')]
        harness="""let admin=true,student=null,config={},local=false,currentStudioView='';
        const $=s=>document.querySelector(s);
        """ + UI_CONTROLS + """
        const expiryMillis=r=>r.expires_at*1000,expiryLabel=r=>'existing';
        async function refresh(){} async function loadExtras(){} function centerNotice(){}
        window.calls=[];window.mode='normal';window.attempts=0;
        async function api(path,data){calls.push({path,data});if(path==='admin/login'){window.mode='normal';return {ok:true};}
        if(path==='student/me'){if(mode==='offline')throw Error('offline');return {teacher:mode!=='expired',student:null};}
        if(path==='admin/pass-expiry'){attempts++;if(mode==='expired'||mode==='offline'||(mode==='transient'&&attempts===1)){const e=Error('denied');e.httpStatus=403;throw e;}return {expires_at:1800000000};}
        throw Error(path);}
        """
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for mode in ('normal','transient','expired','offline'):
                    page=browser.new_page()
                    page.set_content('<body></body>')
                    page.add_script_tag(content=harness+helper)
                    page.evaluate("""mode=>{window.mode=mode;openPassExpiry({id:'p',duration:25,quantity:4,remaining:4,amount:100000,status:'paid',expires_at:1800000000});}""",mode)
                    self.assertEqual(page.locator('#passExpiryDialog textarea').count(),0)
                    page.locator('#passExpiryDialog input[type=date]').fill('2027-03-01')
                    page.get_by_role('button',name='저장',exact=True).click()
                    if mode=='expired':
                        page.locator('#passExpiryDialog input[type=password]').fill('test')
                        page.get_by_role('button',name='다시 로그인').click()
                    if mode=='offline':
                        page.get_by_text('로그인 상태를 확인할 수 없어요.',exact=False).wait_for()
                        self.assertFalse(page.locator('#passExpiryDialog input[type=password]').is_visible())
                    else:
                        page.locator('#passExpiryDialog').wait_for(state='hidden')
                    calls=page.evaluate('window.calls')
                    writes=[c['data'] for c in calls if c['path']=='admin/pass-expiry']
                    self.assertEqual(len(writes),2 if mode in ('expired','transient') else 1)
                    self.assertTrue(all(x=={'id':'p','expires_on':'2027-03-01'} for x in writes))
                    page.close()
            finally:
                browser.close()

    def test_learning_title_preserves_navigation_icon_after_history_refresh(self):
        import re
        from studio_page import load_studio_page
        root=Path(__file__).resolve().parents[1]
        nav=(root/'frontend/js/account-navigation.js').read_text(encoding='utf-8')
        history=(root/'frontend/js/sms-verification.js').read_text(encoding='utf-8')
        helper=nav[nav.index('function syncLearningPageTitle(){'):nav.index('let referralViewOwner=null;')]
        refresh=history[history.index('async function loadHistory(){'):history.index("let past=$('#studentRecords')",history.index('async function loadHistory(){'))]
        self.assertIn('syncLearningPageTitle();',refresh)
        self.assertNotIn("$('#historyGreeting').textContent",history)
        source=load_studio_page()
        heading=re.search(r'<h1[^>]*id="historyGreeting"[\s\S]*?</h1>',source).group(0)
        menu=re.search(r'<button[^>]*id="studentNav"[\s\S]*?</button>',source).group(0)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content(menu+heading)
                page.add_script_tag(content="let student=null;const $=s=>document.querySelector(s);"+helper)
                for name,expected in (('Karen','나의 학습'),('Alex','나의 학습'),('','나의 학습')):
                    page.evaluate("name=>{student={english_first_name:name};syncLearningPageTitle();syncLearningPageTitle();}",name)
                    self.assertEqual(page.locator('#historyGreetingText').inner_text(),expected)
                    self.assertEqual(page.locator('#historyGreeting svg').count(),1)
                    self.assertEqual(page.locator('#historyGreeting svg').inner_html(),page.locator('#studentNav svg').inner_html())
            finally:
                browser.close()

    def test_composed_page_controls_fit_four_viewports(self):
        """Check actual initial markup of every top-level screen without loading providers."""
        import re
        from studio_page import ROOT, load_studio_page
        ui=(ROOT/'frontend/js/workspace-ui.js').read_text(encoding='utf-8')
        icons=ui[ui.index('// Shared text + icon action vocabulary.'):]
        html=re.sub(r'<script\b[^>]*>[\s\S]*?</script>','',load_studio_page(),flags=re.I)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width,height in ((320,820),(390,844),(667,375),(844,390),(768,820),(1024,768),(1366,820),(1920,1080)):
                    page=browser.new_page(viewport={'width':width,'height':height})
                    page.route('**/*',lambda route:route.abort())
                    page.set_content(html,wait_until='domcontentloaded')
                    page.add_script_tag(content=(ROOT / "frontend/js/ui-controls.js").read_text()+icons+"\nsyncStudioJournalLabels();")
                    page.evaluate('document.querySelectorAll("details").forEach(d=>d.open=true)')
                    def background(selector):
                        return page.locator(selector).first.evaluate('e=>getComputedStyle(e).backgroundColor')
                    self.assertEqual(background('body'),'rgb(252, 251, 249)')
                    self.assertEqual(background('.speaking-simulation'),background('body'))
                    self.assertEqual(background('.speaking-clock'),'rgb(242, 244, 239)')
                    for selector in ('.speaking-task','#profileDirectForm textarea','#learningTasks .task-deadline-picker',
                                     '#learningTaskDeadlineDialog','#reviewPerksDialog','#noteQuestionDialog','#readerPaper'):
                        self.assertEqual(background(selector),'rgb(255, 255, 255)',(width,selector))
                    # The last shared stylesheet must not restore nested white cards.
                    for selector, token in (
                        ('#lessonNotesCard', '--studio-ivory'),
                        ('#studentMaterialsPage', '--studio-ivory'),
                        ('#scrapCard .list-filters:has(.notebook-source-filter)', '--studio-filter-bg'),
                    ):
                        color, expected=page.locator(selector).first.evaluate('''(el,token)=>{
                            const probe=document.createElement('span');
                            probe.style.backgroundColor='var('+token+')';
                            el.append(probe);
                            const colors=[getComputedStyle(el).backgroundColor,getComputedStyle(probe).backgroundColor];
                            probe.remove();
                            return colors;
                        }''',token)
                        self.assertEqual(color,expected,(width,selector))
                        self.assertNotIn(color,('rgba(0, 0, 0, 0)','rgb(255, 255, 255)'))
                    result=page.evaluate("""()=>{
                        const sections=[...document.querySelector('main.wrap').children].filter(e=>e.tagName==='SECTION'&&e.id),issues=[];
                        let checked=0;
                        for(const s of sections){
                            sections.forEach(e=>e.classList.toggle('hidden',e!==s));
                            if(!s.getClientRects().length)continue;
                            checked++;
                            for(const e of s.querySelectorAll('button:not([hidden]),input:not([type=hidden]),select,textarea')){
                                if(!e.getClientRects().length||e.closest('[hidden],.hidden,details:not([open])'))continue;
                                const r=e.getBoundingClientRect();
                                if(r.width<2||r.height<2)continue;
                                if(r.left<-1||r.right>innerWidth+1||(e.tagName==='BUTTON'&&e.clientWidth>0&&e.scrollWidth>e.clientWidth+3))issues.push([s.id,e.id||e.textContent.trim().slice(0,40)]);
                                if(e.id==='profilePhotoEdit'){
                                    const icon=e.querySelector(':scope > svg')?.getBoundingClientRect();
                                    if(e.getAttribute('aria-label')!=='사진 변경'||e.title||e.innerText.trim()||
                                        r.width<44||r.height<44||!icon||icon.width<1||icon.height<1||
                                        icon.left<r.left-1||icon.top<r.top-1||icon.right>r.right+1||icon.bottom>r.bottom+1)
                                        issues.push([s.id,e.id,'photo action']);
                                }
                                if(e.matches('#aboutTrialStart,.acct-tabs button')){
                                    const range=document.createRange();
                                    range.selectNodeContents(e);
                                    const lines=[...range.getClientRects()].filter(r=>r.width>0);
                                    if(lines.length && lines.at(-1).top-lines[0].top>5)issues.push([s.id,e.id||e.textContent,'wrapped']);
                                }
                            }
                        }
                        return {checked,issues};
                    }""")
                    self.assertGreaterEqual(result['checked'],20)
                    self.assertEqual(result['issues'],[],(width,result))
                    page.close()
            finally:
                browser.close()

    def test_responsive_workspace_usability(self):
        import re
        from studio_page import load_studio_page
        source = load_studio_page()
        styles = ''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>', source))
        profile = (Path(__file__).resolve().parents[1]/'frontend/pages/student-profile.html').read_text()
        profile = profile.replace('class="hidden" id="profile"', 'id="profile" data-active-pane="history"', 1)
        self.assertIn('id="studio-workspace-usability-refinement"', styles, 'Workspace CSS must be loaded before measuring layout')
        markup = '''
          <main class="wrap">
            ''' + profile + '''
            <section id="myLessons"><div id="myLessonTabs" role="tablist">
              <button role="tab" aria-selected="true"><span>학습 현황</span></button>
              <button role="tab" aria-selected="false"><span>수업 일지</span></button>
              <button id="studentReaderOpen" role="tab"><span>Reader</span></button>
            </div></section>
            <section id="extras"><div id="adminStudentDirectory" class="card">
              <div class="student-directory-heading"><h2>Students</h2>
                <button class="secondary">+ Add student</button><button class="secondary">+ Invite student</button></div>
              <input type="search" id="adminStudentSearch" aria-label="Search students">
              <div class="student-sort-bar"><label for="status">Status</label>
                <select id="status"><option>All statuses</option></select>
                <label for="sort">Sort by</label><select id="sort"><option>Joined (Newest)</option></select>
              </div></div></section>
            <section id="accountingPage"><nav class="acct-tabs"><button>Overview</button>
              <button>Transactions</button><button>Expenses</button></nav></section>
            <section id="studentJournalPage"><div class="journal-list"><button class="journal-row">
              <span class="journal-copy"><span class="journal-topic">2026-12-16 - A very long journal topic for a small screen</span>
              <span class="journal-preview">A long journal entry with anUnusuallyLongUnbrokenWordThatShouldNotOverflowTheAvailableWidth.</span></span>
              <span class="journal-visibility">선생님만</span></button></div></section>
          </main>
        '''
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            try:
                for width in (320, 390, 768, 1366):
                    page = browser.new_page(viewport={'width': width, 'height': 800})
                    page.set_content(styles + markup)
                    for selector in ('#profileMainMenu', '#myLessonTabs', '.student-sort-bar', '.journal-row'):
                        self.assertTrue(page.locator(selector).evaluate(
                            'e=>e.scrollWidth<=e.clientWidth+1'), (width, selector))
                    for selector in ('#profileMainMenu button:visible', '#myLessonTabs button'):
                        for button in page.locator(selector).all():
                            self.assertGreaterEqual(button.bounding_box()['height'], 44 if width<=900 else 36, (width, selector, button.inner_text()))
                            if width>=768:
                                self.assertLessEqual(button.bounding_box()['height'], 50, (width, selector, button.inner_text()))
                    if width <= 760:
                        for selector in ('#adminStudentSearch', '#status', '#sort'):
                            self.assertGreaterEqual(page.locator(selector).bounding_box()['height'], 44)
                    if width <= 360:
                        tops = page.locator('#myLessonTabs button').evaluate_all(
                            'es=>es.map(e=>Math.round(e.getBoundingClientRect().top))')
                        self.assertEqual(len(set(tops)), 1, 'Phone tabs share a row instead of stacking')
                    self.assertEqual(page.locator('.journal-row').evaluate('e=>getComputedStyle(e).display'), 'grid')
                    page.close()
            finally:
                browser.close()

    def test_student_primary_tab_title_sizes_match(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content(styles+'''
                    <main class="wrap">
                      <section id="student"><div class="hero booking-hero"><h1 id="bookingGreeting" class="student-welcome booking-page-title"><span>수업 예약</span></h1></div></section>
                      <section id="passes"><div id="passPurchaseCard"><div class="hero pass-purchase-heading"><h1 class="pass-page-title"><span>수강권 충전</span></h1></div></div></section>
                      <section id="myLessons"><div class="hero"><h1 id="historyGreeting" class="student-welcome learning-page-title">My Learning</h1></div></section>
                      <section id="profile"><div class="hero"><h1 class="profile-page-title">My Profile</h1></div></section>
                    </main>
                ''')
                for signed_in in (False,True):
                    page.evaluate("(v)=>document.body.classList.toggle('studio-member-nav',v)",signed_in)
                    for width,expected in ((390,'24px'),(700,'24px'),(701,'28px'),(1366,'28px')):
                        page.set_viewport_size({'width':width,'height':800})
                        for selector in ('#bookingGreeting','.pass-page-title','#historyGreeting','.profile-page-title'):
                            self.assertEqual(page.locator(selector).evaluate('e=>getComputedStyle(e).fontSize'),expected,selector)
            finally:
                browser.close()

    def test_transaction_headers_share_transparent_layout(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content(styles+"""
                    <main class="wrap">
                      <section id="checkout" class="payment-flow"><div class="hero payment-page-heading"><div><h1>주문서</h1></div><div class="checkout-actions"><button class="secondary">수강권 변경</button></div></div><div class="checkout-grid"><div class="card checkout-card checkout-product">상품</div><div class="card checkout-card checkout-payment">결제</div></div></section>
                      <section id="passes" class="payment-flow"><div class="pass-purchase-layout"><div class="hero payment-page-heading pass-purchase-heading"><div><h1>수강권 충전</h1></div></div><div class="card checkout-card" id="passPurchaseCard">수강권</div></div></section>
                    </main>
                """)
                for width in (320,390,1366):
                    page.set_viewport_size({'width':width,'height':800})
                    for ident in ('checkout','passes'):
                        title=page.locator('#'+ident+' .payment-page-heading')
                        self.assertEqual(title.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(0, 0, 0, 0)',ident)
                        self.assertEqual(title.evaluate('e=>getComputedStyle(e).position'),'static',ident)
                        self.assertEqual(title.locator('h1').evaluate('e=>getComputedStyle(e).fontSize'),'24px' if width<=700 else '28px',ident)
                        self.assertLessEqual(page.locator('#'+ident).evaluate('e=>e.scrollWidth-e.clientWidth'),1,ident)
            finally:
                browser.close()

    def test_teacher_workspace_width_alignment_and_message_layout(self):
        import re
        from studio_page import load_studio_page
        root = Path(__file__).resolve().parents[1]
        styles = ''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>', load_studio_page()))
        pages = ('pass-purchase','student-management','teacher-accounting','teacher-profile','teacher-messages',
                 'teacher-lesson-notes','teacher-materials')
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page = browser.new_page(viewport={'width':1920,'height':1000})
                for width in (1920,1366,390):
                    page.set_viewport_size({'width':width,'height':900})
                    widths = {}
                    for name in pages:
                        markup = (root/'frontend/pages'/f'{name}.html').read_text()
                        markup = markup.replace('class="hidden"', 'class=""', 1)
                        # The messages fragment has its class after the id.
                        page.set_content(styles+'<body class="teacher-workspace"><main class="wrap">'+markup+'</main></body>')
                        section = page.locator('main.wrap>section').first
                        box = section.bounding_box()
                        self.assertIsNotNone(box,name)
                        widths[name] = box['width']
                        self.assertLessEqual(box['width'],1281,name)
                        self.assertGreaterEqual(box['x'],0,name)
                        self.assertLessEqual(box['x']+box['width'],width+1,name)
                        if name == 'teacher-profile':
                            heading = section.locator('h1')
                            self.assertEqual(heading.evaluate('el=>getComputedStyle(el).fontSize'),'24px' if width<=700 else '28px')
                            self.assertLessEqual(page.locator('#teacherProfileSpeechVoice').bounding_box()['width'],361)
                        if name == 'teacher-messages' and width > 760:
                            self.assertGreaterEqual(page.locator('.teacher-split').bounding_box()['height'],520)
                            self.assertLessEqual(page.locator('.teacher-list-pane').bounding_box()['width'],301)
                    for name, measured in widths.items():
                        if name in ('student-management', 'teacher-accounting'):
                            self.assertAlmostEqual(measured, widths['student-management'], delta=1)
                            if width >= 1366:
                                self.assertAlmostEqual(measured, 1200, delta=1, msg=name)
                        elif name in ('teacher-lesson-notes', 'teacher-materials') and width > 1100:
                            # Lesson notes and materials share the 예약가능시간 width.
                            self.assertAlmostEqual(measured, min(1280, width*.88), delta=1, msg=name)
                        else:
                            self.assertAlmostEqual(measured, widths['pass-purchase'], delta=1, msg=name)
                            if width >= 1366:
                                self.assertAlmostEqual(measured, 790, delta=1, msg=name)
            finally:
                browser.close()

    def test_pass_purchase_width_and_duration_palette(self):
        import re
        from studio_page import load_studio_page
        root=Path(__file__).resolve().parents[1]
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        js=(root/'frontend/js/booking-and-account.js').read_text()
        purchase=js[js.index('// Same rule as regular_weeks'):js.index('let cartItem=null')]
        summary=js[js.index('function itemPrice('):js.index('function renderCheckout(')]
        direct=js[js.index('function renderCheckout('):js.index('async function closePaymentWindow(')]
        restoration=js[js.index('function defaultCheckoutPaymentMethod('):js.index('async function checkStudentSession(')]
        cash_receipt=js[js.index("$('#cashReceiptType').onchange="):js.index('// Same rule as regular_weeks')]
        payment_sync=js[js.index('function syncPaymentAvailability()'):js.index('async function copyBankValue(')]
        payment_sync+='\n'+next(line for line in (root/'frontend/js/sms-verification.js').read_text().splitlines() if line.startswith('function smsPhoneKey('))
        submit=js[js.index('async function closePaymentWindow('):js.index("window.addEventListener('popstate'",js.index('async function closePaymentWindow('))]
        flow_harness="""
        let activeWindow=null,requesting=false,submitted=null;
        async function api(path,data){
            if(path!=='passes/purchase')throw Error(path);
            submitted=data;throw Error('모의 요청');
        }
        let student={id:7,name:'Sample',email:'sample@example.test',phone_verified:true,bank_test_allowed:true}, config={review:false,test:false,cashReceiptEnabled:true,bankAccount:{bank:"Test",account:"000",holder:"Sample"}},cartItem=null,bundleBusy=false;
        let lastView='',stored=null,supportsCard=true,supportsBank=true;
        function saveStoredCart(){stored=JSON.stringify(cartItem)}
        function clearStoredCart(){stored=null}
        const local=false,admin=false,passOrders=[];
        let passOrdersOwner=student.id;
        Object.defineProperty(config,'cardRequestEnabled',{get:()=>supportsCard});
        Object.defineProperty(config,'bankTransferEnabled',{get:()=>supportsBank});
        function renderCheckoutExistingBankOrder(){}
        function view(id){lastView=id;if(id==='checkout')renderCheckout()}
        """
        flow_harness+=checkout_rules(js)
        from studio_pass_catalog import render_pass_values
        sections=render_pass_values(''.join((root/'frontend/pages'/name).read_text().replace('class="hidden" id=', 'id=', 1)
                         for name in ('pass-purchase.html','checkout.html')))
        harness="""const $=s=>document.querySelector(s);
        const {bundlePrices,singlePrices,onePassSales,bundleExpiryWeeks,trialPrice}=JSON.parse(document.getElementById('studioPassCatalog').textContent);
        const fmt=n=>'₩'+n.toLocaleString('en-US');
        function make(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
        function button(text,cls,fn){const b=make('button',cls,text);b.type='button';b.onclick=fn;return b}
        """
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content(styles+'<button id="homeTrial" hidden></button><main class="wrap">'+sections+'</main>')
                page.add_script_tag(path=root / 'frontend/js/shared-notifications.js')
                page.add_script_tag(content=harness+purchase+summary+flow_harness+cash_receipt+restoration+payment_sync+direct+submit+'trialOffered=true;renderPassRows();')
                for width,height in ((320,740),(390,844),(844,360),(1366,900),(1920,900)):
                    page.set_viewport_size({'width':width,'height':height})
                    boxes=[page.locator('#'+name).bounding_box() for name in ('passes','checkout')]
                    # Measure each screen independently as in actual navigation. One screen may
                    # need a vertical scrollbar while the other does not.
                    switched=[]
                    for name,other in (('passes','checkout'),('checkout','passes')):
                        page.evaluate("([name,other])=>{document.getElementById(name).classList.remove('hidden');document.getElementById(other).classList.add('hidden')}",[name,other])
                        section_box=page.locator('#'+name).bounding_box()
                        card_selector='#passPurchaseCard' if name=='passes' else '.checkout-product'
                        card_box=page.locator('#'+name+' '+card_selector).bounding_box()
                        self.assertAlmostEqual(section_box['width'],card_box['width'],delta=1)
                        self.assertAlmostEqual(section_box['x'],card_box['x'],delta=1)
                        self.assertEqual(page.evaluate("getComputedStyle(document.documentElement).scrollbarGutter"),'stable')
                        switched.append(section_box)
                    self.assertAlmostEqual(switched[0]['width'],switched[1]['width'],delta=1)
                    self.assertAlmostEqual(switched[0]['x'],switched[1]['x'],delta=1)
                    page.evaluate("document.getElementById('passes').classList.remove('hidden')")
                    for box in boxes:
                        self.assertAlmostEqual(box['x'],boxes[0]['x'],delta=1)
                        self.assertAlmostEqual(box['width'],boxes[0]['width'],delta=1)
                        self.assertLessEqual(box['width'],790)
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
                for duration,surface in (('25','rgb(255, 253, 246)'),('50','rgb(245, 251, 248)'),('100','rgb(244, 248, 255)'),('trial','rgb(255, 248, 241)')):
                    row=page.locator(f'.pass-row[data-duration="{duration}"]')
                    if duration=='trial':row.click()
                    else:row.get_by_text('8회권').click()
                    self.assertEqual(row.evaluate('e=>getComputedStyle(e).backgroundColor'),surface)
                    # Owner decision, December 28, 2026: no ticket pictures on the purchase cards.
                    self.assertEqual(row.locator('.pass-block').count(),0)
                    page.evaluate("""duration=>itemLine($('#orderItem'),{n:duration==='trial'?50:Number(duration),q:duration==='trial'?1:8})""",duration)
                    self.assertEqual(page.locator('#orderItem .visual-pass-item').evaluate('e=>getComputedStyle(e).backgroundColor'),surface)
                    # Owner decision, December 29, 2026: the order page has none either, so any count fits one row.
                    self.assertEqual(page.locator('#orderItem .pass-block').count(),0)
                self.assertEqual(page.locator('.pass-row.active').count(),1)
                page.locator('.pass-row[data-duration="100"]').get_by_text('8회권').click()
                self.assertEqual(page.locator('.pass-row.active').count(),1)
                page.evaluate("$('#purchaseAccept').checked=true;$('#checkoutPolicyDetails').open=true;$('#cashReceiptFields').open=true;$('#cashReceiptType').value='personal';$('#cashReceiptType').onchange();$('#paymentChoice').value='bank'")
                page.locator('#buyBundle').click()
                self.assertEqual(page.evaluate('lastView'),'checkout')
                self.assertEqual(page.locator('#orderTotal').inner_text(),'₩700,000')
                for selector in ('#bundleValidity','#orderItem'):
                    self.assertIn('첫 수업부터 10주 · 결제 7일 후 자동 시작',page.locator(selector).inner_text())
                self.assertFalse(page.locator('#purchaseAccept').is_checked())
                self.assertFalse(page.locator('#checkoutPolicyDetails').evaluate('e=>e.open'))
                self.assertEqual(page.locator('#paymentChoice').input_value(),'card')
                self.assertFalse(page.locator('#cashReceiptFields').evaluate('e=>e.open'))
                self.assertEqual(page.locator('#cashReceiptSelection').inner_text(),'신청하지 않음')
                page.evaluate("config.cardInvoiceAuto=true;student.phone='+821000000123';syncPaymentAvailability()")
                self.assertNotIn('blissful_English',page.locator('#cardCheckoutGuide').inner_text())
                self.assertIn('청구서 발송 후 7일 이내에 결제해 주세요.',page.locator('#cardCheckoutGuide').inner_text())
                self.assertIn('010-****-0123',page.locator('#invoiceRecipient').inner_text())
                self.assertEqual(page.locator('#checkoutPay').inner_text(),'주문하기')
                self.assertEqual(page.locator('#invoiceInstructions').inner_text(),'청구서가 곧 도착할 거예요. 받으신 청구서에서 카드로 결제해 주세요.')
                self.assertEqual(page.locator('#checkout #orderCustomer, #checkout .rule, #checkout .checkout-payment h2').count(),0)
                self.assertNotIn('sample@example.test',page.locator('#checkout').inner_text())
                self.assertEqual(page.locator('#checkout .check a').all_inner_texts(),['이용약관','환불규정'])
                self.assertEqual(page.locator('#checkout .check span').evaluate('e=>getComputedStyle(e).fontWeight'),'400')
                for scale in (100,130):
                    page.evaluate("n=>document.documentElement.style.fontSize=n+'%'",scale)
                    for expanded in (False,True):
                        page.locator('#checkoutPolicyDetails').evaluate('(e,v)=>e.open=v',expanded)
                        details,cta,total,method,guide=[page.locator(selector).bounding_box() for selector in (
                            '#checkoutPolicyDetails','#checkoutPay','#checkout .checkout-submit .summary',
                            '#paymentChoice','#cardCheckoutGuide')]
                        self.assertAlmostEqual(details['width'],cta['width'],delta=1)
                        self.assertAlmostEqual(details['x'],cta['x'],delta=1)
                        self.assertGreaterEqual(cta['height'],52)
                        self.assertGreaterEqual(method['height'],48)
                        self.assertAlmostEqual(cta['y']-total['y']-total['height'],6,delta=1)
                        self.assertGreaterEqual(details['y'],guide['y']+guide['height']-1)
                        if method['width'] < details['width']-1:
                            self.assertAlmostEqual(method['width'],guide['width'],delta=1)
                            self.assertGreaterEqual(guide['x'],method['x']+method['width']-1)
                        else:
                            self.assertGreaterEqual(guide['y'],method['y']+method['height']-1)
                        self.assertTrue(page.locator('#checkout .checkout-payment').evaluate(
                            'e=>e.scrollWidth<=e.clientWidth+1'),(width,scale,expanded))
                        self.assertTrue(page.locator('#invoiceInstructions').evaluate(
                            'e=>parseFloat(getComputedStyle(e).fontSize)>=16'))
                page.evaluate("document.documentElement.style.fontSize='';$('#checkoutPolicyDetails').open=false")
                self.assertTrue(page.locator('#checkoutPay').is_enabled())
                choice=page.locator('#invoiceRecipient')
                field=page.locator('#invoicePhone')
                self.assertEqual(choice.input_value(),'01000000123')
                self.assertFalse(field.is_visible())
                page.locator('#purchaseAccept').check()
                page.evaluate("$('#checkoutPay').onclick()")
                self.assertEqual(page.evaluate("submitted.invoice_phone"),'01000000123')
                choice.select_option(label='다른 번호 입력')
                self.assertTrue(field.is_visible())
                self.assertTrue(page.locator('#checkoutPay').is_disabled())
                field.fill('010-0000-000x')
                self.assertTrue(page.locator('#checkoutPay').is_disabled())
                self.assertEqual(field.get_attribute('aria-invalid'),'true')
                field.fill('010-0000-9876')
                self.assertTrue(page.locator('#checkoutPay').is_enabled())
                for w,h in ((320,568),(390,844),(844,390),(1366,900)):
                    page.set_viewport_size({'width':w,'height':h})
                    for zoom in (100,130):
                        page.evaluate("z=>document.documentElement.style.fontSize=z+'%'",zoom)
                        self.assertTrue(page.locator('#checkout .checkout-payment').evaluate(
                            'e=>e.scrollWidth<=e.clientWidth+1'),(w,h,zoom))
                        boxes=[page.locator(i).bounding_box() for i in ('#paymentChoice','#invoiceRecipient','#invoicePhone')]
                        self.assertTrue(all(x['height']>=48 for x in boxes))
                        self.assertAlmostEqual(boxes[1]['width'],boxes[2]['width'],delta=1)
                        self.assertGreaterEqual(boxes[2]['y'],boxes[1]['y']+boxes[1]['height'])
                        self.assertGreaterEqual(page.locator('#checkoutPay').bounding_box()['height'],52)
                        self.assertEqual(page.locator('#orderTotal').evaluate('e=>getComputedStyle(e).fontWeight'),'700')
                        if w>=844 and zoom==100:
                            self.assertAlmostEqual(boxes[0]['y'],boxes[1]['y'],delta=1)
                            self.assertAlmostEqual(boxes[0]['width'],boxes[1]['width'],delta=1)
                        elif w<=390:
                            self.assertGreaterEqual(boxes[1]['y'],boxes[0]['y']+boxes[0]['height'])
                page.evaluate("document.documentElement.style.fontSize='';renderCheckout()")
                self.assertEqual(field.input_value(),'010-0000-9876')
                page.evaluate("$('#checkoutPay').onclick()")
                self.assertEqual(page.evaluate("submitted.invoice_phone"),'01000009876')
                self.assertEqual(page.evaluate('student.phone'),'+821000000123')
                self.assertNotIn('9876',page.evaluate('stored'))
                page.locator('#paymentChoice').select_option('bank')
                self.assertFalse(field.is_visible())
                page.evaluate("$('#checkoutPay').onclick()")
                self.assertEqual(page.evaluate("submitted.method"),'bank')
                self.assertNotIn('invoice_phone',page.evaluate('submitted'))
                page.locator('#paymentChoice').select_option('card')
                self.assertEqual(field.input_value(),'010-0000-9876')
                choice.select_option('01000000123')
                self.assertFalse(field.is_visible())
                page.evaluate("$('#checkoutPay').onclick()")
                self.assertEqual(page.evaluate("submitted.invoice_phone"),'01000000123')
                page.evaluate('beginPassCheckout({n:100,q:8})')
                self.assertEqual(field.input_value(),'')
                self.assertEqual(choice.input_value(),'01000000123')
                page.evaluate("student.phone='';syncPaymentAvailability()")
                self.assertTrue(page.locator('#checkoutPay').is_disabled())
                self.assertTrue(field.is_visible())
                self.assertFalse(choice.is_visible())
                field.fill('+82 10 0000 9876')
                self.assertTrue(page.locator('#checkoutPay').is_enabled())
                page.evaluate("student.id=8;syncPaymentAvailability()")
                self.assertEqual(field.input_value(),'')
                self.assertTrue(page.locator('#checkoutPay').is_disabled())
                page.evaluate("config.cardInvoiceAuto=false;syncPaymentAvailability()")
                self.assertNotIn('blissful_English',page.locator('#cardCheckoutGuide').inner_text())
                self.assertEqual(page.locator('#manualCardContact').get_attribute('href'),'/contact')
                page.evaluate('config.kakaoChannel=true;syncPaymentAvailability()')
                self.assertEqual(page.locator('#manualCardContact').get_attribute('href'),'/kakao')
                self.assertEqual(page.locator('#manualCardContact').get_attribute('target'),'_blank')
                self.assertEqual(page.locator('#manualCardContact').get_attribute('rel'),'noopener noreferrer')
                page.evaluate('window.studioSampleSession=true;syncPaymentAvailability()')
                self.assertEqual(page.locator('#manualCardContact').get_attribute('href'),'/contact')
                page.evaluate('delete window.studioSampleSession;syncPaymentAvailability()')
                self.assertEqual(page.locator('#manualCardContact').get_attribute('href'),'/kakao')
                self.assertTrue(page.locator('#cardCheckoutGuide').is_visible())
                self.assertFalse(page.locator('#cashReceiptFields').is_visible())
                page.locator('#paymentChoice').select_option('bank')
                self.assertFalse(page.locator('#cardCheckoutGuide').is_visible())
                self.assertTrue(page.locator('#cashReceiptFields').is_visible())
                self.assertFalse(page.locator('#cashReceiptFields').evaluate('e=>e.open'))
                page.locator('#cashReceiptFields summary').click()
                page.locator('#cashReceiptType').select_option('corporate')
                self.assertEqual(page.locator('#cashReceiptSelection').inner_text(),'지출증빙용')
                self.assertTrue(page.locator('#cashReceiptNumber').is_visible())
                page.locator('#cashReceiptFields summary').click()
                self.assertFalse(page.locator('#cashReceiptNumber').is_visible())
                page.locator('#paymentChoice').select_option('card')
                self.assertEqual(page.evaluate("supportsCard=false;defaultCheckoutPaymentMethod()"),'bank')
                self.assertEqual(page.evaluate("supportsBank=false;defaultCheckoutPaymentMethod()"),'toss')
                page.evaluate("supportsCard=true;supportsBank=true")
                self.assertEqual(page.evaluate("JSON.parse(stored)"),{'n':100,'q':8})
                page.locator('#checkoutBack').click()
                self.assertEqual(page.evaluate('lastView'),'passes')
                self.assertEqual(page.locator('.pass-row-quick [aria-pressed=true]').get_attribute('data-pass-action'),'100size8')
                page.evaluate("$('#bankTestPassOptions').hidden=false;$('#buyBankTestPass').disabled=false;$('#bankTestDuration').value='25'")
                page.locator('#buyBankTestPass').click()
                self.assertEqual(page.evaluate('lastView'),'checkout')
                self.assertEqual(page.locator('#orderTotal').inner_text(),'₩1')
                self.assertEqual(page.locator('#paymentChoice').input_value(),'bank')
                self.assertTrue(page.evaluate("restoreCheckoutSelection({n:25,q:4,bankTest:true})"))
                self.assertEqual(page.evaluate('cartItem.bankTest'),True)
                # A reorder carries only the product into a fresh checkout, never the
                # old consent, test flag, request or delivery phone.
                page.add_script_tag(content=js[js.index('function pendingCardOrder('):js.index('function orderSummaryText(')]+"""
                    passOrdersOwner=student.id;
                    const cancelled={id:'old',payment_method:'card',status:'card_pending',request_state:'pending',request_kind:'cancel',
                        duration:50,quantity:4,amount:190000,invoice_phone_last4:'9876'};
                    passOrders.push(cancelled);
                    student.phone='01000000123';config.cardInvoiceAuto=true;
                    submitted=null;document.querySelector('#purchaseAccept').checked=true;
                    document.querySelector('#checkout').prepend(cardReorderButton(cancelled,'primary'));
                """)
                page.get_by_role('button',name='다시 주문',exact=True).click()
                self.assertEqual(page.evaluate('JSON.parse(stored)'),{'n':50,'q':4})
                self.assertEqual(page.locator('#orderTotal').inner_text(),'₩190,000')
                self.assertEqual(page.locator('#paymentChoice').input_value(),'card')
                self.assertFalse(page.locator('#purchaseAccept').is_checked())
                self.assertEqual(choice.input_value(),'01000000123')
                self.assertEqual(field.input_value(),'')
                page.evaluate("$('#checkoutPay').onclick()")
                self.assertIsNone(page.evaluate('submitted'))
                page.locator('#purchaseAccept').check()
                page.evaluate("$('#checkoutPay').onclick()")
                self.assertEqual(page.evaluate('[submitted.duration,submitted.quantity,submitted.invoice_phone]'),[50,4,'01000000123'])
                page.evaluate("passOrders.push({...cancelled,id:'replacement',request_state:null,request_kind:null})")
                self.assertTrue(page.evaluate("cardReorderButton(cancelled,'primary')===null"))
                self.assertFalse(page.evaluate("student.bank_test_allowed=false;validCheckoutSelection({n:25,q:4,bankTest:true})"))
                self.assertFalse(page.evaluate("student.guest_trial=true;validCheckoutSelection({n:100,q:8})"))
                self.assertTrue(page.evaluate("validCheckoutSelection({n:50,q:1})"))
            finally:
                browser.close()

    def test_private_message_composer_fits_profile(self):
        import re
        from studio_page import load_studio_page
        root=Path(__file__).resolve().parents[1]
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        profile=(root/'frontend/pages/student-profile.html').read_text().replace(
            'class="hidden" id="profile"', 'id="profile"',1)
        navigation=(root/'frontend/js/account-navigation.js').read_text()
        navigation=navigation[navigation.index('function selectProfilePane('):navigation.index("$('#profilePhotoEdit').onclick")]
        dialog=re.search(r'<dialog id="directDialog".*?</dialog>',load_studio_page(),re.S).group()
        controller=STUDIO_DATES+(root/'frontend/js/supplementary-03.js').read_text()
        controls='<button id="directTeacherOpen" hidden></button><button id="studentLogout" hidden></button><button id="teacherLogout" hidden></button>'
        harness="""
        const $=s=>document.querySelector(s),student={id:'demo'},admin=false,local=false;
        const qaIdentity=()=>'student:'+student.id,currentStudioView='profile';
        function rememberNavigationChoice(){} function placeReservationCard(){}
        function make(tag,cls,text){const el=document.createElement(tag);el.className=cls;el.textContent=text;return el}
        const studentApp={profile(){},consent(){}};
        const samples=[
            {sender:'student',text:'Hello!',created:1766100000},
            {sender:'student',text:'How are you?',created:1766100010,teacher_read:true},
            {sender:'teacher',text:'Nice to meet you.',created:1766100100,student_read:true}
        ];
        let rows=[],sendError=false;
        async function api(path,data) {
            if(!/^studio\/direct-messages(\?limit=50)?$/.test(path))throw Error('Unexpected request');
            if(data?.action==='send'&&sendError)throw Error('Test delivery failure');
            if(data?.action==='send')rows.push({sender:'student',text:data.text,created:1766110000});
            return {messages:rows};
        }
        """
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content(styles+'<main class="wrap">'+profile+'</main>'+controls+dialog)
                page.add_script_tag(content=harness+navigation+'\n'+controller)
                page.evaluate("selectProfilePane('messages')")
                log=page.locator('#profileDirectMessages')
                field=page.locator('#profileDirectForm textarea')
                send=page.locator('#profileDirectForm button')
                def settle():
                    page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
                for width,height in ((320,740),(390,844),(844,360),(1330,618),(1920,900)):
                    with self.subTest(width=width,height=height):
                        page.set_viewport_size({'width':width,'height':height})
                        page.evaluate("window.scrollTo(0,0); rows=[]; loadProfileDirectMessages()")
                        settle()
                        self.assertTrue(log.locator('.profile-message-empty').is_visible())
                        self.assertLess(log.bounding_box()['height'],140)
                        page.evaluate("rows=samples.slice(); loadProfileDirectMessages()")
                        settle()
                        panel=page.locator('#profileDirectPanel').bounding_box()
                        profile_box=page.locator('#profile').bounding_box()
                        main=page.locator('main.wrap').bounding_box()
                        self.assertLessEqual(panel['width'],790)
                        self.assertAlmostEqual(profile_box['x']+profile_box['width']/2,main['x']+main['width']/2,delta=1)
                        self.assertAlmostEqual(panel['x'],profile_box['x'],delta=1)
                        self.assertAlmostEqual(panel['width'],profile_box['width'],delta=1)
                        if width>=1366:
                            self.assertAlmostEqual(panel['width'],790,delta=1)
                        self.assertEqual(page.locator('#profileMainMenu [data-profile-pane][aria-pressed=true]').get_attribute('data-profile-pane'),'messages')
                        self.assertEqual(log.locator('.direct-date-separator').count(),1)
                        outgoing=log.locator('.direct-message-row.mine')
                        self.assertEqual(outgoing.count(),2)
                        self.assertEqual(outgoing.first.locator('.direct-message-meta').count(),0)
                        self.assertRegex(outgoing.last.locator('.direct-message-meta').inner_text(),r'\d+:\d{2} · 읽음')
                        self.assertLess(log.bounding_box()['height'],275)
                        form=page.locator('#profileDirectForm').bounding_box()
                        editor=field.bounding_box()
                        button=send.bounding_box()
                        self.assertGreater(editor['width'],button['width'])
                        self.assertGreaterEqual(button['height'],44)
                        self.assertGreaterEqual(editor['height'],44)
                        self.assertLessEqual(editor['x']+editor['width'],button['x'])
                        self.assertLessEqual(button['x']+button['width'],form['x']+form['width']+1)
                        self.assertLessEqual(button['y']+button['height'],height+1)
                        if height>=618:
                            self.assertEqual(page.evaluate('window.scrollY'),0)
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                page.set_viewport_size({'width':390,'height':844})
                page.evaluate("rows=Array.from({length:25},(_,i)=>({...samples[2],text:'Message '+i}));loadProfileDirectMessages()")
                settle()
                self.assertTrue(log.evaluate('e=>e.scrollHeight>e.clientHeight'))
                self.assertLessEqual(send.bounding_box()['y']+send.bounding_box()['height'],845)
                field.fill('Draft reply')
                log.evaluate('e=>e.scrollTop=48')
                settle()
                y=send.bounding_box()['y']
                page.evaluate('loadProfileDirectMessages()')
                settle()
                self.assertAlmostEqual(log.evaluate('e=>e.scrollTop'),48,delta=1)
                self.assertEqual(field.input_value(),'Draft reply')
                self.assertAlmostEqual(send.bounding_box()['y'],y,delta=1)
                page.evaluate('sendError=true')
                send.click()
                settle()
                self.assertIn('Test delivery failure',page.locator('#profileDirectStatus').inner_text())
                self.assertEqual(field.input_value(),'Draft reply')
                self.assertTrue(send.is_enabled())
                page.evaluate('sendError=false')
                send.click()
                settle()
                self.assertEqual(field.input_value(),'')
                self.assertEqual(log.locator('.direct-bubble').last.inner_text(),'Draft reply')
                self.assertTrue(log.evaluate('e=>e.scrollHeight-e.clientHeight-e.scrollTop<2'))
                field.fill('Private draft')
                page.evaluate("selectProfilePane('history',false);selectProfilePane('messages')")
                settle()
                self.assertEqual(field.input_value(),'Private draft')
                page.evaluate("student.id='other'; rows=[]; loadProfileDirectMessages()")
                settle()
                self.assertEqual(field.input_value(),'')
                self.assertEqual(log.locator('.direct-bubble').count(),0)
            finally:
                browser.close()

    def test_sitewide_page_title_typography(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content(styles+'''
                    <main class="wrap">
                      <section id="account"><div class="hero home-availability-hero"><h1 id="homeCalendarTitle">예약 가능 시간</h1></div></section>
                      <section id="authPage"><div class="auth-page"><div id="studentAuthCard" class="card"><h1 id="authHeading">로그인</h1></div></div></section>
                      <section id="orderReceived"><div class="bank-received-card"><h1 id="statusTitle">주문 접수</h1></div></section>
                      <section id="teacherReaderPage"><div class="reader-hero"><h1 id="readerTitle" class="reader-page-title">Reader</h1></div></section>
                      <section id="adminAllNotesPage" class="choosing-note-materials"><div class="teacher-library"><div class="teacher-page-heading"><h2 id="teacherLibraryTitle">자료실</h2></div></div></section>
                      <section id="passes"><div id="passPurchaseCard"><div class="pass-purchase-heading"><h1 id="passTitle">수강권 충전</h1></div><label id="formLabel">수업 시간</label><button id="action" class="primary">충전하기</button></div></section>
                      <section id="studentMaterialsPage"><div class="teacher-page-heading"><h2 id="materialsTitle">수업 자료</h2></div><div class="card"><h2 id="cardHeading">자료 목록</h2></div></section>
                      <section id="teacherMessagesPage"><div class="teacher-page-heading"><h2 id="messagesTitle">개인 메시지</h2></div></section>
                      <section id="reviews"><div class="community-page-heading"><h1><span id="reviewTitle">수강 후기</span></h1></div></section>
                      <section id="profile"><div class="hero"><h1 id="englishTitle">My Profile</h1></div></section>
                      <section id="studentJournalPage"><div class="journal-heading"><h2 id="journalTitle">7 Days of Beatitudes</h2></div></section>
                    </main>
                ''')
                css=lambda selector,prop:page.locator(selector).evaluate('(el,prop)=>getComputedStyle(el)[prop]',prop)
                for width in (390,1366):
                    page.set_viewport_size({'width':width,'height':800})
                    for selector in ('#homeCalendarTitle','#passTitle','#materialsTitle','#messagesTitle','#reviewTitle',
                                     '#englishTitle','#journalTitle','#authHeading','#statusTitle','#readerTitle','#teacherLibraryTitle'):
                        self.assertEqual(css(selector,'fontSize'),'24px' if width<=700 else '28px',selector)
                        self.assertIn('Gowun Dodum',css(selector,'fontFamily'),selector)
                        self.assertIn('Studio Georgia Latin',css(selector,'fontFamily'),selector)
                        self.assertEqual(css(selector,'fontWeight'),'400',selector)
                    # Buttons and card titles share the page title's type; form labels keep the UI font.
                    for selector in ('#action','#cardHeading'):
                        self.assertEqual(css(selector,'fontFamily'),css('#messagesTitle','fontFamily'),selector)
                        self.assertEqual(css(selector,'fontWeight'),'400',selector)
                    self.assertTrue(css('#formLabel','fontFamily').startswith('Arial'))
                    self.assertEqual(css('#formLabel','fontWeight'),'600')
            finally:
                browser.close()

    def test_payment_approval_context_and_deduplication(self):
        from playwright.sync_api import expect
        from studio_page import load_studio_page
        import re
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        root=Path(__file__).resolve().parents[1]
        source=(root/'frontend/js/booking-and-account.js').read_text(encoding='utf-8')
        code=source[source.index('let passOrdersOwner=null,'):source.index('async function loadPasses(')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':800})
                page.route('https://studio.test/',lambda route:route.fulfill(body=styles+'<textarea id="editor"></textarea>',content_type='text/html'))
                page.goto('https://studio.test/')
                page.add_script_tag(content="""let local=false,admin=false,student={id:'alice'},config={},currentStudioView='orderReceived',passOrders=[],receivedBankOrder=null;
                function make(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text)e.textContent=text;return e}
                function button(text,cls,fn){const e=make('button',cls,text);e.onclick=fn;return e}
                function makeBankGrowthIndicator(){return document.createElementNS('http://www.w3.org/2000/svg','svg')}
                """+code)
                page.evaluate("""()=>{passOrdersOwner='alice';passOrders=[{id:'sample',status:'card_pending'}];
                    detectPaymentApprovals([{id:'sample',status:'paid',payment_live:0,amount:190000,duration:50,quantity:4}],'alice')}""")
                expect(page.locator('.payment-approved-toast')).to_have_count(0)
                page.evaluate("""()=>{passOrdersOwner='alice';passOrders=[{id:'one',status:'bank_pending'}];detectPaymentApprovals([{id:'one',status:'paid',payment_live:1,amount:190000,duration:50,quantity:4}],'alice')}""")
                expect(page.locator('.payment-approved-toast')).to_be_visible()
                expect(page.locator('dialog.payment-approved-center')).to_have_count(0)
                page.get_by_role('button',name='결제 완료 알림 닫기').click()
                page.evaluate("""()=>detectPaymentApprovals([{id:'one',status:'paid',payment_live:1,amount:190000,duration:50,quantity:4}],'alice')""")
                expect(page.locator('.payment-approved-toast')).to_have_count(0)
                page.locator('#editor').fill('My draft')
                page.locator('#editor').focus()
                page.evaluate("""()=>{currentStudioView='studentJournalPage';passOrders=[{id:'two',status:'bank_pending'}];detectPaymentApprovals([{id:'two',status:'paid',payment_live:1,amount:190000,duration:50,quantity:4}],'alice')}""")
                expect(page.locator('.payment-approved-toast')).to_be_visible()
                expect(page.locator('#editor')).to_be_focused()
                expect(page.locator('#editor')).to_have_value('My draft')
                page.evaluate("""()=>{student=null;syncPaymentNoticeOwner()}""")
                expect(page.locator('.payment-approved-toast')).to_have_count(0)
            finally:
                browser.close()

    def test_mobile_contact_button_does_not_cover_forms(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        markup='''
        <main class="wrap">
          <section id="authPage"><input id="signupName" type="text"></section>
          <section id="guestTrialPage" class="hidden"><input type="tel"></section>
          <section id="account" class="hidden"><input id="otherField" type="text"></section>
        </main>
        <footer><div class="footer-bottom-row">'''+re.search(r'<button id="contactCenterOpen".*?</button>',load_studio_page())[0]+'''</div></footer>
        '''
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (320,390,768,900):
                    page=browser.new_page(viewport={'width':width,'height':640},has_touch=True)
                    page.set_content(styles+markup)
                    contact=page.locator('#contactCenterOpen')
                    expect(contact).to_have_accessible_name('고객센터')
                    expect(contact).to_have_text('')
                    expect(contact.locator('svg')).to_be_visible()
                    self.assertEqual(contact.evaluate('e=>[e.offsetWidth,e.offsetHeight]'),[44,44])
                    position=lambda:contact.evaluate('(el)=>getComputedStyle(el).position')
                    self.assertEqual(position(),'static')
                    page.locator('#signupName').focus()
                    self.assertEqual(position(),'static')
                    page.evaluate("""()=>{document.activeElement.blur();document.querySelector('#authPage').classList.add('hidden');document.querySelector('#guestTrialPage').classList.remove('hidden')}""")
                    self.assertEqual(position(),'static')
                    page.evaluate("""()=>{document.querySelector('#guestTrialPage').classList.add('hidden');document.querySelector('#account').classList.remove('hidden')}""")
                    self.assertEqual(position(),'static')
                    page.locator('#otherField').focus()
                    self.assertEqual(position(),'static')
                    page.locator('#otherField').blur()
                    self.assertEqual(position(),'static')
                    page.close()
            finally:
                browser.close()

    def test_learning_list_readability(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':800})
                page.set_content(styles+'''<main><div id="notesPanel"><div class="card" id="vocabCard"><h2>나의 단어장</h2><label>영어 표현<input placeholder="영어 표현"></label><select><option>최신 3개 · Recent 3</option></select><p class="tiny">아직 저장된 표현이 없습니다.</p><button class="primary">표현 저장하기</button></div><div class="card" id="scrapCard"><h2>스크랩</h2><p data-studio-number-font="english">Recent 3</p></div></div><h1 id="brand">Blissful English Studio</h1></main>''')
                css=lambda selector,prop:page.locator(selector).evaluate('(el,prop)=>getComputedStyle(el)[prop]',prop)
                self.assertTrue(css('#vocabCard select','fontFamily').startswith('Arial'))
                self.assertTrue(css('#scrapCard p','fontFamily').startswith('Arial'))
                self.assertEqual(css('#vocabCard h2','fontWeight'),'400')
                self.assertEqual(css('#vocabCard label','fontWeight'),'600')
                self.assertEqual(css('#vocabCard .tiny','color'),'rgb(64, 75, 87)')
                self.assertEqual(page.locator('#vocabCard input').evaluate("el=>getComputedStyle(el,'::placeholder').opacity"),'1')
                self.assertIn('Studio Georgia Latin',css('#brand','fontFamily'))
            finally:
                browser.close()

    def test_student_directory_readability(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (1250,900,390,320):
                    page=browser.new_page(viewport={'width':width,'height':800})
                    page.set_content(styles+'''<main><div id="extraTeacher"><div class="card" id="adminStudentDirectory" style="width:100%;max-width:1100px;box-sizing:border-box">
                    <div class="withdraw-tabs"><button aria-pressed="true">Account</button><button>Withdrawals</button></div>
                    <div class="student-directory-heading"><h2>Students</h2><button>+ Add student</button><button>+ Invite student</button><button id="invitedStudentsView">Invited Students (0)</button><span id="adminStudentCount">1 student</span></div>
                    <div class="student-directory-labels"><span>Nickname</span><span>Level</span><span>Joined</span><span></span></div>
                    <div id="adminStudentList" class="admin-student-list"><div class="student-directory-row">
                    <div class="directory-identity"><span class="directory-avatar">S</span><div class="directory-name-text"><button class="student-directory-name directory-name-link">Sample Student</button><span class="tiny directory-public-id">Teacher only</span></div></div>
                    <div class="inline-level-control"><select class="inline-level-select"><option>Not assessed</option><option>C2 · Proficiency</option></select></div>
                    <span class="student-joined">2026-12-15</span><span class="student-directory-arrow">›</span>
                    </div></div></div></div></main>''')
                    row=page.locator('.student-directory-row')
                    self.assertTrue(row.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                    select=page.locator('.inline-level-select')
                    self.assertGreaterEqual(select.bounding_box()['height'],34)
                    self.assertEqual(select.evaluate("e=>getComputedStyle(e).fontSize"),'12px' if width<=390 else '13px')
                    self.assertEqual(page.locator('.directory-name-link').evaluate("e=>getComputedStyle(e).fontWeight"),'400')
                    if width==1250:
                        self.assertTrue(page.locator('.student-directory-labels').is_visible())
                        self.assertGreaterEqual(select.bounding_box()['width'],150)
                    if width<=390:
                        self.assertFalse(page.locator('.student-directory-labels').is_visible())
                        self.assertEqual(page.locator('.student-joined').evaluate("e=>getComputedStyle(e,'::before').content"),'"Date"')
                    page.close()
            finally:
                browser.close()

    def test_sitewide_typography_roles(self):
        import re
        from studio_page import load_studio_page
        source=load_studio_page()
        self.assertNotIn('src="/static/studio-typography.js"',source)
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',source))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (320,390,900):
                    page=browser.new_page(viewport={'width':width,'height':800})
                    page.set_content(styles+'''
                        <header><nav class="header-nav"><button id="nav" class="link">My Learning</button></nav></header>
                        <main class="wrap"><section id="student"><div class="hero"><h1 id="bookingGreeting">예약하기</h1></div>
                        <div class="card"><h2 id="cardTitle"><span id="headingText">수업 선택</span></h2><h4 class="section-title" id="subHeading">학습 기록</h4><p id="mixed">50분 · 50 min</p><label id="fieldLabel"><span id="labelText">검색</span><input placeholder="영어 표현"></label><p class="tiny" id="help">안내 문구</p><p class="empty-state" id="empty">No records yet.</p><button id="primary" class="primary"><span id="buttonText">예약하기</span></button></div></section>
                        <div id="teacherReaderPage"><div class="reader-paper" id="reader">Read this text.</div></div>
                        <div class="rich-editor" contenteditable="true"><span id="authored" style="font-family:Verdana;color:rgb(255,0,0);font-weight:700">50 min</span></div>
                        <div class="diary-rich-editor" contenteditable="true"><span id="journalAuthored" style="font-family:Georgia;font-size:24px"><b>Example</b></span></div>
                        </main><dialog open><button id="dialogButton">확인</button></dialog>
                    ''')
                    css=lambda selector,prop:page.locator(selector).evaluate('(el,prop)=>getComputedStyle(el)[prop]',prop)
                    for selector in ('#mixed','#fieldLabel','#fieldLabel input'):
                        self.assertTrue(css(selector,'fontFamily').startswith('Arial'),selector)
                    for selector in ('#bookingGreeting','#nav','#cardTitle','#subHeading','#primary','#dialogButton'):
                        self.assertRegex(css(selector,'fontFamily'),'^"Studio Georgia Latin", "Gowun Dodum"',selector)
                        self.assertEqual(css(selector,'fontWeight'),'400',selector)
                    self.assertTrue(css('#reader','fontFamily').startswith('Georgia'))
                    self.assertEqual(css('#fieldLabel','fontWeight'),'600')
                    self.assertEqual(css('#help','color'),'rgb(64, 75, 87)')
                    self.assertEqual(css('#empty','color'),'rgb(64, 75, 87)')
                    self.assertEqual(css('#headingText','fontWeight'),'400')
                    self.assertEqual(css('#labelText','fontWeight'),'600')
                    self.assertEqual(css('#buttonText','fontWeight'),'400')
                    self.assertEqual(css('#fieldLabel','color'),'rgb(31, 41, 55)')
                    self.assertEqual(page.locator('#mixed').inner_text(),'50분 · 50 min')
                    self.assertTrue(css('#authored','fontFamily').startswith('Verdana'))
                    self.assertEqual(css('#authored','color'),'rgb(255, 0, 0)')
                    self.assertEqual(css('#authored','fontWeight'),'700')
                    self.assertTrue(css('#journalAuthored','fontFamily').startswith('Georgia'))
                    self.assertEqual(css('#journalAuthored','fontSize'),'24px')
                    page.close()
            finally:
                browser.close()

    def test_booking_success_and_featured_next_lesson(self):
        import re
        from studio_page import ROOT,load_studio_page
        source=load_studio_page()
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',source))
        dialog=re.search(r'<section id="bookingSuccessDialog"[\s\S]*?</section>',source).group(0)
        booking=(ROOT/'frontend/js/booking-and-account.js').read_text(encoding='utf-8')
        success=booking[booking.index('let bookingSuccessOwner=null;'):booking.index('function showReceipt(text)')]
        learning=learning_tools_source()
        feature=learning[learning.index('function openJourneyReservations()'):learning.index('function renderStudentProgress')]
        labels=STUDIO_DATES+learning[learning.index('function studentTimeRange('):learning.index('function studentBookingLimit(days)')]
        stub="""
        const $=s=>document.querySelector(s);
        function make(tag,cls='',text=''){let el=document.createElement(tag);el.className=cls;el.textContent=text;return el}
        function button(text,cls,fn){let b=make('button',cls,text);b.onclick=fn;return b}
        let student={id:'a'},admin=false,journeyFuture=[],calls=[];
        const today=()=>'2026-12-15';
        const mins=t=>t.split(':').map(Number).reduce((h,m)=>h*60+m);
        const hm=m=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0');
        const locationForDate=(d,loc)=>loc;
        const view=id=>calls.push(id),selectMyLessonTab=id=>calls.push(id),selectBookingPane=id=>calls.push(id);
        function resetEdit(){}
        """
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':320,'height':568})
                page.set_content(styles+dialog+'<div id="receipt"></div><div id="studentProgress"><div class="journey-top-grid"><div class="progress-next"><div id="progressNext"></div><div id="progressCalendar"></div></div></div></div>')
                reveal=UI_CONTROLS[UI_CONTROLS.index('function revealBelowHeader('):];reveal=reveal[:reveal.index('\n}')+2]
                page.add_script_tag(content=stub+reveal+success+feature+labels)
                page.evaluate("""()=>showBookingSuccess({date:'2026-12-18',start:'20:00',duration:50,lesson_mode:'in_person',lesson_location:'yeongdeungpo'},1,false)""")
                self.assertTrue(page.locator('#bookingSuccessDialog').is_visible())
                self.assertEqual(page.locator('dialog[open]').count(),0)
                # A menu that stays on top never covers the confirmation, wherever the page was scrolled.
                page.evaluate("""()=>{const h=document.createElement('header');h.style.cssText='position:sticky;top:0;height:108px';document.body.prepend(h);
                    const tall=document.createElement('div');tall.style.height='2000px';document.body.append(tall);scrollTo(0,document.querySelector('#bookingSuccessDialog').offsetTop+20);
                    revealBelowHeader(document.querySelector('#bookingSuccessDialog'))}""")
                self.assertGreaterEqual(page.locator('#bookingSuccessTitle').bounding_box()['y'],108)
                self.assertIn('오후 8:00',page.locator('#bookingSuccessDate').inner_text())
                self.assertIn('영등포구청역',page.locator('#bookingSuccessLesson').inner_text())
                page.locator('#bookingSuccessLearning').click()
                self.assertEqual(page.evaluate('calls'),['myLessons','journey'])
                self.assertFalse(page.locator('#bookingSuccessDialog').is_visible())
                page.evaluate("""()=>{calls=[];journeyFuture=[{date:'2026-12-29',start:'20:00',end:'20:50',duration:50,status:'paid',lesson_location:'bangbae'},{date:'2026-12-18',start:'20:00',end:'20:50',duration:50,status:'paid',lesson_location:'yeongdeungpo'}];renderJourneyFuture()}""")
                self.assertEqual(page.locator('.journey-next-feature').count(),1)
                self.assertIn('D-3',page.locator('.journey-next-feature').inner_text())
                self.assertIn('영등포구청역',page.locator('.journey-next-feature').inner_text())
                for width in (320,390,768,1366):
                    page.set_viewport_size({'width':width,'height':640})
                    rect=page.locator('.journey-next-feature').bounding_box()
                    self.assertLessEqual(rect['x']+rect['width'],width+1)
                page.locator('.journey-next-feature').click()
                self.assertEqual(page.evaluate('calls'),['student','upcoming'])
            finally:
                browser.close()

    def test_booking_range_without_credit_stays_gray(self):
        from studio_page import ROOT
        # The page's own order, from the first shared layer to the last style before layers-09.
        layers=re.findall(r'STUDIO_INCLUDE:frontend/styles/([^ ]+)',(ROOT/'static/index.html').read_text(encoding='utf-8'))
        styles=''.join((ROOT/'frontend/styles'/name).read_text(encoding='utf-8') for name in layers[layers.index('layers-01.html'):layers.index('layers-09.html')])
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':844})
                page.set_content(styles+'<section id="student"><div id="slots"><button id="first" class="slot range-covered range-start range-no-credit range-preview" style="--covered-pct:100%">2:00 PM</button><button id="last" class="slot range-covered range-end range-no-credit range-preview" style="--covered-pct:66.6667%">2:30 PM</button></div></section>')
                for duration in (25,50,100):
                    with self.subTest(duration=duration):
                        page.locator('#slots').evaluate("(e,n)=>e.className='slot-duration-'+n",duration)
                        for selector in ('#first','#last'):
                            bg=page.locator(selector).evaluate('e=>getComputedStyle(e).backgroundImage')
                            self.assertIn('rgb(215, 212, 220)',bg)
                            self.assertIn('rgb(244, 243, 245)',bg)
                        last=page.locator('#last')
                        last.evaluate("e=>e.classList.remove('range-no-credit','range-preview')")
                        bg=last.evaluate('e=>getComputedStyle(e).backgroundImage')
                        self.assertNotIn('rgb(215, 212, 220)',bg)
                        last.evaluate("e=>e.classList.add('range-no-credit','range-preview')")
            finally:
                browser.close()

    def test_about_intro_image_and_text_align(self):
        from studio_page import ROOT
        # The page's own order, from the first shared layer to the last style before layers-09.
        layers=re.findall(r'STUDIO_INCLUDE:frontend/styles/([^ ]+)',(ROOT/'static/index.html').read_text(encoding='utf-8'))
        styles=''.join((ROOT/'frontend/styles'/name).read_text(encoding='utf-8') for name in layers[layers.index('layers-01.html'):layers.index('layers-09.html')])
        markup = (
            '<main class="wrap"><section id="about"><div class="about-overview">'
            '<div class="card teacher-intro"><div class="hero"><h1>스튜디오 소개</h1></div>'
            '<div class="teacher-layout"><figure class="studio-illustration teacher-portrait" style="aspect-ratio:1;background:#eee"></figure>'
            '<div class="teacher-copy"><h2>안녕하세요, Karen입니다.</h2>'
            '<div class="studio-about-copy"><p>언어는 사람과 사람을 이어주는 소통의 다리입니다.</p></div></div></div></div>'
            '<div class="card" id="aboutInformation">수강권 안내</div></div></section></main>'
        )
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            try:
                page = browser.new_page()
                for width in (768, 960, 1100, 1440, 390):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width': width, 'height': 900})
                        page.set_content(styles + markup)
                        image = page.locator('.teacher-portrait').bounding_box()
                        copy = page.locator('.teacher-copy').bounding_box()
                        self.assertIsNotNone(image)
                        self.assertIsNotNone(copy)
                        if width > 600:
                            self.assertAlmostEqual(image['y'], copy['y'], delta=2)
                            self.assertGreaterEqual(copy['x'], image['x'] + image['width'])
                        else:
                            self.assertGreaterEqual(copy['y'], image['y'] + image['height'])
                        self.assertLessEqual(copy['x'] + copy['width'], width + 1)
            finally:
                browser.close()

    def test_card_reorder_eligibility_and_account_changes(self):
        import json
        from studio_page import ROOT
        from studio_pass_catalog import browser_catalog
        js=(ROOT/'frontend/js/booking-and-account.js').read_text()
        rules=checkout_rules(js)+js[js.index('function pendingCardOrder('):js.index('function orderSummaryText(')]
        rules+=js[js.index('function canCancelCardOrder('):js.index('function appendOrderNavigation(')]
        rules+=js[js.index('function itemPrice('):js.index('function itemName(')]
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page=browser.new_page()
            page.add_script_tag(content=UI_CONTROLS+rules+
                'const {bundlePrices,singlePrices,onePassSales,trialPrice}='+json.dumps(browser_catalog())+';'+"""
                let student={id:'s',phone_verified:true},admin=false,local=false,passOrdersOwner='s';
                let config={cardRequestEnabled:true},passOrders=[],receivedBankOrder=null,started=[];
                function beginPassCheckout(item){started.push(item)}
                function expiryMillis(){return Date.now()+86400000}
                function allOrders(){return passOrders}
                const trial={id:'trial',payment_method:'card',status:'card_pending',request_kind:'cancel',
                    request_state:'pending',quantity:1,duration:50,amount:trialPrice,remaining:0};
                const regular={...trial,id:'regular',quantity:4,amount:bundlePrices[50][4]};
                const previous={...trial,id:'previous',amount:trialPrice-1000,request_state:null,remaining:1};
                passOrders=[trial];
                const original=cardReorderButton(trial,'secondary');
                document.body.append(original);
            """)
            expect(page.get_by_role('button',name='다시 주문')).to_have_count(1)
            self.assertFalse(page.evaluate("canCancelCardOrder({...trial,can_cancel_card:true})"))
            for evidence in ({'payment_live':0},{'payment_live':1},{'paid_at':1},{'remaining':1}):
                self.assertIsNone(page.evaluate("data=>cardReorderItem({...trial,...data})",evidence))
            for status in ('paid','refund_pending','refunded','processing','review','demo','pending','card_pending','bank_pending'):
                page.evaluate("status=>{passOrders=[trial,{...previous,status}]}",status)
                self.assertIsNone(page.evaluate("cardReorderItem(trial)"),status)
                self.assertEqual(page.evaluate("hasBookableTrial()"),status=='paid')
            # A stale button cannot start a second trial or act for another account.
            page.locator('button').click()
            page.evaluate("passOrders=[trial];student.id='other'")
            page.locator('button').click()
            self.assertEqual(page.evaluate("started"),[])
            self.assertIsNone(page.evaluate("cardReorderItem(trial)"))
            page.evaluate("student.id='s';student.phone_verified=false")
            self.assertIsNone(page.evaluate("cardReorderItem(trial)"))
            page.evaluate("student.guest_trial=true")
            self.assertIsNone(page.evaluate("cardReorderItem(regular)"))
            page.locator('button').click()
            self.assertEqual(page.evaluate("started"),[{'n':50,'q':1}])
            page.evaluate("student.guest_trial=false;student.phone_verified=true")
            for amount in (0,1):
                page.evaluate("amount=>{passOrders=[trial,{...regular,status:'paid',amount}]}",amount)
                self.assertEqual(page.evaluate("cardReorderItem(trial)"),{'n':50,'q':1})
            page.evaluate("passOrders=[trial,{...regular,status:'paid'}]")
            self.assertIsNone(page.evaluate("cardReorderItem(trial)"))
            page.evaluate("passOrders=[regular,{...regular,id:'new',request_state:'declined'}]")
            self.assertIsNone(page.evaluate("cardReorderItem(regular)"))
            page.evaluate("passOrders[1].request_state='pending'")
            self.assertEqual(page.evaluate("cardReorderItem(regular)"),{'n':50,'q':4})
            page.evaluate("local=true;passOrders=[{...previous,status:'demo',student_id:'s'}]")
            self.assertTrue(page.evaluate("hasBookableTrial()"))
            self.assertIsNone(page.evaluate("cardReorderItem(regular)"))
            page.evaluate("student.id='other'")
            self.assertFalse(page.evaluate("hasBookableTrial()"))

    def test_card_invoice_cancellation_surfaces(self):
        import re
        from studio_page import ROOT, load_studio_page
        js=(ROOT/'frontend/js/booking-and-account.js').read_text()
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        from studio_page import compose_studio_page
        component=compose_studio_page(ROOT, '<!-- STUDIO_INCLUDE:frontend/js/customer-support.js -->')
        component+=js[js.index('function showCardInstructions('):js.index('function syncCardDelivery(')]
        component+=js[js.index('function invoiceLabel('):js.index('async function openBankIssueOrder(')]
        component+=js[js.index('function canCancelCardOrder('):js.index('function renderBankOrderReceived(')]
        receipt_js=(ROOT/'frontend/js/booking-receipts.js').read_text()
        component+=receipt_js[receipt_js.index('function orderReceiptButtons('):receipt_js.index('let previewOrderId=')]
        component+=checkout_rules(js)
        component+='const bundlePrices={},singlePrices={},onePassSales=[[50,50000]];'
        helpers=STUDIO_DATES+"""let student={id:'s'},admin=false,receivedBankOrder=null;
        const local=false,config={},fmt=n=>'₩'+n.toLocaleString('en-US');
        function receiptDisplayNumber(r){return r.id}
        function expiryMillis(){return Date.now()+10000}
        function expiryLabel(){return '2027-01-31'}
        function orderDate(r){return new Date(r.created*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'long',day:'numeric',hour:'numeric',minute:'2-digit',hour12:true})}
        function appendCashReceipt(){}
        """ + UI_CONTROLS
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content(styles+'<main class="wrap"><section id="orderReceived"></section><section id="purchaseHistory"><div id="passHistoryCard"></div></section><section id="extras" data-student-management="payments"><div id="teacherOrders" class="student-compact-order-detail"></div></section></main>')
                page.add_script_tag(content=helpers+component+"""
                    const passOrdersOwner='s',passOrders=[];
                    config.cardRequestEnabled=true;
                    function beginPassCheckout(item){calls.push(item)}
                """)
                # The first trial was paid while its replacement was still queued.
                # Students see the next safe action, never device or job state.
                page.evaluate("""()=>{
                    const replacement={id:'new',payment_method:'card',status:'card_pending',amount:24000,
                        duration:50,quantity:1,invoice_auto:true,can_cancel_card:true,watch_payment:false};
                    passOrders.push(replacement,{...replacement,id:'old',status:'paid',amount:23000,remaining:1});
                    renderCardOrderReceived(document.querySelector('#orderReceived'),make('div','card bank-received-card'),replacement);
                    renderOrders(document.querySelector('#passHistoryCard'),passOrders);
                }""")
                received=page.locator('#orderReceived')
                self.assertEqual(received.locator('.bank-card-payment-guide').count(),0)
                self.assertNotRegex(received.inner_text(),r'청구서|발송|실패|중단')
                self.assertIn('추가로 결제하지 마세요',received.inner_text())
                self.assertEqual(received.locator('button').all_text_contents(),['구매 내역 확인','홈으로 돌아가기'])
                self.assertIn('추가 결제 불필요',page.locator('#passHistoryCard').inner_text())
                self.assertEqual(page.locator('#passHistoryCard button').all_text_contents(),['주문 취소','주문 보기','영수증 보기'])
                page.evaluate('passOrders.length=0')
                # Use the actual profile controls and order renderer, with synthetic orders only.
                filters=browser.new_page()
                profile=(ROOT/'frontend/pages/student-profile.html').read_text()
                card=profile[profile.index('<div id="profileHistorySlot">'):profile.index('<section class="card" id="profileCert')]
                filters.set_content(styles+'<main id="profile"><div class="profile-history-notifications">'+card+
                                    '</main><div id="guestHistorySlot"></div><a id="purchaseHistoryLink"></a><div id="passes"></div>')
                history_js=js[js.index('let historyPage='):js.index("$('#purchaseHistoryLink').onclick")]
                filters.add_script_tag(content=helpers+component+"""
                    const $=s=>document.querySelector(s);
                    function renderStudentManualReceipts(){}
                    function renderStudentManualTransactions(){}
                    const passOrdersOwner='s',passOrders=['card_pending','paid','refunded','bank_pending','bank_rejected','paid','paid']
                      .map((status,i)=>({id:String(i),status,duration:50,quantity:4,amount:190000,
                        created:Date.UTC(i===6?2025:2026,10,20-i)/1000,payment_method:status.startsWith('bank')?'bank':'card',
                        invoice_auto:true,can_cancel_card:false,can_request_card_cancel:status==='card_pending',payment_live:1}));
                    Object.assign(passOrders[5],{request_kind:'refund',request_state:'pending'});
                """+history_js+'renderPurchaseHistory();')
                for width,scale in ((1280,100),(844,100),(390,100),(320,100),(390,130)):
                    filters.set_viewport_size({'width':width,'height':800})
                    filters.evaluate("n=>document.documentElement.style.fontSize=n+'%'",scale)
                    year,status=[filters.locator(s).bounding_box() for s in ('#historyYear','#historyStatus')]
                    self.assertEqual(year['height'],status['height'])
                    self.assertGreaterEqual(year['height'],44)
                    self.assertEqual(year['y'],status['y'])
                    self.assertAlmostEqual(status['x']-year['x']-year['width'],8,delta=1)
                    self.assertLessEqual(status['x']+status['width'],width)
                    ends=filters.locator('#passOrders .history-actions button:last-child').evaluate_all(
                        'bs=>bs.map(b=>Math.round(b.getBoundingClientRect().right))')
                    self.assertEqual(len(set(ends)),1,ends)
                filters.locator('#historyPages button').last.click()
                filters.select_option('#historyYear','2026')
                self.assertIn('1–5',filters.inner_text('#historyCount'))
                for state,count in [('paid',1),('pending',2),('refund',2),('cancel',1)]:
                    filters.select_option('#historyStatus',state)
                    self.assertEqual(filters.locator('#passOrders .topup-history-row').count(),count)
                filters.select_option('#historyYear','2025')
                self.assertIn('선택한 조건',filters.inner_text('#passOrders'))
                # Keep the old cache in place to exercise the account boundary during a reload.
                filters.evaluate("student.id='other';renderPurchaseHistory()")
                self.assertEqual(filters.locator('#passOrders .topup-history-row').count(),0)
                self.assertEqual(filters.input_value('#historyStatus'),'all')
                self.assertEqual(filters.input_value('#historyYear'),'all')
                filters.close()
                for width,height in ((1366,900),(390,844),(844,390),(320,730)):
                    page.set_viewport_size({'width':width,'height':height})
                    for state in ('queued','offered','claimed','sending','review','sent','failed','stopped'):
                        page.evaluate("""state=>{
                            const r={id:'sample',payment_method:'card',status:'card_pending',amount:370000,
                              quantity:8,duration:50,invoice_auto:true,invoice_phone_last4:'9876',
                              can_cancel_card:['queued','offered','claimed','failed','stopped'].includes(state),
                              can_request_card_cancel:['sending','review','sent'].includes(state)};
                            const el=document.getElementById('orderReceived');el.replaceChildren();
                            renderCardOrderReceived(el,make('div','card bank-received-card'),r);
                            renderOrders(document.getElementById('passHistoryCard'),[r]);
                        }""",state)
                        for selector in ('#orderReceived','#purchaseHistory'):
                            section=page.locator(selector)
                            eligible=selector=='#purchaseHistory' and state in ('queued','offered','claimed','failed','stopped')
                            self.assertEqual(section.text_content().count('청구서가 곧 도착할 거예요.'),int(selector=='#orderReceived'))
                            self.assertNotRegex(section.text_content(),r'발송|확인 필요|확인 중|실패|결과 확인|관리자|청구서 대기')
                            self.assertEqual(section.get_by_text('주문 취소',exact=True).count(),int(eligible))
                            self.assertEqual(section.get_by_text('취소 요청',exact=True).count(),
                                             int(selector=='#purchaseHistory' and not eligible))
                            support='청구서가 3~5분 이내에 도착하지 않으면 고객센터에 문의해 주세요.'
                            self.assertEqual(section.text_content().count(support),int(selector=='#orderReceived'))
                            self.assertEqual(section.text_content().count('고객센터에 문의해 주세요.'),int(selector=='#orderReceived'))
                            self.assertIn('010-****-9876',section.text_content())
                        self.assertEqual(page.locator('#orderReceived h1').text_content(),'주문이 접수됐어요')
                        self.assertTrue(page.locator('.bank-received-card').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        buttons=page.locator('#orderReceived .order-navigation button')
                        self.assertEqual(buttons.all_text_contents(),['구매 내역 확인','홈으로 돌아가기'])
                        for scale in (100,130):
                            page.evaluate("n=>document.documentElement.style.fontSize=n+'%'",scale)
                            boxes=buttons.evaluate_all('''buttons=>buttons.map(el=>{
                              const r=el.getBoundingClientRect(),s=getComputedStyle(el);
                              return [r.x,r.width,r.height,s.fontSize,s.lineHeight,s.fontWeight,s.borderRadius,
                                      r.top,r.bottom,el.scrollWidth<=el.clientWidth+1,el.scrollHeight<=el.clientHeight+1];
                            })''')
                            first,last=boxes
                            self.assertEqual(first[:7],last[:7],(width,state,scale,boxes))
                            self.assertGreaterEqual(first[2],44)
                            self.assertGreaterEqual(float(first[3][:-2]),16)
                            self.assertAlmostEqual(last[7]-first[8],10,delta=0.5)
                            self.assertTrue(all(first[9:]+last[9:]))
                        page.evaluate("document.documentElement.style.fontSize=''")
                        guide=page.locator('#orderReceived .bank-card-payment-guide')
                        self.assertNotIn('계좌이체',guide.inner_text())
                        self.assertNotIn('중복 결제',guide.inner_text())
                        self.assertEqual(guide.locator('.invoice-destination').text_content(),'수신 번호 · 010-****-9876')
                        self.assertEqual(guide.locator('.card-instructions').text_content(),'카카오톡이나 문자로 받으신 결제선생 청구서에서 카드로 결제해 주세요.')
                        if width==1366 and state in ('claimed','sending','sent','review'):
                            message=page.evaluate("""() => {
                                let question;
                                window.confirm=text=>{question=text;return false};
                                document.querySelector('#passHistoryCard button:first-child').click();
                                return question;
                            }""")
                            self.assertEqual(message, '카드결제 주문을 취소할까요?' if state=='claimed'
                                             else '50분 × 8회 · ₩370,000\n아직 결제하지 않은 주문의 취소를 요청할까요?')
                        self.assertIn('카드결제 대기',page.locator('#purchaseHistory').inner_text())
                        label=page.evaluate('state=>invoiceLabel({invoice_state:state})',state)
                        self.assertEqual(label,{'sent':'청구서 발송 완료','review':'청구서 발송 확인 필요',
                                                'failed':'청구서 발송 실패','stopped':'청구서 발송 중단'}.get(state,'청구서 발송중'))
                # Exercise the paired orders together, including a profile card narrower
                # than the viewport. Button layout follows the card, not the device width.
                for width,height,card_width,scale in ((1366,900,756,100),(1366,900,600,100),(1280,800,536,100),
                                                    (390,844,261,100),(390,844,262,100),(1280,800,511,100),(1280,800,512,100),
                                                    (844,390,710,100),(390,844,350,100),
                                                    (320,730,272,100),(390,844,350,130),
                                                    (1366,900,756,130)):
                    page.set_viewport_size({'width':width,'height':height})
                    page.evaluate("""([w,scale])=>{
                        const card=document.querySelector('#passHistoryCard');
                        document.documentElement.style.fontSize=scale+'%';
                        card.style.width=w+'px';card.style.maxWidth='100%';
                        const r={id:'a',payment_method:'card',status:'card_pending',amount:370000,
                                 duration:50,quantity:8,invoice_auto:true,can_cancel_card:false,can_request_card_cancel:true,created:1797728400};
                        renderOrders(card,[r,{...r,id:'b',amount:190000,quantity:4,created:1797638400,
                            paid_at:1797638600,status:'paid',payment_live:1}]);
                    }""",[card_width,scale])
                    history=page.locator('#passHistoryCard')
                    self.assertEqual(history.locator('button').all_text_contents(),
                                     ['취소 요청','주문 보기','영수증 보기','환불 요청'])
                    self.assertEqual(history.locator('details,summary').count(),0)
                    self.assertEqual(history.locator('.purchase-summary').count(),2)
                    self.assertNotIn('결제선생',history.inner_text())
                    sizes=history.evaluate("""card=>Array.from(card.querySelectorAll('.topup-history-row'),row=>{
                        const box=s=>row.querySelector(s).getBoundingClientRect();
                        const summary=box('.purchase-summary'),price=box('.topup-history-price'),actions=box('.history-actions');
                        const buttons=Array.from(row.querySelectorAll('button'),b=>b.getBoundingClientRect());
                        return {w:card.clientWidth,h:row.getBoundingClientRect().height,
                          inside:[card,row,...row.querySelectorAll('.purchase-summary,button,.pill,.history-actions')]
                               .every(e=>e.scrollWidth<=e.clientWidth+1),
                          priceArea:price.right-actions.right,offset:summary.right-price.right,alignment:actions.left-summary.left,
                          verticalOverlap:Math.min(summary.bottom,actions.bottom)-Math.max(summary.top,actions.top),
                          hgap:price.left-actions.right,vgap:actions.top-box('.purchase-summary').bottom,
                          rightOffset:price.right-buttons[1].right,
                          buttonGap:buttons[1].left-buttons[0].right,buttons:buttons.map(b=>[b.left,b.width,b.height])};
                    })""")
                    a,b=sizes
                    self.assertEqual(a['buttons'],b['buttons'],(width,scale,sizes))
                    for r in sizes:
                        self.assertTrue(r['inside'],(width,scale,r))
                        if scale==100:
                            for _,button_width,button_height in r['buttons']:
                                self.assertAlmostEqual(button_width,116,delta=1,msg=r)
                                self.assertEqual(button_height,44,r)
                        self.assertAlmostEqual(r['offset'],0,delta=1,msg=r)
                        if r['w']>=512*scale/100:
                            self.assertGreaterEqual(r['verticalOverlap'],44,msg=r)
                            self.assertGreaterEqual(r['hgap'],8,msg=r)
                            self.assertAlmostEqual(r['priceArea'],6.5*16*scale/100+8,delta=1,msg=r)
                            self.assertLessEqual(r['h'],88*scale/100,r)
                        else:
                            self.assertAlmostEqual(r['alignment'],0,delta=1,msg=r)
                            self.assertAlmostEqual(r['vgap'],10,delta=1,msg=r)
                            self.assertAlmostEqual(r['rightOffset'],0,delta=1,msg=r)
                        if r['w']>=232*scale/100+30:
                            self.assertAlmostEqual(r['buttonGap'],8,delta=1,msg=r)
                    if width==1366 and scale==100 and card_width==756:
                        self.assertGreaterEqual(a['w'],688,a)
                    if card_width==512:
                        self.assertTrue(history.locator('.history-date').evaluate_all('''dates=>dates.every(d=>
                            d.offsetHeight<=parseFloat(getComputedStyle(d).lineHeight)+1)'''))
                    # Price and status must reach the same inset with zero, one or two actions.
                    edges=history.evaluate('''card=>{
                        const r={duration:50,quantity:4,amount:190000,created:1797638400,payment_method:'bank'};
                        renderOrders(card,[{...r,status:'bank_rejected'},{...r,status:'refunded',refunded_amount:95000},
                                           {...r,status:'bank_pending'},{...r,status:'card_pending',payment_method:'card',can_cancel_card:true,can_request_card_cancel:false}]);
                        return Array.from(card.children,row=>{
                            const right=el=>el.getBoundingClientRect().right;
                            const end=right(row)-parseFloat(getComputedStyle(row).paddingRight)-row.clientLeft;
                            const price=row.querySelector('.topup-history-price'),pill=row.querySelector('.pill');
                            const button=row.querySelector('button');
                            return [end-right(price),right(price)-right(pill),button?.offsetWidth||0];
                        });
                    }''')
                    self.assertEqual(history.locator('button').all_text_contents(),
                                     ['환불 내역 보기','주문 취소','주문 보기','주문 취소','주문 보기'])
                    if a['w']<512*scale/100:
                        offset=history.get_by_text('환불 내역 보기',exact=True).evaluate('''b=>{
                            const a=b.parentElement.getBoundingClientRect(),r=b.getBoundingClientRect();
                            return a.right-r.right;
                        }''')
                        self.assertAlmostEqual(offset,0,delta=1)
                    self.assertEqual(edges[0][2],0)
                    self.assertGreater(edges[1][2],0)
                    if scale==100:
                        for size in history.locator('button').evaluate_all('bs=>bs.map(b=>[b.offsetWidth,b.offsetHeight])'):
                            self.assertEqual(size,[116,44],(width,card_width,size))
                    for gap,offset,_ in edges:
                        self.assertAlmostEqual(gap,0,delta=1)
                        self.assertAlmostEqual(offset,0,delta=1)
                page.evaluate("document.querySelector('#passHistoryCard').removeAttribute('style');document.documentElement.style.fontSize=''")
                # A request is not a cancellation or a refund. Show one action for each
                # payment state and never prompt for payment while cancellation is pending.
                for width,height in ((320,730),(844,390),(1366,900)):
                    page.set_viewport_size({'width':width,'height':height})
                    for kind in ('cancel','refund'):
                        page.evaluate("""kind=>{
                            student={id:'s'};admin=false;window.calls=[];window.confirm=()=>true;
                            window.activeOrder={id:'demo',payment_method:'card',quantity:4,duration:50,amount:190000,
                                invoice_auto:true,can_cancel_card:false,can_request_card_cancel:kind==='cancel',status:kind==='cancel'?'card_pending':'paid',
                                payment_live:kind==='cancel'?null:1,remaining:kind==='cancel'?0:4};
                            window.api=async(path,data)=>{calls.push([path,data]);return {ok:true}};
                            window.renderPurchaseHistory=()=>renderOrders(document.querySelector('#passHistoryCard'),[activeOrder]);
                            window.loadPasses=async()=>{};window.centerNotice=()=>{};
                            document.documentElement.style.fontSize='130%';renderPurchaseHistory();
                        }""",kind)
                        history=page.locator('#passHistoryCard')
                        label='취소 요청' if kind=='cancel' else '환불 요청'
                        self.assertEqual(history.get_by_text(label,exact=True).count(),1)
                        self.assertEqual(history.get_by_text('주문 취소',exact=True).count(),0)
                        boxes=history.locator('.history-actions button').evaluate_all("""bs=>bs.map(b=>{
                            const r=b.getBoundingClientRect(),s=getComputedStyle(b);
                            return [Math.round(r.width),Math.round(r.height),s.fontSize,s.fontWeight,
                                    b.clientWidth+1>=b.scrollWidth && b.clientHeight+1>=b.scrollHeight];
                        })""")
                        self.assertEqual(len(boxes),2)
                        self.assertAlmostEqual(boxes[0][0],boxes[1][0],delta=1)
                        self.assertEqual(boxes[0][1:],boxes[1][1:])
                        self.assertGreaterEqual(boxes[0][1],44)
                        self.assertTrue(boxes[0][-1])
                        self.assertTrue(history.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),(width,kind))
                        history.get_by_text(label,exact=True).click()
                        self.assertEqual(page.evaluate('calls'),[['student/order-request',{'id':'demo','kind':kind}]])
                        self.assertIn(label+' 접수',history.inner_text())
                        self.assertEqual(history.get_by_text(label,exact=True).count(),0)
                        self.assertEqual(page.evaluate('activeOrder.remaining'),0 if kind=='cancel' else 4)
                        if kind=='cancel':
                            page.evaluate("""()=>{
                                const target=document.querySelector('#orderReceived');target.replaceChildren();
                                renderCardOrderReceived(target,make('div','card bank-received-card'),activeOrder);
                            }""")
                            self.assertNotIn('결제해 주세요',page.locator('#orderReceived').inner_text())
                            for source in (history,page.locator('#orderReceived')):
                                reorder=source.get_by_role('button',name='다시 주문',exact=True)
                                self.assertEqual(reorder.count(),1)
                                self.assertGreaterEqual(reorder.bounding_box()['height'],44)
                                self.assertTrue(reorder.evaluate('e=>e.scrollWidth<=e.clientWidth+1 && e.scrollHeight<=e.clientHeight+1'))
                                reorder.click()
                                self.assertEqual(page.evaluate('calls.pop()'),{'n':50,'q':4})
                        else:
                            self.assertEqual(history.get_by_text('다시 주문',exact=True).count(),0)
                        page.evaluate("""()=>{
                            student=null;admin=true;Object.assign(activeOrder,{invoice_state:'sent',request_id:57,can_resolve_card_cancel:activeOrder.request_kind==='cancel'});
                            renderOrders(document.querySelector('#teacherOrders'),[activeOrder],true);
                        }""")
                        teacher=page.locator('#teacherOrders')
                        self.assertEqual(teacher.get_by_text('다시 주문',exact=True).count(),0)
                        self.assertIn(label+' 접수',teacher.text_content())
                        self.assertEqual(teacher.get_by_text('요청 거절',exact=True).count(),1)
                        self.assertEqual(teacher.get_by_role('button',name='주문 취소',exact=True).count(),int(kind=='cancel'))
                        self.assertEqual(teacher.get_by_text('환불 처리 시작',exact=True).count(),int(kind=='refund'))
                        if kind=='cancel':
                            page.evaluate('window.loadExtras=async()=>{}')
                            teacher.get_by_role('button',name='주문 취소',exact=True).click()
                            self.assertEqual(page.evaluate('calls[1]'),['admin/order-request',dict(id='demo',request_id=57,action='cancel',verified=True)])
                page.evaluate("""()=>{
                    student={id:'s'};admin=false;activeOrder={id:'blocked',payment_method:'card',status:'card_pending',
                        duration:50,quantity:4,amount:190000,invoice_auto:true,can_cancel_card:false,can_request_card_cancel:false};
                    renderPurchaseHistory();
                }""")
                self.assertEqual(page.locator('#passHistoryCard').get_by_text('주문 취소',exact=True).count(),0)
                self.assertEqual(page.locator('#passHistoryCard').get_by_text('취소 요청',exact=True).count(),0)
                page.evaluate("""()=>{
                    student={id:'s'};admin=false;activeOrder={id:'test',payment_method:'card',status:'paid',amount:1,payment_live:1};
                    renderPurchaseHistory();
                }""")
                self.assertNotIn('환불 요청',page.locator('#passHistoryCard').text_content())
            finally:
                browser.close()

    def test_payment_history_auto_refresh(self):
        from studio_page import ROOT
        source=(ROOT/'frontend/js/booking-and-account.js').read_text(encoding='utf-8')
        loader='var passOrdersOwner=null'+source.split('let passOrdersOwner=null',1)[1].split('function weeklyDate',1)[0]
        watcher=source[source.index('function activeBankStatusOrder('):source.index('setInterval(pollBankOrderPayment')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<section id="student" class="hidden"></section>')
                page.evaluate("""() => {
                    window.$=s=>document.querySelector(s);
                    window.student={id:'student-a',bank_test_allowed:false};
                    window.admin=false; window.local=false; window.config={};
                    window.receivedBankOrder=null;
                    window.make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
                    window.button=(txt,cls,fn)=>{const e=make('button',cls,txt);e.onclick=fn;return e};
                    window.makeBankGrowthIndicator=()=>document.createElementNS('http://www.w3.org/2000/svg','svg');
                    window.currentStudioView='profile'; window.bankOrderPollBusy=false;
                    window.passOrders=[];window.draws=0;window.reads=0;
                    window.renderProgressPasses=()=>{};window.renderDur=()=>{};
                    window.summary=()=>{};window.renderPasses=()=>{window.draws+=1;};
                    window.renderBankOrderReceived=()=>{};window.renderSlots=()=>{};
                    window.nextOrders=[{id:'order-a',status:'bank_pending',amount:190000,duration:50,quantity:4,cash_receipt:{status:'waiting_payment'}}];
                    window.api=async path=>{if(path!=='student/passes')throw Error(path);window.reads+=1;return {orders:structuredClone(window.nextOrders),bank_test_allowed:false}};
                }""")
                page.add_script_tag(content=(loader+watcher).replace('let passOrders', 'var passOrders'))
                page.evaluate("()=>loadPasses()")
                self.assertEqual(page.evaluate("()=>window.passOrders[0].status"),'bank_pending')
                page.evaluate("()=>{window.nextOrders[0].status='paid';window.nextOrders[0].payment_live=1;window.nextOrders[0].cash_receipt.status='queued';return pollStudentPaymentHistory()}")
                self.assertEqual(page.evaluate("()=>window.passOrders[0].status"),'paid')
                self.assertEqual(page.locator('.payment-approved-toast').count(),1)
                self.assertEqual(page.evaluate("()=>window.draws"),2)
                page.evaluate("()=>pollStudentPaymentHistory()")
                self.assertEqual(page.evaluate("()=>window.draws"),2)
                page.evaluate("()=>{window.currentStudioView='passes';window.nextOrders[0].cash_receipt.status='ISSUED';return pollStudentPaymentHistory()}")
                self.assertEqual(page.evaluate("()=>window.passOrders[0].cash_receipt.status"),'ISSUED')
                self.assertEqual(page.evaluate("()=>window.draws"),3)
                page.evaluate("()=>pollStudentPaymentHistory()")
                self.assertEqual(page.evaluate("()=>window.reads"),4)
            finally:
                browser.close()

    def test_mobile_shortcut_visibility(self):
        from studio_page import ROOT
        source=(ROOT/'frontend/js/preferences-and-pwa.js').read_text(encoding='utf-8')
        native_helper=source[source.index('function isStudioNativeApp()'):source.index('function pushBrowserIssue(')]
        sync=native_helper+source[source.index('function syncMobileNav()'):source.index("window.addEventListener('appinstalled'")]
        styles=(ROOT/'frontend/styles/layers-06.html').read_text(encoding='utf-8')+(ROOT/'frontend/styles/compact-workspace.html').read_text(encoding='utf-8')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':844})
                shell=(ROOT/'static/index.html').read_text(encoding='utf-8')
                header=shell[shell.index('<header>'):shell.index('</header>')+9]
                page.set_content(styles+header+'<button id="installApp"></button><div id="installHint"></div>')
                page.evaluate("""() => {
                    window.$=s=>document.querySelector(s);
                    window.student=null; window.admin=false; window.config={review:false};
                    window.publicPage=null; window.currentStudioView='account';
                }""")
                page.add_script_tag(content=sync)
                for student,admin,review,view in [
                    (None,False,False,'about'),
                    (None,False,False,'loginPage'),
                    (None,False,False,'signupPage'),
                    (None,False,False,'account'),
                    ({'id':1},False,False,'account'),
                    ({'id':1},False,False,'profile'),
                    ({'id':1},False,False,'student'),
                    ({'id':1},False,False,'passes'),
                    ({'id':1},False,False,'cart'),
                    ({'id':1},False,False,'checkout'),
                    ({'id':1},False,False,'orderReceived'),
                    ({'id':1,'guest_trial':True},False,False,'profile'),
                    (None,True,False,'teacher'),
                    (None,False,True,'about'),
                    (None,False,False,'about'),
                ]:
                    with self.subTest(student=student,admin=admin,review=review,view=view):
                        page.evaluate("""([s,a,r,v])=>{
                            window.student=s; window.admin=a; window.config.review=r;
                            window.currentStudioView=v; syncMobileNav();
                        }""",[student,admin,review,view])
                        classes=page.locator('body').evaluate("b=>[...b.classList]")
                        self.assertNotIn('mobile-menu-active',classes)
                        self.assertEqual('mobile-visitor' in classes,not (student or admin or review))
                        self.assertEqual('mobile-member' in classes,bool(student and not student.get('guest_trial') and not admin and not review))
                        self.assertEqual(page.locator('body').evaluate("b=>getComputedStyle(b).paddingBottom"),'0px')
                        self.assertTrue(page.locator('#homeNav').is_visible())
                # The native client must hide the duplicate install action without
                # changing the actual browser's install affordance.
                self.assertIsNone(page.locator('#installApp').get_attribute('hidden'))
                page.evaluate("""() => {
                    Object.defineProperty(navigator,'userAgent',{configurable:true,value:'Mozilla/5.0 BlissfulStudioApp/1.0'});
                    syncMobileNav();
                }""")
                self.assertIsNotNone(page.locator('#installApp').get_attribute('hidden'))
                self.assertTrue(page.locator('#homeNav').is_visible())
            finally:
                browser.close()

    def test_shared_copy_avatar_and_phone_helpers(self):
        from studio_page import ROOT
        js=ROOT/'frontend/js'
        booking=(js/'booking-and-account.js').read_text()
        phone=(js/'sms-verification.js').read_text()
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<div id="bankCopyStatus"></div><span id="receiptStatus"></span>')
                for filename in ('studio-browser.js','shared-notifications.js'):
                    page.add_script_tag(path=js/filename)
                page.add_script_tag(content="const $=s=>document.querySelector(s);"+
                    booking[booking.index('async function copyBankValue('):booking.index("$('#copyBankAccount').onclick")]+
                    next(line for line in phone.splitlines() if line.startswith('function smsPhoneKey(')))
                result=page.evaluate("""async()=>{
                    const copied=[];
                    Object.defineProperty(navigator,'clipboard',{value:{writeText:async value=>copied.push(value)}});
                    await copyBankValue(190000);
                    await copyBankValue('000-123',$('#receiptStatus'));
                    const status=$('#receiptStatus').textContent;
                    navigator.clipboard.writeText=async()=>{throw Error('denied')};
                    await copyBankValue('000-123',$('#receiptStatus'));
                    const src=document.createElement('canvas');src.width=520;src.height=240;
                    const ctx=src.getContext('2d');ctx.fillStyle='green';ctx.fillRect(140,0,240,240);
                    const photo=await new Promise(done=>src.toBlob(done,'image/png'));
                    const sizes=[];
                    for(const quality of [.85,.82]){
                        const img=new Image();img.src=await prepareAvatar(photo,{quality});await img.decode();
                        sizes.push([img.width,img.height,img.src.startsWith('data:image/jpeg;')]);
                    }
                    const bad=await prepareAvatar(new Blob(['x'],{type:'text/plain'})).then(()=>false,()=>true);
                    return [copied,$('#bankCopyStatus').textContent,status,$('#receiptStatus').textContent,
                            smsPhoneKey('+82 10-1234-5678'),sizes,bad];
                }""")
                self.assertEqual(result[:3],[['190000','000-123'],'복사했습니다.','복사했습니다.'])
                self.assertIn('직접 복사',result[3])
                self.assertEqual(result[4:],['01012345678',[[256,256,True],[256,256,True]],True])
            finally:
                browser.close()

    def test_receipt_preview_matches_one_page_a4_pdf(self):
        import base64
        import pypdfium2 as pdfium
        from studio_page import ROOT
        source=(ROOT/'frontend/js/booking-and-account.js').read_text(encoding='utf-8')
        source=source.replace('// Receipt presentation and export live in booking-receipts.js.',(ROOT/'frontend/js/booking-receipts.js').read_text(encoding='utf-8'))
        receipt=STUDIO_DATES+source[source.index('function studentPassOrders('):source.index('function receivedOrderById(')]
        receipt+='function receiptOrderDate('+source.split('function receiptOrderDate(',1)[1].split('function requestTestCashReceipt(',1)[0]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':844},accept_downloads=True)
                page.set_content('<article id="printReceipt" hidden></article><dialog id="receiptPreviewDialog"><article id="receiptPreviewBody"></article><button id="closeReceiptPreview">Close</button><button id="printReceiptPreview">PDF</button></dialog>')
                page.evaluate("""() => {
                    window.$=s=>document.querySelector(s);
                    window.make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e;};
                    window.student={id:1,name:'테스트 학생',english_first_name:'Test',english_last_name:'Student'};
                    window.admin=false;window.config={business:[{label:'상호명',value:'Example Studio'},{label:'사업자등록번호',value:'000-00-00000'}]};
                    window.passOrdersOwner=1;
                    window.passOrders=[{id:'example-order',status:'paid',payment_live:1,amount:190000,duration:50,quantity:4,payment_method:'bank',created:1797292800}];
                    window.local=true;window.fmt=n=>'₩'+n.toLocaleString('en-US');window.today=()=> '2026-12-15';
                }""")
                page.add_script_tag(path=ROOT / 'frontend/js/studio-browser.js')
                page.add_script_tag(content=receipt)
                # A previous member's order can still be cached briefly during a session change.
                page.evaluate("student.id=2;local=false")
                page.evaluate("viewOrderReceipt('example-order')")
                self.assertFalse(page.locator('#receiptPreviewDialog').evaluate('el=>el.open'))
                page.evaluate("student.id=1;local=true")
                page.evaluate("viewOrderReceipt('example-order')")
                self.assertEqual(page.locator('#receiptPreviewBody .receipt-notice').text_content(),'위 금액을 정히 영수하였습니다.')
                preview=page.locator('#receiptPreviewBody canvas')
                preview.wait_for(state='attached')
                dimensions=preview.evaluate('c=>[c.width,c.height]')
                manual=page.evaluate("""async()=>{const el=document.createElement('article');buildManualReceipt({buyer:'Sample Student',paid_on:'2026-12-16',item:'50분 수강권 × 4회',amount:190000,method:'계좌이체',id:'sample-receipt'},el);const cv=await renderReceiptCanvas(el);return {ratio:cv.width/cv.height,notice:el.querySelector('.receipt-notice').textContent,tax:[...el.querySelectorAll('.receipt-tax-line')].map(r=>r.lastElementChild.textContent.replace(/[^0-9]/g,''))}}""")
                self.assertAlmostEqual(manual['ratio'],210/297,places=3)
                self.assertEqual(manual['notice'],'위 금액을 정히 영수하였습니다.')
                self.assertEqual(manual['tax'],['172727','17273'])
                self.assertAlmostEqual(dimensions[0]/dimensions[1],210/297,places=3)
                jpg=base64.b64decode(preview.evaluate("c=>c.toDataURL('image/jpeg',.97).split(',')[1]"))
                with page.expect_download() as download:
                    page.locator('#printReceiptPreview').click()
                downloaded=download.value
                self.assertTrue(downloaded.suggested_filename.endswith('-receipt.pdf'))
                pdf_bytes=Path(downloaded.path()).read_bytes()
                self.assertIn(jpg,pdf_bytes)
                pdf=pdfium.PdfDocument(pdf_bytes)
                try:
                    self.assertEqual(len(pdf),1)
                    sheet=pdf[0]
                    try:
                        width,height=sheet.get_size()
                        self.assertAlmostEqual(width*25.4/72,210,places=2)
                        self.assertAlmostEqual(height*25.4/72,297,places=2)
                        bitmap=sheet.render(scale=1)
                        try:
                            self.assertGreater(bitmap.width,500)
                        finally:
                            bitmap.close()
                    finally:
                        sheet.close()
                finally:
                    pdf.close()
            finally:
                browser.close()

    def test_checkout_submit_follows_consent_and_is_reachable(self):
        import re
        from studio_page import load_studio_page
        source=load_studio_page()
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',source))
        header=re.search(r'<header>[\s\S]*?</header>',source).group(0)
        sections={}
        for name in ('checkout',):
            section=re.search(r'<section class="hidden" id="'+name+r'">[\s\S]*?</section>',source).group(0)
            sections[name]=section.replace('<section class="hidden"','<section',1)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                for width,height in ((320,568),(390,640),(768,600),(1366,650),(1493,820),(1920,600)):
                    for name,selector in (('checkout','#checkoutBack'),):
                        with self.subTest(width=width,height=height,page=name):
                            page.set_viewport_size({'width':width,'height':height})
                            page.set_content(styles+header+'<main class="wrap">'+sections[name]+'</main>')
                            page.evaluate("""name=>{
                                const id='orderItem';
                                document.getElementById(id).innerHTML='<div class="checkout-line visual-pass-item visual-pass-item--50"><div class="visual-pass-heading"><h3>50분 영어회화 8회권</h3><b>₩370,000</b></div><div class="visual-pass-blocks">'+ '<div class="pass-block">50분</div>'.repeat(8)+'</div><div class="visual-pass-meta">수강권 8회 · 유효기간 10주</div></div>';
                                document.querySelector('#orderTotal').textContent='₩370,000';
                                {document.querySelector('#bankCheckout').classList.remove('hidden');document.querySelector('#cashReceiptFields').classList.remove('hidden');document.querySelector('#checkoutPay').textContent='주문 접수하기';document.querySelector('#checkoutPay').disabled=false;}
                                window.scrollTo(0,0);
                            }""",name)
                            heading=page.locator('.payment-page-heading')
                            heading_rect=heading.bounding_box()
                            self.assertIsNotNone(heading_rect)
                            self.assertLessEqual(heading_rect['height'],160 if width<=760 else 100, (name,width,'oversized payment heading'))
                            content=page.locator('.checkout-grid').bounding_box()
                            self.assertIsNotNone(content)
                            self.assertLessEqual(content['y']-(heading_rect['y']+heading_rect['height']),18, (name,width,'excessive content gap'))
                            action=page.locator(selector)
                            rect=action.bounding_box()
                            self.assertIsNotNone(rect)
                            self.assertGreaterEqual(rect['x'],0)
                            self.assertGreaterEqual(rect['y'],0)
                            self.assertLessEqual(rect['x']+rect['width'],width+1)
                            self.assertLessEqual(rect['y']+rect['height'],height)
                            self.assertTrue(action.evaluate("e=>e.contains(document.elementFromPoint(e.getBoundingClientRect().x+e.offsetWidth/2,e.getBoundingClientRect().y+e.offsetHeight/2))"))
                            self.assertEqual(page.evaluate('window.scrollY'),0)
                            self.assertEqual(heading.locator('button').count(),1)
                            self.assertEqual(heading.locator('#checkoutPay').count(),0)
                            pay=page.locator('#checkoutPay')
                            total=page.locator('#orderTotal')
                            consent=page.locator('label.check').filter(has=page.locator('#purchaseAccept'))
                            self.assertEqual(pay.count(),1)
                            disclosure=page.locator('#checkoutPolicyDetails')
                            policy_text=disclosure.locator('p').first
                            self.assertFalse(disclosure.evaluate('e=>e.open'))
                            self.assertFalse(policy_text.is_visible())
                            self.assertTrue(consent.is_visible())
                            receipt=page.locator('#cashReceiptFields')
                            self.assertFalse(receipt.evaluate('e=>e.open'))
                            self.assertFalse(receipt.locator('select').is_visible())
                            receipt.locator('summary').click()
                            self.assertTrue(receipt.locator('select').is_visible())
                            receipt.locator('summary').click()
                            self.assertFalse(receipt.locator('select').is_visible())
                            disclosure.locator('summary').click()
                            self.assertTrue(disclosure.evaluate('e=>e.open'))
                            self.assertTrue(policy_text.is_visible())
                            disclosure.locator('summary').click()
                            self.assertFalse(policy_text.is_visible())
                            self.assertTrue(consent.is_visible())
                            self.assertGreaterEqual(total.bounding_box()['y'], consent.bounding_box()['y']+consent.bounding_box()['height']-1)
                            self.assertGreaterEqual(pay.bounding_box()['y'], total.bounding_box()['y']+total.bounding_box()['height']-1)
                            self.assertGreaterEqual(pay.bounding_box()['height'],44)
                            self.assertAlmostEqual(pay.bounding_box()['width'],page.locator('.checkout-submit').bounding_box()['width'],delta=1)
                            self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
                            # Always center the CTA: Chromium may round a near-edge
                            # scroll position to an integer while the button's DOMRect
                            # retains a fractional pixel. Keep strict visibility checks.
                            pay.evaluate("e=>e.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})")
                            pay_rect=pay.bounding_box()
                            self.assertGreaterEqual(pay_rect['x'],0)
                            self.assertGreaterEqual(pay_rect['y'],0)
                            self.assertLessEqual(pay_rect['x']+pay_rect['width'],width+1)
                            self.assertLessEqual(pay_rect['y']+pay_rect['height'],height)
                            self.assertTrue(pay.evaluate("e=>e.contains(document.elementFromPoint(e.getBoundingClientRect().x+e.offsetWidth/2,e.getBoundingClientRect().y+e.offsetHeight/2))"))
            finally:
                browser.close()

    def test_purchase_controls_fit_narrow_viewports(self):
        import re
        from studio_page import load_studio_page
        source=load_studio_page()
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',source))
        section=re.search(r'<section class="hidden" id="passes">[\s\S]*?(?=<section class="hidden" id="adminAllNotesPage">)',source).group(0)
        section=section.replace('<section class="hidden" id="passes">','<section id="passes">',1)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':640})
                page.set_content(styles+'<main class="wrap">'+section+'</main>')
                page.evaluate("""() => {
                    document.querySelector('#bundleTotal').textContent='₩190,000';
                    document.querySelector('#bundleValidity').textContent='부가세 포함 · 결제 완료일로부터 6주간 유효';
                    document.querySelector('#passRows').innerHTML=[25,50,100].map(n=>
                        '<div class="pass-row" data-duration="'+n+'"><div class="pass-row-head"><strong>'+n+'분</strong></div><div class="pass-row-count"><button class="secondary">−</button><output>0회</output><button class="secondary">+</button></div>'+
                        '<div class="pass-row-quick"><button class="secondary">4회권 <b>₩190,000</b></button><button class="secondary">8회권 <b>₩370,000</b></button></div></div>').join('');
                }""")
                for width in (320,360,390,580,780):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width':width,'height':640})
                        card=page.locator('#passPurchaseCard').bounding_box()
                        options=page.locator('#passRows').bounding_box()
                        buy=page.locator('#buyBundle').bounding_box()
                        self.assertGreaterEqual(card['x'],0)
                        self.assertLessEqual(card['x']+card['width'],width+1)
                        self.assertLessEqual(buy['x']+buy['width'],width+1)
                        self.assertGreaterEqual(buy['y']+buy['height'],options['y']+options['height'])
                        self.assertLessEqual(buy['y']+buy['height']-card['y'],480 if width<=360 else 420)
                        self.assertLessEqual(buy['y']+buy['height'],640)
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
            finally:
                browser.close()

    def test_signup_email_button_initializes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{
            # Preserve only the browser executable location from the test runner.
            'PLAYWRIGHT_BROWSERS_PATH': os.environ.get('PLAYWRIGHT_BROWSERS_PATH', ''),
            'BOOKING_DB': str(Path(tmp)/'browser.sqlite3'),
            'PUBLIC_DEPLOYMENT':'0','STAGING_MODE':'0','RENDER':'false','REVIEW_MODE':'0',
            'TOSS_CLIENT_KEY':'','TOSS_SECRET_KEY':'','ADMIN_KEY':'local-browser-only-password',
            'SESSION_SECRET':'local-browser-only-session-secret-1234'
        },clear=True):
            import app as studio
            server=make_server('127.0.0.1',0,studio.app,threaded=True)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
                    page=browser.new_page()
                    errors=[]
                    page.on('pageerror',lambda e: errors.append(e.stack or str(e)))
                    page.on('console',lambda m: errors.append(m.text) if m.type=='error' else None)
                    origin=f'http://127.0.0.1:{server.server_port}'
                    page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
                    # Intercept email delivery; the click and request must be real.
                    requests=[]
                    def signup_email(route):
                        requests.append(route.request.post_data_json)
                        route.fulfill(json={'ok':True})
                    page.route('**/api/student/signup-email',signup_email)
                    # The canonical homepage must work without the complete app.
                    page.goto(origin+'/', wait_until='load')
                    page.locator('#homeCalendar .day').first.wait_for()
                    self.assertEqual(page.locator('script[src*="/studio-assets/core-"]').count(),0)
                    self.assertEqual(page.locator('#teacherReaderPage').count(),0)
                    # Today can have no lesson times left in the evening, so use the next open day.
                    today=datetime.now(ZoneInfo('Asia/Seoul')).date().isoformat()
                    cell=page.locator(f'#homeCalendar button[data-home-date]:enabled:not([data-home-date="{today}"])').first
                    if not cell.count():
                        page.locator('#homeNext').click()
                    cell.wait_for()
                    cell.evaluate('element=>window.initialCalendarCell=element')
                    cell.click()
                    page.wait_for_function("window.initialCalendarCell?.isConnected && window.initialCalendarCell.getAttribute('aria-pressed')==='true'")
                    page.locator('#homeSlots button').first.click()
                    # A visitor's time leads straight to the trial, without a popup.
                    page.wait_for_url('**/?page=trial')
                    page.goto(origin+'/', wait_until='load')
                    page.locator('#homeCalendar .day').first.wait_for()
                    for width in (320, 390, 844):
                        page.set_viewport_size({'width':width,'height':850})
                        self.assertTrue(page.locator('#homeCalendar').is_visible())
                        page.wait_for_function('document.documentElement.scrollWidth<=innerWidth+2')
                    page.locator('#heroRegister').click()
                    page.wait_for_url('**/?page=signup')
                    page.locator('#studentForm input[name=email]').wait_for()
                    # Guest trial entry goes through the original application handler.
                    page.goto(origin+'/',wait_until='load')
                    page.locator('#guestTrialOpen').evaluate('button=>button.click()')
                    # Until the stylesheet arrives the hidden trial section counts as visible,
                    # so wait for the application to open it before looking.
                    page.wait_for_url('**/?page=trial')
                    page.locator('#guestTrialPage').wait_for(state='visible')
                    self.assertEqual(page.locator('script[src*="/studio-assets/core-"]').count(),1)
                    # Guests intentionally do not load the study bundle. An element
                    # with id=sevenBeatitudes must not masquerade as its controller.
                    page.goto(origin+'/?page=home',wait_until='load')
                    page.wait_for_function("typeof sessionReady!=='undefined'&&sessionReady&&currentStudioView==='account'")
                    self.assertFalse(page.locator('#studioSessionStatus').is_visible(),errors)
                    self.assertFalse(page.locator('#homeStartupStatus').is_visible(),errors)
                    self.assertFalse(any('Studio startup failed' in error for error in errors),errors)
                    self.assertEqual(page.evaluate('typeof window.studioSevenBeatitudes'),'undefined')
                    skip=page.locator('.studio-skip-link')
                    skip.focus()
                    self.assertTrue(skip.evaluate("e=>e.getBoundingClientRect().width>1 && document.activeElement===e"))
                    skip.press('Enter')
                    page.wait_for_function("document.activeElement?.id==='studioMain'")

                    # Opening the public feed must load the shared journal code on demand.
                    page.route('**/api/diary/community?*',lambda route:route.fulfill(json={'items':[
                        {'post_key':'sample','day':'2026-12-15','corrected':'Music.',
                         'music':{'track':'winter','start':1,'length':5}}],'has_more':False}))
                    page.route('**/api/diary/community/comments?*',lambda route:route.fulfill(json={'comments':[]}))
                    page.evaluate("async()=>{await ensureStudioScripts(null,true);studioSevenBeatitudes.openPost('sample')}")
                    page.locator('.feed-music').wait_for(timeout=6000)
                    self.assertIn('Winter',page.locator('.feed-music').inner_text())
                    self.assertEqual(page.evaluate('typeof loadAccounting'),'undefined')
                    self.assertFalse(page.locator('.diary-comment-composer').count())
                    page.goto(origin+'/?page=signup',wait_until='domcontentloaded')
                    page.locator('#studentForm input[name=email]').fill('browser-check@example.invalid')
                    try:
                        page.locator('#signupSend').click(timeout=8000)
                        page.wait_for_timeout(300)
                        self.assertEqual(len(requests),1)
                        self.assertEqual(requests[0]['email'],'browser-check@example.invalid')
                        page.route('**/api/student/signup-verify',lambda route:route.fulfill(status=400,json={'error':'인증번호가 올바르지 않습니다. 다시 확인해 주세요.'}))
                        page.locator('#signupEmailCode').fill('123456')
                        page.locator('#signupContinue').click(timeout=8000)
                        page.locator('#signupCodeError').wait_for(state='visible',timeout=8000)
                        self.assertEqual(page.locator('#signupCodeError').inner_text(),'인증번호가 올바르지 않습니다. 다시 확인해 주세요.')
                        self.assertEqual(page.locator('#signupEmailCode').get_attribute('aria-invalid'),'true')
                        page.locator('#signupEmailCode').fill('654321')
                        self.assertFalse(page.locator('#signupCodeError').is_visible())
                        # Simulate the server proof becoming available after link
                        # verification in another tab of the same browser.
                        page.locator('#studentForm input[name=name]').fill('Test Student')
                        page.route('**/api/student/signup-status',lambda route:route.fulfill(json={'verified':True,'email':'browser-check@example.invalid','phone_verification':None}))
                        page.evaluate("window.dispatchEvent(new Event('focus'))")
                        page.locator('#signupEmailDone').wait_for(state='visible',timeout=8000)
                        self.assertEqual(page.locator('#studentForm input[name=name]').input_value(),'Test Student')
                        page.locator('#studentForm input[name=email]').fill('different@example.invalid')
                        page.evaluate("window.dispatchEvent(new Event('focus'))")
                        page.wait_for_timeout(300)
                        self.assertFalse(page.locator('#signupEmailDone').is_visible())
                        self.assertEqual(page.locator('#studentForm input[name=email]').input_value(),'different@example.invalid')
                        self.assertFalse(page.evaluate('refreshSignupStatus(true)'))
                        # A guest can become signed in without navigating away. Concurrent
                        # startup paths must install each role script and its listeners once.
                        self.assertEqual(page.evaluate("typeof window.studentJournal"), 'undefined')
                        page.evaluate("""async () => {
                            const identity={student:{id:'local-fixture'}};
                            await Promise.all([ensureStudioScripts(identity),ensureStudioScripts(identity)]);
                        }""")
                        self.assertTrue(page.evaluate("!!window.teacherReader && !!window.studentJournal"))
                        self.assertEqual(page.locator('script[src^="/studio-assets/speaking-"]').count(),0)
                        attempts=[]
                        def speaking_asset(route):
                            attempts.append(route.request.url)
                            if len(attempts)==1: route.abort()
                            else: route.continue_()
                        page.route('**/studio-assets/speaking-*.js',speaking_asset)
                        # This simulated login sets a JS identity without a Flask session.
                        # Provide that same member's saved survey after the asset retry.
                        page.route('**/api/studio/opic-survey',lambda route:route.fulfill(json={
                            'account':'synthetic-student','version':1,'revision':1,
                            'answers':[[3],[3],[0],[5],[4],[4],[4]]}))
                        page.evaluate('''() => {
                          student={id:'synthetic-student',guest_trial:false};admin=false;
                          currentStudioView='myLessons';
                          document.getElementById('myLessons').classList.remove('hidden');
                          selectMyLessonTab('speaking');
                          ensureSpeakingScripts();
                        }''')
                        page.locator('#speakingStatus button').wait_for(state='visible')
                        self.assertFalse(page.locator('#speakingSetup').is_visible())
                        self.assertEqual(len(attempts),1)
                        page.locator('#speakingStatus button').click()
                        page.wait_for_function('!!window.studioSpeakingSimulation')
                        page.locator('#speakingSetup').wait_for(state='visible')
                        page.locator('#speakingSurveyEdit').wait_for(state='visible',timeout=8000)
                        self.assertEqual(page.locator('#speakingStart').inner_text(),'이전 설문 사용')
                        page.locator('[data-speaking-exam="toss"]').click()
                        self.assertFalse(page.locator('#speakingSurveyEdit').is_visible())
                        self.assertGreater(page.locator('#speakingTossGoal input').count(),1)
                        page.evaluate("selectMyLessonTab('journey');selectMyLessonTab('speaking');ensureSpeakingScripts()")
                        self.assertEqual(len(attempts),2)
                        self.assertEqual(page.locator('script[src^="/studio-assets/speaking-"]').count(),1)
                        page.evaluate("student=null;currentStudioView='authPage';window.studioSpeakingSimulation.sync()")

                        self.assertEqual(page.evaluate("typeof loadAccounting"), 'undefined')
                        page.evaluate("ensureStudioScripts({teacher:true})")
                        self.assertEqual(page.evaluate("typeof loadAccounting"), 'function')
                        for group in ('core', 'study', 'accounting'):
                            self.assertEqual(page.locator(f'script[src^="/studio-assets/{group}-"]').count(), 1)
                    except Exception as e:
                        self.fail(f'Signup control failed: {e}; browser errors: {errors}')
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)

    def test_social_auth_responsive_signup_and_return(self):
        """Only the issuer is simulated. Serve the full registration UI from Flask."""
        from urllib.parse import parse_qs, urlsplit
        shots=os.environ.get('STUDY_SCREENSHOTS')
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {
            'PLAYWRIGHT_BROWSERS_PATH': os.environ.get('PLAYWRIGHT_BROWSERS_PATH', ''),
            'BOOKING_DB':str(Path(temp)/'social.sqlite3'),
            **{provider+'_LOGIN_CLIENT_'+key:'test-only-'+key
               for provider in ('GOOGLE','KAKAO','NAVER') for key in ('ID','SECRET')}
        },clear=True):
            import app as studio
            server=make_server('127.0.0.1',0,studio.app,threaded=True)
            origin=f'http://127.0.0.1:{server.server_port}'
            def fake_issuer(url,**_):
                if 'token' in url:
                    return {'access_token':'test-only'}
                return {'sub':'synthetic-google','email':'signup.demo@gmail.com','email_verified':True}
            def route(r):
                if r.request.url.startswith(origin+'/'):
                    return r.continue_()
                if r.request.url.startswith('https://accounts.google.com/'):
                    q=parse_qs(urlsplit(r.request.url).query)
                    callback=origin+urlsplit(q['redirect_uri'][0]).path+'?state='+q['state'][0]+'&code=test'
                    return r.fulfill(content_type='text/html',body='<script>location.replace("'+callback+'")</script>')
                return r.abort()
            with patch.multiple(studio.settings,DB=os.environ['BOOKING_DB'],PUBLIC=True,
                                BASE_URL=origin.replace('http:','https:'),SIGNUP_PHONE_VERIFICATION_REQUIRED=False), \
                 patch.object(studio.social_auth.providers,'read_json',side_effect=fake_issuer):
                studio.init_schema(studio.settings.DB)
                studio.init_workspace(studio.settings.DB)
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    with sync_playwright() as p:
                        browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
                        page=browser.new_page()
                        page.route('**/*',route)
                        page.goto(origin+'/?page=login')
                        page.wait_for_selector('[data-social=google]')
                        buttons = page.locator('#socialButtons button:visible')
                        self.assertEqual(buttons.all_inner_texts(), ['Google', '카카오', '네이버'])
                        self.assertEqual(buttons.first.get_attribute('aria-label'), 'Google로 로그인')
                        page.click('.login-help summary')
                        self.assertTrue(page.locator('#loginDeviceHint').is_visible())
                        page.click('.login-help summary')
                        self.assertTrue(page.locator('#studentPassword').is_visible())
                        for w,h in [(1366,900),(820,1024),(390,844),(844,390),(320,665)]:
                            page.set_viewport_size({'width':w,'height':h})
                            page.evaluate("document.documentElement.style.fontSize=innerWidth===320?'130%':''")
                            rows = buttons.evaluate_all("bs => new Set(bs.map(b => b.offsetTop)).size")
                            self.assertEqual(rows, 3 if w == 320 else 1)
                            self.assertTrue(page.evaluate("""()=>document.documentElement.scrollWidth<=innerWidth+1
                                && [...document.querySelectorAll('#socialButtons button')].every(b=>
                                 b.offsetHeight>=44 && b.scrollWidth<=b.clientWidth+1
                                 && b.getBoundingClientRect().right<=innerWidth)"""))
                        page.goto(origin+'/?page=signup')
                        page.wait_for_selector('[data-social=google]')
                        self.assertEqual(buttons.first.get_attribute('aria-label'), 'Google로 가입하기')
                        self.assertFalse(page.locator('.login-help summary').is_visible())
                        page.click('[data-social=google]')
                        page.wait_for_selector('#socialVerifiedEmail')
                        self.assertEqual(page.inner_text('#socialVerifiedEmail'),'signup.demo@gmail.com')
                        self.assertTrue(page.locator('#studentPassword').is_disabled())
                        self.assertFalse(page.locator('#signupPasswordConfirmLabel').is_visible())
                        self.assertTrue(page.locator('#studentForm [name=consent]').evaluate('x=>x.required&&!x.checked'))
                        # Nickname, then name, as in My Profile. No English name, and no phone needed.
                        self.assertEqual(page.locator('#studentForm [name^=english_]').count(),0)
                        self.assertFalse(page.locator('#signupPhoneInput').evaluate('x=>x.required'))
                        self.assertTrue(page.locator('#signupPhoneOptional').is_visible())
                        for w,h in [(1366,900),(820,1024),(390,844),(844,390),(320,665)]:
                            page.set_viewport_size({'width':w,'height':h})
                            page.evaluate("document.documentElement.style.fontSize=innerWidth===320?'130%':''")
                            box=lambda q:page.locator(q).bounding_box()
                            nick,name,birth,phone,consent,submit=(box(q) for q in ('#signupNickname','#newName input','#newBirthDate input','#signupPhoneInput','#registerConsent','#studentSubmit'))
                            if shots:page.locator('#studentAuthCard').screenshot(path=str(Path(shots)/f'signup-{w}.png'))
                            if w in (1366,820,844):
                                for left,right in ((nick,name),(birth,phone)):
                                    self.assertAlmostEqual(left['y'],right['y'],delta=1);self.assertAlmostEqual(left['height'],right['height'],delta=1)
                                self.assertAlmostEqual(nick['x'],birth['x'],delta=1);self.assertAlmostEqual(name['x'],phone['x'],delta=1)
                            else:self.assertLess(nick['y'],name['y']);self.assertLess(birth['y'],phone['y'])
                            self.assertGreater(consent['y'],phone['y']+phone['height']);self.assertGreater(submit['y'],consent['y'])
                            self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),w)
                        page.evaluate("document.documentElement.style.fontSize=''")
                        page.fill('#signupNickname','Demo Teacher');page.fill('#newName input','데모');page.fill('#newBirthDate input','1990-01-01')
                        page.check('#studentForm [name=consent]');page.click('#studentSubmit')
                        page.wait_for_function("document.querySelector('#studentError').textContent.includes('선생님으로 보일')")
                        self.assertTrue(page.locator('#signupNickname').evaluate('x=>x===document.activeElement'))
                        page.fill('#signupNickname','Demo Sunny')
                        self.assertEqual(page.inner_text('#signupNicknameHint'),'표시 이름: demo_sunny · 이름은 비공개')
                        page.fill('#signupNickname','')
                        page.click('#socialCancel')
                        page.wait_for_selector('#studentPassword')
                        self.assertTrue(page.locator('#studentPassword').evaluate('x=>x.required&&!x.disabled'))
                        self.assertTrue(page.locator('#studentEmail').is_editable())
                        browser.close()
                finally:
                    server.shutdown()
                    thread.join(timeout=5)
                    server.server_close()


class StudentLanding(unittest.TestCase):
    def test_members_open_learning_and_trials_open_booking(self):
        """Real sign-in form and Flask session; no provider or production data."""
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {
                'BOOKING_DB':str(Path(temp)/'landing.sqlite3'), 'PUBLIC_DEPLOYMENT':'0',
                'STAGING_MODE':'0', 'RENDER':'false', 'REVIEW_MODE':'0',
                'SESSION_SECRET':'synthetic-browser-session-secret-for-landing'}):
            import app as studio
            import studio_settings as settings
            database=str(Path(temp)/'landing.sqlite3')
            password='Synthetic-landing-84!'
            studio.init_schema(database)
            studio.init_workspace(database)
            server=make_server('127.0.0.1',0,studio.app,threaded=True)
            origin=f'http://127.0.0.1:{server.server_port}'
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                with patch.multiple(settings,DB=database,PUBLIC=True,STAGING=False,REVIEW_MODE=False,BASE_URL=origin), \
                        patch.dict(studio.app.config,SESSION_COOKIE_SECURE=False), \
                        sync_playwright() as pw, pw.chromium.launch() as browser:
                    with studio.db() as c:
                        c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                                     VALUES(?,?,?,?,?,?,1,?)""",('landing','Demo','landing@example.invalid','',
                                     studio.password_hash(password),1,settings.POLICY_VERSION))
                        # With published content, a fresh login used to take members to Toofish.
                        c.execute("""INSERT INTO studio_items(id,kind,owner,payload,created)
                                     VALUES('welcome','daily_marketing','public_marketing',
                                            '{"published":true,"title":"Welcome","content":"Hello"}',1)""")
                    def login(page,path):
                        page.goto(origin+path)
                        page.fill('#studentEmail','landing@example.invalid')
                        page.fill('#studentPassword',password)
                        page.click('#studentSubmit')
                    for size in ({'width':1366,'height':900},{'width':390,'height':844}):
                        with browser.new_context(viewport=size,locale='ko-KR') as context:
                            page=context.new_page()
                            page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin) else r.abort())
                            login(page,'/?page=login')
                            expect(page.locator('#myLessons')).to_be_visible()
                            expect(page.locator('#student')).to_be_hidden()
                            expect(page.locator('#journeyTab')).to_have_attribute('aria-selected','true')
                            # A lesson-free member still has a direct way to book.
                            expect(page.locator('#myLessons').get_by_role('button',name='수업 예약하기')).to_be_visible()
                            # An icon, not the word, with a name and a full tap target.
                            gear=page.locator('#learningGarden').get_by_role('button',name='정원 메뉴')
                            expect(gear).to_have_text('')
                            expect(gear.locator('.studio-more-icon circle')).to_have_count(3)
                            self.assertGreaterEqual(gear.locator('.studio-more-icon').bounding_box()['width'],14)
                            # One of the paintings for this sky is shown, and its picture really loads.
                            self.assertRegex(page.locator('#learningGarden').get_attribute('data-painting'),r'^[1-6]$')
                            self.assertEqual(page.locator('#learningGarden').evaluate('''async e=>{const bad=[];for(const u of getComputedStyle(e).backgroundImage.matchAll(/url\\("([^"]+)/g)){const r=await fetch(u[1]);if(!r.ok)bad.push(u[1])}return bad}'''),[])
                            # Both are drawn at full finger size, and nothing covers their edges.
                            page.wait_for_function("!document.documentElement.matches('[data-loading],[data-switching]')")
                            for control in (gear,page.locator('#learningGarden .garden-water-icon')):
                                area=control.evaluate('''e=>{e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect(),x=r.x+r.width/2;return {w:r.width,h:r.height,up:e.contains(document.elementFromPoint(x,r.y+2)),down:e.contains(document.elementFromPoint(x,r.bottom-2))}}''')
                                self.assertGreaterEqual(min(area['w'],area['h']),43.5,area); self.assertTrue(area['up'] and area['down'],area)
                            expect(page.locator('#learningGarden').get_by_role('button',name='물주기',exact=True)).to_have_text('')
                            # Growth steps sit under the garden name; the pot stands at the bottom of the card.
                            expect(page.locator('#gardenArt svg, #gardenArt img').first).to_be_visible()
                            scene=page.locator('#learningGarden .garden-main').bounding_box()
                            steps=page.locator('#learningGarden .garden-current').bounding_box()
                            pot=page.locator('#gardenArt').bounding_box()
                            self.assertLessEqual(steps['y']+steps['height'],pot['y']+1)
                            self.assertLessEqual(scene['y']+scene['height']-pot['y']-pot['height'],12)
                            # The greenhouse starts empty and only the student's finished plants fill it.
                            pots=page.locator('#greenhousePlants .greenhouse-plant')
                            expect(pots).to_have_count(0)
                            room=8 if size['width']>=650 else 4
                            for finished,shown in ((3,3),(room+1,room),(room,room)):
                                page.evaluate('n=>{gardenSeenMaster=n;paintGreenhouse(n)}',finished)
                                expect(pots).to_have_count(shown)
                                self.assertEqual(pots.evaluate_all('all=>new Set(all.map(e=>e.dataset.place)).size'),shown)
                            # A shelf without a pot looked like a bar in the air: each side shows only with a pot on it.
                            wide=room==8
                            shelves=lambda:page.locator('.greenhouse-shelves i').evaluate_all("all=>all.map(e=>getComputedStyle(e).display!=='none')")
                            for finished,layout,seen in ((0,None,[False,False]),(3,None,[False,False]),(3,[-1,0,1,None,None,2,None,None,None],[True,False]),
                                                         (3,[-1,0,1,None,None,None,None,None,2],[False,True]),(8,None,[True,True])):
                                page.evaluate('([n,wide])=>{gardenLayouts=wide?{wide}:{};gardenSeenMaster=n;paintGreenhouse(n)}',[finished,layout])
                                self.assertEqual(shelves(),seen if wide else [False,False],(finished,layout))
                            # Lifting a finished pot shows both empty shelves as places to put it, and a dropped pot keeps its shelf.
                            page.evaluate('()=>{gardenLayouts={};gardenSeenMaster=3;paintGreenhouse(3);window.keptApi=learningApi;learningApi=async()=>({})}')
                            page.locator('#learningGarden').scroll_into_view_if_needed()
                            box=page.locator('.greenhouse-plant[data-place="1"]').bounding_box()
                            page.mouse.move(box['x']+box['width']/2,box['y']+box['height']*.85); page.mouse.down()
                            page.mouse.move(box['x']+box['width']/2,box['y']+box['height']*.85-40,steps=4)
                            self.assertEqual(shelves(),[wide,wide])
                            if wide:
                                left=page.locator('.greenhouse-shelves i').first.bounding_box()
                                page.mouse.move(left['x']+left['width']*.75,left['y']-10,steps=6)
                            page.mouse.up()
                            self.assertEqual(shelves(),[wide,False])
                            page.evaluate('()=>{learningApi=keptApi;gardenLayouts={}}')
                            page.evaluate('n=>{gardenSeenMaster=n;paintGreenhouse(n)}',room)
                            # Finished plants use the shelf's own pots; the growing one wears the design the member chose.
                            self.assertEqual(pots.evaluate_all("all=>all.every(e=>e.querySelector('.garden-pot image').getAttribute('href').includes('greenhouse-pots'))"),True)
                            self.assertIn('greenhouse-pot-designs',page.locator('#gardenArt .garden-pot image').get_attribute('href'))
                            # The sky follows the device clock and the season.
                            self.assertEqual(page.evaluate('''()=>[[11,26,1],[11,26,7,40],[11,26,12],[11,26,17],[11,26,18,30],[5,21,5],[5,21,18],[5,21,19,30],[5,21,21]]
                                .map(([m,d,h,min=0])=>greenhouseSky(new Date(2026,m,d,h,min)))'''),
                                ['night','dawn','day','sunset','night','dawn','day','sunset','night'])
                            # The server and the drawing agree on every species, so the level rule shows the right kind.
                            from studio_garden_care import species_index
                            self.assertEqual(page.evaluate('Array.from({length:30},(_,i)=>StudioGardenArt.variety(gardenOwner,0,[i]).index)'),
                                             [species_index('landing',i) for i in range(30)])
                            # Dragging one pot onto another swaps them; the browser keeps and sends the new places.
                            page.evaluate('''()=>{window.sentLayouts=[];window.realLearningApi=learningApi;
                                learningApi=async(path,data)=>{sentLayouts.push(data.layout);return {}}}''')
                            page.locator('#learningGarden').scroll_into_view_if_needed()
                            first=page.locator('.greenhouse-plant[data-place="1"]'); second=page.locator('.greenhouse-plant[data-place="2"]')
                            name=first.get_attribute('data-plant'); other=second.get_attribute('data-plant')
                            def drag(source,target):
                                a,b=source.bounding_box(),target.bounding_box()
                                page.mouse.move(a['x']+a['width']/2,a['y']+a['height']*.85); page.mouse.down()
                                page.mouse.move(b['x']+b['width']/2,b['y']+b['height']*.85,steps=6); page.mouse.up()
                            drag(first,second)
                            expect(second).to_have_attribute('data-plant',name)
                            expect(first).to_have_attribute('data-plant',other)
                            # The growing pot moves too, and arrow keys do the same as dragging.
                            drag(page.locator('#gardenArt'),first)
                            expect(page.locator('#gardenArt')).to_have_attribute('data-place','1')
                            expect(page.locator('.greenhouse-plant[data-place="0"]')).to_have_attribute('data-plant',other)
                            page.locator('.greenhouse-plant[data-place="0"]').press('ArrowRight')
                            expect(second).to_have_attribute('data-plant',other)
                            page.wait_for_function('sentLayouts.length===3')
                            self.assertEqual(page.evaluate('sentLayouts.at(-1).places.length'),room+1)
                            page.evaluate('()=>{learningApi=realLearningApi;gardenLayouts={};gardenSeenMaster=0;paintGreenhouse(0)}')
                            # A real save survives a reload.
                            page.evaluate('()=>movePot(growingPot,2)')
                            page.wait_for_timeout(300); page.evaluate('()=>gardenLayoutSave'); page.reload()
                            expect(page.locator('#gardenArt')).to_have_attribute('data-place','2')
                            page.evaluate('()=>movePot(growingPot,0)'); page.evaluate('()=>gardenLayoutSave')
                            if os.environ.get('LANDING_SHOTS'):
                                page.wait_for_timeout(1000)
                                page.screenshot(path=os.environ['LANDING_SHOTS']+f"/landing-{size['width']}.png")
                            for path in ('/','/?page=login'):
                                page.goto(origin+path)
                                expect(page.locator('#myLessons')).to_be_visible()
                            page.goto(origin+'/?page=home')
                            expect(page.locator('#homeFeed')).to_be_visible()
                            page.goto(origin+'/?page=booking')
                            expect(page.locator('#student')).to_be_visible()
                            self.assertEqual(page.evaluate("""()=>{const old=student;
                                student={...old,guest_trial:1};const target=studentHomeView();student=old;return target}"""),'student')
                    with browser.new_context() as context:
                        page=context.new_page()
                        login(page,'/?page=login&returnPage=passes')
                        expect(page.locator('#passes')).to_be_visible()
            finally:
                server.shutdown()
                thread.join(timeout=5)
                server.server_close()


class ProfileHistory(unittest.TestCase):
    def test_compact_orders_and_pager_controls(self):
        source=(Path(__file__).resolve().parents[1]/'frontend/js/student-directory.js').read_text()
        js=(Path(__file__).resolve().parents[1]/'frontend/js/booking-and-account.js').read_text()
        orders=js[js.index('function pendingCardOrder('):js.index('function activeCardOrder(')]
        orders+=js[js.index('function orderPasses('):js.index('// Payment splits a combined order')]
        orders+=source[source.index('function renderCompactStudentPurchases('):source.index('function resetStudentDirectory(')]
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page=browser.new_page(viewport={'width':390,'height':844})
            page.set_content('<form><div id="orders"></div><div id="pages"></div></form>')
            page.add_script_tag(content=UI_CONTROLS+orders+"""
              const fmt=String,orderDate=r=>r.id;
              function renderOrders(host,rows,admin){host.textContent=rows[0].id+' '+admin}
              renderCompactStudentPurchases(document.querySelector('#orders'),
                Array.from({length:11},(_,i)=>({id:'row-'+i,created:11-i,status:'paid',amount:i,duration:50,remaining:1,quantity:4})));
            """)
            rows=page.locator('.student-compact-order')
            nav=page.locator('.student-compact-pager')
            expect(rows).to_have_count(5)
            expect(nav.locator('button').first).to_be_disabled()
            nav.locator('button').last.click()
            expect(rows.first).to_contain_text('row-5')
            nav.locator('button').last.click()
            expect(rows).to_have_count(1)
            expect(nav.locator('button').last).to_be_disabled()
            rows.get_by_role('button',name='상세').click()
            expect(rows.locator('.student-compact-order-detail')).to_have_text('row-10 true')
            nav.locator('button').first.click()
            expect(nav.locator('span')).to_have_text('2 / 3')
            page.evaluate("""()=>{
                const host=document.querySelector('#orders');
                host.replaceChildren();
                const old={id:'old',created:1,status:'card_pending',payment_method:'card',quantity:4,duration:50,
                           amount:190000,remaining:0,request_kind:'cancel',request_state:'pending'};
                renderCompactStudentPurchases(host,[{...old,id:'new',created:2,request_kind:null,request_state:null},old]);
            }""")
            expect(rows.locator('.pill')).to_have_text(['취소 요청 접수','카드결제 대기'])
            rows.first.get_by_role('button',name='상세').click()
            expect(rows.first.locator('.student-compact-order-detail')).to_have_text('old true')
            for mode,labels in [('english',['‹ Previous','Next ›']),('journal',['이전','다음']),
                                ('compact',['‹','›']),('count',['‹ 이전','다음 ›'])]:
                page.evaluate("mode=>studioPager(document.querySelector('#pages'),{page:2,total:3},n=>window.target=n,mode)",mode)
                buttons=page.locator('#pages button')
                expect(buttons).to_have_text(labels)
                buttons.last.click()
                self.assertEqual(page.evaluate('window.target'),3)
            expect(page.locator('form button:not([type=button])')).to_have_count(0)

    def test_history_filters_paging_and_account_change(self):
        js = Path(__file__).resolve().parents[1] / 'frontend/js'
        source = (js / 'booking-and-account.js').read_text()
        helpers = [STUDIO_DATES, source[source.index('const bookingPrettyDayFormatter='):source.index('function load(){')],
                   UI_CONTROLS,
                   source[source.index('function profileHistoryRow('):source.index('function available(')]]
        helpers.append(next(line for line in (js / 'boards-and-checkout.js').read_text().splitlines()
                            if line.startswith('function boardMonthKey(')))
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(timezone_id='America/Toronto')
            page.set_content("""
                <div id="profile" data-active-pane="certificates">
                  <div id="profileLessonHistory"></div><div id="profileLessonPager"></div>
                  <select id="bookingHistoryMonth"></select>
                  <select id="bookingHistoryStatus"><option value="all">전체</option>
                    <option value="rescheduled">변경</option></select>
                  <div id="bookingEventList"></div><div id="bookingEventPager"></div>
                </div>""")
            page.add_script_tag(content="""
                const $=s=>document.querySelector(s), local=false, admin=false, currentStudioView='profile';
                let student={id:'a'}, finish;
                const api=path=>new Promise(resolve=>{if(path==='student/history')finish=resolve});
                const booking={date:'2022-10-04',start:'13:00',end:'13:50',status:'paid',duration:50};
                const eventRow={new_date:booking.date,new_start:booking.start,new_end:booking.end,
                    actor:'admin',action:'booked',created:Date.parse('2022-09-30T15:30:00Z')/1000};
            """ + '\n'.join(helpers))
            page.evaluate("""() => setStudentBookingEvents('a', [
                ...Array(5).fill(eventRow),{...eventRow,action:'rescheduled',
                    old_date:'2022-10-01',old_start:'11:00',old_end:'11:50'}])""")
            events = page.locator('#bookingEventList')
            self.assertEqual(events.locator('.profile-history-row').count(), 5)
            page.select_option('#bookingHistoryMonth', '2022-10')
            page.locator('#bookingEventPager button[aria-label="다음 페이지"]').click()
            self.assertEqual(events.locator('.changed').inner_text(), '예약 변경')
            page.select_option('#bookingHistoryStatus', 'rescheduled')
            self.assertIn('11:00–11:50 →', events.inner_text())
            self.assertIn('13:00–13:50', events.inner_text())
            self.assertIn('관리자 · 2022. 10. 1.', events.inner_text())
            page.evaluate("""async () => {
                const stale=loadProfileLessonHistory(), first=finish;
                student={id:'b'};
                const current=loadProfileLessonHistory();
                finish({records:[...Array(6).fill(booking), {...booking,status:'no_show'},
                    {...booking,status:'cancelled'},{...booking,date:'2999-01-01'}]});
                await current;
                first({records:[{...booking,focus:'stale'}]});await stale;
            }""")
            lessons = page.locator('#profileLessonHistory')
            self.assertEqual(lessons.locator('.profile-history-row').count(), 5)
            self.assertNotIn('stale', lessons.inner_text())
            page.locator('#profileLessonPager button[aria-label="다음 페이지"]').click()
            self.assertEqual(lessons.locator('.res-status').all_inner_texts(), ['수업 종료'])
            page.evaluate('clearProfileLessonHistory()')
            self.assertEqual(lessons.inner_text(), '')
            self.assertEqual(page.locator('#profileLessonPager button').count(), 0)


class GuestBooking(unittest.TestCase):
    def test_trial_booking_choice_and_verified_reservations(self):
        """Test both home shells against a real isolated Flask session, without sending texts."""
        from datetime import date, timedelta
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                'BOOKING_DB':str(Path(tmp)/'booking.sqlite3'), 'PUBLIC_DEPLOYMENT':'0',
                'STAGING_MODE':'0','RENDER':'false','REVIEW_MODE':'0',
                'SESSION_SECRET':'synthetic-browser-session-secret-for-trial'}):
            import app as studio
            import studio_settings as settings
            database=str(Path(tmp)/'guest.sqlite3')
            studio.init_schema(database)
            codes=[]
            phone='01000000242'
            from studio_member_phone import trial_phone
            stored_phone=trial_phone(phone)
            with patch.multiple(settings, DB=database, PUBLIC=True, STAGING=False, REVIEW_MODE=False,
                                GUEST_TRIAL_ENABLED=True, GUEST_TRIAL_NO_SMS_ENABLED=False), \
                    patch('studio_sms_delivery.send_solapi_sms',side_effect=lambda number,code:codes.append(code) or True):
                with studio.db() as c:
                    c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,phone_verified)
                                 VALUES(?,?,?,?,?,?,?,?)""",('trialguest_demo','테스트','sample@example.invalid',stored_phone,'unused',1,1,1))
                    c.execute('INSERT INTO trial_guest_phones VALUES(?,?)',(stored_phone,'trialguest_demo'))
                    from time import time
                    history_phone='01000000243'
                    history_stored=trial_phone(history_phone)
                    c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,phone_verified)
                                 VALUES(?,?,?,?,?,?,?,?)""",('trialguest_history','Sample','history@example.invalid',history_stored,'unused',1,1,1))
                    c.execute('INSERT INTO trial_guest_phones VALUES(?,?)',(history_stored,'trialguest_history'))
                    c.execute('INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created) VALUES(?,?,?,?,?,?,?,?)',
                              ('trial-history-order','trialguest_history',50,1,1,24000,'paid',time()))
                server=make_server('127.0.0.1',0,studio.app,threaded=True)
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                origin=f'http://127.0.0.1:{server.server_port}'
                try:
                    with sync_playwright() as p:
                        browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
                        page=browser.new_page(viewport={'width':320,'height':680},has_touch=True,service_workers='block')
                        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                        page.route('**/api/slots?*',lambda r:r.fulfill(json={'slots':['20:00','20:30','21:00']}))
                        tomorrow=(date.today()+timedelta(days=2)).isoformat()
                        page.route('**/api/student/history',lambda r:r.fulfill(json={'records':[dict(
                            id='example',student_id='trialguest_demo',date=tomorrow,start='20:00',end='20:50',
                            duration=50,status='paid',focus='Trial conversation',amount=24000)],'events':[]}))
                        errors=[]
                        page.on('pageerror',lambda e:errors.append(str(e)))
                        page.goto(origin+'/')
                        slots=page.locator('#homeSlots button')
                        slots.last.wait_for()
                        for width,height in [(320,680),(360,640),(390,844),(844,390)]:
                            page.set_viewport_size(dict(width=width,height=height))
                            expect(page.locator('#contactCenterOpen')).to_be_hidden()
                            launcher=page.locator('#supportFloat')
                            self.assertLessEqual(launcher.evaluate('el=>el.getBoundingClientRect().left'),20)
                            self.assertEqual(launcher.evaluate('el=>getComputedStyle(el).position'),'fixed')
                            target=slots.first if width==360 else slots.last
                            target.scroll_into_view_if_needed()
                            box=target.bounding_box()
                            page.wait_for_function('(p)=>!!document.elementFromPoint(p[0],p[1])?.closest("#homeSlots button")',arg=[box['x']+box['width']/2,box['y']+box['height']/2])
                            page.touchscreen.tap(box['x']+box['width']/2,box['y']+box['height']/2)
                            # A tap leads straight to the trial; the visitor returns to pick again.
                            page.locator('#guestTrialEmailField').wait_for()
                            page.goto(origin+'/')
                            slots.last.wait_for()
                        page.set_viewport_size(dict(width=390,height=844))
                        page.locator('#homeSlots button').first.click()
                        page.locator('#guestTrialEmailField').wait_for()
                        self.assertTrue(page.locator('#guestTrialFocusField').is_visible())
                        page.locator('#guestHistoryOpen').click()
                        self.assertIn('lookup=passes',page.url)
                        self.assertIn('충전 내역',page.locator('#guestTrialTitle').inner_text())
                        page.go_back()
                        page.locator('#guestTrialEmailField').wait_for()
                        page.locator('#guestTrialBack').click()
                        page.locator('#headerStudentSignIn').click()
                        page.locator('#authPage').wait_for()
                        self.assertIn('page=login',page.url)
                        page.go_back()
                        page.locator('#guestRecover').click()
                        page.locator('#guestTrialTitle').wait_for()
                        self.assertEqual(page.locator('#guestTrialTitle').inner_text(),'체험 예약 확인')
                        page.goto(origin+'/')
                        page.locator('#guestRecover').click()
                        page.wait_for_url('**/?page=trial&lookup=booking')
                        page.reload()
                        page.locator('#guestTrialTitle').wait_for()
                        self.assertEqual(page.locator('#guestTrialTitle').inner_text(),'체험 예약 확인')
                        for selector in ['#guestTrialEmailField','#guestTrialFocusField','.guest-trial-offer-summary']:
                            self.assertFalse(page.locator(selector).is_visible())
                        form=page.locator('#guestTrialForm')
                        form.locator('[name=name]').fill('테스트')
                        form.locator('[name=phone]').fill(phone)
                        form.locator('[name=consent]').check()
                        page.locator('#guestSmsSend').click()
                        page.locator('#guestSmsStatus').get_by_text('인증번호를 발송했습니다.',exact=False).wait_for()
                        wrong='000000' if codes[-1]!='000000' else '111111'
                        form.locator('[name=code]').fill(wrong)
                        page.locator('#guestSmsVerify').click()
                        page.locator('#guestSmsStatus').get_by_text('인증번호가 올바르지 않습니다.',exact=False).wait_for()
                        self.assertTrue(form.is_visible())
                        form.locator('[name=code]').fill(codes[-1])
                        with page.expect_request('**/api/guest-trial/verify') as verification:
                            page.locator('#guestSmsVerify').click()
                        payload=verification.value.post_data_json
                        self.assertFalse(payload['application'])
                        self.assertNotIn('email',payload)
                        self.assertNotIn('focus',payload)
                        page.locator('#student[data-booking-pane=upcoming] #upcomingRecords [data-booking-id=example]').wait_for()
                        self.assertFalse(page.locator('#checkout').is_visible())
                        self.assertNotIn('lookup=',page.url)
                        expect(page.locator('#contactCenterOpen')).to_be_hidden()
                        expect(page.locator('#supportFloat')).to_be_hidden()
                        self.assertEqual(errors,[])
                        # A new guest session recovers the existing purchase rather than
                        # starting another checkout. This uses the same card as members.
                        history=browser.new_page(viewport={'width':390,'height':844},service_workers='block')
                        history.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                        history.goto(origin+'/?page=trial')
                        link=history.locator('#guestHistoryOpen')
                        expect(link).to_be_visible()
                        for width,height in ((320,680),(390,844),(844,390),(1440,900)):
                            history.set_viewport_size(dict(width=width,height=height))
                            self.assertTrue(link.evaluate('el=>{const r=el.getBoundingClientRect();return r.height>=44&&r.left>=0&&r.right<=innerWidth+1&&el.scrollWidth<=el.clientWidth+1}'))
                        history.set_viewport_size(dict(width=390,height=844))
                        link.click()
                        history.wait_for_url('**/?page=trial&lookup=passes')
                        form=history.locator('#guestTrialForm')
                        form.locator('[name=name]').fill('Sample')
                        form.locator('[name=phone]').fill(history_phone)
                        form.locator('[name=consent]').check()
                        history.locator('#guestSmsSend').click()
                        history.locator('#guestSmsStatus').get_by_text('인증번호를 발송했습니다.',exact=False).wait_for()
                        form.locator('[name=code]').fill(codes[-1])
                        with history.expect_request('**/api/guest-trial/verify') as verified:
                            history.locator('#guestSmsVerify').click()
                        self.assertFalse(verified.value.post_data_json['application'])
                        expect(history.locator('#guestHistorySlot > #passHistoryCard')).to_be_visible()
                        expect(history.locator('#passOrders')).to_contain_text('50분 × 1회')
                        expect(history.locator('#passOrders')).to_contain_text('24,000')
                        expect(history.locator('#checkout')).not_to_be_visible()
                        self.assertEqual(history.locator('#passHistoryCard').count(),1)
                        if os.environ.get('STUDY_SCREENSHOTS'):
                            history.locator('#guestHistorySlot').screenshot(path=str(Path(os.environ['STUDY_SCREENSHOTS'])/'compact-trial-history.png'))
                        browser.close()
                finally:
                    server.shutdown()
                    thread.join()
                    server.server_close()

class TrialPhone(unittest.TestCase):
    def test_only_a_trial_asks_for_the_phone_then_continues_to_the_order(self):
        """A member who joined by email verifies the phone only for a trial pass. No texts are sent."""
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                'BOOKING_DB':str(Path(tmp)/'booking.sqlite3'), 'PUBLIC_DEPLOYMENT':'0',
                'STAGING_MODE':'0','RENDER':'false','REVIEW_MODE':'0',
                'SESSION_SECRET':'synthetic-browser-session-secret-for-purchase',
                'BANKAPI_AUTO_ENABLED':'1','BANKAPI_RELAY_TOKEN':'a'*64}):
            import app as studio
            import studio_settings as settings
            database=str(Path(tmp)/'purchase.sqlite3')
            studio.init_schema(database)
            studio.init_workspace(database)
            codes=[];shots=os.environ.get('STUDY_SCREENSHOTS')
            with patch.multiple(settings, DB=database, PUBLIC=True, STAGING=False, REVIEW_MODE=False,
                                GUEST_TRIAL_ENABLED=True, SIGNUP_PHONE_VERIFICATION_REQUIRED=False,
                                BANK_ENABLED=True,
                                BANK_ACCOUNT={'bank':'Test','account':'000','holder':'Test'}), \
                    patch('studio_checkout_policy.bank_enabled',return_value=True), \
                    patch('studio_sms_delivery.send_solapi_sms',side_effect=lambda number,code:codes.append(code) or True):
                with studio.db() as c:
                    c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,phone_verified,policy_version)
                                 VALUES(?,?,?,?,?,?,?,?,?)""",
                              ('buyer','Sample','buyer@example.invalid','+821000000251','unused',1,1,0,settings.POLICY_VERSION))
                signer=studio.app.test_client()
                with signer.session_transaction() as sess:
                    sess.update(student_id='buyer',student_version=0,review_scope=False)
                cookie=signer.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                server=make_server('127.0.0.1',0,studio.app,threaded=True)
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                origin=f'http://127.0.0.1:{server.server_port}'
                try:
                    with sync_playwright() as p, p.chromium.launch(headless=True,args=['--no-sandbox']) as browser:
                        guest=browser.new_page(viewport={'width':390,'height':844},service_workers='block')
                        guest.goto(origin+'/?page=signup')
                        guest.locator('#signupPhoneInput').wait_for()
                        expect(guest.locator('#signupPhoneSend')).to_be_hidden()
                        expect(guest.locator('#signupPhoneTools')).to_be_hidden()
                        if shots:guest.screenshot(path=str(Path(shots)/'signup-no-sms.png'),full_page=True)
                        context=browser.new_context(viewport={'width':390,'height':844},service_workers='block')
                        context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                        page=context.new_page()
                        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                        errors=[]
                        page.on('pageerror',lambda e:errors.append(str(e)))
                        page.goto(origin+'/?page=passes')
                        # Regular passes go straight to the order page.
                        row=lambda n:page.locator(f'.pass-row[data-duration="{n}"]')
                        add=lambda n:row(n).get_by_role('button',name=f'{n}분 1회 늘리기')
                        expect(page.locator('#buyBundle')).to_be_disabled()
                        row(25).get_by_text('8회권').click()
                        expect(page.locator('#memberPhoneTools')).to_be_hidden()
                        page.locator('#buyBundle').click()
                        expect(page.locator('#orderItem')).to_contain_text('25분 영어회화 8회')
                        expect(page.locator('#orderTotal')).to_have_text('₩192,000')
                        page.locator('#checkoutBack').click()
                        row(25).get_by_text('8회권').click()
                        expect(page.locator('#buyBundle')).to_be_disabled()
                        # Any number from 1 to 12: the bundle price at four and eight, and less for each after four.
                        for total in ('₩50,000','₩100,000','₩150,000','₩190,000','₩238,000','₩286,000','₩334,000','₩370,000','₩418,000'):
                            add(50).click()
                            expect(page.locator('#bundleTotal')).to_have_text(total)
                        expect(add(50)).to_be_focused()
                        expect(page.locator('#bundleValidity')).to_contain_text('14주')
                        for _ in range(3):add(50).click()
                        expect(add(50)).to_be_disabled()
                        for _ in range(11):row(50).get_by_role('button',name='50분 1회 줄이기').click()
                        # Several lengths together are one order with one total.
                        add(25).click();add(25).click();add(100).click()
                        expect(page.locator('#bundleTotal')).to_have_text('₩205,000')
                        for width in (320,390,1280):
                            page.set_viewport_size(dict(width=width,height=844))
                            self.assertTrue(page.evaluate("""()=>{
                                const box=e=>e.getBoundingClientRect(),rows=[...document.querySelectorAll('.pass-row')];
                                return rows.length===4&&rows.every(r=>Math.abs(box(r).left-box(rows[0]).left)<1&&Math.abs(box(r).width-box(rows[0]).width)<1)&&
                                 [...document.querySelectorAll('.pass-row :is(button,output)')].every(b=>box(b).right<=box(b.closest('.pass-row')).right&&b.scrollWidth<=b.clientWidth+1)&&
                                 [...document.querySelectorAll('.pass-row button')].every(b=>box(b).height>=44)&&
                                 document.documentElement.scrollWidth<=innerWidth+1}"""),width)
                            if shots:page.locator('#passes').screenshot(path=str(Path(shots)/f'combined-{width}.png'))
                        if shots:
                            page.set_viewport_size(dict(width=390,height=1600))
                            page.mouse.move(0,0);page.evaluate('scrollTo(0,0)');page.wait_for_timeout(300)
                            page.screenshot(path=str(Path(shots)/'combined-card.png'),clip=dict(x=0,y=0,width=390,height=780))
                        page.set_viewport_size(dict(width=390,height=844))
                        page.locator('#buyBundle').click()
                        expect(page.locator('#orderItem h3')).to_have_text(['25분 영어회화 2회','50분 영어회화 1회','100분 영어회화 1회'])
                        # The number of passes never changes the size of a row, and rows sit evenly apart.
                        self.assertTrue(page.evaluate("""()=>{const r=[...document.querySelectorAll('#orderItem .visual-pass-item')].map(e=>e.getBoundingClientRect());
                            return r.length===3&&r.every(b=>Math.abs(b.height-r[0].height)<1&&b.height<90)&&Math.abs((r[1].top-r[0].bottom)-(r[2].top-r[1].bottom))<1}"""))
                        expect(page.locator('#orderTotal')).to_have_text('₩205,000')
                        page.reload()
                        expect(page.locator('#orderTotal')).to_have_text('₩205,000')
                        if shots:page.screenshot(path=str(Path(shots)/'combined-checkout.png'),full_page=True)
                        with page.expect_response('**/api/passes/purchase') as bought:
                            page.locator('#paymentChoice').select_option('bank')
                            page.locator('#purchaseAccept').check()
                            page.locator('#checkoutPay').click()
                        self.assertEqual((bought.value.status,bought.value.json()['amount']),(200,205000))
                        expect(page.locator('#orderReceived')).to_contain_text('25분 × 2회 + 50분 × 1회 + 100분 × 1회')
                        if shots:page.screenshot(path=str(Path(shots)/'combined-received.png'),full_page=True)
                        with studio.db() as c:
                            self.assertEqual(c.execute('SELECT COUNT(*) FROM pass_orders').fetchone()[0],1)
                            c.execute('DELETE FROM pass_orders')
                        page.goto(origin+'/?page=passes')
                        row('trial').click()
                        expect(page.locator('#memberPhoneTools')).to_be_visible()
                        expect(page.locator('#memberPhone')).to_have_value('01000000251')
                        for width in (320,390,1280):
                            page.set_viewport_size(dict(width=width,height=844))
                            self.assertTrue(page.evaluate("""()=>{
                                const box=document.querySelector('#memberPhoneTools').getBoundingClientRect(),
                                 buy=document.querySelector('#buyBundle').getBoundingClientRect(),
                                 rules=document.querySelector('#passCancellationNotice').getBoundingClientRect();
                                const [send,verify]=['Send','Verify'].map(x=>document.querySelector('#memberPhone'+x).getBoundingClientRect());
                                return Math.abs(send.width-verify.width)<1&&Math.abs(send.height-verify.height)<1&&send.height>=44&&box.top>=buy.bottom&&box.bottom<=rules.top&&box.right<=innerWidth+1&&
                                 document.documentElement.scrollWidth<=innerWidth+1}"""),width)
                            if shots:page.locator('#passes').screenshot(path=str(Path(shots)/f'purchase-phone-{width}.png'))
                        page.set_viewport_size(dict(width=390,height=844))
                        page.locator('#buyBundle').click()
                        expect(page.locator('#memberPhone')).to_be_focused()
                        expect(page.locator('#memberPhoneStatus')).to_contain_text('주문 화면으로 이어집니다')
                        expect(page.locator('#checkout')).to_be_hidden()
                        page.locator('#memberPhoneConsent').check()
                        page.locator('#memberPhoneSend').click()
                        expect(page.locator('#memberPhoneStatus')).to_contain_text('발송했습니다')
                        page.locator('#memberPhoneCode').fill('000000' if codes[-1]!='000000' else '111111')
                        page.locator('#memberPhoneVerify').click()
                        expect(page.locator('#memberPhoneStatus')).to_contain_text('올바르지 않습니다')
                        expect(page.locator('#checkout')).to_be_hidden()
                        page.locator('#memberPhoneCode').fill(codes[-1])
                        page.locator('#memberPhoneVerify').click()
                        expect(page.locator('#checkout')).to_be_visible()
                        expect(page.locator('#orderItem')).to_contain_text('체험')
                        if shots:page.screenshot(path=str(Path(shots)/'purchase-after-phone.png'))
                        self.assertEqual((len(codes),errors),(1,[]))
                finally:
                    server.shutdown()
                    thread.join()
                    server.server_close()

if __name__=='__main__':
    unittest.main()
