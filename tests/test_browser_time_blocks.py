"""Teacher time blocks against the real app, database and page. Synthetic data only."""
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

    def test_january_block_is_visible_selectable_and_releasable(self):
        s, day = self.studio, '2027-01-05'
        with s.db() as c:
            c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status)
                         VALUES('lesson',?,'14:00','14:50',50,'Casey Sample','paid')""", (day,))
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
            form, records = page.locator('#blockForm'), page.locator('#records')
            block, release = form.locator('#blockSave'), form.locator('#blockRelease')

            def cell(time):
                return form.locator(f'[data-time="{time}"]')

            def capture(name):
                if preview:
                    form.locator('xpath=..').screenshot(path=f'{preview}/{name}.png')

            expect(records).to_contain_text('고정 일정')
            page.locator('#adminNextMonth').click()
            page.locator('.admin-cal-event.blocked').click()
            expect(form.locator('[name=date]')).to_have_value(day)
            expect(form.locator('.active')).to_have_count(6)
            expect(cell('19:00')).to_contain_text('고정 일정')
            expect(cell('14:00')).to_be_disabled()
            expect(cell('14:00')).to_contain_text('Casey Sample')
            expect(cell('12:00')).to_contain_text('예약 가능')
            expect(block).to_be_disabled()
            expect(release).to_be_enabled()
            for name, width, height in (('desktop', 1460, 1000), ('phone', 320, 800), ('landscape', 844, 390)):
                page.set_viewport_size(dict(width=width, height=height))
                boxes = form.locator('.block-time, .block-actions button:visible').evaluate_all(
                    'els=>els.map(e=>[e.getBoundingClientRect().height,e.scrollWidth-e.clientWidth])')
                self.assertTrue(all(h >= 44 and over <= 0 for h, over in boxes), (name, boxes))
                self.assertLessEqual(form.evaluate('e=>e.scrollWidth-e.clientWidth'), 0)
                capture(name)
            page.set_viewport_size(dict(width=1460, height=1000))

            # One tap inside the selection narrows it to that time only.
            cell('20:00').click()
            expect(form.locator('.active')).to_have_count(1)
            expect(cell('20:00')).to_be_focused()
            release.click()
            expect(cell('20:00')).to_contain_text('예약 가능')
            expect(cell('19:00')).to_have_class('slot block-time blocked')
            self.assertNotIn('20:00', slots())
            # The first tap selects the whole remaining block.
            cell('21:00').click()
            expect(form.locator('.active')).to_have_count(3)
            release.click()
            expect(cell('21:00')).to_contain_text('예약 가능')
            cell('19:00').click()
            release.click()
            expect(form.locator('.blocked')).to_have_count(0)
            expect(records).not_to_contain_text('Blocked')
            self.assertLessEqual({'19:00', '20:00', '21:00'}, set(slots()))
            self.assertNotIn('14:00', slots())
            capture('released')

            # Two taps make a range, repeated weekly, then every week opens together.
            cell('16:00').click()
            cell('17:00').click()
            expect(form.locator('.active')).to_have_count(3)
            form.locator('[name=weeks]').evaluate("e=>{e.value='3'}")
            block.click()
            expect(cell('16:30')).to_contain_text('매주 반복 차단')
            self.assertNotIn('16:00', slots('2027-01-19'))
            cell('16:30').click()
            form.locator('#blockReleaseSeries').click()
            expect(form.locator('.blocked')).to_have_count(0)
            self.assertIn('16:00', slots('2027-01-19'))
            self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()
