"""Teacher week view against the real app, database and page. Synthetic data only."""
from datetime import datetime
import json
import os
import sqlite3
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


class BrowserTimeBlocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234'})
        env.start()
        cls.addClassCleanup(env.stop)
        import app
        cls.studio = app
        app.app.config.update(TESTING=True)

    def serve(self, client):
        def handle(route):
            req, url = route.request, urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            reply = client.open(url.path + ('?' + url.query if url.query else ''), method=req.method,
                                data=req.post_data_buffer, headers={
                                    k: v for k, v in req.headers.items() if k in ('content-type', 'x-booking-request','x-studio-scope','x-studio-owner','x-studio-attachments')})
            route.fulfill(status=reply.status_code, body=reply.data, content_type=reply.content_type)
        return handle

    def setUp(self):
        with self.studio.db() as c:
            c.execute("DELETE FROM bookings WHERE status<>'blocked'")

    def alias(self,c,ident):
        c.execute("INSERT OR IGNORE INTO students(id,name,email,phone,password_hash,created) VALUES(?,?,?,'','x',1)",
                  (ident, 'Registered '+ident, ident+'@example.invalid'))
        c.execute("UPDATE students SET nickname=? WHERE id=?",('nick_'+ident,ident))

    def test_shared_weekly_lessons_and_local_times(self):
        import studio_checkout_policy
        s = self.studio
        fixed = datetime(2027,1,5,12,0,tzinfo=s.KST)
        with s.db() as c:
            self.alias(c,'weekly')
            c.execute("UPDATE students SET verified=1,policy_version=? WHERE id='weekly'",(s.POLICY_VERSION,))
            status='paid' if studio_checkout_policy.real_pass_mode() else 'demo'
            c.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created)
                         VALUES('weekly50','weekly',50,4,4,0,?,1)""",(status,))
        client,member=s.app.test_client(),s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher']=True
        with member.session_transaction() as sess:
            sess.update(student_id='weekly',student_version=0)
        with patch('studio_request_context.now',return_value=fixed),sync_playwright() as pw,pw.chromium.launch() as browser:
            teacher=browser.new_page(viewport=dict(width=1460,height=920),timezone_id='Asia/Seoul',service_workers='block')
            teacher.clock.set_fixed_time(fixed)
            teacher.route('**/*',self.serve(client))
            teacher.goto('https://studio.test/?page=teacher')
            teacher.locator('#weekGrid [data-key="2027-01-05 15:00"]').click()
            form=teacher.locator('#weekBar .week-book')
            for field,value in [('owner','weekly'),('repeat_count','2')]:
                control=form.locator('[name='+field+']')
                expect(control).to_be_enabled()
                control.evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('change'))}",value)
                expect(control).to_have_value(value)
            mode=form.get_by_label('수업 방식',exact=True)
            mode.evaluate("(e)=>{e.value='online';e.dispatchEvent(new Event('change'))}")
            if os.environ.get('CALENDAR_SHOTS'):
                teacher.screenshot(path=os.environ['CALENDAR_SHOTS']+'/repeat.png')
            teacher.on('dialog',lambda dialog:dialog.accept())
            form.get_by_role('button',name='수업 추가',exact=True).click()
            expect(teacher.locator('#weekBar')).to_contain_text('매주 2회')
            rows=member.get('/api/student/history').json['records']
            self.assertEqual(sorted(r['date'] for r in rows),['2027-01-05','2027-01-12'])
            with s.db() as c:
                self.assertEqual(c.execute("SELECT remaining FROM pass_orders WHERE id='weekly50'").fetchone()[0],2)
                c.execute("UPDATE bookings SET meeting_url='https://meet.google.com/abc-defg-hij' WHERE student_id='weekly'")
            page=browser.new_page(viewport=dict(width=1460,height=920),timezone_id='America/New_York',service_workers='block')
            page.clock.set_fixed_time(fixed)
            page.route('**/*',self.serve(member))
            page.goto('https://studio.test/?page=myLessons')
            expect(page.locator('#neighborsNav')).to_be_visible()
            expect(page.locator('.journey-next-feature')).to_contain_text('현지')
            page.wait_for_selector('body:not([data-studio-starting])')
            expect(page.locator('#progressNext a')).to_have_attribute('href','https://meet.google.com/abc-defg-hij')
            expect(page.locator('.journey-next-feature')).to_be_visible()
            for width in (1460,390):
                page.set_viewport_size(dict(width=width,height=900))
                page.evaluate("()=>document.fonts.ready.then(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))")
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'),0)
                if os.environ.get('CALENDAR_SHOTS'):
                    page.locator('.journey-next-feature').wait_for(state='visible')
                    page.wait_for_function("!document.elementFromPoint(innerWidth/2,innerHeight/2)?.closest('[aria-busy=true]')")
                    page.screenshot(animations='disabled',path=os.environ['CALENDAR_SHOTS']+f'/student-weekly-{width}.png')

    def test_calendar_opens_material_for_selected_lesson(self):
        s = self.studio
        with s.db() as c:
            self.alias(c, 'pupil')
            c.execute('''INSERT INTO bookings(id,date,start,end,duration,name,status,student_id,lesson_location)
                       VALUES('target','2027-01-07','14:00','14:50',50,'Registered pupil','paid','pupil','yeongdeungpo')''')
        client = s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        fixed = datetime(2027,1,7,12,0,tzinfo=s.KST)
        with patch('studio_request_context.now',return_value=fixed), sync_playwright() as pw, pw.chromium.launch() as browser:
            for width in (1460,390):
                page=browser.new_page(viewport=dict(width=width,height=900),service_workers='block')
                page.set_default_navigation_timeout(45000)
                page.clock.set_fixed_time(fixed)
                page.route('**/*',self.serve(client))
                page.goto('https://studio.test/?page=teacher')
                chip=page.locator('#weekGrid [data-lesson=target]')
                expect(chip).to_contain_text('nick_pupil')
                logo = page.locator('#homeNav .studio-compact-wordmark').bounding_box()
                self.assertAlmostEqual(logo['x'], 12, delta=.1)
                self.assertAlmostEqual(logo['width'], 130 if width > 960 else width * .22, delta=.1)
                self.assertNotIn('Registered pupil',chip.get_attribute('aria-label'))
                chip.click()
                bar=page.locator('#weekBar')
                expect(bar).not_to_contain_text('Registered pupil')
                expect(bar.get_by_role('button',name='학생 정보')).to_be_visible()
                page.evaluate("document.getElementById('weekBar').getAnimations().forEach(a=>a.finish())")
                if os.environ.get('CALENDAR_SHOTS'):
                    page.screenshot(path=os.environ['CALENDAR_SHOTS']+f'/calendar-{width}.png')
                bar.get_by_role('button',name='수업 자료',exact=True).click()
                form=page.locator('#materialNoteForm')
                expect(form).to_be_visible()
                expect(form.locator('[name=lesson_id]')).to_have_value('target')
                expect(page.locator('#adminMaterialsHeading')).to_contain_text('nick_pupil')
                expect(page.locator('#materialSave')).to_have_text('Send')
                page.close()

    def test_week_view_opens_closes_undoes_and_keeps_lessons(self):
        s, day = self.studio, '2027-01-05'
        with s.db() as c:
            self.alias(c,'casey')
            c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id,lesson_location)
                         VALUES('lesson',?,'14:00','14:50',50,'Casey Sample','paid','casey','yeongdeungpo')""", (day,))
        client = s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        visitor = s.app.test_client()

        def slots(date=day):
            return visitor.get(f'/api/slots?date={date}&duration=50').json['slots']

        errors = []
        serve = self.serve(client)

        fixed = datetime(2026, 12, 25, 12, 0, tzinfo=s.KST)
        preview = os.environ.get('TIME_BLOCK_PREVIEW')
        with patch('studio_request_context.now', return_value=fixed), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(viewport={'width': 1460, 'height': 1000}, service_workers='block')
            page.clock.set_fixed_time(fixed)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('dialog', lambda d: d.accept())
            page.route('**/*', serve)
            page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
            grid, bar = page.locator('#weekGrid'), page.locator('#weekBar')

            def cell(date, time):
                return grid.locator(f'[data-key="{date} {time}"]')

            def press(name):
                bar.get_by_role('button', name=name, exact=True).click()

            def capture(name):
                if preview:
                    page.locator('#weekCard').screenshot(path=f'{preview}/week-{name}.png')

            expect(grid.locator('.week-day')).to_have_count(7)
            page.get_by_role('button', name='Month', exact=True).click()
            page.locator('#weekNext').click()
            page.locator('.admin-cal-event.blocked').click()
            # A day in the month opens in Day. Week shows Monday to Sunday around it.
            expect(grid.locator('.week-day')).to_have_count(1)
            page.get_by_role('button', name='Week', exact=True).click()
            self.assertEqual(grid.locator('.week-day').evaluate_all('els=>els.map(e=>e.dataset.date)'),
                             [f'2027-01-{n:02}' for n in range(4, 11)])
            expect(cell(day, '19:00')).to_have_class('week-cell closed')
            # The lesson is one block as long as the lesson, and open time is blank.
            block, slot = cell(day, '14:00').bounding_box(), cell(day, '12:00').bounding_box()
            expect(cell(day, '14:30')).to_have_count(0)
            self.assertAlmostEqual(block['height'], slot['height'] * 50 / 30, delta=1.5)
            self.assertAlmostEqual(block['y'], slot['y'] + slot['height'] * 4, delta=1.5)
            expect(cell(day, '12:00')).to_have_text('')
            expect(grid.locator('.week-hours span').first).to_have_text('11:00')
            expect(cell(day, '12:00')).to_have_class('week-cell open')
            expect(cell(day, '14:00')).to_contain_text('nick_casey')
            # One tap on a block selects all of it, with the reason shown only then.
            cell(day, '20:00').click()
            expect(grid.locator('.picked')).to_have_count(6)
            expect(bar).to_contain_text('고정 일정')
            for view, name, width, height in [(v, *size) for v in ('Day', 'Week') for size in (
                    ('desktop', 1460, 1000), ('phone', 320, 800), ('phone-390', 390, 844), ('landscape', 844, 390))]:
                page.set_viewport_size(dict(width=width, height=height))
                page.get_by_role('button', name=view, exact=True).click()
                cell(day, '20:00').click()
                name = view.lower() + '-' + name
                # A lesson block may clip its text; its label and the panel carry all of it.
                boxes = page.locator('#weekCard button:visible').evaluate_all(
                    'els=>els.map(e=>[e.getBoundingClientRect().height,e.matches(".week-lesson")?0:e.scrollWidth-e.clientWidth,e.textContent])')
                phone = width <= 760
                self.assertTrue(all(over <= 0 for h, over, text in boxes), (name, boxes))
                # The times of a week share one screen. Everything around them, and Day, keeps its full target.
                boxes = page.locator('#weekCard button:visible' + (':not(.week-cell,.week-lesson)' if view == 'Week' else '')).evaluate_all(
                    'els=>els.map(e=>[e.getBoundingClientRect().height,e.textContent])')
                self.assertTrue(all(h >= (44 if phone and '더 ' not in text else 28) for h, text in boxes), (name, boxes))
                self.assertLessEqual(page.locator('#weekCard').evaluate('e=>e.scrollWidth-e.clientWidth'), 0)
                expect(grid.locator('.week-day:visible')).to_have_count(1 if view == 'Day' else 7)
                # Scrolled into the times, the date stays visible right below the site menu.
                page.evaluate("window.scrollTo({top:scrollY+document.querySelector('#weekGrid').getBoundingClientRect().top+200,behavior:'instant'})")
                gap = page.evaluate('''phone=>document.querySelector(phone?'#weekStrip':'.week-head').getBoundingClientRect().top
                    -Math.max(0,document.querySelector('body>header').getBoundingClientRect().bottom)''', view == 'Day')
                self.assertTrue(-1 <= gap <= 12, (name, gap))
                capture(name)
            page.set_viewport_size(dict(width=1460, height=1000))
            page.get_by_role('button', name='Week', exact=True).click()
            cell(day, '20:00').click()
            press('이 날만 열기')
            expect(cell(day, '20:00')).to_have_class('week-cell open')
            self.assertLessEqual({'19:00', '20:00', '21:00'}, set(slots()))
            capture('opened')
            press('되돌리기')
            expect(cell(day, '20:00')).to_have_class('week-cell closed')
            self.assertNotIn('20:00', slots())

            # A time outside the regular hours, every week.
            page.locator('#weekEarlier').click()
            cell(day, '10:00').click()
            cell(day, '10:30').click()
            expect(bar).to_contain_text('10:00–11:00')
            expect(bar).to_contain_text('운영 시간 외')
            press('매주 열기')
            expect(cell(day, '10:30')).to_have_class('week-cell open')
            expect(bar).to_contain_text('따로 정한 1일은 그대로예요')
            self.assertIn('10:00', slots('2027-01-19'))

            # Drag over two days with a mouse. The drag itself must not also count as a tap.
            page.mouse.move(*cell('2027-01-06', '16:00').evaluate('e=>{e.scrollIntoView({block:"center"});const r=e.getBoundingClientRect();return [r.x+9,r.y+9]}'))
            page.mouse.down()
            end = cell('2027-01-07', '17:00').bounding_box()
            page.mouse.move(end['x']+9, end['y']+9, steps=6)
            page.mouse.up()
            expect(grid.locator('.picked')).to_have_count(6)
            bar.get_by_label('사유').fill('Dentist')
            press('선택한 날만 닫기')
            expect(cell('2027-01-07', '16:30')).to_have_attribute('aria-label', '1월 7일 (목) 16:30 닫힘 · 직접 닫음 · Dentist')
            self.assertNotIn('16:00', slots('2027-01-06'))

            # Closing regular hours keeps the lesson and lists it.
            cell(day, '14:00').click()
            expect(bar).to_contain_text('nick_casey')
            expect(bar.get_by_role('button', name='직접 변경')).to_be_visible()
            capture('lesson')
            # The panel stands beside the calendar. Cancelling is apart from the other actions.
            self.assertEqual(bar.locator('.week-actions button').all_text_contents(), ['Lesson notes', '수업 자료', '학생 정보', '메시지', '변경 요청', '직접 변경'])
            expect(bar.locator('.week-cancel button')).to_have_text('예약 취소')
            self.assertGreaterEqual(bar.bounding_box()['x'], grid.bounding_box()['x'] + grid.bounding_box()['width'])
            page.locator('#weekNext').click()
            cell('2027-01-12', '14:00').click()
            press('매주 닫기')
            expect(bar).to_contain_text('그대로 둔 수업 1건')
            bar.locator('.week-kept button').click()
            expect(bar).to_contain_text('nick_casey')
            self.assertNotIn('14:00', slots('2027-01-19'))

            # 방배 is paused, so a day cannot be limited to it and no form offers it.
            expect(grid.locator(f'[data-date="{day}"] select option[value="bangbae"]')).to_have_count(0)
            choices = page.evaluate('''()=>{
                const form=$('#manualForm'),open=()=>[...form.elements.lesson_mode.options].filter(o=>!o.disabled).map(o=>o.value);
                studioSchedule.days['2027-02-10']={ranges:null,location:null};studioSchedule.days['2027-02-11']={ranges:null,location:'bangbae'};
                showModeLocation(form,'2027-02-10');const free=open();
                showModeLocation(form,'2027-02-10','bangbae');const kept=open();
                showModeLocation(form,'2027-02-11');
                return {free,kept,only:open(),value:form.elements.lesson_mode.value};}''')
            self.assertEqual(choices, dict(free=['in_person','online'], kept=['in_person','bangbae','online'], only=['online'], value='online'))
            grid.locator(f'[data-date="{day}"] select').evaluate(
                "e=>{e.value='yeongdeungpo';e.dispatchEvent(new Event('change'))}")
            expect(bar).to_contain_text('장소를 바꿨어요')
            expect(grid.locator(f'[data-date="{day}"] select')).to_have_value('yeongdeungpo')
            self.assertEqual(errors, [])


    def test_attendance_is_marked_together_from_the_calendar(self):
        s = self.studio
        lessons = (('gone1', '2026-12-28', '10:00', 'ana', 'Ana Sample', 'paid'), ('gone2', '2026-12-29', '09:00', 'ben', 'Ben Sample', 'paid'),
                   ('first', '2026-12-24', '10:00', 'ben', 'Ben Sample', 'paid'),
                   ('came', '2026-12-28', '15:00', 'cho', 'Cho Sample', 'paid'), ('later', '2026-12-29', '20:00', 'ana', 'Ana Sample', 'paid'))
        with s.db() as c:
            for member in ('ana','ben','cho'):self.alias(c,member)
            for ident, day, start, owner, name, status in lessons:
                c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id,lesson_location)
                             VALUES(?,?,?,?,50,?,?,?,'yeongdeungpo')""", (ident, day, start, start[:2]+':50', name, status, owner))
        client = s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        errors, asked = [], []
        fixed = datetime(2026, 12, 29, 13, 0, tzinfo=s.KST)
        preview = os.environ.get('TIME_BLOCK_PREVIEW')
        with patch('studio_request_context.now', return_value=fixed), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(viewport={'width': 1460, 'height': 1000}, service_workers='block')
            page.clock.set_fixed_time(fixed)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('dialog', lambda d: (asked.append(d.message), d.accept()))
            page.route('**/*', self.serve(client))
            page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
            grid, bar = page.locator('#weekGrid'), page.locator('#weekBar')

            def cell(date, time):
                return grid.locator(f'[data-key="{date} {time}"]')

            # A lesson that has not ended keeps its own actions.
            cell('2026-12-29', '20:00').click()
            expect(bar.get_by_role('button', name='예약 취소', exact=True)).to_be_visible()
            expect(bar).not_to_contain_text('Present')
            # Yesterday is in the same week. The calendar goes back to the week of the first lesson.
            page.locator('#weekPrev').click()
            expect(page.locator('#weekPrev')).to_be_disabled()
            self.assertEqual(grid.locator('.week-day').first.get_attribute('data-date'), '2026-12-21')
            cell('2026-12-24', '10:00').click()
            expect(bar.get_by_role('button', name='Absent', exact=True)).to_be_visible()
            page.locator('#weekToday').click()
            cell('2026-12-29', '09:00').click()
            expect(bar.get_by_role('button', name='Absent', exact=True)).to_be_visible()
            cell('2026-12-29', '09:00').click()
            cell('2026-12-28', '10:00').click()
            cell('2026-12-28', '15:00').click()
            expect(bar.get_by_role('button', name='Absent', exact=True)).to_be_visible()
            for name, width, height in (('desktop', 1460, 1000), ('phone', 320, 800), ('phone-390', 390, 844), ('landscape', 844, 390)):
                page.set_viewport_size(dict(width=width, height=height))
                boxes = bar.locator('button').evaluate_all('els=>els.map(e=>{const r=e.getBoundingClientRect(),b=e.closest(".week-bar").getBoundingClientRect();return [r.height,r.left>=b.left&&r.right<=b.right+1]})')
                self.assertTrue(all(h >= 44 and inside for h, inside in boxes), (name, boxes))
                self.assertLessEqual(page.locator('#weekCard').evaluate('e=>e.scrollWidth-e.clientWidth'), 0)
                if preview:
                    cell('2026-12-28', '10:00').evaluate("e=>e.scrollIntoView({block:'center'})")
                    page.screenshot(path=f'{preview}/absence-{name}.png')
            page.set_viewport_size(dict(width=1460, height=1000))
            # One press for both, no popup. The time stays on the calendar with its mark.
            bar.get_by_role('button', name='Absent', exact=True).click()
            expect(bar).to_contain_text('nick_ana, nick_cho · Absent')
            self.assertEqual(asked, [])
            expect(cell('2026-12-28', '10:00')).to_have_class('week-lesson absent')
            expect(cell('2026-12-28', '10:00')).to_contain_text('Absent')
            page.get_by_role('button', name='Month', exact=True).click()
            expect(page.locator('.admin-cal-event.absent')).to_have_count(2)
            if preview:
                page.locator('#weekCard').screenshot(path=f'{preview}/absence-month.png')
            # A lesson in the month opens the same panel, where the mark can be changed.
            page.locator('.admin-cal-event.absent').first.click()
            expect(page.locator('#weekTitle')).to_have_text('2026년 12월')
            expect(bar).to_contain_text('12월 28일 (월)')
            expect(bar.locator('[aria-pressed=true]')).to_have_text('Absent')
            page.get_by_role('button', name='Week', exact=True).click()

            def reviewable(owner, ident):
                with s.db() as c:
                    return s.review_rewards.review_completed_booking(c, owner, ident) is not None

            self.assertFalse(reviewable('ana', 'gone1'))
            self.assertTrue(reviewable('ben', 'gone2'))  # Not marked.
            # A mark is changed by choosing the lesson again.
            for name, state, review in (('No show', 'absent', False), ('Present', 'booked', True), ('No show', 'absent', False), ('Present', 'booked', True)):
                cell('2026-12-28', '10:00').click()
                expect(bar.locator('[aria-pressed=true]')).to_have_count(1)
                bar.get_by_role('button', name=name, exact=True).click()
                expect(cell('2026-12-28', '10:00')).to_have_class('week-lesson '+state)
                expect(cell('2026-12-28', '10:00')).to_contain_text(name)
                self.assertEqual(reviewable('ana', 'gone1'), review)
            self.assertTrue(all(grid.locator('.week-name').evaluate_all('els=>els.map(e=>e.scrollWidth<=e.clientWidth)')))
            if preview:
                page.screenshot(path=f'{preview}/absence-done.png')
            with s.db() as c:
                self.assertEqual([r[0] for r in c.execute("SELECT action FROM booking_events WHERE booking_id='gone1' ORDER BY id")],
                                 ['booked', 'absent', 'no_show', 'present', 'no_show', 'present'])
            sent = {'X-Booking-Request': '1'}

            def mark(ident, value, who=client):
                return who.post('/api/admin/no-show', json={'id': ident, 'mark': value}, headers=sent).status_code

            self.assertEqual([mark('later', 'present'), mark('missing', 'absent'), mark('gone1', 'other')], [409, 409, 400])
            self.assertIn(mark('came', 'present', s.app.test_client()), (401, 403))
            # Present goes back to what the lesson's pass says. The pass is never charged or returned.
            with s.db() as c:
                for status in ('paid', 'demo'):
                    c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created) VALUES(?,'ana',50,4,3,0,?,0)", ('order_'+status, status))
                    c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id,pass_order)
                                 VALUES(?,'2026-12-27','10:00','10:50',50,'Ana Sample','no_show','ana',?)""", ('of_'+status, 'order_'+status))
            for status in ('paid', 'demo'):
                self.assertEqual(mark('of_'+status, 'present'), 200)
                with s.db() as c:
                    self.assertEqual(c.execute('SELECT status FROM bookings WHERE id=?', ('of_'+status,)).fetchone()[0], status)
                    self.assertEqual(c.execute('SELECT remaining FROM pass_orders WHERE id=?', ('order_'+status,)).fetchone()[0], 3)
            self.assertEqual(errors, [])

    def test_lesson_is_added_from_the_calendar(self):
        import studio_checkout_policy
        s, day = self.studio, '2026-12-29'
        fixed = datetime(2026, 12, 25, 12, 0, tzinfo=s.KST)
        with s.db() as c:
            self.alias(c,'casey')
            status = 'paid' if studio_checkout_policy.real_pass_mode() else 'demo'
            for ident, name in (('dana', 'Dana Sample'), ('evan', 'Evan Sample'), ('fran', 'Fran Sample')):
                c.execute("INSERT INTO students(id,name,email,phone,password_hash,created) VALUES(?,?,?,'','x',1)",
                          (ident, name, ident + '@example.test'))
                self.alias(c,ident)
            for ident, owner, duration, expiry in (
                    ('dana50', 'dana', 50, '2027-03-01'), ('dana100', 'dana', 100, '2027-03-01'),
                    ('fran50', 'fran', 50, '2026-12-27')):
                c.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at)
                             VALUES(?,?,?,4,4,0,?,1,?)""",
                          (ident, owner, duration, status, datetime.fromisoformat(expiry + 'T00:00+09:00').timestamp()))
        client = s.app.test_client()
        errors, preview = [], os.environ.get('TIME_BLOCK_PREVIEW')

        def booked(owner):
            with s.db() as c:
                return [tuple(r) for r in c.execute("""SELECT date,start,end,duration,pass_order,lesson_mode,lesson_location
                    FROM bookings WHERE student_id=? AND status IN ('paid','demo') ORDER BY date,start""", (owner,))]

        with patch('studio_request_context.now', return_value=fixed), patch('time.time', return_value=fixed.timestamp()), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            with client.session_transaction() as sess:
                sess['teacher'] = True
            page = browser.new_page(viewport={'width': 1460, 'height': 1000}, service_workers='block')
            page.clock.set_fixed_time(fixed)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', self.serve(client))
            page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
            grid, bar = page.locator('#weekGrid'), page.locator('#weekBar')
            who, length, place = (bar.get_by_label(x, exact=True) for x in ('학생', '수업 시간', '수업 방식'))
            add = bar.get_by_role('button', name='수업 추가', exact=True)

            def cell(date, time):
                return grid.locator(f'[data-key="{date} {time}"]')

            def choose(select, value):
                expect(select).to_be_enabled()  # The roster loads after the first tap.
                select.evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('change'))}", value)

            expect(grid.locator('.week-day')).to_have_count(7)
            # The month calendar leads to the same week, where the student is chosen in place.
            page.get_by_role('button', name='Month', exact=True).click()
            page.locator('.admin-cal-day', has=page.locator('.admin-day-area', has_text='29')).get_by_role(
                'button', name='+', exact=True).click()
            expect(page.locator('#weekTitle')).to_have_text('12월 29일 (화)')
            page.get_by_role('button', name='Week', exact=True).click()
            cell(day, '14:00').click()
            expect(who).to_be_enabled()
            expect(length).to_be_hidden()
            expect(add).to_be_disabled()
            choose(who, 'dana')
            self.assertEqual(length.locator('option').all_text_contents(),
                             ['50분 · 4회 · 14:50까지', '100분 · 4회 · 15:40까지'])
            expect(length).to_have_value('50')
            # Marking a longer time keeps the student and suggests the longer lesson.
            for time in ('14:30', '15:00', '15:30'):
                cell(day, time).click()
            expect(who).to_have_value('dana')
            expect(length).to_have_value('100')
            choose(length, '50')
            choose(place, 'online')
            for name, width, height in (('desktop', 1460, 1000), ('phone', 320, 800), ('phone-390', 390, 844), ('landscape', 844, 390)):
                page.set_viewport_size(dict(width=width, height=height))
                boxes = bar.locator('.week-book :is(select,button):visible').evaluate_all(
                    'els=>els.map(e=>{const r=e.getBoundingClientRect(),b=e.closest(".week-bar").getBoundingClientRect();'
                    'return [r.height,r.left>=b.left&&r.right<=b.right+1]})')
                self.assertEqual(len(boxes), 5)
                # Fractional layout coordinates can report a 44px control as 43.99997px.
                self.assertTrue(all(round(h, 3) >= 44 and inside for h, inside in boxes), (name, boxes))
                self.assertLessEqual(page.locator('#weekCard').evaluate('e=>e.scrollWidth-e.clientWidth'), 0)
                if preview:
                    cell(day, '14:00').evaluate("e=>e.scrollIntoView({block:'center'})")
                    page.screenshot(path=f'{preview}/add-{name}.png')
            page.set_viewport_size(dict(width=1460, height=1000))
            add.click()
            expect(bar).to_contain_text('nick_dana · 12월 29일 (화) 14:00–14:50 수업을 추가했어요')
            expect(cell(day, '14:00')).to_contain_text('nick_dana')
            if preview:
                page.screenshot(path=f'{preview}/add-done.png')
            self.assertEqual(booked('dana'), [(day, '14:00', '14:50', 50, 'dana50', 'online', 'online')])
            with s.db() as c:
                self.assertEqual(c.execute("SELECT remaining FROM pass_orders WHERE id='dana50'").fetchone()[0], 3)

            # A 100-minute lesson is not offered when the next lesson is too close.
            cell(day, '13:00').click()
            expect(who).to_have_value('')
            choose(who, 'dana')
            self.assertEqual(length.locator('option').evaluate_all('els=>els.map(e=>[e.value,e.disabled])'),
                             [['50', False], ['100', True]])
            # The half a late cancellation returned pays for one 25-minute lesson.
            with s.db() as c: c.execute("UPDATE pass_orders SET remaining=2.5 WHERE id='dana50'")
            page.evaluate("weekView.people=null;clearWeekSelection()")
            cell(day, '13:00').click()
            choose(who, 'dana')
            self.assertEqual(length.locator('option').first.text_content(), '25분 · 50분권 0.5회 · 13:25까지')
            with s.db() as c: c.execute("UPDATE pass_orders SET remaining=3 WHERE id='dana50'")
            # A pass that ends before the lesson cannot pay for it.
            choose(who, 'fran')
            expect(bar.get_by_role('alert')).to_have_text('이 시간에 쓸 수 있는 수강권이 없어요')
            expect(add).to_be_disabled()
            # No pass at all: the lesson is added without one, as on the Students page.
            choose(who, 'evan')
            expect(length.locator('option:checked')).to_contain_text('수강권 없이')
            add.click()
            expect(cell(day, '13:00')).to_contain_text('nick_evan')
            self.assertEqual(booked('evan'), [(day, '13:00', '13:50', 50, None, 'in_person', 'yeongdeungpo')])

            # The toolbar adds a lesson without looking for a free time first, in every view.
            page.get_by_role('button', name='Month', exact=True).click()
            page.locator('#weekAdd').click()
            when, begin = bar.get_by_label('날짜', exact=True), bar.get_by_label('시작 시간', exact=True)
            choose(when, '2027-01-08')
            expect(begin).to_have_value('14:00')
            choose(begin, '16:00')
            choose(who, 'evan')
            expect(begin).to_have_value('16:00')
            choose(length, '50')
            if preview:
                page.screenshot(path=f'{preview}/add-toolbar.png')
            add.click()
            expect(bar).to_contain_text('1월 8일 (금) 16:00–16:50 수업을 추가했어요')
            expect(page.locator('#weekTitle')).to_have_text('2027년 1월')
            self.assertEqual(booked('evan')[1][:3], ('2027-01-08', '16:00', '16:50'))
            page.locator('#weekToday').click()
            page.get_by_role('button', name='Week', exact=True).click()
            page.locator('#weekNext').click()

            # Someone else took the time meanwhile: explain, reload and add nothing.
            cell('2026-12-30', '15:00').click()
            choose(who, 'dana')
            with s.db() as c:
                c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id)
                             VALUES('taken','2026-12-30','15:00','15:50',50,'Casey Sample',?,'casey')""", (status,))
            add.click()
            expect(bar.get_by_role('alert')).to_contain_text('Time unavailable.')
            expect(cell('2026-12-30', '15:00')).to_contain_text('nick_casey')
            self.assertEqual(len(booked('dana')), 1)
            # Separate times can still be closed together, without a lesson form.
            cell('2026-12-30', '13:00').click()
            cell('2026-12-31', '13:00').click()
            expect(bar.locator('.week-book')).to_have_count(0)
            expect(bar.get_by_role('button', name='선택한 날만 닫기')).to_be_visible()
            self.assertEqual(errors, [])

    def test_toolbar_can_close_time_without_choosing_a_student(self):
        s, day = self.studio, '2027-01-08'
        fixed = datetime(2026, 12, 25, 12, 0, tzinfo=s.KST)
        with s.db() as c:
            c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id)
                         VALUES('keep-quick-close',?,'17:00','17:50',50,'Keep Sample','paid','sample')""", (day,))
        client, visitor = s.app.test_client(), s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True

        def slots(date):
            return visitor.get(f'/api/slots?date={date}&duration=25').json['slots']

        with patch('studio_request_context.now', return_value=fixed), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(viewport={'width': 390, 'height': 844}, service_workers='block')
            page.clock.set_fixed_time(fixed)
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', self.serve(client))
            page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
            bar = page.locator('#weekBar')

            def prepare():
                page.locator('#weekAdd').click()
                bar.get_by_label('날짜', exact=True).select_option(day)
                bar.get_by_label('시작 시간', exact=True).select_option('16:00')
                bar.get_by_label('닫는 시간 종료').select_option('1080')
                expect(bar.get_by_label('학생', exact=True)).to_have_value('')
                expect(bar.get_by_role('button', name='수업 추가', exact=True)).to_be_disabled()
                expect(bar.get_by_role('button', name='이 날만 닫기')).to_be_enabled()
                expect(bar.get_by_role('button', name='매주 닫기')).to_be_enabled()

            prepare()
            bar.get_by_label('사유').fill('Quick closure')
            for width, height in ((320, 800), (390, 844), (844, 390), (1460, 1000)):
                page.set_viewport_size(dict(width=width, height=height))
                controls = bar.locator('.week-time-form :is(select,input,button)').evaluate_all(
                    'els=>els.map(e=>{const r=e.getBoundingClientRect(),b=e.closest(".week-bar").getBoundingClientRect();'
                    'return [r.height,r.left>=b.left&&r.right<=b.right+1]})')
                self.assertEqual(len(controls), 4)
                self.assertTrue(all(h >= 44 and inside for h, inside in controls), (width, controls))
            page.set_viewport_size(dict(width=390, height=844))
            if os.environ.get('TIME_BLOCK_PREVIEW'):
                page.screenshot(path=os.path.join(os.environ['TIME_BLOCK_PREVIEW'], 'quick-close-phone.png'))
            self.assertIn('16:00', slots(day))
            bar.get_by_role('button', name='이 날만 닫기').click()
            expect(bar).to_contain_text('닫았어요')
            expect(bar).to_contain_text('그대로 둔 수업 1건')
            self.assertNotIn('16:00', slots(day))
            self.assertIn('16:00', slots('2027-01-15'))
            with s.db() as c:
                self.assertEqual(c.execute("SELECT status FROM bookings WHERE id='keep-quick-close'").fetchone()[0], 'paid')
                self.assertTrue(c.execute("SELECT 1 FROM bookings WHERE date=? AND status='blocked' AND reason='Quick closure'", (day,)).fetchone())
            bar.get_by_role('button', name='되돌리기').click()
            expect(bar).to_contain_text('되돌렸어요')
            self.assertIn('16:00', slots(day))

            prepare()
            bar.get_by_role('button', name='매주 닫기').click()
            expect(bar).to_contain_text('매주 닫았어요')
            self.assertNotIn('16:00', slots('2027-01-15'))
            bar.get_by_role('button', name='되돌리기').click()
            expect(bar).to_contain_text('되돌렸어요')
            self.assertIn('16:00', slots('2027-01-15'))
            self.assertEqual(errors, [])

    def test_student_is_messaged_about_a_lesson_from_the_calendar(self):
        s = self.studio
        with s.db() as c:
            c.execute("""INSERT OR REPLACE INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                         VALUES('casey','Casey Sample','casey@example.invalid','','unused',1,1,?)""", (s.POLICY_VERSION,))
            c.execute("DELETE FROM studio_items WHERE owner='casey'")
            for ident, day, start, end in (('soon', '2027-01-05', '20:00', '20:50'), ('next', '2027-01-06', '18:30', '19:20')):
                c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,created,student_id,lesson_location)
                             VALUES(?,?,?,?,50,'Casey Sample','paid',1,'casey','yeongdeungpo')""", (ident, day, start, end))
        client, member = s.app.test_client(), s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        with member.session_transaction() as sess:
            sess.update(student_id='casey', student_version=0)
        self.assertEqual(member.post('/api/studio/direct-messages', json=dict(action='send', text='선생님, 조금 늦을 수도 있어요.'),
                                     headers={'X-Booking-Request': '1'}).status_code, 200)
        errors, fixed = [], datetime(2027, 1, 5, 12, 0, tzinfo=s.KST)
        shots = os.environ.get('TIME_BLOCK_PREVIEW')
        with patch('studio_request_context.now', return_value=fixed), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            for width, height, old, new in ((1460, 900, '20:00', '18:00'), (390, 844, '18:00', '17:00'), (320, 640, '17:00', '16:00')):
                with self.subTest(width=width):
                    page = browser.new_page(viewport={'width': width, 'height': height}, service_workers='block')
                    page.clock.set_fixed_time(fixed)
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.route('**/*', self.serve(client))
                    page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
                    bar = page.locator('#weekBar')
                    lesson = page.locator(f'#weekGrid [data-key="2027-01-05 {old}"]')
                    lesson.click()
                    contact = bar.get_by_role('button', name='메시지', exact=True)
                    contact.click()
                    text = bar.locator('textarea')
                    expect(text).to_be_focused()
                    expect(bar.locator('.week-contact-form .direct-lesson')).to_contain_text(old)
                    expect(bar.locator('.week-contact-log')).to_contain_text('조금 늦을 수도 있어요.')
                    # A refresh underneath keeps the unsent words and the cursor.
                    text.fill('괜찮아요')
                    page.evaluate('drawWeek()')
                    expect(text).to_have_value('괜찮아요')
                    expect(text).to_be_focused()
                    bar.get_by_role('button', name='보내기', exact=True).click()
                    sent = bar.locator('.direct-message-row.mine').last
                    expect(sent.locator('.direct-lesson')).to_contain_text(old)
                    expect(sent).to_contain_text('괜찮아요')
                    expect(text).to_have_value('')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                    box = bar.bounding_box()
                    self.assertLessEqual(box['height'], height * .8)
                    for control in bar.locator('button,textarea').all():
                        inner = control.bounding_box()
                        self.assertGreaterEqual(inner['height'], 43.5)
                        self.assertLessEqual(inner['x'] + inner['width'], box['x'] + box['width'])
                    if shots:
                        page.screenshot(path=f'{shots}/contact-{width}.png')
                    # On a phone the panel lies over the page and never over the chosen lesson.
                    chosen = page.locator('#weekGrid .week-lesson.picked').bounding_box()
                    if width <= 760:
                        self.assertAlmostEqual(box['y'] + box['height'], height, delta=1)
                        self.assertLessEqual(chosen['y'] + chosen['height'], box['y'])
                        self.assertGreaterEqual(chosen['y'], page.locator('body>header').bounding_box()['height'])
                    else:
                        self.assertLessEqual(chosen['x'] + chosen['width'], box['x'])
                    # Unsent words come back after the panel was closed.
                    text.fill('Unsent')
                    bar.get_by_role('button', name='닫기', exact=True).click()
                    expect(bar).to_be_hidden()
                    lesson.click()
                    contact.click()
                    expect(text).to_have_value('Unsent')
                    text.fill('')
                    # A new time opens the message with the change in it.
                    bar.get_by_role('button', name='직접 변경', exact=True).click()
                    dialog = page.locator('#adminChangeDialog')
                    options = dialog.locator('select[name=start]')
                    expect(options.locator(f'option[value="{new}"]')).to_have_count(1)
                    options.select_option(new)
                    dialog.locator('#adminChangeSubmit').click()
                    expect(dialog).to_be_hidden()
                    change = f'1월 5일 (화) {old} → {new} 변경'
                    expect(bar.locator('.week-contact-form .direct-lesson')).to_have_text(change)
                    text.fill('말씀하신 시간으로 바꿔 드렸어요.')
                    bar.get_by_role('button', name='보내기', exact=True).click()
                    expect(bar.locator('.direct-message-row.mine .direct-lesson').last).to_have_text(change)
                    if shots:
                        page.screenshot(path=f'{shots}/changed-{width}.png')
                    # Another lesson starts its own message.
                    page.evaluate("setCalendarView('week')")
                    page.locator('#weekGrid [data-key="2027-01-06 18:30"]').click()
                    expect(bar.locator('.week-contact')).to_have_count(0)
                    if width == 320:
                        # A cancelled lesson leaves the grid, and its message stays open.
                        page.once('dialog', lambda d: d.accept())
                        page.locator('#weekGrid [data-key="2027-01-06 18:30"]').click()
                        page.locator('#weekGrid [data-key="2027-01-06 18:30"]').click()
                        bar.get_by_role('button', name='예약 취소', exact=True).click()
                        expect(bar).to_contain_text('예약을 취소했어요')
                        expect(bar.locator('.week-contact-form .direct-lesson')).to_have_text('1월 6일 (수) 18:30 수업 취소')
                        bar.locator('textarea').fill('취소해 드렸어요.')
                        bar.get_by_role('button', name='보내기', exact=True).click()
                        expect(bar.locator('.direct-message-row.mine .direct-lesson').last).to_have_text('1월 6일 (수) 18:30 수업 취소')
                    page.close()
            self.assertEqual(client.post('/api/studio/action', headers={'X-Booking-Request': '1'}, json=dict(
                action='adjust', owner='casey', duration=50, delta='0.5', message='0.5회 넣어 드렸어요!')).status_code, 200)
            page = browser.new_page(viewport={'width': 390, 'height': 844}, service_workers='block')
            page.clock.set_fixed_time(fixed)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', self.serve(member))
            page.goto('https://studio.test/?page=about', wait_until='domcontentloaded')
            page.wait_for_function("qaIdentity()==='student:casey'")
            page.evaluate("openDirectMessage()")
            expect(page.locator('#profileDirectMessages .direct-lesson').last).to_have_text('50분권 0.5회 추가 · 0회 → 0.5회')
            expect(page.locator('#profileDirectMessages .direct-lesson').first).to_have_text('1월 5일 (화) 20:00–20:50 수업')
            if shots:
                page.locator('#profileDirectMessages .direct-message-row').last.scroll_into_view_if_needed()
                page.screenshot(path=f'{shots}/contact-student.png')
        self.assertEqual(errors, [])

    def test_a_heart_or_a_like_is_left_on_a_message(self):
        s, shots = self.studio, os.environ.get('TIME_BLOCK_PREVIEW')
        fixed = datetime(2027, 1, 5, 12, 0, tzinfo=s.KST)
        def message(ident):
            with s.db() as c:
                return next(m for m in s.studio_read(c, 'direct_message', 'casey') if m['id'] == ident)
        with s.db() as c:
            c.execute("""INSERT OR REPLACE INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                         VALUES('casey','Casey Sample','casey@example.invalid','','unused',1,1,?)""", (s.POLICY_VERSION,))
            c.execute("DELETE FROM studio_items WHERE owner='casey'")
            for i, (sender, text) in enumerate((('teacher', '수요일로 바꿔도 괜찮을까요?'), ('student', '네! 수요일로 변경했어요~~'), ('teacher', '고마워요. 굿나잇!'))):
                c.execute('INSERT INTO studio_items(id,kind,owner,payload,created) VALUES(?,?,?,?,?)', (f'react{i}', 'direct_message', 'casey', json.dumps(
                    dict(text=text, sender=sender, teacher_read=True, student_read=True)), fixed.timestamp() - 600 + i * 120))
        teacher, member, errors = s.app.test_client(), s.app.test_client(), []
        with patch('studio_request_context.now', return_value=fixed), patch('time.time', return_value=fixed.timestamp()), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            with teacher.session_transaction() as sess:
                sess['teacher'] = True
            with member.session_transaction() as sess:
                sess.update(student_id='casey', student_version=0)
            def show(client, address, width, height):
                phone = width < 800
                page = browser.new_page(viewport={'width': width, 'height': height}, has_touch=phone, is_mobile=phone,
                                        device_scale_factor=2 if shots else 1, service_workers='block')
                page.clock.set_fixed_time(fixed)
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.route('**/*', self.serve(client))
                page.goto('https://studio.test/' + address, wait_until='domcontentloaded')
                page.wait_for_function('sessionReady')
                return page
            for width, height in ((390, 844), (320, 640), (1460, 900)):
                with self.subTest(width=width):
                    page = show(teacher, '?page=teacher', width, height)
                    page.evaluate("openTeacherMessages('direct:casey')")
                    log = page.locator('#teacherMessageConversation')
                    rows = log.locator('.direct-message-row')
                    expect(rows).to_have_count(3)
                    # Only a received message takes a reaction.
                    expect(log.locator('.direct-react-add')).to_have_count(1)
                    add = rows.nth(1).get_by_role('button', name='반응 남기기')
                    rows.nth(1).hover()
                    self.assertGreaterEqual(add.bounding_box()['width'], 44)
                    if shots: page.screenshot(path=f'{shots}/r-{width}-start.png')
                    height = log.evaluate('e=>e.scrollHeight')
                    add.click()
                    # The choice floats, so no message moves.
                    self.assertEqual(log.evaluate('e=>e.scrollHeight'), height)
                    choices = rows.nth(1).locator('.direct-react-choice')
                    expect(choices).to_have_text(['❤️', '👍'])
                    page.locator('.direct-react-pill').evaluate('e=>Promise.all(e.getAnimations().map(a=>a.finished))')
                    if shots: page.screenshot(path=f'{shots}/r-{width}-open.png')
                    page.keyboard.press('Escape')
                    expect(choices).to_have_count(0)
                    add.click()
                    rows.nth(1).get_by_role('button', name='좋아요').click()
                    given = rows.nth(1).locator('.direct-reaction')
                    expect(given).to_have_text('👍')
                    page.wait_for_timeout(100)
                    self.assertEqual(message('react1')['reaction'], 'like')
                    # Two taps on the words leave a heart instead.
                    rows.nth(1).locator('.direct-bubble p').dblclick()
                    expect(given).to_have_text('❤️')
                    page.wait_for_timeout(100)
                    self.assertEqual(message('react1')['reaction'], 'heart')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                    self.assertLessEqual(log.evaluate('e=>e.scrollWidth-e.clientWidth'), 0)
                    if shots: page.screenshot(path=f'{shots}/r-{width}-heart.png')
                    page.close()

                    page = show(member, '?page=profile', width, height)
                    page.evaluate("openDirectMessage()")
                    rows = page.locator('#profileDirectMessages .direct-message-row')
                    expect(rows.nth(1).get_by_role('img', name='받은 반응: 하트')).to_be_visible()
                    rows.nth(2).locator('.direct-bubble p').dblclick()
                    given = rows.nth(2).locator('.direct-reaction')
                    expect(given).to_have_text('❤️')
                    page.wait_for_timeout(100)
                    self.assertEqual(message('react2')['reaction'], 'heart')
                    if shots: page.screenshot(path=f'{shots}/r-{width}-student.png')
                    # A failed save goes back to what was there. The same mark again takes it off.
                    page.route('**/api/studio/direct-messages', lambda r: r.fulfill(status=503, json=dict(error='잠시 후 다시 시도해 주세요.')))
                    given.click()
                    rows.nth(2).get_by_role('button', name='하트', exact=True).click()
                    expect(rows.nth(2).get_by_role('alert')).to_contain_text('잠시 후')
                    expect(given).to_have_text('❤️')
                    page.unroute('**/api/studio/direct-messages')
                    given.click()
                    rows.nth(2).get_by_role('button', name='하트', exact=True).click()
                    expect(given).to_have_count(0)
                    page.wait_for_timeout(100)
                    self.assertEqual(message('react2')['reaction'], '')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                    page.close()
                    with s.db() as c:
                        c.execute("UPDATE studio_items SET payload=json_remove(payload,'$.reaction') WHERE owner='casey'")
        self.assertEqual(errors, [])

    def test_members_leave_a_heart_on_each_others_messages(self):
        s, shots, errors = self.studio, os.environ.get('TIME_BLOCK_PREVIEW'), []
        clients = {}
        with s.db() as c:
            for name in ('Juniper', 'Rowan'):
                c.execute("""INSERT OR REPLACE INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name)
                             VALUES(?,?,?,'','unused',1,1,?,?)""", (name.lower(), name, name.lower() + '@example.invalid', s.POLICY_VERSION, name))
        for ident in ('juniper', 'rowan'):
            clients[ident] = s.app.test_client()
            with clients[ident].session_transaction() as sess:
                sess.update(student_id=ident, student_version=0)
        def call(who, action, **extra):
            answer = clients[who].post('/api/friends', json=dict(action=action, **extra), headers={'X-Booking-Request': '1'})
            self.assertEqual(answer.status_code, 200, answer.data)
            return answer.json
        code = {who: call(who, 'list')['code'] for who in clients}
        for who in clients:
            call(who, 'scope', audience='public')
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            def show(who, other, width, height):
                phone = width < 1000
                page = browser.new_page(viewport={'width': width, 'height': height}, has_touch=phone, is_mobile=phone,
                                        device_scale_factor=2 if shots else 1, service_workers='block')
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.route('**/*', self.serve(clients[who]))
                page.goto('https://studio.test/?page=favbread', wait_until='domcontentloaded')
                page.wait_for_function('sessionReady&&window.studioFriends')
                page.evaluate('code=>studioFriends.openChat(code)', code[other])
                return page, page.locator('.friend-sheet .direct-message-row')
            for width, height in ((390, 844), (320, 640), (844, 390), (1460, 900)):
                with self.subTest(width=width):
                    with s.db() as c:
                        c.execute('DELETE FROM friend_messages')
                    call('juniper', 'send', code=code['rowan'], text='오늘 일기 잘 읽었어요! 저도 산책하면서 영어로 생각해 보려고요.')
                    call('rowan', 'send', code=code['juniper'], text='고마워요. 같이 해요!')
                    call('juniper', 'send', code=code['rowan'], text='🌱')
                    page, rows = show('rowan', 'juniper', width, height)
                    away, theirs = show('juniper', 'rowan', width, height)
                    expect(rows).to_have_count(3)
                    expect(theirs).to_have_count(3)
                    expect(page.locator('.friend-sheet .direct-react-add')).to_have_count(2)
                    # One date for the day, and the emoji wait until a message is being written.
                    expect(page.locator('.friend-sheet .direct-date-separator')).to_have_count(1)
                    emoji = page.locator('.friend-sheet .emoji-row')
                    expect(emoji).to_be_hidden()
                    page.locator('.friend-sheet input').focus()
                    expect(emoji).to_be_visible()
                    page.locator('.friend-sheet').get_by_role('button', name='닫기').focus()
                    expect(emoji).to_be_hidden()
                    touch = width < 1000
                    seen = [r.locator('.direct-react-add').evaluate('e=>getComputedStyle(e).opacity') for r in (rows.nth(0), rows.nth(2))]
                    self.assertEqual(seen, ['0', '1'] if touch else ['0', '0'])
                    rows.nth(0).hover()
                    add = rows.nth(0).get_by_role('button', name='반응 남기기')
                    sheet, box = page.locator('.friend-sheet').bounding_box(), add.bounding_box()
                    self.assertGreaterEqual(min(box['width'], box['height']), 44)
                    self.assertLessEqual(box['x'] + box['width'], sheet['x'] + sheet['width'])
                    height = page.locator('.friend-sheet .thread').evaluate('e=>e.scrollHeight')
                    choices = rows.nth(0).locator('.direct-react-choice')
                    if touch:
                        # An older message answers to a long press, and a moving finger only scrolls.
                        press = dict(pointerType='touch', bubbles=True, clientX=60, clientY=60)
                        bubble = rows.nth(0).locator('.bubble')
                        bubble.dispatch_event('pointerdown', press)
                        bubble.dispatch_event('pointermove', dict(press, clientY=90))
                        page.wait_for_timeout(600)
                        expect(choices).to_have_count(0)
                        bubble.dispatch_event('pointerdown', press)
                    else:
                        add.click()
                    expect(choices).to_have_text(['❤️', '👍'])
                    self.assertEqual(page.locator('.friend-sheet .thread').evaluate('e=>e.scrollHeight'), height)
                    page.locator('.direct-react-pill').evaluate('e=>Promise.all(e.getAnimations().map(a=>a.finished))')
                    self.assertTrue(page.locator('.direct-react-pill').evaluate("e=>{const r=e.getBoundingClientRect(),log=e.closest('.thread').getBoundingClientRect();return r.top>=log.top-1&&r.bottom<=log.bottom+1&&r.right<=log.right}"))
                    for choice in choices.all():
                        self.assertTrue(choice.evaluate('e=>{const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}'))
                        self.assertGreaterEqual(min(choice.bounding_box()['width'], choice.bounding_box()['height']), 44)
                    if shots: page.screenshot(path=f'{shots}/m-{width}-open.png')
                    # The regular reading of the conversation leaves an open choice alone.
                    with page.expect_response('**/api/friends', timeout=8000):
                        pass
                    rows.nth(0).get_by_role('button', name='하트', exact=True).click()
                    expect(rows.nth(0).locator('.direct-reaction')).to_have_text('❤️')
                    rows.nth(2).locator('.bubble').dblclick(position={'x': 12, 'y': 12})
                    expect(rows.nth(2).locator('.direct-reaction')).to_have_text('❤️')
                    # The other member sees it without opening the conversation again.
                    expect(theirs.nth(0).get_by_role('img', name='받은 반응: 하트')).to_be_visible(timeout=8000)
                    for row in (rows.nth(0), rows.nth(2)):
                        words, mark = row.locator('time').bounding_box(), row.locator('.direct-reaction').bounding_box()
                        self.assertGreaterEqual(mark['y'], words['y'] + words['height'] - 1)
                    for view in (page, away):
                        self.assertLessEqual(view.locator('.friend-sheet .thread').evaluate('e=>e.scrollWidth-e.clientWidth'), 0)
                        self.assertLessEqual(view.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                    if shots:
                        page.screenshot(path=f'{shots}/m-{width}-heart.png')
                        away.screenshot(path=f'{shots}/m-{width}-other.png')
                    rows.nth(0).locator('.direct-reaction').click()
                    rows.nth(0).get_by_role('button', name='하트', exact=True).click()
                    expect(rows.nth(0).locator('.direct-reaction')).to_have_count(0)
                    expect(theirs.nth(0).locator('.direct-reaction')).to_have_count(0, timeout=8000)
                    # Copying keeps working on a touch screen, and pressing elsewhere closes the choice.
                    page.evaluate("copyStudioText=async text=>{window.copied=text}")
                    rows.nth(2).hover()
                    rows.nth(2).locator('.direct-reaction').click()
                    page.locator('#friendTitle').click()
                    expect(page.locator('.direct-react-pill')).to_have_count(0)
                    rows.nth(2).locator('.direct-reaction').click()
                    rows.nth(2).get_by_role('button', name='복사').click()
                    self.assertEqual(page.evaluate('window.copied'), '🌱')
                    page.get_by_role('button', name='Juniper 대화 더보기').click()
                    page.get_by_role('button', name='Juniper님의 메시지 신고').click()
                    expect(page.get_by_label('신고 이유')).to_be_visible()
                    page.close()
                    away.close()
        self.assertEqual(errors, [])

    def test_teacher_asks_to_move_a_lesson_and_the_student_picks_a_new_time(self):
        s = self.studio
        import studio_checkout_policy
        status = 'paid' if studio_checkout_policy.real_pass_mode() else 'demo'
        with s.db() as c:
            c.execute("""INSERT OR REPLACE INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                         VALUES('casey','Casey Sample','casey@example.invalid','','unused',1,1,?)""", (s.POLICY_VERSION,))
            c.execute("DELETE FROM studio_items WHERE owner='casey'")
            c.execute("DELETE FROM pass_orders WHERE student_id='casey'")
            c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created) VALUES('casey50','casey',50,4,3,0,?,1)", (status,))
            c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,created,student_id,lesson_location,pass_order,pass_allocations)
                         VALUES('today','2027-01-05','15:00','15:50',50,'Casey Sample',?,1,'casey','yeongdeungpo','casey50','[["casey50",1]]')""", (status,))
        client, member = s.app.test_client(), s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        with member.session_transaction() as sess:
            sess.update(student_id='casey', student_version=0)
        errors, fixed, shots = [], datetime(2027, 1, 4, 12, 0, tzinfo=s.KST), os.environ.get('TIME_BLOCK_PREVIEW')
        with patch('studio_request_context.now', return_value=fixed), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            def show(who, address, width, height):
                page = browser.new_page(viewport={'width': width, 'height': height}, service_workers='block')
                page.clock.set_fixed_time(fixed)
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.route('**/*', self.serve(who))
                page.goto('https://studio.test/' + address, wait_until='domcontentloaded')
                return page
            for width, height in ((1460, 900), (320, 640)):
                page = show(client, '?page=teacher', width, height)
                bar = page.locator('#weekBar')
                page.locator('#weekGrid [data-key="2027-01-05 15:00"]').click()
                # The request is one press from the lesson. Changing to a plain message keeps the text.
                ask, about = bar.get_by_role('button', name='변경 요청', exact=True), bar.locator('.week-contact-form .direct-lesson')
                ask.click()
                bar.locator('textarea').fill('Draft')
                bar.get_by_role('button', name='메시지', exact=True).click()
                expect(about).to_have_text('1월 5일 (화) 15:00–15:50 수업')
                expect(ask).to_have_attribute('aria-expanded', 'false')
                expect(bar.locator('textarea')).to_have_value('Draft')
                ask.click()
                expect(ask).to_have_attribute('aria-expanded', 'true')
                expect(about).to_have_text('1월 5일 (화) 15:00 수업 변경 요청')
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                bar.locator('textarea').fill('제가 급한 일이 생겼어요. 다른 시간으로 바꿔 주실 수 있을까요?')
                if shots:
                    page.screenshot(path=f'{shots}/ask-{width}.png')
                if width == 1460:
                    bar.get_by_role('button', name='변경 요청 보내기', exact=True).click()
                    expect(bar.locator('.direct-message-row.mine .direct-lesson')).to_have_text('1월 5일 (화) 15:00 수업 변경 요청')
                    expect(ask).to_have_attribute('aria-expanded', 'false')
                    expect(bar.get_by_role('button', name='보내기', exact=True)).to_be_visible()
                page.close()
            page = show(member, '?page=about', 390, 844)
            page.wait_for_function("qaIdentity()==='student:casey'")
            page.evaluate('openDirectMessage()')
            choose = page.locator('#profileDirectMessages').get_by_role('button', name='다른 시간 고르기')
            expect(choose).to_be_visible()
            if shots:
                page.screenshot(path=f'{shots}/ask-student.png')
            # On the day before the lesson, only the teacher's request opens other dates.
            choose.click()
            expect(page.locator('#editNotice')).to_contain_text('새 날짜와 시간을 골라 주세요')
            page.locator('#calendar button:not([disabled])', has_text='7').first.click()
            page.locator('#slots button:not([disabled])').first.click()
            page.locator('#pay').click()
            page.wait_for_function('!busy&&!editing')
            with s.db() as c:
                moved = c.execute("SELECT date,pass_order FROM bookings WHERE id='today'").fetchone()
                self.assertEqual(tuple(moved), ('2027-01-07', 'casey50'))
                self.assertEqual(c.execute("SELECT remaining FROM pass_orders WHERE id='casey50'").fetchone()[0], 3)
            page.evaluate('openDirectMessage()')
            expect(page.locator('#profileDirectMessages .direct-lesson')).to_have_count(1)
            expect(choose).to_have_count(0)
            # Cancelling a lesson the teacher asked to move returns the whole pass, on the previous day.
            for asked, returned in ((True, 1), (False, 0.5)):
                ident = f'cancel-{asked}'
                with s.db() as c:
                    c.execute("UPDATE pass_orders SET remaining=2 WHERE id='casey50'")
                    c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,created,student_id,lesson_location,pass_order,pass_allocations)
                                 VALUES(?,'2027-01-05','16:00','16:50',50,'Casey Sample',?,1,'casey','yeongdeungpo','casey50','[["casey50",1]]')""", (ident, status))
                if asked:
                    self.assertEqual(client.post('/api/studio/direct-messages', headers={'X-Booking-Request': '1'}, json=dict(
                        action='send', owner='casey', text='급한 일이 생겼어요.', booking=ident, request=True)).status_code, 200)
                shown = page.evaluate("""async id=>{
                    const r=(await api('student/history')).records.find(x=>x.id===id);
                    return returnedPasses(r,cancellationFraction(r));
                }""", ident)
                reply = member.post('/api/student/change', headers={'X-Booking-Request': '1'}, json=dict(id=ident, action='cancel'))
                self.assertEqual((shown, reply.json['pass_returned']), (returned, returned))
                with s.db() as c:
                    self.assertEqual(c.execute("SELECT remaining FROM pass_orders WHERE id='casey50'").fetchone()[0], 2 + returned)
        self.assertEqual(errors, [])

    def test_calendar_starts_on_the_first_screen_below_one_line_for_today(self):
        s = self.studio
        with s.db() as c:
            for ident, start, name in (('t1', '14:00', 'Ana Sample'), ('t2', '15:00', 'Ben Sample'), ('t3', '16:00', 'Cho Sample'),
                                       ('t4', '17:00', 'Dana Sample'), ('t5', '18:00', 'Evan Sample'), ('t6', '20:00', 'Fran Sample')):
                c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id,lesson_location)
                             VALUES(?,'2027-01-07',?,?,50,?,'paid',?,'yeongdeungpo')""", (ident, start, start[:2] + ':50', name, ident))
        client, errors = s.app.test_client(), []
        with client.session_transaction() as sess:
            sess['teacher'] = True
        fixed = datetime(2027, 1, 7, 12, 0, tzinfo=s.KST)
        with patch('studio_request_context.now', return_value=fixed), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            for width, height in ((1536, 740), (1460, 900), (844, 390), (390, 844), (320, 640)):
                with self.subTest(width=width):
                    page = browser.new_page(viewport={'width': width, 'height': height}, service_workers='block')
                    page.clock.set_fixed_time(fixed)
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.route('**/*', self.serve(client))
                    page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
                    chips = page.locator('.teacher-today-chip')
                    expect(chips).to_have_count(6)
                    # Six lessons and the note count share one line on every screen.
                    tops = page.locator('.teacher-today-line button:visible').evaluate_all('els=>els.map(e=>Math.round(e.getBoundingClientRect().top))')
                    self.assertEqual(len(set(tops)), 1, tops)
                    self.assertLess(page.locator('#calendarViews').bounding_box()['y'] + 44, height)
                    if width > 1100:
                        self.assertLess(page.locator('[data-lesson=t1]').bounding_box()['y'] + 46, height)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                    # Twice the text size fits too, once the header has measured itself again.
                    page.evaluate("document.documentElement.style.fontSize='32px'")
                    page.wait_for_function('document.documentElement.scrollWidth<=innerWidth')
                    page.close()
        self.assertEqual(errors, [])

    def test_coming_lessons_are_listed_once_and_the_place_is_small_text(self):
        s = self.studio
        with s.db() as c:
            for ident, start, mode, status in (('n1', '14:00', 'in_person', 'paid'), ('n2', '15:00', 'online', 'paid'), ('n3', '16:00', 'in_person', 'pending')):
                self.alias(c,ident)
                c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,created,student_id,lesson_mode,lesson_location)
                             VALUES(?,'2027-01-08',?,?,50,?,?,?,?,?,?)""",
                          (ident, start, start[:2] + ':50', 'Sample ' + ident, status, datetime(2027, 1, 8, 12, tzinfo=s.KST).timestamp(),
                           ident, mode, 'online' if mode == 'online' else 'yeongdeungpo'))
        client, errors = s.app.test_client(), []
        fixed = datetime(2027, 1, 8, 12, 0, tzinfo=s.KST)
        with patch('studio_request_context.now', return_value=fixed), patch('time.time', return_value=fixed.timestamp()), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            with client.session_transaction() as sess:
                sess['teacher'] = True
            for width, height, touch in ((1460, 900, False), (390, 844, True), (320, 640, True)):
                with self.subTest(width=width):
                    page = browser.new_page(viewport={'width': width, 'height': height}, has_touch=touch, is_mobile=touch, service_workers='block')
                    page.clock.set_fixed_time(fixed)
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.on('dialog', lambda d: d.accept())
                    page.route('**/*', self.serve(client))
                    page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
                    rows = page.locator('#records .admin-row')
                    def row(ident):
                        return rows.filter(has_text='nick_' + ident)
                    # The calendar and this list are the only places a coming lesson appears.
                    expect(row('n1')).to_have_count(1)
                    expect(row('n1').get_by_role('button', name='Lesson notes')).to_be_visible()
                    expect(row('n2').get_by_role('button', name='회의 링크 등록')).to_be_visible()
                    if touch:
                        page.get_by_role('button', name='Day', exact=True).click()
                    place = page.locator('.week-day[data-date="2027-01-08"] .week-place')
                    expect(place).to_have_css('border-top-width', '0px')
                    self.assertGreaterEqual(place.bounding_box()['height'], 44 if touch else 24)
                    place.click()
                    expect(page.locator('#studioSelectMenu')).to_contain_text('영등포')
                    page.keyboard.press('Escape')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                    if width == 320:
                        # An entry that was never paid is still removed from the list.
                        row('n3').get_by_role('button', name='Remove').click()
                        expect(row('n3')).to_have_count(0)
                    page.close()
        self.assertEqual(errors, [])

    def test_a_phone_shows_the_whole_week_and_the_workspace_is_in_the_site_menu(self):
        s, errors = self.studio, []
        with s.db() as c:
            c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id,lesson_location)
                         VALUES('fit','2027-01-08','17:00','17:50',50,'김샘플','paid','sample','yeongdeungpo')""")
        client = s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        fixed = datetime(2027, 1, 7, 9, 0, tzinfo=s.KST)
        with patch('studio_request_context.now', return_value=fixed), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, service_workers='block')
            page.clock.set_fixed_time(fixed)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', self.serve(client))
            page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
            grid = page.locator('#weekGrid')
            expect(grid.locator('.week-lesson')).to_have_count(1)
            # A day without lessons has no line of its own.
            expect(page.locator('#teacherTodaySummary')).to_be_hidden()
            expect(page.get_by_text('오늘 예정된 수업이 없습니다')).to_have_count(0)
            # Seven days and every shown time are on the screen without scrolling.
            page.wait_for_function('''()=>{
                const times=document.querySelector('.week-times').getBoundingClientRect();
                return document.querySelectorAll('.week-day').length===7&&times.bottom<=innerHeight&&times.right<=innerWidth}''')
            expect(grid.locator('.week-hours span').last).to_have_text('21:00')
            # The arrow goes on by a week, and a date opens its day with full-size times.
            page.locator('#weekNext').click()
            expect(grid.locator('.week-day').first).to_have_attribute('data-date', '2027-01-11')
            grid.locator('[data-date="2027-01-12"] .week-date').click()
            expect(grid.locator('.week-day')).to_have_count(1)
            self.assertGreaterEqual(grid.locator('.week-cell').first.bounding_box()['height'], 44)
            page.get_by_role('button', name='Week', exact=True).click()

            # One menu, right of the bell, in place of a second Studio Workspace menu.
            expect(page.locator('#teacherWorkspaceSideNav')).to_be_hidden()
            toggle = page.locator('#studioHeaderMenuToggle')
            menu = page.locator('#studioHeaderNav > .studio-adaptive-menu')
            for width, height in ((320, 640), (390, 844), (844, 390), (1280, 800)):
                with self.subTest(width=width):
                    page.set_viewport_size(dict(width=width, height=height))
                    expect(toggle).to_be_visible()
                    self.assertLess(page.locator('#siteNoticeBell').bounding_box()['x'], toggle.bounding_box()['x'])
                    toggle.click()
                    # A group belongs in the overflow only while it contains destinations.
                    groups=['Lessons', 'Learning', 'Admin', 'Blissful']
                    if menu.locator('[data-workspace-item=teacherMessagesPage],[data-workspace-item=sevenBeatitudes]').count():
                        groups.insert(2,'Connect')
                    expect(menu.locator('.site-menu-label')).to_have_text(groups)
                    places = page.locator('#studioHeaderNav button:visible').evaluate_all(
                        "els=>els.map(e=>(e.querySelector('.header-menu-label')||e).innerText.replace(/\\d+\\+?$/,'').trim()).filter(Boolean)")
                    for name in ('Search', 'Calendar', 'Students', 'Lesson Notes', 'Lesson Materials', 'Content', 'Reader',
                                 'Messages', 'Accounting', 'My Profile', 'Toofish', 'Treedays', 'Favbread', 'Log out'):
                        self.assertEqual(places.count(name), 1, (name, places))
                    box = menu.bounding_box()
                    self.assertTrue(box['x'] >= 0 and box['x'] + box['width'] <= width and box['y'] + box['height'] <= height, box)
                    self.assertTrue(menu.locator('button').evaluate_all('els=>els.every(e=>e.offsetHeight>=44&&e.scrollWidth<=e.clientWidth+1)'))
                    toggle.click()
            page.set_viewport_size(dict(width=390, height=844))
            toggle.click()
            menu.get_by_role('button', name='Lesson Materials', exact=True).click()
            expect(page.locator('#teacherLibraryPage')).to_be_visible()
            expect(menu).to_be_hidden()
            toggle.click()
            expect(menu.locator('[aria-current=page]')).to_have_text('Lesson Materials')
            page.keyboard.press('Escape')
            expect(menu).to_be_hidden()
            page.evaluate("view('dailyBeatitudes')")
            toggle.click()
            expect(menu.get_by_role('button', name='Calendar', exact=True)).to_be_visible()
        self.assertEqual(errors, [])

    def test_time_is_closed_from_the_form_every_week_and_for_dates(self):
        s, preview = self.studio, os.environ.get('TIME_BLOCK_PREVIEW')
        fixed = datetime(2027, 2, 3, 12, 0, tzinfo=s.KST)  # Wednesday
        # The other tests use the schedule of the first start.
        before = sqlite3.connect(':memory:')
        with s.db() as c:
            c.backup(before)
        def restore():
            with s.db() as c:
                before.backup(c)
            before.close()
        self.addCleanup(restore)
        with s.db() as c:
            c.execute('DELETE FROM schedule_days')
            c.execute("DELETE FROM bookings")
            c.execute("UPDATE schedule_weekly SET ranges='[[720,1320]]'")
            c.execute("INSERT INTO schedule_days(date,ranges) VALUES('2027-02-15','[[720,1080]]')")
            c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id,lesson_location)
                         VALUES('kept','2027-02-11','14:00','14:50',50,'Casey Sample','paid','casey','yeongdeungpo')""")
        client, visitor, errors = s.app.test_client(), s.app.test_client(), []
        with client.session_transaction() as sess:
            sess['teacher'] = True

        def slots(date):
            return visitor.get(f'/api/slots?date={date}&duration=50').json['slots']

        with patch('studio_request_context.now', return_value=fixed), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(viewport={'width': 1460, 'height': 1000}, service_workers='block')
            page.clock.set_fixed_time(fixed)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', self.serve(client))
            page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
            grid, bar, form, rules, save = (page.locator(x) for x in (
                '#weekGrid', '#weekBar', '#timeOffForm', '#timeOffRules', '#timeOffSave'))

            def tap(name):
                form.get_by_role('button', name=name, exact=True).click()

            def pick(label, value):
                form.get_by_label(label, exact=True).select_option(value)

            # This week starts on Monday although today is Wednesday. Past days cannot be changed.
            expect(grid.locator('.week-day')).to_have_count(7)
            self.assertEqual(grid.locator('.week-day').first.get_attribute('data-date'), '2027-02-01')
            expect(grid.locator('.week-day.today')).to_have_attribute('data-date', '2027-02-03')
            expect(grid.locator('[data-key="2027-02-01 15:00"]')).to_be_disabled()
            expect(page.locator('#weekPrev')).to_be_disabled()
            # Moving on and back returns to today, also in Day.
            page.locator('#weekNext').click()
            page.locator('#weekPrev').click()
            page.get_by_role('button', name='Day', exact=True).click()
            expect(page.locator('#weekTitle')).to_have_text('2월 3일 (수)')
            page.locator('#weekNext').click()
            expect(page.locator('#weekTitle')).to_have_text('2월 4일 (목)')
            page.get_by_role('button', name='Week', exact=True).click()

            # One button in the toolbar opens the form in place, in every view.
            expect(form).to_be_hidden()
            for view in ('Day', 'Month', 'Week'):
                page.get_by_role('button', name=view, exact=True).click()
                expect(page.locator('#timeOffToggle')).to_be_visible()
            page.locator('#timeOffToggle').click()
            expect(page.locator('#timeOffToggle')).to_have_attribute('aria-expanded', 'true')
            expect(save).to_be_disabled()
            tap('월'), tap('수')
            pick('시작 시간', '14:00'), pick('끝 시간', '16:00')
            expect(save).to_have_text('매주 월·수 14:00–16:00 닫기')
            for name, width, height in (('desktop', 1460, 1000), ('phone', 320, 800), ('phone-390', 390, 844), ('landscape', 844, 390)):
                page.set_viewport_size(dict(width=width, height=height))
                boxes = form.locator(':is(button,select,input:not([type=checkbox])):visible').evaluate_all(
                    'els=>els.map(e=>[e.getBoundingClientRect().height,e.scrollWidth-e.clientWidth])')
                self.assertTrue(all(h >= 44 and over <= 0 for h, over in boxes), (name, boxes))
                self.assertLessEqual(page.locator('#weekCard').evaluate('e=>e.scrollWidth-e.clientWidth'), 0)
                if preview:
                    page.locator('#weekCard').screenshot(path=f'{preview}/form-{name}.png')
            page.set_viewport_size(dict(width=1460, height=1000))
            save.click()
            expect(bar).to_contain_text('매주 월·수 14:00–16:00 닫았어요 · 따로 정한 1일은 그대로예요')
            expect(rules.get_by_role('button')).to_have_text('월·수 14:00–16:00 ✕')
            for date in ('2027-02-08', '2027-02-10', '2027-03-31'):
                self.assertFalse({'13:30', '14:00', '15:30'} & set(slots(date)), date)
                self.assertIn('16:00', slots(date))
            self.assertIn('14:00', slots('2027-02-09'))
            # A date with its own hours joins with one more press.
            self.assertIn('14:00', slots('2027-02-15'))
            bar.get_by_role('button', name='그 1일도 닫기').click()
            expect(bar).to_contain_text('2월 15일 (월) 14:00–16:00 닫았어요')
            self.assertNotIn('14:00', slots('2027-02-15'))
            if preview:
                page.screenshot(path=f'{preview}/form-done.png', full_page=True)
            # The rule is listed and can be opened again there, or undone.
            rules.get_by_role('button').click()
            expect(rules.get_by_role('button')).to_have_count(0)
            self.assertIn('14:00', slots('2027-02-08'))
            bar.get_by_role('button', name='되돌리기').click()
            expect(rules.get_by_role('button')).to_have_count(1)
            self.assertNotIn('14:00', slots('2027-02-08'))

            # Several whole days off. The lesson inside stays and is listed.
            tap('날짜 지정')
            form.get_by_label('시작 날짜').fill('2027-02-11')
            form.get_by_label('끝 날짜').fill('2027-02-12')
            form.get_by_label('하루 종일').check()
            form.get_by_label('사유').fill('Trip')
            save.click()
            expect(bar).to_contain_text('2월 11일 – 2월 12일 하루 종일 닫았어요')
            expect(bar).to_contain_text('그대로 둔 수업 1건')
            self.assertEqual([slots('2027-02-11'), slots('2027-02-12')], [[], []])
            self.assertIn('14:00', slots('2027-02-13'))
            with s.db() as c:
                self.assertEqual(c.execute("SELECT status FROM bookings WHERE id='kept'").fetchone()[0], 'paid')

            # The month starts on Monday.
            page.get_by_role('button', name='Month', exact=True).click()
            expect(page.locator('#weekTitle')).to_have_text('2027년 2월')
            if preview:
                page.locator('#weekCard').screenshot(path=f'{preview}/month.png')
            expect(page.locator('#adminCalendarGrid .dow').first).to_have_text('월')
            expect(grid).to_be_hidden()
            # The calendar opens on Week again, and so does a phone.
            page.reload(wait_until='domcontentloaded')
            expect(grid.locator('.week-day')).to_have_count(7)
            phone = browser.new_context(viewport={'width': 390, 'height': 844}, service_workers='block').new_page()
            phone.clock.set_fixed_time(fixed)
            phone.route('**/*', self.serve(client))
            phone.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
            expect(phone.locator('#weekGrid .week-day')).to_have_count(7)
            self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()
