"""Staff-only admin area: login, dashboard, and destination management (list, add, edit, Live/Draft, delete)."""

import csv
from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import email_check, email_otp, login_limits
from .forms import DestinationForm, PackingForm, ProfileForm, TipForm, mask_password_fields
from .models import Destination, PackingItem, SavedDestination, TravelTip, Trip
from .photos import place_images


def _safe_next(request, default=None):
    """A local address from ?next= / the form, or `default`."""
    target = request.POST.get('next') or request.GET.get('next') or ''
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return target
    return default


def staff_required(view):
    """Only staff accounts get in. Everyone else is sent to the admin login page."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('admin_login')}?{urlencode({'next': request.get_full_path()})}")
        if not request.user.is_staff:
            messages.error(request, 'That account does not have admin access. Log in with an admin account.')
            return redirect('admin_login')
        return view(request, *args, **kwargs)
    return wrapper


# ---------------------------------------------------------------- login / logout

def admin_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect('admin_dashboard')

    error = ''
    if request.method == 'POST':
        ident = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        wait = login_limits.locked_minutes('admin', ident, request)
        if wait:                                   # too many failures: do not even check the password
            return render(request, 'core/manage/login.html', {
                'error': login_limits.message(wait), 'next': _safe_next(request, ''), 'username': ident,
            }, status=429)
        user = authenticate(request, username=ident, password=password)
        if user is None and ident != ident.lower():
            user = authenticate(request, username=ident.lower(), password=password)
        if user is None and '@' in ident:
            # The form says "Username or email", so an admin's email works too (only if it is unambiguous).
            matches = list(User.objects.filter(email__iexact=ident, is_staff=True)[:2])
            if len(matches) == 1:
                user = authenticate(request, username=matches[0].get_username(), password=password)
        if user is None:
            login_limits.record_failure('admin', ident, request)
            error = 'Incorrect username or password.'
        elif not user.is_staff:
            error = 'This account does not have admin access.'
        else:
            login_limits.record_success('admin', ident, request)
            login(request, user)
            return redirect(_safe_next(request, reverse('admin_dashboard')))
    return render(request, 'core/manage/login.html', {
        'error': error, 'next': _safe_next(request, ''), 'username': request.POST.get('username', ''),
    })


@require_POST
def admin_logout(request):
    logout(request)
    return redirect('admin_login')


# ---------------------------------------------------------------- dashboard

def _signup_chart(days=7):
    """Signups per day for the last `days` days (staff accounts are not counted)."""
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    counts = {start + timedelta(i): 0 for i in range(days)}
    recent = User.objects.filter(is_staff=False, date_joined__date__gte=start - timedelta(days=1))
    for joined in recent.values_list('date_joined', flat=True):
        day = timezone.localtime(joined).date()
        if day in counts:
            counts[day] += 1
    biggest = max(counts.values())
    top_marked = False
    bars = []
    for day, n in counts.items():
        is_top = bool(biggest) and n == biggest and not top_marked
        top_marked = top_marked or is_top
        bars.append({'label': day.strftime('%a') if days <= 7 else str(day.day), 'date': day, 'count': n,
                     'height': max(4, round(n / biggest * 82)) if biggest else 4, 'top': is_top})
    return bars, sum(counts.values())


def _nice_top(n):
    """A round number at or above n for the top of a chart axis (at least 4)."""
    if n <= 4:
        return 4
    step = 2 if n <= 10 else 5 if n <= 50 else 10
    return -(-n // step) * step


def _weekly_signups(weeks=8):
    """Signups per week for the last `weeks` weeks, oldest first (staff accounts are not counted).

    Each bar has a label (week start), a tooltip text, the count and its height in % of the axis top.
    """
    today = timezone.localdate()
    first = today - timedelta(days=weeks * 7 - 1)
    counts = [0] * weeks
    joined = User.objects.filter(is_staff=False, date_joined__date__gte=first - timedelta(days=1))
    for when in joined.values_list('date_joined', flat=True):
        day = timezone.localtime(when).date()
        if day >= first:
            counts[min(weeks - 1, (day - first).days // 7)] += 1
    top = _nice_top(max(counts))
    bars = []
    for i, n in enumerate(counts):
        start = first + timedelta(days=i * 7)
        end = min(start + timedelta(days=6), today)
        label = 'This week' if i == weeks - 1 else f'{start:%b} {start.day}'
        bars.append({'label': label, 'count': n, 'height': round(n / top * 100),
                     'tip': f"{start:%b} {start.day} to {end:%b} {end.day}: {n} signup{'s' if n != 1 else ''}"})
    return bars, [top, top // 2, 0]


def _thumb(dest):
    """First local photo URL of a destination model, or '' when it has none."""
    photos = place_images(dest.to_dict())
    return photos[0] if photos else ''


@staff_required
def dashboard(request):
    today = timezone.localdate()
    bars, grid = _weekly_signups()
    week_new = User.objects.filter(is_staff=False, date_joined__date__gte=today - timedelta(days=6)).count()
    total = Destination.objects.count()
    live = Destination.objects.filter(status='live').count()
    destinations = list(Destination.objects.all()[:5])
    for d in destinations:
        d.thumb = _thumb(d)
    names = dict(Destination.objects.values_list('key', 'name'))
    saved_rows = list(SavedDestination.objects.values('key').annotate(n=Count('id')).order_by('-n', 'key')[:5])
    trips_total = Trip.objects.count()
    return render(request, 'core/manage/dashboard.html', {
        'total_users': User.objects.filter(is_staff=False).count(),
        'new_signups': week_new,
        'bars': bars, 'grid': grid, 'weeks_total': sum(b['count'] for b in bars),
        'recent_users': User.objects.filter(is_staff=False).order_by('-date_joined')[:6],
        'trips_total': trips_total,
        'trips_upcoming': Trip.objects.filter(end_date__gte=today).count(),
        'saved_total': SavedDestination.objects.count(),
        'top_saved': _top_destinations(saved_rows, names, 'key'),
        'dest_total': total, 'dest_live': live, 'dest_draft': total - live,
        'tips_live': TravelTip.objects.filter(status='live').count(),
        'tips_draft': TravelTip.objects.filter(status='draft').count(),
        'recent_tips': TravelTip.objects.all()[:5],
        'tips_more': max(0, TravelTip.objects.count() - 5),
        'pack_live': PackingItem.objects.filter(status='live').count(),
        'pack_draft': PackingItem.objects.filter(status='draft').count(),
        'destinations': destinations,
        'more': max(0, total - 5),
        'here': request.get_full_path(),
    })


# ---------------------------------------------------------------- destinations

@staff_required
def destination_list(request):
    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', '')
    qs = Destination.objects.all()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(place__icontains=q) | Q(key__icontains=q))
    if status in ('live', 'draft'):
        qs = qs.filter(status=status)
    total = Destination.objects.count()
    live = Destination.objects.filter(status='live').count()
    destinations = list(qs)
    for d in destinations:
        d.thumb = _thumb(d)
    return render(request, 'core/manage/destinations.html', {
        'destinations': destinations, 'q': q, 'status': status,
        'total': total, 'live': live, 'draft': total - live,
        'here': request.get_full_path(),
    })


@staff_required
def destination_add(request):
    form = DestinationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        dest = form.save()
        messages.success(request, f'Added {dest.name} as {dest.get_status_display()}.')
        return redirect('dest_list')
    return render(request, 'core/manage/destination_form.html', {'form': form, 'dest': None})


@staff_required
def destination_edit(request, pk):
    dest = get_object_or_404(Destination, pk=pk)
    form = DestinationForm(request.POST or None, instance=dest)
    if request.method == 'POST' and form.is_valid():
        dest = form.save()
        messages.success(request, f'Saved {dest.name}.')
        return redirect('dest_list')
    return render(request, 'core/manage/destination_form.html', {'form': form, 'dest': dest})


@staff_required
@require_POST
def destination_toggle(request, pk):
    dest = get_object_or_404(Destination, pk=pk)
    dest.status = 'draft' if dest.is_live else 'live'
    dest.save(update_fields=['status', 'updated_at'])
    if dest.is_live:
        messages.success(request, f'{dest.name} is now Live.')
    else:
        messages.success(request, f'{dest.name} moved to Draft and is hidden from the app.')
    return redirect(_safe_next(request, reverse('dest_list')))


@staff_required
def destination_delete(request, pk):
    dest = get_object_or_404(Destination, pk=pk)
    if request.method == 'POST':
        name = dest.name
        with transaction.atomic():
            SavedDestination.objects.filter(key=dest.key).delete()   # nothing left pointing at it
            dest.delete()
        messages.success(request, f'Deleted {name}.')
        return redirect('dest_list')
    return render(request, 'core/manage/destination_confirm_delete.html', {
        'dest': dest,
        'saved_count': SavedDestination.objects.filter(key=dest.key).count(),
        'trip_count': Trip.objects.filter(destination_key=dest.key).count(),
    })


# ---------------------------------------------------------------- users

USER_FILTERS = ('active', 'inactive', 'admin')


def _manageable_user(pk):
    """Regular accounts only. Staff / superuser accounts are managed in the Django admin, never from here."""
    return get_object_or_404(User, pk=pk, is_staff=False, is_superuser=False)


@staff_required
def user_list(request):
    q = request.GET.get('q', '').strip()
    flt = request.GET.get('filter', '')
    qs = User.objects.annotate(trip_count=Count('trips')).order_by('-date_joined')
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(email__icontains=q) | Q(username__icontains=q))
    if flt == 'active':
        qs = qs.filter(is_active=True, is_staff=False)
    elif flt == 'inactive':
        qs = qs.filter(is_active=False)
    elif flt == 'admin':
        qs = qs.filter(is_staff=True)
    regular = User.objects.filter(is_staff=False)
    return render(request, 'core/manage/users.html', {
        'users': qs, 'q': q, 'filter': flt,
        'total': regular.count(), 'inactive': regular.filter(is_active=False).count(),
        'here': request.get_full_path(),
    })


@staff_required
@require_POST
def user_toggle(request, pk):
    user = _manageable_user(pk)
    user.is_active = not user.is_active
    user.save(update_fields=['is_active'])
    who = user.first_name or user.username
    if user.is_active:
        messages.success(request, f'{who} can log in again.')
    else:
        messages.success(request, f'{who} was deactivated and can no longer log in.')
    return redirect(_safe_next(request, reverse('user_list')))


@staff_required
def user_delete(request, pk):
    user = _manageable_user(pk)
    if request.method == 'POST':
        who = user.first_name or user.username
        user.delete()                      # their trips, saved places and profile go with them
        messages.success(request, f'Deleted the account of {who}.')
        return redirect('user_list')
    return render(request, 'core/manage/user_confirm_delete.html', {
        'person': user,
        'trip_count': user.trips.count(),
        'saved_count': user.saved_destinations.count(),
    })


# ---------------------------------------------------------------- travel tips

@staff_required
def tip_list(request):
    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', '')
    qs = TravelTip.objects.all()
    if q:
        qs = qs.filter(Q(tag__icontains=q) | Q(text__icontains=q))
    if status in ('live', 'draft'):
        qs = qs.filter(status=status)
    total = TravelTip.objects.count()
    live = TravelTip.objects.filter(status='live').count()
    return render(request, 'core/manage/tips.html', {
        'tips': qs, 'q': q, 'status': status,
        'total': total, 'live': live, 'draft': total - live,
        'here': request.get_full_path(),
    })


@staff_required
def tip_add(request):
    form = TipForm(request.POST or None, initial={'status': 'draft'})
    if request.method == 'POST' and form.is_valid():
        tip = form.save()
        messages.success(request, f'Added the {tip.tag} tip as {tip.get_status_display()}.')
        return redirect('tip_list')
    return render(request, 'core/manage/tip_form.html', {'form': form, 'tip': None})


@staff_required
def tip_edit(request, pk):
    tip = get_object_or_404(TravelTip, pk=pk)
    form = TipForm(request.POST or None, instance=tip)
    if request.method == 'POST' and form.is_valid():
        tip = form.save()
        messages.success(request, f'Saved the {tip.tag} tip.')
        return redirect('tip_list')
    return render(request, 'core/manage/tip_form.html', {'form': form, 'tip': tip})


@staff_required
@require_POST
def tip_toggle(request, pk):
    tip = get_object_or_404(TravelTip, pk=pk)
    tip.status = 'draft' if tip.is_live else 'live'
    tip.save(update_fields=['status', 'updated_at'])
    messages.success(request, f'The {tip.tag} tip is now {tip.get_status_display()}.')
    return redirect(_safe_next(request, reverse('tip_list')))


@staff_required
def tip_delete(request, pk):
    tip = get_object_or_404(TravelTip, pk=pk)
    if request.method == 'POST':
        label = tip.tag
        tip.delete()
        messages.success(request, f'Deleted the {label} tip.')
        return redirect('tip_list')
    return render(request, 'core/manage/tip_confirm_delete.html', {'tip': tip})


# ---------------------------------------------------------------- packing checklist

@staff_required
def pack_list(request):
    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', '')
    qs = PackingItem.objects.all()
    if q:
        qs = qs.filter(label__icontains=q)
    if status in ('live', 'draft'):
        qs = qs.filter(status=status)
    total = PackingItem.objects.count()
    live = PackingItem.objects.filter(status='live').count()
    return render(request, 'core/manage/packing.html', {
        'items': qs, 'q': q, 'status': status,
        'total': total, 'live': live, 'draft': total - live,
        'here': request.get_full_path(),
    })


@staff_required
def pack_add(request):
    form = PackingForm(request.POST or None, initial={'status': 'draft'})
    if request.method == 'POST' and form.is_valid():
        item = form.save()
        messages.success(request, f'Added {item.label} as {item.get_status_display()}.')
        return redirect('pack_list')
    return render(request, 'core/manage/packing_form.html', {'form': form, 'item': None})


@staff_required
def pack_edit(request, pk):
    item = get_object_or_404(PackingItem, pk=pk)
    form = PackingForm(request.POST or None, instance=item)
    if request.method == 'POST' and form.is_valid():
        item = form.save()
        messages.success(request, f'Saved {item.label}.')
        return redirect('pack_list')
    return render(request, 'core/manage/packing_form.html', {'form': form, 'item': item})


@staff_required
@require_POST
def pack_toggle(request, pk):
    item = get_object_or_404(PackingItem, pk=pk)
    item.status = 'draft' if item.is_live else 'live'
    item.save(update_fields=['status', 'updated_at'])
    messages.success(request, f'{item.label} is now {item.get_status_display()}.')
    return redirect(_safe_next(request, reverse('pack_list')))


@staff_required
def pack_delete(request, pk):
    item = get_object_or_404(PackingItem, pk=pk)
    if request.method == 'POST':
        label = item.label
        item.delete()
        messages.success(request, f'Deleted {label}.')
        return redirect('pack_list')
    return render(request, 'core/manage/packing_confirm_delete.html', {'item': item})


# ---------------------------------------------------------------- reports

def _top_destinations(rows, names, key_field):
    """[{'name', 'n', 'pct'}] with bar widths relative to the biggest count."""
    biggest = max((r['n'] for r in rows), default=0)
    return [{'name': names.get(r[key_field], r[key_field]), 'n': r['n'],
             'pct': max(4, round(r['n'] / biggest * 100)) if biggest else 4} for r in rows]


@staff_required
def reports(request):
    today = timezone.localdate()
    bars, month_new = _signup_chart(30)
    top = _nice_top(max(b['count'] for b in bars))
    for i, b in enumerate(bars):        # same scaled chart as the dashboard: axis top, tooltip, every 5th date
        b['height'] = round(b['count'] / top * 100)
        b['tip'] = f"{b['date']:%b} {b['date'].day}: {b['count']} signup{'s' if b['count'] != 1 else ''}"
        b['show'] = i % 5 == 0 or i == len(bars) - 1
    names = dict(Destination.objects.values_list('key', 'name'))
    saved_rows = list(SavedDestination.objects.values('key').annotate(n=Count('id')).order_by('-n', 'key')[:5])
    planned_rows = list(Trip.objects.exclude(destination_key='').values('destination_key')
                        .annotate(n=Count('id')).order_by('-n', 'destination_key')[:5])
    trips_total = Trip.objects.count()
    trips_upcoming = Trip.objects.filter(end_date__gte=today).count()
    return render(request, 'core/manage/reports.html', {
        'total_users': User.objects.filter(is_staff=False).count(),
        'month_new': month_new, 'bars': bars, 'grid': [top, top // 2, 0],
        'trips_total': trips_total, 'trips_upcoming': trips_upcoming,
        'trips_completed': trips_total - trips_upcoming,
        'saved_total': SavedDestination.objects.count(),
        'top_saved': _top_destinations(saved_rows, names, 'key'),
        'top_planned': _top_destinations(planned_rows, names, 'destination_key'),
    })


def _csv_safe(value):
    """Stops spreadsheet programs from running a name or email that starts with = + - @ as a formula."""
    value = str(value or '')
    return "'" + value if value[:1] in ('=', '+', '-', '@', '\t', '\r') else value


@staff_required
def reports_users_csv(request):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="lakbaytayu-users.csv"'
    writer = csv.writer(response)
    writer.writerow(['Name', 'Email', 'Joined', 'Trips', 'Active'])
    users = User.objects.filter(is_staff=False).annotate(trip_count=Count('trips')).order_by('date_joined')
    for u in users:
        writer.writerow([_csv_safe(u.first_name), _csv_safe(u.email),
                         timezone.localtime(u.date_joined).strftime('%Y-%m-%d %H:%M'),
                         u.trip_count, 'yes' if u.is_active else 'no'])
    return response


# ---------------------------------------------------------------- settings

@staff_required
def admin_settings(request):
    """Profile and password. A new password is saved only after the 6-digit code emailed to the admin's
    address is entered (core/email_otp.py, the same check as the traveler's Settings)."""
    profile_form = ProfileForm(instance=request.user, prefix='profile')
    password_form = mask_password_fields(PasswordChangeForm(request.user, prefix='pw'))
    pending = email_otp.pending(request, 'password')
    if pending and pending.get('user_id') != request.user.pk:          # another account's leftover
        email_otp.clear(request, 'password')
        pending = None
    code_error = ''
    if request.method == 'POST':
        which = request.POST.get('which')
        if which == 'password':
            password_form = mask_password_fields(PasswordChangeForm(request.user, request.POST, prefix='pw'))
            if password_form.is_valid():
                if not request.user.email:
                    messages.error(request, 'Add your email address in Profile first, so the code can be sent.')
                    return redirect('admin_settings')
                # Nothing changes yet: the new password waits for the emailed code.
                email_otp.start_password_change(request, request.user, password_form.cleaned_data['new_password1'])
                problem = email_otp.send_code(request, 'password')
                if problem:
                    email_otp.clear(request, 'password')
                    messages.error(request, problem)
                else:
                    messages.success(request, f'We sent a 6-digit code to {request.user.email}. '
                                              'Enter it below to change your password.')
                return redirect('admin_settings')
        elif which == 'password_cancel':
            email_otp.clear(request, 'password')
            messages.success(request, 'Password change cancelled. Your password is the same as before.')
            return redirect('admin_settings')
        elif which == 'password_resend':
            problem = email_otp.send_code(request, 'password') if pending else email_otp.EXPIRED['password']
            if problem:
                messages.error(request, problem)
            else:
                messages.success(request, f'We sent a new code to {pending["email"]}.')
            return redirect('admin_settings')
        elif which == 'password_code':
            if not pending:
                messages.error(request, email_otp.EXPIRED['password'])
                return redirect('admin_settings')
            ok, code_error = email_otp.check_code(request, request.POST.get('code', ''), 'password')
            if ok:
                if request.user.password != pending['old']:            # changed some other way meanwhile
                    email_otp.clear(request, 'password')
                    messages.error(request, 'Your password was changed in the meantime. Please start again.')
                    return redirect('admin_settings')
                request.user.password = pending['password']            # already hashed
                request.user.save(update_fields=['password'])
                email_otp.clear(request, 'password')
                update_session_auth_hash(request, request.user)        # keeps you logged in
                messages.success(request, 'Password changed.')
                return redirect('admin_settings')
        else:
            old_email = request.user.email
            profile_form = ProfileForm(request.POST, instance=request.user, prefix='profile')
            if profile_form.is_valid():
                email = profile_form.cleaned_data['email'].strip().lower()
                problem = (email_check.problem_with(email, login_limits._client_ip(request))
                           if email != (old_email or '').lower() else None)
                if problem:                     # password codes go to this address, so it must be real
                    profile_form.add_error('email', problem)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Profile saved.')
                return redirect('admin_settings')
    pending = email_otp.pending(request, 'password')
    if pending and pending.get('user_id') != request.user.pk:
        pending = None
    return render(request, 'core/manage/settings.html', {
        'profile_form': profile_form, 'password_form': password_form,
        'pending_password': pending, 'code_error': code_error,
        'resend_wait': email_otp.resend_wait(pending) if pending else 0,
    })
