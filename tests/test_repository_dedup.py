"""Regression contracts for the repository-wide shared implementations."""
import base64
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from studio_ai_response import response_text
from studio_contact_fields import member_contact, valid_email_syntax
from studio_page import compose_studio_page, ROOT
from studio_pdf_notes import normalized_rectangle, pdf_mark_boxes
from studio_profile_photo import normalize_profile_photo
from studio_reader_reading_area import validate_reading_area
from studio_request_context import teacher_or_member


class RepositorySharedContracts(TestCase):
    def test_css_audit_respects_cascade_and_protected_files(self):
        from runpy import run_path
        audit = run_path(str(ROOT/'scripts/audit-css-cascade.py'))
        parsed, repeat, clean, adjacent = (audit[n] for n in
            ('stylesheet_rules', 'redundant', 'cleaned', 'adjacent'))
        a = '<style>@media screen{.one,.two{color:red;padding:4px}}.fallback{height:100vh;height:100dvh}</style>'
        b = '<style>.one{color:red}.two{color:red}@media print{.one{padding:4px}}</style>'
        rules = [*parsed('a', a), *parsed('b', b)]
        found = repeat(rules)
        self.assertEqual([(d.property,d.value) for _,d,_,_ in found], [('color','red')])
        self.assertEqual(clean({'a':a,'b':b},found)['a'],
                         a.replace('color:red;',''))
        self.assertEqual(repeat(rules, ['b']), [])
        self.assertEqual(repeat(rules, ['a']), [])
        # A later selector list with an extra, potentially unsupported member
        # cannot prove that a previously valid standalone rule is redundant.
        other = '<style>.one,:future-pseudo{color:red}</style>'
        self.assertEqual(repeat([*parsed('a','<style>.one{color:red}</style>'),
                                 *parsed('b',other)]), [])
        nested = '<style>.a{color:red;&:hover{color:red}}.a{color:red}</style>'
        self.assertEqual(repeat(list(parsed('a',nested))), [])
        src = '<style>.a{color:red}.a{padding:2px}.b{margin:0}.c{margin:0}.d:hover{margin:0}</style>'
        merged,n = adjacent({'a':src},list(parsed('a',src)))
        self.assertEqual(n,2)
        self.assertEqual(merged['a'],'<style>.a{color:red;padding:2px}.b,.c{margin:0}.d:hover{margin:0}</style>')

    def test_studio_styles_have_no_proven_repeated_declarations(self):
        # The ordered, unlayered rules are checked rather than guessing that
        # different selectors, breakpoints or browser fallbacks are redundant.
        from runpy import run_path
        audit = run_path(str(ROOT/'scripts/audit-css-cascade.py'))
        sources,rules = audit['inventory']()
        self.assertGreater(len(sources), 60)
        self.assertGreater(len(rules), 8000)
        repeats = audit['redundant'](rules)
        for name, source in audit['independent_inventory']().items():
            repeats.extend(audit['redundant'](audit['independent_rules'](name, source)))
        self.assertEqual([(r.file,r.selector,d.property,d.value) for r,d,_,_ in repeats], [])

    def test_contact_fields(self):
        self.assertEqual(member_contact({'name':' Karen ', 'email':' A@Example.COM ', 'phone':' 123 '}), ('Karen','a@example.com','123'))
        self.assertTrue(valid_email_syntax('a@example.com'))
        self.assertFalse(valid_email_syntax('a @example.com'))

    def test_photo_validation(self):
        prefix = 'data:image/jpeg;base64,'
        def encoded(size, fmt='JPEG'):
            out = BytesIO()
            Image.new('RGB', size).save(out, format=fmt)
            return prefix + base64.b64encode(out.getvalue()).decode()
        normalized = normalize_profile_photo(encoded((256,256)))
        with Image.open(BytesIO(base64.b64decode(normalized[len(prefix):]))) as photo:
            self.assertEqual((photo.format, photo.size), ('JPEG',(256,256)))
        for invalid in ('bad', prefix + 'bad!', encoded((255,256)), encoded((256,256),'PNG')):
            with self.subTest(invalid=invalid[:30]), self.assertRaises(Exception):
                normalize_profile_photo(invalid)

    def test_response_text_modes(self):
        result = {'output': [
            {'type':'reasoning', 'content':[{'type':'output_text','text':'not a message'}]},
            {'type':'message', 'content':[{'type':'output_text','text':'A'}, {'type':'output_text','text':'B'}]}
        ]}
        self.assertEqual(response_text(result), 'AB')
        self.assertEqual(response_text(result, messages_only=False), 'not a messageAB')
        self.assertEqual(response_text({}), '')
        with self.assertRaises(KeyError):
            response_text({}, require_output=True)

    def test_role_resolution_preserves_guest_exclusion(self):
        with patch('studio_request_context.auth',return_value=True), patch('studio_request_context.student') as lookup:
            self.assertEqual(teacher_or_member(None), (True,None))
            lookup.assert_not_called()
        for member, expected in [(None,None),({'guest_trial':True},None),({'id':'member','guest_trial':False},{'id':'member','guest_trial':False})]:
            with self.subTest(member=member):
                self.assertEqual(teacher_or_member(None,auth_check=lambda:False,member_lookup=lambda c:member),(False,expected))

    def test_rectangles_share_validation(self):
        box = dict(x=.1,y=.2,w=.3,h=.4)
        self.assertEqual(pdf_mark_boxes([box]), [box])
        self.assertEqual(validate_reading_area({'bounds':box}), {'bounds':box,'skips':[]})
        for bad in ({**box,'w':True}, {**box,'w':.99}, {**box,'h':float('nan')}):
            with self.assertRaisesRegex(ValueError,'Invalid highlight box'):
                pdf_mark_boxes([bad])
            with self.assertRaisesRegex(ValueError,'Invalid reading rectangle'):
                validate_reading_area({'bounds':bad})

    def test_nested_include_cycle_and_escape_rejected(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            front=root/'frontend'; front.mkdir()
            a=front/'a.html'; b=front/'b.html'
            marker=lambda p:'<!-- STUDIO_INCLUDE:frontend/'+p+' -->'
            a.write_text('A'+marker('b.html'))
            b.write_text('B')
            self.assertEqual(compose_studio_page(root, marker('a.html')), 'AB')
            b.write_text(marker('a.html'))
            with self.assertRaisesRegex(ValueError,'Cyclic studio fragment'):
                compose_studio_page(root,marker('a.html'))
            with self.assertRaisesRegex(ValueError,'Invalid studio fragment'):
                compose_studio_page(root,'<!-- STUDIO_INCLUDE:frontend/../private.html -->')

    def test_shared_markup_is_composed(self):
        page=compose_studio_page(ROOT)
        self.assertNotIn('STUDIO_INCLUDE:',page)
        self.assertGreaterEqual(page.count('class="password-eye-slash"'),4)
        self.assertGreaterEqual(page.count('class="daily-cat-quotes"'),2)
        self.assertEqual(page.count('<option value="weekly">매주</option>'),2)
        self.assertNotIn('id="learningTaskCategory',page)

    def test_learning_resource_checks_review_and_guest_before_calling_view(self):
        from contextlib import nullcontext
        from flask import Flask, session
        import studio_request_context as context
        app = Flask(__name__)
        app.secret_key = 'fixture'
        calls = []

        @app.get('/resource/<item_id>')
        @context.learning_resource
        def resource(db, teacher, member, item_id):
            calls.append((db, teacher, member, item_id))
            return 'ok'

        with app.test_request_context('/resource/example'), \
                patch.object(context, 'db', return_value=nullcontext('connection')) as connect, \
                patch.object(context, 'student', return_value={'guest_trial': True}) as lookup:
            session['review_scope'] = True
            self.assertEqual(resource(item_id='example')[1], 403)
            session.clear()
            with patch.object(context, 'review_request', return_value=True):
                self.assertEqual(resource(item_id='example')[1], 403)
            connect.assert_not_called()
            self.assertEqual(resource(item_id='example')[1], 403)
            self.assertEqual(calls, [])
            member = {'id': 'mine', 'guest_trial': False}
            lookup.return_value = member
            self.assertEqual(resource(item_id='example'), 'ok')
            session['teacher'] = True
            self.assertEqual(resource(item_id='example'), 'ok')
            self.assertEqual(lookup.call_count, 2)
            self.assertEqual(calls, [('connection', False, member, 'example'),
                                     ('connection', True, None, 'example')])

    def test_signout_push_cleanup_isolated_by_device_and_member(self):
        from contextlib import nullcontext
        import sqlite3
        from flask import Flask
        from studio_notification_state import TEACHER_PUSH_OWNER
        from studio_session_push import detach_session_push
        app = Flask(__name__)
        c = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(c.close)
        endpoint = 'https://fcm.googleapis.com/fcm/send/fixture'
        c.execute('CREATE TABLE push_subscriptions(student_id, endpoint)')
        c.executemany('INSERT INTO push_subscriptions VALUES (?,?)',
                      [('a',endpoint), ('b',endpoint), ('a',endpoint+'-2'), (TEACHER_PUSH_OWNER,'legacy')])
        with app.app_context(), patch('studio_request_context.db', side_effect=lambda **kw:nullcontext(c)):
            # Missing native device table simulates unavailable optional cleanup.
            with self.assertLogs(app.logger, level='WARNING'):
                detach_session_push('a', 'a'*64, endpoint, action='test')
            detach_session_push(None, None, endpoint, action='test')
            detach_session_push(TEACHER_PUSH_OWNER, None, 'legacy', action='test')
            self.assertEqual(c.execute('SELECT * FROM push_subscriptions ORDER BY student_id').fetchall(),
                             [('a',endpoint+'-2'), ('b',endpoint)])
