"""OAuth provider adapters for student sign-in.

The authorization server, client and callback are fixed per provider. All
network requests terminate here. Only an opaque subject and mailbox claims
may reach the account-linking code. No credential belongs in the app's JSON
responses, a redirect query or an exception logged by the caller.
"""
from studio_contact_fields import valid_email_syntax
import base64
import hashlib
import json
import os
import secrets
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from flask import request, session

import studio_request_context as context
import studio_settings as settings


# The studio's original address keeps working for students who still use it.
# It is a constant, so a request can select it but never introduce a host.
# Keep its callback registered with every provider.
LEGACY_ORIGIN = 'https://blissful-english.onrender.com'

# The browser chooses an enum, never an endpoint, scope or callback URL.
PROVIDERS = {
    'kakao': ('https://kauth.kakao.com/oauth/authorize', 'https://kauth.kakao.com/oauth/token',
              'https://kapi.kakao.com/v2/user/me'),
    'naver': ('https://nid.naver.com/oauth2.0/authorize', 'https://nid.naver.com/oauth2.0/token',
              'https://openapi.naver.com/v1/nid/me'),
    'google': ('https://accounts.google.com/o/oauth2/v2/auth', 'https://oauth2.googleapis.com/token',
               'https://openidconnect.googleapis.com/v1/userinfo'),
}


def credentials(provider):
    # An existing Calendar client is independent of student sign-in.
    # A partial pair must never make an authorization button available.
    prefix = provider.upper() + '_LOGIN_CLIENT_'
    return tuple(os.environ.get(prefix + field, '').strip() for field in ('ID', 'SECRET'))


def login_origin():
    """Return the approved origin this request arrived on, or an empty string.

    The Host header only selects between the two fixed origins. Cookies are
    host-scoped, so the round trip must end on the address where it began.
    """
    canonical = urlsplit(settings.BASE_URL)
    if canonical.scheme != 'https':
        return ''
    for origin in (settings.BASE_URL, LEGACY_ORIGIN):
        if urlsplit(origin).netloc.lower() == request.host.lower():
            return origin
    return ''


def available():
    if (not context.is_live_member_environment() or session.get('teacher') or session.get('student_id')
            or 'BlissfulStudioApp/' in request.user_agent.string):
        return []
    if not login_origin():
        return []
    return [key for key in PROVIDERS if all(credentials(key))]


def callback_url(provider):
    return (login_origin() or settings.BASE_URL) + '/api/student/social/' + provider + '/callback'


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class NoRedirect(HTTPRedirectHandler):
    # A redirect must not forward a bearer token or the client secret to
    # another host. Treat an issuer redirect here as a failed exchange.
    def redirect_request(self, *args):
        return None


def read_json(url, *, data=None, bearer=None):
    headers = {'Accept': 'application/json'}
    if bearer:
        headers['Authorization'] = 'Bearer ' + bearer
    payload = urlencode(data).encode() if data else None
    req = Request(url, data=payload, headers=headers)
    with build_opener(NoRedirect).open(req, timeout=7) as response:
        raw = response.read(65537)
        if response.status != 200 or len(raw) > 65536:
            raise ValueError('Provider response rejected')
        result = json.loads(raw)
        if not isinstance(result, dict) or 'error' in result:
            raise ValueError('Provider request failed')
        return result


def authorization(provider, state):
    """Return the authorization URL and the verifier for this browser only."""
    params = dict(client_id=credentials(provider)[0], response_type='code',
                  redirect_uri=callback_url(provider), state=state)
    verifier = ''
    if provider == 'google':
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=')
        params.update(scope='openid email', code_challenge=challenge.decode(), code_challenge_method='S256')
    return PROVIDERS[provider][0] + '?' + urlencode(params), verifier


def email_address(value):
    """Use the same lowercase address as the studio's email login.

    Reserved placeholders are never mailboxes. Do not collapse dots, plus
    aliases or different domains into the same account.
    """
    email = value.strip().lower() if isinstance(value, str) else ''
    if len(email) > 200 or not valid_email_syntax(email) or email.endswith('.invalid'):
        return ''
    return email


def naver_claims(profile):
    # Naver's successful profile response has no mailbox ownership flag.
    # The ID remains useful on later visits even if the email is absent.
    data = profile.get('response')
    if profile.get('resultcode') != '00' or not isinstance(data, dict):
        raise ValueError('Invalid profile')
    return data.get('id'), email_address(data.get('email')), False


def kakao_claims(profile):
    # A missing email permission still allows the code flow to continue.
    # Require a fresh Studio challenge for an externally hosted mailbox.
    ident = profile.get('id')
    account = profile.get('kakao_account', {})
    if type(ident) is not int or ident <= 0 or not isinstance(account, dict):
        raise ValueError('Invalid Kakao profile')
    email = email_address(account.get('email'))
    hosted = email.partition('@')[2] in ('kakao.com', 'daum.net', 'hanmail.net')
    verified = hosted and account.get('is_email_valid') is True and account.get('is_email_verified') is True
    return str(ident), email, verified


def google_claims(profile):
    # email_verified alone is insufficient for an external Google Account.
    # Workspace must also assert the address's hosted domain in this response.
    email = email_address(profile.get('email'))
    domain = email.partition('@')[2]
    hosted = domain == 'gmail.com' or bool(domain and domain == profile.get('hd'))
    return profile.get('sub'), email, hosted and profile.get('email_verified') is True


CLAIMS = {'naver': naver_claims, 'kakao': kakao_claims, 'google': google_claims}


def identity(provider, code, state, verifier):
    _, token_url, user_url = PROVIDERS[provider]
    client, secret = credentials(provider)
    fields = dict(grant_type='authorization_code', client_id=client, client_secret=secret,
                  redirect_uri=callback_url(provider), code=code)
    if provider == 'google':
        fields['code_verifier'] = verifier
    if provider == 'naver':
        fields['state'] = state
    token = read_json(token_url, data=fields).get('access_token')
    if not isinstance(token, str) or not token or len(token) > 8192:
        raise ValueError('Missing access token')
    # Only a server-exchanged token is accepted. Read the stable subject directly
    # from the issuer over TLS. Never decode or trust a client-supplied ID token.
    profile = read_json(user_url, bearer=token)
    subject, email, verified = CLAIMS[provider](profile)
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 255:
        raise ValueError('Missing provider subject')
    # A provider subject belongs to a particular client. Changing that client
    # requires an explicit migration, never a match on the raw subject alone.
    return digest(provider + '\0' + client + '\0' + subject), email, verified
