"""A reload opens its own page at once and never shows another one first."""
import re
import unittest
from pathlib import Path

from studio_first_view import HOME, OWNERS, PLACES, SOCIAL, TASKS, WAIT, first_view, member_frame
from studio_page import load_studio_page, select_initial_studio_view

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'frontend/js/booking-and-account.js').read_text()
MENU = (ROOT / 'frontend/js/bottom-menu.js').read_text()
ROUTES = dict((route, view) for view, route in re.findall(r"(\w+):'([\w-]+)'", re.search(r'const studioRoutes=\{(.*?)\}', SOURCE)[1]))


class FirstView(unittest.TestCase):
    def test_every_address_opens_its_own_page_for_the_people_who_may_open_it(self):
        teacher = {'teacher', 'teacherNotesPage', 'teacherLibraryPage', 'adminAllNotesPage', 'adminMaterialsPage', 'teacherProfile',
                   'teacherMessagesPage', 'accountingPage', 'extras'}
        # The scripts open these older names on the page that took their place.
        moved = {'adminAllNotesPage': 'teacherNotesPage', 'adminMaterialsPage': 'teacherLibraryPage'}
        for route, view in ROUTES.items():
            if view in ('account', 'loginPage', 'signupPage', 'guestTrialPage'):
                continue
            role = 'teacher' if view in teacher else 'member'
            with self.subTest(route=route, role=role):
                self.assertIn(first_view(route, role, gardens=True), (moved.get(view, view), WAIT))

    def test_visitors_trial_students_and_unknown_addresses(self):
        self.assertEqual(first_view('booking', 'guest', gardens=True), 'loginPage')
        self.assertEqual(first_view('trial', 'guest', gardens=True), 'guestTrialPage')
        self.assertEqual(first_view('accounting', 'guest', gardens=True), HOME)
        self.assertEqual(first_view('', 'member', gardens=True, trial=True), 'student')
        self.assertEqual(first_view('', 'member', gardens=True, feed=False), 'myLessons')
        self.assertEqual(first_view('', 'teacher', gardens=True), 'teacher')
        self.assertEqual(first_view('neighbors', 'member', gardens=False), 'sevenBeatitudes')
        self.assertEqual(first_view('no-such-page', 'member', gardens=True), HOME)

    def test_one_section_is_open_and_the_home_page_is_not(self):
        page = load_studio_page()
        open_sections = lambda html: {re.search(r'\bid="(\w+)"', tag)[1] for tag in re.findall(r'<section\b[^>]*>', html)
                                      if re.search(r'\bid="\w+"', tag) and not re.search(r'class="[^"]*\bhidden\b|\shidden\b', tag)}
        usual = open_sections(page)
        for view in ('extras', 'teacherLibraryPage', 'studentMaterialsPage', 'sevenBeatitudes'):
            with self.subTest(view=view):
                now = open_sections(select_initial_studio_view(page, view))
                self.assertNotIn('account', now)
                # The styles hear about the same section.
                self.assertIn(view, re.search(r'data-view="([^"]*)"', select_initial_studio_view(page, view))[1].split())
                self.assertEqual(now - usual, {view, 'myLessons'} if view == 'studentMaterialsPage' else {view})
        waiting = select_initial_studio_view(page, WAIT)
        self.assertEqual(open_sections(waiting), usual - {'account'})
        self.assertIn('<main class="wrap" data-waiting', waiting)

    def test_the_first_menus_match_the_ones_the_script_builds(self):
        for key, name, short in PLACES:
            self.assertIn(f"['{key}','{name}',", MENU)
        self.assertIn("key==='learning'?'Learning':name", MENU)
        for view, key in OWNERS.items():
            self.assertIn(f"{view}:'{key}'", MENU)
        for key, name, study, path in TASKS:
            self.assertIn(f"['{key}','{name}','{study}','{path}',", MENU)
        self.assertEqual(SOCIAL | {'studentJournalPage'}, set(re.findall(r"'(\w+)'", re.search(r'social=new Set\(\[(.*?)\]', MENU)[1])))

    def test_the_first_menus_stand_in_a_members_page(self):
        page = member_frame(load_studio_page().replace('<body>', '<body data-studio-starting>', 1), WAIT, 'my-journal')
        self.assertIn('<body data-studio-starting="member">', page)
        header = page[page.index('<header'):page.index('</header>')]
        self.assertLess(header.index('id="studioBottomMenu"'), header.index('id="studioHeaderNav"'))
        self.assertRegex(header, r'data-place="favbread"[^>]*aria-current="page"')
        self.assertEqual(header.count('data-place='), 5)
        self.assertEqual(page[page.index('</header>'):page.index('<main class="wrap"')].count('data-task='), 6)
        self.assertLess(page.index('id="studioTaskMenu"'), page.index('<main class="wrap"'))


if __name__ == '__main__':
    unittest.main()
