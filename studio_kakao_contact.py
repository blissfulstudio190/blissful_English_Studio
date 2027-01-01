"""Kakao skill adapter for the existing customer centre; off until explicitly configured."""
import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from flask import jsonify, request

import studio_contact_agent as agent
import studio_request_context as context
from studio_contact import contact_payload, get_contact
from studio_items import studio_save

PATH = '/api/studio/contact/kakao'
SITE = 'https://blissful-english-studio.com'
MAX_BODY = 32768
MAX_QUESTION = 1000
MAX_CALLBACK_AGE = 45
WORKERS = threading.BoundedSemaphore(2)
CONSENT = ('AI 문의:', 'AI question:')
NOTICE = ('AI 상담은 질문 내용을 외부 AI(Claude)로 보내 답변합니다. 개인정보, 결제정보를 쓰지 마세요. '
          '동의하시면 AI 문의: 질문 형태로 입력해 주세요. To consent, type AI question: followed by your question. 직접 상담: ' + SITE)
FALLBACK = ('개별 예약·결제·수강권 확인이나 직접 상담은 공식 홈페이지 고객센터를 이용해 주세요. For account help or a human reply, visit our website. ' + SITE)
UNAVAILABLE = '지금 AI 상담을 연결할 수 없어요. ' + FALLBACK


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def reply(text):
    # Kakao simpleText has a 1,000-character limit; never truncate a policy answer.
    return {'version': '2.0', 'template': {'outputs': [
        {'simpleText': {'text': text[i:i + 1000]}} for i in range(0, len(text), 1000)
    ]}}


def callback_url(value, host):
    """Only the exact, operator-confirmed Kakao HTTPS hostname; no redirects."""
    if not isinstance(value, str) or not 0 < len(value) <= 2048 or not host:
        return None
    if not re.fullmatch(r'[a-z0-9.-]+\.kakao\.(?:com|co\.kr)', host):
        return None
    if any(ord(ch) <= 32 or ord(ch) >= 127 for ch in value):
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme == 'https' and parts.netloc == host and parts.path.startswith('/') and not parts.fragment:
            return value
    except ValueError:
        pass
    return None


def question(text):
    if not isinstance(text, str):
        return None
    for prefix in CONSENT:
        if text.startswith(prefix):
            value = text[len(prefix):].strip()
            if 0 < len(value) <= MAX_QUESTION:
                # Keep common identifiers away from the provider; this is not a DLP guarantee.
                if re.search(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?<!\d)\d{2,4}[ -]?\d{3,4}[ -]?\d{4}(?!\d)', value):
                    return None
                return value
    return None


def send_callback(url, payload):
    req = Request(url, method='POST', headers={'Content-Type': 'application/json'},
                  data=json.dumps(payload, ensure_ascii=False).encode())
    with build_opener(NoRedirect()).open(req, timeout=4) as response:
        result = json.loads(response.read(8192))
        return 200 <= response.status < 300 and isinstance(result, dict) and result.get('status') == 'SUCCESS'


def mark_delivery(ident, state):
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = get_contact(c, ident)
        if row:
            payload = dict(contact_payload(row), kakao_delivery=state)
            if state != 'sent':
                payload['needs_person'] = True
            studio_save(c, 'customer_enquiry', row['owner'], payload, ident)
        c.commit()


def worker(ident, url, started, logger):
    state = 'failed_or_uncertain'
    try:
        row = agent.answer(ident, logger)
        # Guest enquiries cannot read/act on a member account. No resend, account ID, or booking mutation.
        answers = row.get('replies', []) if row else []
        text = next((r['text'] for r in answers if r.get('author') in ('ai','faq')), None)
        if time.monotonic() - started < MAX_CALLBACK_AGE:
            if send_callback(url, reply(text or FALLBACK)):
                state = 'sent'
    except Exception:
        logger.warning('Kakao customer enquiry callback failed (details withheld)')
    finally:
        try:
            mark_delivery(ident, state)
        except Exception:
            logger.warning('Kakao customer enquiry delivery state unavailable')
        finally:
            WORKERS.release()


def start_worker(ident, url, started, logger):
    threading.Thread(target=worker, args=(ident, url, started, logger), daemon=True,
                     name='kakao-contact').start()


def register_routes(app):
    @app.post(PATH)
    def kakao_contact():
        secret = os.environ.get('KAKAO_CONTACT_SECRET', '')
        bot_id = os.environ.get('KAKAO_CONTACT_BOT_ID', '')
        host = os.environ.get('KAKAO_CONTACT_CALLBACK_HOST', '')
        if os.environ.get('KAKAO_CONTACT_ENABLED') != '1' or len(secret) < 32 or not bot_id or not host:
            return jsonify(error='Unavailable'), 503
        if not hmac.compare_digest(request.headers.get('X-Blissful-Kakao-Key', '').encode(), secret.encode()):
            return jsonify(error='Forbidden'), 403
        if context.in_review_scope() or context.throttled('kakao-contact', limit=60):
            return jsonify(error='Unavailable'), 429
        if request.content_length is None or request.content_length > MAX_BODY:
            return jsonify(error='Invalid request'), 400
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get('bot'), dict) or data['bot'].get('id') != bot_id:
            return jsonify(error='Forbidden'), 403
        incoming = data.get('userRequest')
        if not isinstance(incoming, dict):
            return jsonify(error='Invalid request'), 400
        # A user explicitly opts in with every question; never send a raw unconsented utterance.
        text = question(incoming.get('utterance'))
        if text is None:
            return jsonify(reply(NOTICE))
        url = callback_url(incoming.get('callbackUrl'), host)
        if not url or not agent.enabled():
            return jsonify(reply(UNAVAILABLE))
        # The one-use callback URL acts as the retry key; only its hash is stored.
        ident = hashlib.sha256(url.encode()).hexdigest()
        if not WORKERS.acquire(blocking=False):
            return jsonify(reply(UNAVAILABLE))
        handed_off = False
        try:
            with context.db(timeout=0.5) as c:
                c.execute('BEGIN IMMEDIATE')
                existing = get_contact(c, ident)
                if existing:
                    c.commit()
                    return jsonify(reply(UNAVAILABLE))
                studio_save(c, 'customer_enquiry', 'guest:' + ident,
                            dict(title='[카카오톡] AI 문의', text=text, name='카카오톡 고객',
                                 replies=[], source='kakao', kakao_delivery='pending'), ident)
                c.commit()
            start_worker(ident, url, time.monotonic(), app.logger)
            handed_off = True
            return jsonify(version='2.0', useCallback=True, data={'text': '답변을 준비하고 있어요. 잠시만 기다려 주세요.'})
        except (sqlite3.Error, RuntimeError, ValueError):
            app.logger.warning('Kakao customer enquiry queue unavailable (details withheld)')
            return jsonify(reply(UNAVAILABLE))
        finally:
            if not handed_off:
                WORKERS.release()
