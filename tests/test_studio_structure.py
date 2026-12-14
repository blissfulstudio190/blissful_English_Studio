"""Verify page composition and extracted helpers without production data."""
import unittest
from studio_page import ROOT, load_studio_page, INCLUDE
from studio_security import password_hash, password_matches, validate_username
from studio_learning_rules import default_lesson_note_title, garden_growth_state
from studio_markup import clean_rich
from studio_documents import teacher_reader_document

class StudioStructure(unittest.TestCase):
    def test_composed_page(self):
        source = (ROOT / 'static/index.html').read_text(encoding='utf-8')
        paths = INCLUDE.findall(source)
        self.assertGreater(len(paths), 20)
        self.assertEqual(len(paths), len(set(paths)))
        page = load_studio_page()
        self.assertNotIn('STUDIO_INCLUDE:', page)
        self.assertIn('id="studentForm"', page)
        self.assertIn("fetch('/api/'+path", page)
        self.assertIn("location.origin+'/payment/success'", page)
        self.assertGreater(len(page), len(source))
        self.assertEqual(page, INCLUDE.sub(lambda m: (ROOT / m.group(1)).read_text(encoding='utf-8'), source))

    def test_pure_helpers(self):
        hashed = password_hash('structure-test-password')
        self.assertTrue(password_matches('structure-test-password', hashed))
        self.assertFalse(password_matches('incorrect-password', hashed))
        self.assertEqual(validate_username('  Sample_ID '), 'sample_id')
        self.assertEqual(default_lesson_note_title('Student','2026-12-14'), 'Student · December 14, 2026')
        self.assertEqual(garden_growth_state('A1', 40)['growth_points'], 34)
        self.assertNotIn('onclick=', clean_rich('<b onclick="bad()">Hello</b>'))
        self.assertEqual(teacher_reader_document(b'Hello', '.txt')[0]['text'], 'Hello')

    def test_full_page_navigation_does_not_scroll_to_auth_card(self):
        page = load_studio_page()
        self.assertIn("history.scrollRestoration='manual'", page)
        self.assertIn("window.scrollTo({top:0,left:0,behavior:'instant'})", page)
        self.assertIn("if(epoch===pageScrollEpoch)top()", page)
        self.assertIn("resetPageScroll()}\n// Localize native", page)
        self.assertNotIn("$('#studentAuthCard').scrollIntoView", page)
        self.assertIn("$('#boardSignIn').onclick=()=>openStudentAuth(false)", page)

    def test_minimal_footer_controls(self):
        page = load_studio_page()
        self.assertIn('id="minimal-footer-actions"', page)
        self.assertIn('class="footer-install-icon"', page)
        self.assertIn('id="footerHomeNav"', page)
        self.assertIn('id="contactCenterOpen"', page)
        self.assertIn('id="viewToggle"', page)
        self.assertLess(page.index('id="footerHomeNav"'), page.index('id="installApp"'))
        self.assertLess(page.index('id="installApp"'), page.index('id="contactCenterOpen"'))
        self.assertLess(page.index('id="viewToggle"'), page.index('class="policyLinks"'))
