"""Checks a sign-up email address before a verification code is sent to it.

1. Typos of Gmail (gmial.com, gamil.com, gmail.co...) are caught with a "Did you mean" message.
2. Gmail addresses must follow Gmail's own rules: 6 to 30 letters, numbers and dots, starting and
   ending with a letter or number, no two dots in a row.
3. Gmail is asked whether the mailbox exists, the way mail servers do before delivering: connect to
   Gmail's mail server, give the address as the recipient, and stop before any message is sent.
   Gmail answers "550 5.1.1 The email account that you tried to reach does not exist" for made-up
   addresses. Nothing is delivered, so the person is not bothered.

When Gmail cannot be reached (no internet, port 25 blocked, a slow answer) the check is skipped and the
code is sent as before: the emailed code is still the final proof that the address is real and the
person owns it. Answers are cached for a day, and each visitor can run at most 10 checks an hour, so the
form cannot be used to test lists of addresses.
"""

import logging
import re
import smtplib
import socket

from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

GMAIL_DOMAINS = ('gmail.com', 'googlemail.com')
GMAIL_MX = ['gmail-smtp-in.l.google.com', 'alt1.gmail-smtp-in.l.google.com']
TIMEOUT = 6
CACHE_SECONDS = 24 * 60 * 60
MAX_CHECKS_PER_HOUR = 10

GMAIL_TYPOS = {
    'gmial.com', 'gmai.com', 'gmal.com', 'gmaill.com', 'gmail.co', 'gmail.cm', 'gmail.con', 'gmail.om',
    'gamil.com', 'gnail.com', 'gmaik.com', 'gmeil.com', 'gemail.com', 'gmali.com', 'gmail.coom', 'gmail.comm',
    'gmail.ph', 'gmail.com.ph', 'gmsil.com', 'gmaul.com', 'g-mail.com', 'gmail.c', 'gmailcom', 'gimail.com',
}
GMAIL_LOCAL = re.compile(r'^[a-z0-9](?:[a-z0-9]|\.(?!\.))*[a-z0-9]$')

OK, MISSING, UNKNOWN = 'ok', 'missing', 'unknown'
NOT_FOUND_MESSAGE = ("That Gmail account doesn't exist. Check the spelling of your email address, "
                     'or use an email address you can open.')


def gmail_problem(email):
    """A message when the address cannot be a Gmail address (typo in the domain or Gmail's name rules)."""
    local, _, domain = email.rpartition('@')
    if domain in GMAIL_TYPOS:
        return f'Did you mean {local}@gmail.com? Check the part after the @.'
    if domain not in GMAIL_DOMAINS:
        return None
    name = local.split('+', 1)[0]                     # Gmail ignores everything after a +
    if not GMAIL_LOCAL.match(name):
        return ('That is not a valid Gmail address. Gmail addresses use only letters, numbers and dots, '
                'and start and end with a letter or number.')
    letters = name.replace('.', '')
    if not 6 <= len(letters) <= 30:
        return 'That is not a valid Gmail address. The part before @gmail.com has 6 to 30 letters and numbers.'
    return None


def _ask_gmail(email):
    """OK / MISSING / UNKNOWN from Gmail's mail server, without sending a message."""
    for host in GMAIL_MX:
        try:
            with smtplib.SMTP(host, 25, timeout=TIMEOUT) as server:
                server.ehlo(settings.EMAIL_CHECK_HELO)
                code, _ = server.mail('')
                if code != 250:
                    return UNKNOWN
                code, reply = server.rcpt(email)
                text = reply.decode('utf-8', 'replace') if isinstance(reply, bytes) else str(reply)
                if code == 250:
                    return OK
                if code == 550 and '5.1.1' in text:
                    return MISSING
                return UNKNOWN                         # e.g. 421/450 "try again later": do not guess
        except (OSError, smtplib.SMTPException, socket.timeout) as exc:
            log.info('Gmail mailbox check via %s failed: %s', host, exc)
            continue
    return UNKNOWN


def mailbox_status(email, client_key=''):
    """OK / MISSING / UNKNOWN for a Gmail address; other addresses are UNKNOWN (only the code proves them)."""
    if not settings.EMAIL_MAILBOX_CHECK or email.rpartition('@')[2] not in GMAIL_DOMAINS:
        return UNKNOWN
    key = f'mailbox-check:{email}'
    cached = cache.get(key)
    if cached:
        return cached
    if client_key:
        count_key = f'mailbox-check-count:{client_key}'
        count = cache.get(count_key, 0)
        if count >= MAX_CHECKS_PER_HOUR:
            return UNKNOWN                             # too many checks: skip it, the emailed code still decides
        cache.set(count_key, count + 1, 60 * 60)
    status = _ask_gmail(email)
    if status != UNKNOWN:
        cache.set(key, status, CACHE_SECONDS)
    return status


def problem_with(email, client_key=''):
    """None when the code may be sent, or a message saying what is wrong with the address."""
    problem = gmail_problem(email)
    if problem:
        return problem
    if mailbox_status(email, client_key) == MISSING:
        return NOT_FOUND_MESSAGE
    return None
