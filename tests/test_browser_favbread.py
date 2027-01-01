"""Shared journal reading layout, using the real app and synthetic member data."""
import time
import unittest

from playwright.sync_api import sync_playwright, expect
import test_browser_diary


class FavbreadReadingFeed(unittest.TestCase):
    def test_reading_feed_gallery_and_original(self):
        with test_browser_diary.BrowserDiary().studio_server() as (studio, origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('reader', 'Reader', 'reader@example.org', '', 'unused', time.time(), 1, studio.POLICY_VERSION))
            client = studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='reader', student_version=0, review_scope=False)
            cookie = client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            text = 'A long journal about the quiet garden. ' * 120
            posts = [
                dict(post_key='a'*64, day='2026-12-18', display_name='Alice', corrected=text,
                     journal_rich=['<b>'+text+'</b>', ''], card_design={'layout':'lined','mood':'happy'},
                     visibility='member_only', likes=2, comments=0),
                dict(post_key='b'*64, day='2026-12-17', display_name='Bob', corrected='A short journal.',
                     visibility='public', likes=0, comments=0),
            ]
            with pw.chromium.launch(headless=True) as browser:
                page = browser.new_page(service_workers='block', viewport=dict(width=390,height=800))
                page.context.add_cookies([dict(name=cookie.key, value=cookie.value, url=origin)])
                page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.route('**/api/diary/community?*', lambda r: r.fulfill(json=dict(items=posts, has_more=False)))
                page.goto(origin+'/?page=seven-days-beatitudes', wait_until='domcontentloaded')
                feed = page.locator('#sevenBeatitudesFeed')
                cards = feed.locator('.diary-feed-post')
                modes = page.locator('#sevenBeatitudes .journal-modes')
                expect(cards).to_have_count(2)
                expect(modes.locator('[data-mode=list]')).to_have_attribute('aria-pressed','true')
                for width, height in [(320,780),(390,800),(844,390),(1366,900)]:
                    page.set_viewport_size(dict(width=width,height=height))
                    first, second = cards.first.bounding_box(), cards.last.bounding_box()
                    self.assertAlmostEqual(first['x'],second['x'],delta=1)
                    self.assertLessEqual(first['width'], 641)
                    self.assertLess(first['y']+first['height'],second['y'])
                    self.assertLess(second['height'],first['height'])
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'),1)
                page.set_viewport_size(dict(width=1366,height=900))
                modes.locator('[data-mode=gallery]').click()
                expect(feed).to_have_class('journal-gallery')
                expect(cards.first.locator('.journal-folded')).to_have_count(1)
                self.assertLess(cards.last.bounding_box()['height'],cards.first.bounding_box()['height'])
                cards.first.get_by_role('button',name='원본 보기').click()
                expect(cards.last).to_be_hidden()
                expect(cards.first.locator('.journal-folded')).to_have_count(0)
                expect(cards.first.locator('.journal-pages-track b')).to_have_text(text.strip())
                expect(cards.first.locator('.journal-mood-badge')).to_be_visible()
                cards.first.get_by_role('button',name='갤러리로 돌아가기').click()
                expect(cards.last).to_be_visible()
                expect(cards.first.locator('.journal-folded')).to_have_count(1)
                expect(modes.locator('[data-mode=gallery]')).to_have_attribute('aria-pressed','true')
                page.reload(wait_until='domcontentloaded')
                expect(cards).to_have_count(2)
                expect(modes.locator('[data-mode=gallery]')).to_have_attribute('aria-pressed','true')
                modes.locator('[data-mode=list]').click()
                expect(feed).not_to_have_class('journal-gallery')
