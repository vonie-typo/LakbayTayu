"""Phones and tablets cannot open the admin area (/manage/ and Django's /admin/).

The admin dashboard is built for a computer screen, so on a phone or tablet those pages show a short
"open it on a computer" page instead. The device is recognised from the browser's User-Agent text, so this
is a convenience rule, not a security control: a phone browser set to "Request desktop site" gets through,
and the admin password is what actually protects the area.
"""
import re

from django.shortcuts import render

MOBILE_USER_AGENT = re.compile(r'Mobi|Android|iPhone|iPad|iPod|Windows Phone|webOS|BlackBerry|Opera Mini|IEMobile', re.I)
ADMIN_PATHS = ('/manage/', '/admin/')


def is_mobile(request):
    return bool(MOBILE_USER_AGENT.search(request.META.get('HTTP_USER_AGENT', '')))


class DesktopOnlyAdminMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(ADMIN_PATHS) and is_mobile(request):
            return render(request, 'core/manage/desktop_only.html', status=403)
        return self.get_response(request)


def device(request):
    """Template context: is_mobile_device (used to hide the "Log in as admin" button on phones)."""
    return {'is_mobile_device': is_mobile(request)}
