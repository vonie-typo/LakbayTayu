"""
Email verification codes (OTP), used in two places:

* Sign up (kind 'signup'): the account is made only after the code is entered.
* Change password in Settings (kind 'password'): the new password is saved only after the code is entered,
  so someone using a logged-in computer cannot change the password without access to the owner's email.

Details for sign up:

Sign up does not create the account straight away. The name, email and a hash of the password are kept in
the session, a 6-digit code is emailed (through Gmail when GMAIL_ADDRESS and GMAIL_APP_PASSWORD are set,
see settings.py), and the account is created only after the right code is entered. So every account has an
email address its owner can open.

* The code expires after 10 minutes and only a salted hash of it is stored.
* 5 wrong codes cancel that code; the person asks for a new one.
* A new code can be sent once a minute, at most 5 times for one sign-up and 5 times an hour to one address
  (so nobody can use the form to flood someone's inbox).
"""

import secrets
import time

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.crypto import constant_time_compare, salted_hmac

SESSION_KEY = 'pending_signup'
PASSWORD_SESSION_KEY = 'pending_password'

KINDS = {
    'signup': {'session': SESSION_KEY, 'template': 'core/signup_code_email.txt',
               'subject': '{code} is your LakbayTayu PH verification code'},
    'password': {'session': PASSWORD_SESSION_KEY, 'template': 'core/password_code_email.txt',
                 'subject': '{code} is your LakbayTayu PH code to change your password'},
}
CODE_LENGTH = 6
CODE_SECONDS = 10 * 60
MAX_ATTEMPTS = 5
RESEND_SECONDS = 60
MAX_SENDS = 5
MAX_SENDS_PER_EMAIL_PER_HOUR = 5


def _hash(code, email):
    return salted_hmac('lakbaytayu-signup-otp', f'{email}:{code}').hexdigest()


def _email_key(email, kind='signup'):
    return f'{kind}-otp-sends:{email}'


def _blank(name, email, password, **extra):
    return dict(name=name, email=email, password=make_password(password),
                code='', expires=0, sent_at=0, attempts=0, sends=0, **extra)


def start(request, name, email, password):
    """Keep the sign-up details in the session (password hashed, never plain)."""
    request.session[SESSION_KEY] = _blank(name, email, password)


def start_password_change(request, user, new_password):
    """Keep the wanted new password (hashed) until the emailed code is entered. 'old' is the current hash,
    so the change is refused if the password was changed some other way in the meantime."""
    request.session[PASSWORD_SESSION_KEY] = _blank(
        user.first_name or user.get_username(), user.email or user.get_username(), new_password,
        user_id=user.pk, old=user.password)


def pending(request, kind='signup'):
    return request.session.get(KINDS[kind]['session'])


def clear(request, kind='signup'):
    request.session.pop(KINDS[kind]['session'], None)


def resend_wait(data):
    """Seconds before another code may be sent (0 = now)."""
    if not data or not data['sent_at']:
        return 0
    return max(0, int(data['sent_at'] + RESEND_SECONDS - time.time()))


EXPIRED = {'signup': 'Your sign-up has expired. Please fill in the form again.',
           'password': 'Your password change has expired. Please fill in the form again.'}


def send_code(request, kind='signup'):
    """Email a new code. Returns None when sent, or a message saying why not."""
    data = pending(request, kind)
    if not data:
        return EXPIRED[kind]
    if data['sends'] >= MAX_SENDS:
        return 'Too many codes were sent for this request. Please start again.'
    wait = resend_wait(data)
    if wait:
        return f'Please wait {wait} seconds before asking for a new code.'
    hour_count = cache.get(_email_key(data['email'], kind), 0)
    if hour_count >= MAX_SENDS_PER_EMAIL_PER_HOUR:
        return 'Too many codes were sent to this email. Please try again in an hour.'

    code = ''.join(secrets.choice('0123456789') for _ in range(CODE_LENGTH))
    context = {'name': data['name'], 'code': code, 'minutes': CODE_SECONDS // 60}
    try:
        send_mail(
            subject=KINDS[kind]['subject'].format(code=code),
            message=render_to_string(KINDS[kind]['template'], context),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[data['email']],
        )
    except Exception:          # SMTP refused, no network, wrong app password...
        return "We couldn't send the code right now. Check the email address or try again in a minute."

    now = time.time()
    data.update(code=_hash(code, data['email']), expires=now + CODE_SECONDS, sent_at=now,
                attempts=0, sends=data['sends'] + 1)
    request.session[KINDS[kind]['session']] = data
    cache.set(_email_key(data['email'], kind), hour_count + 1, 60 * 60)
    return None


def check_code(request, entered, kind='signup'):
    """Returns (ok, message). On success the caller uses pending(request, kind) (new account or password)."""
    key = KINDS[kind]['session']
    data = pending(request, kind)
    if not data:
        return False, EXPIRED[kind]
    entered = ''.join(ch for ch in (entered or '') if ch.isdigit())
    if not data['code']:
        return False, 'That code can no longer be used. Click Send a new code.'
    if time.time() > data['expires']:
        return False, 'That code has expired. Click Send a new code.'
    if len(entered) != CODE_LENGTH:
        return False, f'Enter the {CODE_LENGTH}-digit code from the email.'
    if constant_time_compare(_hash(entered, data['email']), data['code']):
        return True, ''
    data['attempts'] += 1
    if data['attempts'] >= MAX_ATTEMPTS:
        data['code'] = ''
        request.session[key] = data
        return False, 'Too many wrong codes. Click Send a new code.'
    request.session[key] = data
    left = MAX_ATTEMPTS - data['attempts']
    return False, f'That code is not right. {left} tr{"y" if left == 1 else "ies"} left.'
