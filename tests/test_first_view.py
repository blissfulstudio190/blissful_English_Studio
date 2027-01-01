"""A reload opens its own page at once and never shows another one first."""
import re
import unittest
from pathlib import Path

from studio_first_view import HOME, OWNERS, SERVICES, WAIT, first_view, member_frame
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

    def test_member_default_and_explicit_destinations(self):
        for route in (None, '', 'login', 'signup'):
            with self.subTest(route=route):
                self.assertEqual(first_view(route, 'member', gardens=True), 'myLessons')
                self.assertEqual(first_view(route, 'member', gardens=True, trial=True), 'student')
        self.assertEqual(first_view('', 'guest', gardens=True), HOME)
        self.assertEqual(first_view('home', 'member', gardens=True), HOME)
        self.assertEqual(first_view('home', 'member', gardens=True, trial=True), 'student')
        self.assertEqual(first_view('booking', 'member', gardens=True), 'student')

    def test_visitors_trial_students_and_unknown_addresses(self):
        self.assertEqual(first_view('booking', 'guest', gardens=True), 'loginPage')
        self.assertEqual(first_view('trial', 'guest', gardens=True), 'guestTrialPage')
        self.assertEqual(first_view('accounting', 'guest', gardens=True), HOME)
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

    def test_the_first_menu_matches_the_one_the_script_builds(self):
        self.assertIn('<!-- STUDIO_INCLUDE:frontend/shared/member-navigation.json -->', MENU)
        overview = member_frame('<body><header></header></body>', 'myLessons', '')
        self.assertEqual(re.findall(r'data-place="(\w+)"', overview), ['learning', 'toofish', 'favbread', 'treedays', 'profile'])
        self.assertIn('data-place="learning" aria-current="page"', overview)
        self.assertEqual(overview.count('aria-current'), 1)
        for key, name, hint, nav_id in SERVICES:
            self.assertIn(f'id="{nav_id}"', load_studio_page())
            self.assertIn(f'class="bottom-menu-name">{name}</span>', overview)
            self.assertIn(f'class="bottom-menu-hint" aria-hidden="true">{hint}</span>', overview)
        for view, key in OWNERS.items():
            self.assertIn(f"{view}:'{key}'", MENU)
        page = member_frame('<body><header></header></body>', WAIT, 'my-journal')
        self.assertIn('data-place="favbread" aria-current="page"', page)
        self.assertEqual(page.count('aria-current'), 1)
        self.assertIn('id="serviceHeaderBrand" data-service="favbread"', page)


if __name__ == '__main__':
    unittest.main()
