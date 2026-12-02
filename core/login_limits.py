"""
Limits failed log-ins, so nobody can keep guessing passwords on the app or admin login page.

* 5 wrong passwords for one account lock that account for 15 minutes.
* 20 failed log-ins from one IP address (guessing across many accounts) lock that address for 15 minutes.
* While locked, even the right password is refused, and the message is the same whether or not the
  account exists, so it does not reveal which emails are registered.
* A successful log-in clears that account's count (not the IP count, so an attacker cannot reset it by
  logging in to an account of their own).

Counts live in Django's cache. The default cache is kept in memory by the server process, which suits
`runserver`. With several server processes, set up a shared cache (for example Redis) in settings.py.
"""

import math
import time

from django.core.cache import cache

MAX_FAILS_PER_ACCOUNT = 5
MAX_FAILS_PER_IP = 20
LOCK_SECONDS = 15 * 60


def _client_ip(request):
    return request.META.get('REMOTE_ADDR', '') or 'unknown'


def _keys(scope, ident, request):
    ident = (ident or '').strip().lower()
    return (f'login-fail:{scope}:account:{ident}', MAX_FAILS_PER_ACCOUNT), \
           (f'login-fail:{scope}:ip:{_client_ip(request)}', MAX_FAILS_PER_IP)


def locked_minutes(scope, ident, request):
    """Minutes left on a lock for this account or IP, or 0 when log-in is allowed."""
    now = time.time()
    left = 0
    for key, _limit in _keys(scope, ident, request):
        entry = cache.get(key)
        if entry and entry.get('locked_until', 0) > now:
            left = max(left, entry['locked_until'] - now)
    return math.ceil(left / 60) if left else 0


def record_failure(scope, ident, request):
    """Count one failed log-in; lock the account or IP once it reaches its limit."""
    now = time.time()
    for key, limit in _keys(scope, ident, request):
        entry = cache.get(key) or {'count': 0, 'locked_until': 0}
        entry['count'] += 1
        if entry['count'] >= limit:
            entry['locked_until'] = now + LOCK_SECONDS
        cache.set(key, entry, LOCK_SECONDS)       # the count is forgotten 15 minutes after the last failure


def record_success(scope, ident, request):
    account_key = _keys(scope, ident, request)[0][0]
    cache.delete(account_key)


def message(minutes):
    unit = 'minute' if minutes == 1 else 'minutes'
    return f'Too many failed log-in attempts. Please wait {minutes} {unit} and try again.'
