import hashlib
import hmac
import json
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

import studio_request_context as context
import studio_settings as settings
from studio_web import app


def account_email_link(purpose, token):
    # Keep the one-time token in the fragment so it is not sent in GET requests.
    # The actual studio route is /studio, not /studio/.
    base=urlsplit(settings.BASE_URL)
    origin=base.scheme+'://'+base.netloc
    page='/studio' if settings.REVIEW_MODE else '/'
    return origin+page+('?page=signup' if purpose=='signup' else '')+'#'+purpose+'='+quote(token,safe='')


def send_token(ident,email,purpose):
    if str(ident).startswith(('trialguest_', 'mockguest_')): return False
    if not settings.MAIL_READY: return False
    token=secrets.token_urlsafe(32); digest=hashlib.sha256(token.encode()).hexdigest()
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE');c.execute('DELETE FROM account_tokens WHERE expires<=? OR (student_id=? AND purpose=?)',(time.time(),ident,purpose));c.execute('INSERT INTO account_tokens VALUES(?,?,?,?,?)',(digest,ident,email,purpose,time.time()+(86400 if purpose=='verify' else 1800)));c.commit()
    msg=EmailMessage();msg['From']=settings.MAIL_FROM;msg['To']=email;msg['Subject']='[Blissful English Studio] 이메일 인증 안내' if purpose=='verify' else 'Blissful English Studio — Reset your password'
    link=account_email_link(purpose,token)
    if purpose=='verify':
        msg.set_content('안녕하세요, 블리스풀 영어 스튜디오입니다.\n\n아래 링크를 클릭하여 이메일 인증을 완료해 주세요. 인증이 완료되면 로그인하실 수 있습니다.\n\n'+link+'\n\n인증 링크는 발송 후 24시간 동안 유효하며 한 번만 사용할 수 있습니다.\n본인이 요청하지 않은 경우 이 메일을 무시해 주세요.\n\n감사합니다.\nBlissful English Studio')
    else:
        msg.set_content('안녕하세요, 블리스풀 영어 스튜디오입니다.\n\n아래 링크에서 새 비밀번호를 설정해 주세요.\n\n'+link+'\n\n링크는 30분 동안 유효하며 한 번만 사용할 수 있습니다. 본인이 요청하지 않은 경우 이 메일을 무시해 주세요.\n\nBlissful English Studio')
    delivered=deliver_email(msg)
    if not delivered:
        with context.db() as c: c.execute('DELETE FROM account_tokens WHERE digest=?',(digest,))
    return delivered


def deliver_email(msg):
    if not settings.MAIL_READY:
        app.logger.warning('Account email not sent: missing mail configuration')
        return False
    if settings.BREVO_API_KEY:
        # Explicit API configuration takes precedence; never retry via SMTP after
        # an uncertain API outcome, since that could deliver duplicate links.
        payload={'sender':{'name':'Blissful English Studio','email':str(msg['From'].addresses[0].addr_spec)},'to':[{'email':str(msg['To'].addresses[0].addr_spec)}],'subject':str(msg['Subject']),'textContent':msg.get_content()}
        try:
            req=Request('https://api.brevo.com/v3/smtp/email',data=json.dumps(payload).encode('utf-8'),headers={'api-key':settings.BREVO_API_KEY,'Content-Type':'application/json','Accept':'application/json'},method='POST')
            with urlopen(req,timeout=15) as response:
                result=json.loads(response.read(65536))
                if response.status not in (200,201,202) or not result.get('messageId'):
                    app.logger.error('Account email API returned unexpected response (HTTP %s)',response.status)
                    return False
            app.logger.info('Account email accepted by Brevo API')
            return True
        except HTTPError as exc:
            app.logger.error('Account email API failed: HTTP %s (details withheld)',exc.code)
            return False
        except (OSError,ValueError,TypeError) as exc:
            app.logger.error('Account email API failed: %s (details withheld)',type(exc).__name__)
            return False
    try:
        ctx=ssl.create_default_context()
        with (smtplib.SMTP_SSL(settings.SMTP_HOST,settings.SMTP_PORT,timeout=10,context=ctx) if settings.SMTP_PORT==465 else smtplib.SMTP(settings.SMTP_HOST,settings.SMTP_PORT,timeout=10)) as mail:
            if settings.SMTP_PORT!=465: mail.starttls(context=ctx)
            if settings.SMTP_USER: mail.login(settings.SMTP_USER,settings.SMTP_PASSWORD)
            mail.send_message(msg)
        app.logger.info('Account email accepted by SMTP relay')
        return True
    except smtplib.SMTPResponseException as exc:
        app.logger.error('Account email delivery failed: %s (SMTP status %s; details withheld)', type(exc).__name__, exc.smtp_code)
        return False
    except (OSError,smtplib.SMTPException) as exc:
        app.logger.error('Account email delivery failed: %s (details withheld)', type(exc).__name__)
        return False


def signup_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def signup_code_digest(digest, code):
    return hmac.new(app.secret_key.encode() if isinstance(app.secret_key,str) else app.secret_key,
                    ('signup-email-code:'+digest+':'+code).encode(),hashlib.sha256).hexdigest()
