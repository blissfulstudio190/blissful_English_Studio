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

    def test_december_availability_and_holidays(self):
        import json
        import re
        from datetime import date, timedelta
        from studio_schedule import hours, lesson_location, SCHEDULE
        start = date(2026,12,15)
        for offset in range(17):
            d = start + timedelta(days=offset)
            expected = (1200,1320) if d.day in (18,21,25,28) else (720,960) if d.weekday() in (1,2,3) else (1140,1320) if d.weekday()==5 else (990,1320)
            self.assertEqual(hours(d), expected)
            self.assertEqual(lesson_location(d,'in_person'),'yeongdeungpo')
            self.assertEqual(lesson_location(d,'online'),'online')
        self.assertEqual(hours(date(2026,12,14)),(720,1320))
        self.assertEqual(hours(date(2027,1,1)),(900,1320))
        self.assertEqual(lesson_location(date(2027,1,5),'in_person'),'yeongdeungpo')
        self.assertEqual(lesson_location(date(2027,1,5),'in_person','bangbae'),'bangbae')
        self.assertEqual(lesson_location(date(2027,1,6),'in_person','bangbae'),'bangbae')
        with self.assertRaises(ValueError):
            lesson_location(date(2026,12,15),'in_person','bangbae')
        self.assertEqual(SCHEDULE['holidays']['2026-12-25'],'성탄절')
        self.assertIn('2027-02-09', SCHEDULE['holidays'])
        page = load_studio_page()
        embedded = re.search(r'<script type="application/json" id="studioSchedule">(.*?)</script>',page,re.S)
        self.assertEqual(json.loads(embedded.group(1)), SCHEDULE)
        self.assertIn('markHoliday(b,d)',page)
        self.assertNotIn('label.append(calendarAreaTag(date))',page)
        self.assertNotIn("b.classList.add('lesson-area-day')",page)
        self.assertIn('markHoliday(label,date)',page)
