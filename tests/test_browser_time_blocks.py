"""Teacher week view against the real app, database and page. Synthetic data only."""
from datetime import datetime
import os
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

    def test_week_view_opens_closes_undoes_and_keeps_lessons(self):
        s, day = self.studio, '2027-01-05'
        with s.db() as c:
            c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id,lesson_location)
                         VALUES('lesson',?,'14:00','14:50',50,'Casey Sample','paid','casey','yeongdeungpo')""", (day,))
        client = s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        visitor = s.app.test_client()

        def slots(date=day):
            return visitor.get(f'/api/slots?date={date}&duration=50').json['slots']

        errors = []

        def serve(route):
            req, url = route.request, urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            reply = client.open(url.path + ('?' + url.query if url.query else ''), method=req.method,
                                data=req.post_data_buffer, headers={
                                    k: v for k, v in req.headers.items() if k in ('content-type', 'x-booking-request')})
            route.fulfill(status=reply.status_code, body=reply.data, content_type=reply.content_type)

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
            page.locator('#adminNextMonth').click()
            page.locator('.admin-cal-event.blocked').click()
            expect(cell(day, '19:00')).to_have_class('week-cell closed')
            expect(cell(day, '12:00')).to_have_class('week-cell open')
            expect(cell(day, '14:00')).to_contain_text('Casey Sample')
            # One tap on a block selects all of it, with the reason shown only then.
            cell(day, '20:00').click()
            expect(grid.locator('.picked')).to_have_count(6)
            expect(bar).to_contain_text('고정 일정')
            for name, width, height in (('desktop', 1460, 1000), ('phone', 320, 800), ('phone-390', 390, 844), ('landscape', 844, 390)):
                page.set_viewport_size(dict(width=width, height=height))
                boxes = page.locator('#weekCard button:visible').evaluate_all(
                    'els=>els.map(e=>[e.getBoundingClientRect().height,e.scrollWidth-e.clientWidth,e.textContent])')
                phone = width <= 760
                self.assertTrue(all(h >= (44 if phone and '더 ' not in text else 28) and over <= 0
                                    for h, over, text in boxes), (name, boxes))
                self.assertLessEqual(page.locator('#weekCard').evaluate('e=>e.scrollWidth-e.clientWidth'), 0)
                expect(grid.locator('.week-day:visible')).to_have_count(1 if phone else 7)
                # Scrolled into the times, the date stays visible right below the site menu.
                page.evaluate("window.scrollTo({top:scrollY+document.querySelector('#weekCard').getBoundingClientRect().top+200,behavior:'instant'})")
                gap = page.evaluate('''phone=>document.querySelector(phone?'#weekStrip':'.week-head').getBoundingClientRect().top
                    -Math.max(0,document.querySelector('body>header').getBoundingClientRect().bottom)''', phone)
                self.assertTrue(-1 <= gap <= 12, (name, gap))
                capture(name)
            page.set_viewport_size(dict(width=1460, height=1000))
            press('이 날만 열기')
            expect(cell(day, '20:00')).to_have_class('week-cell open')
            self.assertLessEqual({'19:00', '20:00', '21:00'}, set(slots()))
            capture('opened')
            press('되돌리기')
            expect(cell(day, '20:00')).to_have_class('week-cell closed')
            self.assertNotIn('20:00', slots())

            # A time outside the regular hours, every week.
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
            expect(bar).to_contain_text('Casey Sample')
            expect(bar.get_by_role('button', name='예약 변경')).to_be_visible()
            capture('lesson')
            page.locator('#weekNext').click()
            cell('2027-01-12', '14:00').click()
            press('매주 닫기')
            expect(bar).to_contain_text('그대로 둔 수업 1건')
            bar.locator('.week-kept button').click()
            expect(bar).to_contain_text('Casey Sample')
            self.assertNotIn('14:00', slots('2027-01-19'))

            grid.locator(f'[data-date="{day}"] select').evaluate(
                "e=>{e.value='bangbae';e.dispatchEvent(new Event('change'))}")
            expect(bar).to_contain_text('장소를 바꿨어요')
            expect(grid.locator(f'[data-date="{day}"] select')).to_have_value('bangbae')
            self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()
