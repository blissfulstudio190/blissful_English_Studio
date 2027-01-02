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
MAX_TAP_CONSENT = 200
# Kakao rejects a callback that arrives before it has processed our useCallback response.
MIN_CALLBACK_DELAY = 2
WORKERS = threading.BoundedSemaphore(2)
CONSENT = re.compile(r'\s*AI\s*(?:문의|question)\s*[:：](.*)', re.I | re.S)
# Keep common identifiers away from the provider; this is not a DLP guarantee.
IDENTIFIER = re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?<!\d)\d{2,4}[ -]?\d{3,4}[ -]?\d{4}(?!\d)')
PERSON = re.compile(r'상담원|상담\s*직원|상담\s*연결|직접\s*상담|(?:사람|카렌|선생님).{0,6}(?:상담|연결|대화|통화)|'
                    r'\b(?:talk|speak|chat|connect)\b.{0,12}\b(?:to|with)\b.{0,15}\b(?:human|person|someone|agent|karen|teacher)\b|\bhuman\b', re.I)
NOTICE = ('AI 상담은 질문 내용을 외부 AI(Claude)로 보내 답변합니다. 개인정보와 결제정보는 쓰지 마세요. '
          '동의하시면 ‘AI 문의: 질문’ 형태로 보내 주세요.\n\n'
          'Your question is sent to an external AI (Claude). Leave out personal and payment details. '
          'To agree, send “AI question: your question”.')
PERSON_TEXT = ('아래 ‘상담 연결’을 누르면 Karen 선생님과 직접 상담할 수 있어요. 개별 예약·결제·수강권은 홈페이지에 로그인해서 확인해 주세요.\n\n'
               'Tap 상담 연결 to chat with Karen. Sign in on our website to check your bookings, payments or passes.')
FALLBACK = ('이 질문은 자동으로 답변드리기 어려워요. 개별 예약·결제·수강권은 공식 홈페이지에 로그인해서 확인하고, 직접 상담은 ‘상담 연결’을 눌러 주세요.\n\n'
            'We can’t answer this automatically. Sign in on our website for account help, or tap 상담 연결 to reach Karen.')
UNAVAILABLE = ('지금 AI 상담을 연결할 수 없어요. ‘상담 연결’을 눌러 Karen 선생님에게 문의해 주세요.\n\n'
               'AI support is unavailable right now. Tap 상담 연결 to reach Karen.')
MORE_HELP = '더 도움이 필요하신가요? Need more help?'
WAITING = dict(version='2.0', useCallback=True, data={'text': '답변을 준비하고 있어요. 잠시만 기다려 주세요.'})
# Kakao's own action opens the channel's one-to-one chat; no identity passes through the studio.
HANDOFF = ({'action': 'operator', 'label': '상담 연결'},
           {'action': 'webLink', 'label': '홈페이지 고객센터', 'webLinkUrl': SITE + '/contact'})


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def reply(text, buttons=HANDOFF, menu=()):
    """Kakao allows 400 characters in a card, 1,000 in simpleText and three outputs; never truncate a policy answer."""
    if len(text) <= 400:
        outputs = [{'textCard': {'description': text, 'buttons': list(buttons)}}]
    else:
        outputs = [{'simpleText': {'text': text[i:i + 1000]}} for i in range(0, len(text), 1000)]
        outputs.append({'textCard': {'description': MORE_HELP, 'buttons': list(buttons)}})
    template = {'outputs': outputs}
    if menu:
        template['quickReplies'] = [dict(action='message', label=label, messageText=label) for label in menu]
    return {'version': '2.0', 'template': template}


def faq_menu(text):
    """The website's own frequent questions, as one-tap messages."""
    language = 'en' if agent.is_english(text) else 'ko'
    return [entry[language][0] for entry in agent.FAQ.values()][:10]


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


def log_callback_host(value, logger):
    """Setup aid: the operator needs Kakao's actual hostname. Never log the one-use URL itself."""
    try:
        host = urlsplit(value).hostname or ''
    except (ValueError, TypeError, AttributeError):
        host = ''
    logger.warning('Kakao callback not accepted, hostname: %s', re.sub(r'[^a-z0-9.-]', '', host)[:100] or 'missing')


def parse_question(text):
    """(question, whether the customer agreed to external AI processing of this question)."""
    if not isinstance(text, str):
        return '', False
    match = CONSENT.fullmatch(text)
    return (match[1] if match else text).strip(), bool(match)


def sendable(text):
    return 0 < len(text) <= MAX_QUESTION and not IDENTIFIER.search(text)


def consent_notice(text, agreed):
    """Ask before anything leaves the studio. One tap repeats the same question with consent."""
    buttons = HANDOFF
    if not agreed and sendable(text) and len(text) <= MAX_TAP_CONSENT:
        english = agent.is_english(text)
        buttons = ({'action': 'message', 'label': 'Agree, ask AI' if english else '동의하고 AI에게 질문',
                    'messageText': ('AI question: ' if english else 'AI 문의: ') + text}, *HANDOFF)
    return reply(NOTICE, buttons, faq_menu(text))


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
            time.sleep(max(0, started + MIN_CALLBACK_DELAY - time.monotonic()))
            if send_callback(url, reply(text or FALLBACK)):
                state = 'sent'
            else:
                logger.warning('Kakao customer enquiry callback was not accepted')
    except Exception as exc:
        logger.warning('Kakao customer enquiry callback failed: %s %s', type(exc).__name__, getattr(exc, 'code', ''))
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
        if os.environ.get('KAKAO_CONTACT_ENABLED') != '1' or len(secret) < 32 or not bot_id:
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
        text, agreed = parse_question(incoming.get('utterance'))
        # Fixed answers stay inside the studio, so they need no consent, quota or callback.
        if PERSON.search(text):
            return jsonify(reply(PERSON_TEXT))
        _, fixed = agent.quick_answer(text)
        if fixed:
            return jsonify(reply(fixed, menu=faq_menu(text)))
        # A user explicitly opts in with every question; never send a raw unconsented utterance.
        if not agreed or not sendable(text):
            return jsonify(consent_notice(text, agreed))
        url = callback_url(incoming.get('callbackUrl'), host)
        if not url:
            log_callback_host(incoming.get('callbackUrl'), app.logger)
        if not url or not agent.enabled():
            return jsonify(reply(UNAVAILABLE))
        # The one-use callback URL acts as the retry key; only its hash is stored.
        ident = hashlib.sha256(url.encode()).hexdigest()
        reserved = False
        try:
            with context.db(timeout=0.5) as c:
                c.execute('BEGIN IMMEDIATE')
                if get_contact(c, ident):
                    c.commit()
                    # A retry must keep waiting: any other response cancels the pending callback.
                    return jsonify(WAITING)
                reserved = WORKERS.acquire(blocking=False)
                if not reserved:
                    c.rollback()
                    return jsonify(reply(UNAVAILABLE))
                studio_save(c, 'customer_enquiry', 'guest:' + ident,
                            dict(title='[카카오톡] AI 문의', text=text, name='카카오톡 고객',
                                 replies=[], source='kakao', kakao_delivery='pending'), ident)
                c.commit()
            start_worker(ident, url, time.monotonic(), app.logger)
            reserved = False
            return jsonify(WAITING)
        except (sqlite3.Error, RuntimeError, ValueError):
            app.logger.warning('Kakao customer enquiry queue unavailable (details withheld)')
            return jsonify(reply(UNAVAILABLE))
        finally:
            if reserved:
                WORKERS.release()
