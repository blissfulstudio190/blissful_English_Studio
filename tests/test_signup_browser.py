"""Exercise actual signup email links in Chromium on a disposable local database."""
import os
import re
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server

class SignupBrowser(unittest.TestCase):
    def test_email_link_opens_verified_signup(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            'BOOKING_DB': str(Path(tmp)/'browser.sqlite3'),
            'PUBLIC_DEPLOYMENT':'0','STAGING_MODE':'0','RENDER':'false','REVIEW_MODE':'0',
            'TOSS_CLIENT_KEY':'','TOSS_SECRET_KEY':'',
            'ADMIN_KEY':'local-regression-only-password',
            'SESSION_SECRET':'local-regression-only-session-secret-1234',
        },clear=True):
            import app as studio
            server=make_server('127.0.0.1',0,studio.app,threaded=True)
            base='http://127.0.0.1:'+str(server.server_port)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                with patch.multiple(studio,MAIL_READY=True,BASE_URL=base,SIGNUP_PHONE_VERIFICATION_REQUIRED=False), patch.object(studio,'deliver_email',return_value=True) as mail, sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        for idx,legacy in enumerate((False,True)):
                            email='browser-link-'+str(idx)+'@example.invalid'
                            sender=studio.app.test_client()
                            response=sender.post('/api/student/signup-email',json={'email':email},headers={'X-Booking-Request':'1'})
                            self.assertEqual(response.status_code,200)
                            token=re.search(r'#signup=([A-Za-z0-9_-]+)',mail.call_args.args[0].get_content()).group(1)
                            context=browser.new_context()
                            try:
                                page=context.new_page()
                                page.route('**/*',lambda route: route.continue_() if route.request.url.startswith(base+'/') else route.abort())
                                page.goto(base+('/?page=signup' if legacy else '/signup/verify')+'#signup='+token,wait_until='domcontentloaded')
                                page.wait_for_url(base+'/?page=signup',timeout=30000)
                                expect(page.locator('#authHeading')).to_have_text('Create an account',timeout=30000)
                                expect(page.locator('#authPage')).to_be_visible()
                                expect(page.locator('#account')).to_be_hidden()
                                expect(page.locator('#studentEmail')).to_have_value(email)
                                expect(page.locator('#signupHint')).to_contain_text('이메일 인증 완료')
                                expect(page.locator('#newUsername')).to_be_visible()
                                expect(page.locator('#studentSubmit')).to_be_enabled()
                                expect(page.locator('#signupEmailCode')).to_be_hidden()
                                page.reload(wait_until='domcontentloaded')
                                expect(page.locator('#studentEmail')).to_have_value(email)
                                expect(page.locator('#signupHint')).to_contain_text('이메일 인증 완료')
                                expect(page.locator('#newUsername')).to_be_visible()
                                page.locator('#studentEmail').fill('changed@example.invalid')
                                expect(page.locator('#signupHint')).not_to_contain_text('이메일 인증 완료')
                                expect(page.locator('#signupSend')).to_be_visible()
                            finally:
                                context.close()
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)
                server.server_close()

if __name__=='__main__':
    unittest.main()
