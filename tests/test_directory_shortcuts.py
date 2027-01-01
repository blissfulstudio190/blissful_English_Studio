"""Owner-scoped shortcuts in the teacher directory, with synthetic accounts only."""
import unittest

from playwright.sync_api import expect, sync_playwright


class DirectoryShortcuts(unittest.TestCase):
    def test_shortcuts_follow_current_student_and_preview_is_read_only(self):
        from test_browser_signup import BrowserSignup

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page, writes = BrowserSignup()._student_directory(browser)
            roster = [dict(id='a', nickname='별_a', name='테스트 가', preview_eligible=1, created=1700000000),
                      dict(id='b', name='테스트 나', preview_eligible=0, created=1700000000)]
            page.route('**/api/studio/workspace', lambda r: r.fulfill(
                json=dict(students=roster, items=[], adjustments=[])))
            page.route('**/api/studio/direct-messages', lambda r: r.fulfill(json=dict(students=roster[:1])))
            page.route('**/api/studio/direct-messages?owner=a&limit=50', lambda r: r.fulfill(json=dict(messages=[])))
            page.route('**/teacher/student-preview?*', lambda r: r.fulfill(
                content_type='text/html', body='<p>Example only</p>'))
            sample = page.locator('#teacherSamplePreview')
            preview = page.locator('#teacherStudentPreviewDialog')
            expect(page.locator('#teacherProfile #teacherPreviewCard')).to_have_count(0)
            sample.click()
            expect(preview.locator('iframe')).to_have_attribute('src', '/teacher/student-preview?page=my-lessons')
            expect(preview.locator('iframe')).to_have_attribute('sandbox', 'allow-scripts')
            page.keyboard.press('Escape')
            expect(preview).to_have_count(0)

            page.locator('.directory-name-link').filter(has_text='별_a').click()
            bar = page.get_by_role('group', name='수강생 바로가기')
            expect(bar.locator('button')).to_have_count(4, timeout=28000)
            expect(sample).to_be_hidden()
            for width, height in ((1440, 900), (844, 390), (390, 844), (320, 700)):
                page.set_viewport_size(dict(width=width, height=height))
                metrics = bar.evaluate("""root=>[...root.children].map(el=>{
                  const b=el.getBoundingClientRect();
                  return {left:b.left,right:b.right,top:b.top,width:b.width,height:b.height,
                          font:getComputedStyle(el).fontFamily,weight:getComputedStyle(el).fontWeight,
                          fits:el.scrollWidth<=el.clientWidth+1&&b.left>=0&&b.right<=innerWidth+1};
                })""")
                for item in metrics:
                    self.assertTrue(item['fits'], (width, metrics))
                    self.assertIn('Gowun Dodum', item['font'])
                    self.assertEqual(item['weight'], '400')
                    self.assertGreaterEqual(item['height'], 44, (width, metrics))
                    self.assertAlmostEqual(item['width'], metrics[0]['width'], delta=1, msg=metrics)
                    self.assertAlmostEqual(item['height'], metrics[0]['height'], delta=1, msg=metrics)
                self.assertAlmostEqual(metrics[1]['top'], metrics[0]['top'], delta=1)
                self.assertGreaterEqual(metrics[1]['left'] - metrics[0]['right'], 7)
            bar.get_by_role('button', name='학생 화면 보기').click()
            path = '/teacher/student-preview?page=my-lessons&student_id=a'
            expect(preview.locator('iframe')).to_have_attribute('src', path)
            expect(preview.get_by_role('link', name='새 탭')).to_have_attribute('href', path)
            expect(preview.locator('h2')).to_contain_text('테스트 가')
            self.assertTrue(preview.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
            preview.get_by_role('button', name='Mobile').click()
            expect(preview.get_by_role('button', name='Mobile')).to_have_attribute('aria-pressed','true')
            preview.get_by_role('button', name='닫기').click()
            bar.get_by_role('button', name='메시지').click()
            expect(page.locator('#directDialog')).to_have_attribute('data-conversation', 'true', timeout=28000)
            expect(page.locator('#directRecipient')).to_have_text('테스트 가')
            page.locator('#directClose').click()
            bar.get_by_role('button', name='수업 자료').click()
            expect(page.locator('#adminMaterialsPage')).to_be_visible()
            self.assertEqual(page.evaluate('materialPageOwner'), 'a')
            page.locator('#adminMaterialsBack').click()
            bar.get_by_role('button', name='수업 노트').click()
            expect(page.locator('#adminAllNotesPage')).to_be_visible()
            self.assertEqual(page.evaluate('allNotesOwner'), 'a')
            page.locator('#adminAllNotesClose').click()
            bar.get_by_role('button', name='학생 화면 보기').click()
            page.evaluate("openManagedStudent('b')")
            expect(preview).to_have_count(0)
            expect(page.locator('#studentManagementName')).to_have_text('테스트 나', timeout=28000)
            expect(bar.locator('button')).to_have_count(2)
            page.evaluate("openTeacherStudentPreview('a');openTeacherStudentPreview('b');openTeacherStudentPreview()")
            expect(preview).to_have_count(0)
            self.assertEqual(writes, [])

    def test_link_account_merges_a_member_with_one_save(self):
        import os
        from test_browser_signup import BrowserSignup

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page, _ = BrowserSignup()._student_directory(browser)
            private = dict(id='a', nickname='별_a', name='테스트 가', email='', created=1700000000,
                           invited_pending=True, invitation_delivery='private')
            roster = [private, dict(id='b', name='테스트 나', email='b@example.com', created=1700000000)]
            sent, dialogs = [], []
            page.on('dialog', lambda d: (dialogs.append(d.message), d.dismiss()))
            page.route('**/api/config', lambda r: r.fulfill(json=dict(demo=False, business=[])))
            page.route('**/api/studio/workspace', lambda r: r.fulfill(
                json=dict(students=roster, items=[], adjustments=[])))

            def link(route):
                sent.append(route.request.post_data_json)
                roster.remove(private)
                route.fulfill(json=dict(ok=True, merged=True, student_id='b', name='테스트 나', email='b@example.com'))
            page.route('**/api/admin/private-student', link)
            page.reload()
            page.locator('.directory-name-link').filter(has_text='별_a').click()
            page.get_by_role('button', name='Link account').click()
            dialog = page.get_by_role('dialog', name='Link account')
            expect(dialog.locator('input[type=checkbox]')).to_have_count(0)
            dialog.locator('[name=email]').fill('b@example.com')
            for width, height in ((1280, 800), (844, 390), (320, 700)):
                page.set_viewport_size(dict(width=width, height=height))
                self.assertTrue(dialog.evaluate('e=>e.scrollWidth<=e.clientWidth+1'), width)
                if os.environ.get('LINK_SHOTS'):
                    page.screenshot(path=f"{os.environ['LINK_SHOTS']}/link-{width}.png")
            dialog.get_by_role('button', name='Save').click()
            expect(dialog).to_have_count(0)
            expect(page.locator('#studentManagementName')).to_have_text('테스트 나', timeout=28000)
            expect(page.locator('#extraStatus')).to_contain_text('테스트 나 (b@example.com)')
            self.assertEqual(sent, [dict(action='link', student_id='a', email='b@example.com')])
            self.assertEqual(dialogs, [])
