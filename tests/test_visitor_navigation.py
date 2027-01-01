"""Keep a direct Home route without covering the visitor's form."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class VisitorNavigationTests(unittest.TestCase):
    def test_banner_is_home_without_a_fixed_visitor_bar(self):
        shell = (ROOT / "static/index.html").read_text(encoding="utf-8")
        auth = (ROOT / "frontend/pages/authentication.html").read_text(encoding="utf-8")
        controls = (ROOT / "frontend/js/preferences-and-pwa.js").read_text(encoding="utf-8")
        handlers = (ROOT / "frontend/js/sms-verification.js").read_text(encoding="utf-8")
        self.assertIn('id="homeNav"', shell)
        account = (ROOT / "frontend/js/booking-and-account.js").read_text(encoding="utf-8")
        self.assertIn("function openLearningOverview(){return view('myLessons',false,{learningTab:'journey'})}", account)
        self.assertIn("$('#homeNav').onclick=()=>student&&!admin?openLearningOverview():view('account')", handlers)
        self.assertNotIn('id="mobileNav"', shell)
        self.assertNotIn('id="authBack"', auth)
        self.assertNotIn("#authBack", handlers)
        self.assertNotIn("mobile-menu-active", controls)
        self.assertNotIn("#mobileNav", controls)
