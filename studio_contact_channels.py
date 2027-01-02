"""Public support destinations; never forward identifiers to the channel."""
import os
import re

import studio_settings as settings

# Owner-confirmed public chat URL (channel @blissfulstudio). An operator can
# override it in Render without changing printed /kakao links.
DEFAULT_KAKAO_CHAT_URL = 'https://pf.kakao.com/_xfzxgkX/chat'
KAKAO_PATH = '/kakao'
CONTACT_PATH = '/contact'


def kakao_chat_url():
    if not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE:
        return ''
    url = os.environ.get('KAKAO_CHANNEL_CHAT_URL', DEFAULT_KAKAO_CHAT_URL).strip()
    return url.rstrip('/') if re.fullmatch(r'https://pf\.kakao\.com/_[A-Za-z0-9]+/chat/?', url) else ''


def public_contact_text():
    # Old deployments may still have the personal Kakao ID in STUDIO_CONTACT.
    if re.search(r'(?i)\bblissful_english\b', settings.CONTACT):
        return settings.BUSINESS['BUSINESS_EMAIL'] or settings.BUSINESS['BUSINESS_PHONE']
    return settings.CONTACT


def receipt_contact():
    channel = bool(kakao_chat_url())
    return {'label': '카카오톡 채널' if channel else '고객센터',
            'value': settings.BASE_URL.rstrip('/') + (KAKAO_PATH if channel else CONTACT_PATH)}
