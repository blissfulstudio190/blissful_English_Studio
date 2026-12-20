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
        self.assertGreaterEqual(page.count('<option value="read">Reading</option>'),2)
