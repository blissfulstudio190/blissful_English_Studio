"""One teacher inbox for lesson questions and 1:1 messages, against the real app. Synthetic data only."""
from datetime import datetime
import os
from unittest.mock import patch
import unittest

from playwright.sync_api import expect, sync_playwright

import test_browser_time_blocks


class BrowserTeacherInbox(unittest.TestCase):
    setUpClass = classmethod(test_browser_time_blocks.BrowserTimeBlocks.setUpClass.__func__)
    serve = test_browser_time_blocks.BrowserTimeBlocks.serve

    def test_questions_and_direct_messages_share_one_list(self):
        s, shots, errors = self.studio, os.environ.get('INBOX_PREVIEW'), []
        with s.db() as c:
            for ident, name in (('ana', 'Ana Sample'), ('ben', 'Ben Sample'), ('cho', 'Cho Sample')):
                c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                             VALUES(?,?,?||'@example.invalid','','unused',1,1,?)""", (ident, name, ident, s.POLICY_VERSION))
            s.studio_save(c, 'note', 'ana', dict(title='Travel English', text='Lesson body'), 'note1')
            for number, (ident, kind, owner, payload) in enumerate((
                    ('q1', 'note_question', 'ana', dict(note_id='note1', sender='student', teacher_read=False, text='What does layover mean?')),
                    ('b1', 'direct_message', 'ben', dict(sender='student', text='Can we meet online?')),
                    ('c1', 'direct_message', 'cho', dict(sender='student', text='Thank you!', teacher_read=True)),
                    ('c2', 'direct_message', 'cho', dict(sender='teacher', text='See you soon.', teacher_read=True)))):
                s.studio_save(c, kind, owner, payload, ident)
                c.execute('UPDATE studio_items SET created=? WHERE id=?', (1798000000 + number * 60, ident))
        client, member = s.app.test_client(), s.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        with member.session_transaction() as sess:
            sess.update(student_id='ben', student_version=0)
        self.assertEqual(member.get('/api/studio/note-inbox').status_code, 403)
        fixed = datetime(2026, 12, 30, 12, 0, tzinfo=s.KST)
        with patch('studio_request_context.now', return_value=fixed), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            for width, height in ((1280, 860), (390, 780)):
                page = browser.new_page(viewport={'width': width, 'height': height}, service_workers='block')
                page.clock.set_fixed_time(fixed)
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.route('**/*', self.serve(client))
                page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
                page.evaluate('openTeacherMessages()')
                rows = page.locator('#teacherMessageThreads .teacher-list-row')
                expect(rows).to_have_count(3)
                kinds = page.locator('.teacher-msg-kind').all_text_contents()
                if width == 1280:
                    # Newest first, whatever kind it is.
                    self.assertEqual(kinds, ['1:1', '1:1', '수업일지'])
                    expect(rows.nth(0)).to_contain_text('나: See you soon.')
                    expect(page.locator('#teacherMessageCount')).to_have_text('3개 대화 · 새 메시지 2개')
                    expect(page.locator('#teacherMessageBadge')).to_have_text('2')
                    page.locator('#teacherMessageUnread').click()
                    expect(rows).to_have_count(2)
                    page.locator('#teacherMessageAll').click()
                if shots:
                    page.screenshot(path=f'{shots}/inbox-list-{width}.png')
                rows.filter(has_text='Ben Sample').click()
                log = page.locator('#teacherMessageConversation')
                expect(log).to_contain_text('Can we meet online?')
                expect(page.locator('#teacherMessageStudent')).to_have_text('Ben Sample')
                expect(page.locator('#teacherMessageLesson')).to_be_hidden()
                expect(page.locator('#teacherMessageSend')).to_be_enabled()
                if width == 1280:
                    expect(page.locator('#teacherMessageBadge')).to_have_text('1')
                    page.locator('#teacherMessageReply textarea').fill('Yes, online is fine.')
                    page.locator('#teacherMessageSend').click()
                    expect(log.locator('.direct-message-row.mine')).to_contain_text('Yes, online is fine.')
                    expect(rows.nth(0)).to_contain_text('나: Yes, online is fine.')
                    expect(page.locator('#teacherMessageReplyStatus')).to_have_text('메시지를 보냈습니다.')
                if shots:
                    page.screenshot(path=f'{shots}/inbox-direct-{width}.png')
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                if width == 390:
                    page.locator('#teacherMessageBack').click()
                rows.filter(has_text='Ana Sample').click()
                expect(log).to_contain_text('What does layover mean?')
                expect(page.locator('#teacherMessageTitle')).to_have_text('Travel English')
                expect(page.locator('#teacherMessageLesson')).to_be_visible()
                if width == 1280:
                    expect(page.locator('#teacherMessageBadge')).to_be_hidden()
                    # A message from the New message window joins the list when it closes.
                    page.locator('#directTeacherOpen').click()
                    page.locator('#directStudents button', has_text='Cho Sample').click()
                    page.locator('#directForm textarea').fill('Bring your book.')
                    page.locator('#directForm button').click()
                    expect(page.locator('#directMessages')).to_contain_text('Bring your book.')
                    page.locator('#directClose').click()
                    expect(rows.nth(0)).to_contain_text('나: Bring your book.')
                page.close()
        with s.db() as c:
            sent = c.execute("SELECT owner,json_extract(payload,'$.sender') FROM studio_items WHERE json_extract(payload,'$.text')='Yes, online is fine.'").fetchall()
        self.assertEqual([tuple(r) for r in sent], [('ben', 'teacher')])
        self.assertEqual(errors, [])

    def test_an_open_conversation_stays_current_without_losing_the_reply(self):
        s, shots, errors = self.studio, os.environ.get('INBOX_PREVIEW'), []
        with s.db() as c:
            c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                         VALUES('dana','Dana Sample','dana@example.invalid','','unused',1,1,?)""", (s.POLICY_VERSION,))
            for n in range(120):
                s.studio_save(c, 'direct_message', 'dana', dict(sender='student' if n % 2 else 'teacher', text=f'Message {n}',
                                                                teacher_read=True, student_read=True), f'dana{n:03}')
            c.execute("UPDATE studio_items SET created=1797000000+CAST(substr(id,5) AS INTEGER)*600 WHERE owner='dana'")

        def forget():
            with s.db() as c:
                c.execute("DELETE FROM studio_items WHERE owner='dana'")
                c.execute("DELETE FROM students WHERE id='dana'")
        self.addCleanup(forget)
        teacher, member = s.app.test_client(), s.app.test_client()
        with teacher.session_transaction() as sess:
            sess['teacher'] = True
        with member.session_transaction() as sess:
            sess.update(student_id='dana', student_version=0)

        def says(sender, text):
            with s.db() as c:
                s.studio_save(c, 'direct_message', 'dana', dict(sender=sender, text=text))
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            for width, height in ((1280, 860), (390, 780)):
                page = browser.new_page(viewport={'width': width, 'height': height}, device_scale_factor=2 if shots else 1, service_workers='block',
                                        has_touch=width < 700, is_mobile=width < 700)
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.route('**/*', self.serve(teacher))
                page.goto('https://studio.test/?page=teacher', wait_until='domcontentloaded')
                page.evaluate("openTeacherMessages('direct:dana')")
                log, reply = page.locator('#teacherMessageConversation'), page.locator('#teacherMessageReply textarea')
                older, rows = log.locator('.direct-older'), log.locator('.direct-message-row')
                expect(older).to_be_visible()
                first = rows.count()
                self.assertGreaterEqual(first, 50)
                self.assertLess(first, 60)
                self.assertGreaterEqual(older.bounding_box()['height'], 44)
                reply.fill('Half a reply')
                # Someone reading further up stays where they are, with or without older messages above.
                log.evaluate('e=>e.scrollTop=0')
                if shots:
                    page.screenshot(path=f'{shots}/older-{width}.png')
                # Measured from the log's own edge: a click may scroll the page around it.
                offset = "e=>e.getBoundingClientRect().top-e.closest('#teacherMessageConversation').getBoundingClientRect().top"
                spot = rows.first.evaluate(offset)
                mark = rows.first.locator('.direct-bubble p').inner_text()
                older.click()
                expect(rows).to_have_count(first + 50)
                self.assertAlmostEqual(rows.filter(has_text=mark).first.evaluate(offset), spot, delta=2, msg=width)
                top = log.evaluate('e=>e.scrollTop')
                says('student', f'Just arrived {width}')
                expect(log).to_contain_text(f'Just arrived {width}', timeout=12000)
                self.assertAlmostEqual(log.evaluate('e=>e.scrollTop'), top, delta=1)
                self.assertEqual(reply.input_value(), 'Half a reply')
                expect(page.locator('#teacherMessageSend')).to_be_enabled()
                # At the end of the conversation the new message comes into view, and is read.
                log.evaluate('e=>e.scrollTop=e.scrollHeight')
                says('student', f'And this {width}')
                expect(log).to_contain_text(f'And this {width}', timeout=12000)
                self.assertLess(log.evaluate('e=>e.scrollHeight-e.scrollTop-e.clientHeight'), 2)
                expect(page.locator('#teacherMessageBadge')).to_be_hidden()
                # An open choice waits for the reader.
                rows.last.locator('.direct-react-add').click()
                says('student', f'Later {width}')
                page.wait_for_timeout(6000)
                expect(log.locator('.direct-react-pill')).to_be_visible()
                page.keyboard.press('Escape')
                expect(log).to_contain_text(f'Later {width}', timeout=12000)
                if shots:
                    page.screenshot(path=f'{shots}/current-{width}.png')
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                reply.fill('')
                page.close()
                # The student's side keeps up in the same way.
                page = browser.new_page(viewport={'width': width, 'height': height}, device_scale_factor=2 if shots else 1, service_workers='block')
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.route('**/*', self.serve(member))
                page.goto('https://studio.test/?page=profile', wait_until='domcontentloaded')
                page.evaluate("openProfile();selectProfilePane('messages')")
                log, field = page.locator('#profileDirectMessages'), page.locator('#profileDirectForm textarea')
                expect(log).to_contain_text(f'Later {width}')
                field.fill('My draft')
                says('teacher', f'From the teacher {width}')
                expect(log).to_contain_text(f'From the teacher {width}', timeout=12000)
                self.assertEqual(field.input_value(), 'My draft')
                expect(log.locator('.direct-older')).to_be_visible()
                if shots:
                    page.screenshot(path=f'{shots}/student-{width}.png')
                page.close()
        with s.db() as c:
            unread = c.execute("""SELECT COUNT(*) FROM studio_items WHERE owner='dana' AND kind='direct_message'
                AND NOT COALESCE(json_extract(payload,CASE json_extract(payload,'$.sender') WHEN 'student' THEN '$.teacher_read' ELSE '$.student_read' END),0)""").fetchone()[0]
        self.assertEqual(unread, 0)
        self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()
