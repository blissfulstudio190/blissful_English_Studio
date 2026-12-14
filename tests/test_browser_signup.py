"""Browser regression: real DOM and Flask routes, disposable DB and no external mail."""
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright

class BrowserSignup(unittest.TestCase):
    def test_signup_email_button_initializes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{
            'BOOKING_DB': str(Path(tmp)/'browser.sqlite3'),
            'PUBLIC_DEPLOYMENT':'0','STAGING_MODE':'0','RENDER':'false','REVIEW_MODE':'0',
            'TOSS_CLIENT_KEY':'','TOSS_SECRET_KEY':'','ADMIN_KEY':'local-browser-only-password',
            'SESSION_SECRET':'local-browser-only-session-secret-1234'
        },clear=True):
            import app as studio
            server=make_server('127.0.0.1',0,studio.app,threaded=True)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
                    page=browser.new_page()
                    errors=[]
                    page.on('pageerror',lambda e: errors.append(e.stack or str(e)))
                    page.on('console',lambda m: errors.append(m.text) if m.type=='error' else None)
                    origin=f'http://127.0.0.1:{server.server_port}'
                    page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
                    # Intercept email delivery; the click and request must be real.
                    requests=[]
                    def signup_email(route):
                        requests.append(route.request.post_data_json)
                        route.fulfill(json={'ok':True})
                    page.route('**/api/student/signup-email',signup_email)
                    page.goto(origin+'/?page=signup',wait_until='domcontentloaded')
                    page.locator('#studentForm input[name=email]').fill('browser-check@example.invalid')
                    try:
                        page.locator('#signupSend').click(timeout=8000)
                        page.wait_for_timeout(300)
                        self.assertEqual(len(requests),1)
                        self.assertEqual(requests[0]['email'],'browser-check@example.invalid')
                    except Exception as e:
                        self.fail(f'Signup control failed: {e}; browser errors: {errors}')
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)

if __name__=='__main__':
    unittest.main()
