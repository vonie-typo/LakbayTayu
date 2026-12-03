import json
from datetime import date, time, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.db import transaction
from django.db.models import Sum
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from . import bad_words, email_check, email_otp, login_limits, weather
from .catalog import get_destination, live_categories, live_destinations, live_keys, live_packing, live_tips
from .destinations import CATEGORY_LABELS, GATEWAYS, GATEWAYS_BY_KEY, POPULAR_LIMIT
from .models import (BOOKING_KINDS, EXPENSE_CATEGORIES, PACE_CHOICES, Booking, Expense, ItineraryItem,
                     SavedDestination, TravelerProfile, Trip, TripMember)
from .photos import place_images
from .places_service import get_place_info
from .rentals import rental_info
from .planner_utils import budget_summary, settle, to_money

MAX_TRIPS_PER_USER = 200

DIETARY_OPTIONS = [
    ('vegetarian', 'Vegetarian'), ('vegan', 'Vegan'), ('pescatarian', 'Pescatarian'),
    ('halal', 'Halal'), ('kosher', 'Kosher'), ('gluten_free', 'Gluten-free'),
    ('dairy_free', 'Dairy-free'), ('no_pork', 'No pork'), ('no_shellfish', 'No shellfish'),
    ('nut_allergy', 'Nut allergy'),
]
# Suggested most activities per day for each pace (the itinerary builder shows a gentle warning above this).
PACE_LIMITS = {'relaxed': 3, 'balanced': 5, 'packed': 8}

PLANNER_CONFIG = {
    'gateways': GATEWAYS,
    'dietary': [{'key': k, 'label': v} for k, v in DIETARY_OPTIONS],
    'interests': [{'key': k, 'label': v} for k, v in CATEGORY_LABELS.items()],
    'paces': [{'key': k, 'label': v} for k, v in PACE_CHOICES],
    'pace_limits': PACE_LIMITS,
    'expense_categories': [{'key': k, 'label': v} for k, v in EXPENSE_CATEGORIES],
    'booking_kinds': [{'key': k, 'label': v} for k, v in BOOKING_KINDS],
}


def is_admin_account(user):
    return user.is_staff or user.is_superuser


def app_login_required(view):
    """Like @login_required, but admin accounts belong to the admin area, so they are sent there."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated and is_admin_account(request.user):
            return redirect('admin_dashboard')
        return login_required(view)(request, *args, **kwargs)
    return wrapper


@app_login_required
def home(request):
    destinations = []
    for d in live_destinations():           # Draft destinations are not shown to visitors
        item = dict(d)
        # Some destinations have no photo yet: an empty img makes the page draw a coloured placeholder.
        item['imgs'] = place_images(d)          # every photo found for this place (see core/photos.py)
        item['img'] = item['imgs'][0] if item['imgs'] else ''
        destinations.append(item)
    popular = sorted((d for d in destinations if d.get('popular_rank')), key=lambda d: d['popular_rank'])[:POPULAR_LIMIT]
    return render(request, 'core/app.html', {
        'destinations': destinations,
        'popular': popular,
        'categories': live_categories(destinations),
        'tips': live_tips(),
        'packing': live_packing(),
        'planner_config': PLANNER_CONFIG,
    })


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        wait = login_limits.locked_minutes('app', email, request)
        if wait:                                   # too many failures: do not even check the password
            messages.error(request, login_limits.message(wait))
            return render(request, 'core/login.html', status=429)
        user = authenticate(request, username=email, password=password)
        if user is None:
            login_limits.record_failure('app', email, request)
            messages.error(request, 'Incorrect email or password.')
        elif is_admin_account(user):
            # Admin accounts are not app users: they log in on the admin page instead.
            messages.error(request, 'This is an admin account. Please use the admin login.')
            return render(request, 'core/login.html', {'admin_blocked': True})
        else:
            login_limits.record_success('app', email, request)
            login(request, user)
            return redirect('home')

    return render(request, 'core/login.html')


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    context = {}
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        confirm = request.POST.get('confirm', '')

        error = None
        if not (name and email and password and confirm):
            error = 'Please fill in every field.'
        else:
            try:
                validate_email(email)
            except ValidationError:
                error = 'Enter a valid email address.'

        if not error and (bad_words.is_offensive(name) or bad_words.is_offensive(email.partition('@')[0])):
            error = bad_words.MESSAGE
        if not error and password != confirm:
            error = 'Passwords do not match.'
        if not error and User.objects.filter(username=email).exists():
            error = 'An account with that email already exists.'
        if not error:
            try:
                validate_password(password)   # uses AUTH_PASSWORD_VALIDATORS in settings.py
            except ValidationError as e:
                error = ' '.join(e.messages)
        if not error:
            # Gmail typos and made-up Gmail accounts are refused before any code is sent
            error = email_check.problem_with(email, login_limits._client_ip(request))

        if error:
            messages.error(request, error)
            context = {'name': name, 'email': email}
        else:
            # The account is made only after the emailed code is entered (see core/email_otp.py).
            email_otp.start(request, name, email, password)
            problem = email_otp.send_code(request)
            if problem:
                email_otp.clear(request)
                messages.error(request, problem)
                context = {'name': name, 'email': email}
            else:
                return redirect('signup_verify')

    return render(request, 'core/signup.html', context)


def signup_verify(request):
    """Second step of sign up: enter the 6-digit code emailed to the new address."""
    if request.user.is_authenticated:
        return redirect('home')
    data = email_otp.pending(request)
    if not data:
        messages.error(request, 'Please fill in the sign-up form first.')
        return redirect('signup')

    if request.method == 'POST':
        if request.POST.get('action') == 'resend':
            problem = email_otp.send_code(request)
            if problem:
                messages.error(request, problem)
            else:
                messages.success(request, f"We sent a new code to {data['email']}.")
            return redirect('signup_verify')

        ok, problem = email_otp.check_code(request, request.POST.get('code', ''))
        if not ok:
            messages.error(request, problem)
        elif User.objects.filter(username=data['email']).exists():   # made in another tab meanwhile
            email_otp.clear(request)
            messages.error(request, 'An account with that email already exists. Please log in.')
            return redirect('login')
        else:
            user = User(username=data['email'], email=data['email'], first_name=data['name'])
            user.password = data['password']            # already hashed in email_otp.start
            user.save()
            email_otp.clear(request)
            # no auto login: send them to the login page
            messages.success(request, 'Email verified and account created! Please log in.')
            return redirect('login')
        data = email_otp.pending(request)

    return render(request, 'core/signup_verify.html', {
        'email': data['email'],
        'resend_wait': email_otp.resend_wait(data),
        'code_length': email_otp.CODE_LENGTH,
    })


@app_login_required
@require_POST
def change_password(request):
    """Settings > Change password, in two steps:
    1. current + new + confirm are checked, then a 6-digit code is emailed to the account's address;
    2. action=verify with the code saves the new password (action=resend / cancel are also accepted)."""
    def fail(msg):
        return JsonResponse({'ok': False, 'error': msg}, status=400)

    action = request.POST.get('action', '')
    if action in ('verify', 'resend', 'cancel'):
        data = email_otp.pending(request, 'password')
        if data and data.get('user_id') != request.user.pk:          # another account's leftover
            email_otp.clear(request, 'password')
            data = None
        if action == 'cancel':
            email_otp.clear(request, 'password')
            return JsonResponse({'ok': True})
        if not data:
            return fail(email_otp.EXPIRED['password'])
        if action == 'resend':
            problem = email_otp.send_code(request, 'password')
            if problem:
                return fail(problem)
            return JsonResponse({'ok': True, 'code_sent': True, 'email': data['email']})
        ok, problem = email_otp.check_code(request, request.POST.get('code', ''), 'password')
        if not ok:
            return fail(problem)
        if request.user.password != data['old']:       # changed some other way meanwhile
            email_otp.clear(request, 'password')
            return fail('Your password was changed in the meantime. Please start again.')
        request.user.password = data['password']       # hashed in email_otp.start_password_change
        request.user.save(update_fields=['password'])
        email_otp.clear(request, 'password')
        update_session_auth_hash(request, request.user)   # keeps them logged in
        return JsonResponse({'ok': True, 'changed': True})

    current = request.POST.get('current', '')
    new = request.POST.get('new', '')
    confirm = request.POST.get('confirm', '')

    if not (current and new and confirm):
        return fail('Please fill in every field.')
    if not request.user.check_password(current):
        return fail('Current password is incorrect.')
    if new == current:
        return fail('New password must be different from the current one.')
    if new != confirm:
        return fail('New passwords do not match.')
    try:
        validate_password(new, request.user)
    except ValidationError as e:
        return fail(' '.join(e.messages))

    # Nothing changes yet: the new password is saved only after the emailed code is entered.
    email_otp.start_password_change(request, request.user, new)
    problem = email_otp.send_code(request, 'password')
    if problem:
        email_otp.clear(request, 'password')
        return fail(problem)
    return JsonResponse({'ok': True, 'code_sent': True,
                         'email': email_otp.pending(request, 'password')['email']})


@app_login_required
@require_POST
def delete_account(request):
    user = request.user
    logout(request)
    user.delete()
    messages.success(request, 'Your account was deleted.')
    return redirect('login')


# ---------------------------------------------------------------- JSON API (trips, saved)

def api_login_required(view):
    """Like @login_required, but answers JSON 401 instead of redirecting to the login page."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'ok': False, 'error': 'Please log in again.'}, status=401)
        if is_admin_account(request.user):
            return JsonResponse({'ok': False, 'error': 'Admin accounts cannot use the app.'}, status=403)
        if request.method in ('POST', 'PUT', 'PATCH'):
            # Trip names, activities, notes, expenses, bookings...: nothing offensive is saved (core/bad_words.py)
            data = _json_body(request)
            if data is not None and bad_words.find_in(data) is not None:
                return JsonResponse({'ok': False, 'error': bad_words.MESSAGE}, status=400)
        return view(request, *args, **kwargs)
    return wrapper


def _bad(message, status=400):
    return JsonResponse({'ok': False, 'error': message}, status=status)


def _json_body(request):
    try:
        data = json.loads(request.body.decode('utf-8') or '{}')
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _clean_text(value, limit):
    return value.strip()[:limit] if isinstance(value, str) else ''


class Invalid(Exception):
    """A validation problem with something the user sent; the message is shown to them."""


def _money_out(value):
    return None if value is None else float(value)


def _money(value, label='Amount'):
    if value is None or value == '':
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise Invalid(f'{label}: enter a valid amount.')
    if not amount.is_finite() or amount < 0 or amount > Decimal('99999999.99'):
        raise Invalid(f'{label}: enter an amount from 0 to 99,999,999.')
    return to_money(amount)


def _date(value, label):
    try:
        return date.fromisoformat(str(value or ''))
    except ValueError:
        raise Invalid(f'Pick {label}.')


def _time(value, label, required=False):
    if value is None or value == '':
        if required:
            raise Invalid(f'Enter {label}.')
        return None
    try:
        parsed = time.fromisoformat(str(value))
    except ValueError:
        raise Invalid(f'Enter {label} as HH:MM.')
    if parsed.tzinfo is not None:
        raise Invalid(f'Enter {label} as HH:MM.')
    return parsed.replace(second=0, microsecond=0)


def _hhmm(value):
    return value.strftime('%H:%M') if value else ''


def _ids(value):
    """A list of integer ids from JSON, or raise."""
    if value in (None, ''):
        return []
    if not isinstance(value, list):
        raise Invalid('Invalid selection.')
    try:
        return [int(v) for v in value]
    except (TypeError, ValueError):
        raise Invalid('Invalid selection.')


def _trip_dict(trip, spent=None):
    dest = get_destination(trip.destination_key)      # any status: an old trip keeps its place
    origin = None
    if trip.origin_name and trip.origin_lat is not None and trip.origin_lng is not None:
        origin = {'name': trip.origin_name, 'lat': trip.origin_lat, 'lng': trip.origin_lng}
    return {
        'id': trip.id,
        'name': trip.name,
        'destination': trip.destination,
        'destination_key': trip.destination_key,
        'start': trip.start_date.isoformat(),
        'end': trip.end_date.isoformat(),
        'travelers': trip.travelers,
        'status': trip.status,
        'budget': _money_out(trip.budget),
        'origin': origin,
        'origin_key': next((g['key'] for g in GATEWAYS if g['name'] == trip.origin_name), ''),
        'dest': {'name': dest['name'], 'lat': dest['lat'], 'lng': dest['lng']} if dest else None,
        'spent': _money_out(spent),
        'ended_early': trip.ended_early,
    }


def _owner_name(user):
    return (user.first_name or user.email.split('@')[0] or 'Me')[:60]


def _ensure_owner_member(trip):
    """Every trip has at least its owner as a cost-sharing member (older trips get theirs on first open)."""
    if not trip.members.exists():
        TripMember.objects.create(trip=trip, name=_owner_name(trip.user), is_owner=True)


def _end_early(trip):
    """Finish a trip that is in progress today: the end date becomes today and it is Completed at once."""
    today = timezone.localdate()
    if trip.status == 'completed':
        raise Invalid('This trip is already completed.')
    if trip.start_date > today:
        raise Invalid('This trip has not started yet. Delete it instead if you are not going.')
    trip.end_date = min(trip.end_date, today)
    trip.ended_early = True


def _apply_origin(trip, key):
    if key in (None, ''):
        trip.origin_name, trip.origin_lat, trip.origin_lng = '', None, None
        return
    gateway = GATEWAYS_BY_KEY.get(key)
    if gateway is None:
        raise Invalid('Unknown starting point.')
    trip.origin_name, trip.origin_lat, trip.origin_lng = gateway['name'], gateway['lat'], gateway['lng']


@api_login_required
@require_http_methods(['GET', 'POST'])
def trips_api(request):
    if request.method == 'GET':
        trips = request.user.trips.annotate(spent_total=Sum('expenses__actual'))
        return JsonResponse({'trips': [_trip_dict(t, t.spent_total) for t in trips]})

    data = _json_body(request)
    if data is None:
        return _bad('Invalid request.')

    destination = _clean_text(data.get('destination'), 120)
    if not destination:
        return _bad('Enter a destination.')
    try:
        start = date.fromisoformat(str(data.get('start', '')))
        end = date.fromisoformat(str(data.get('end', '')))
    except ValueError:
        return _bad('Pick a start and end date.')
    if end < start:
        return _bad('End date must be after the start date.')
    try:
        travelers = int(data.get('travelers'))
    except (TypeError, ValueError):
        return _bad('Enter at least 1 traveler.')
    if not 1 <= travelers <= 50:
        return _bad('Travelers must be between 1 and 50.')
    if request.user.trips.count() >= MAX_TRIPS_PER_USER:
        return _bad('You have reached the maximum number of trips.')

    name = _clean_text(data.get('name'), 120) or f'{destination} trip'[:120]
    key = data.get('destination_key')
    trip = Trip(user=request.user, name=name, destination=destination, start_date=start,
                end_date=end, travelers=travelers,
                destination_key=key if key in live_keys() else '')
    try:
        trip.budget = _money(data.get('budget'), 'Budget')
        _apply_origin(trip, data.get('origin_key'))
    except Invalid as exc:
        return _bad(str(exc))
    trip.save()
    _ensure_owner_member(trip)
    return JsonResponse({'ok': True, 'trip': _trip_dict(trip)}, status=201)


@api_login_required
@require_POST
def trip_delete(request, pk):
    deleted, _ = Trip.objects.filter(pk=pk, user=request.user).delete()
    if not deleted:
        return _bad('Trip not found.', status=404)
    return JsonResponse({'ok': True})


@api_login_required
@require_http_methods(['GET', 'POST'])
def saved_api(request):
    if request.method == 'GET':
        return JsonResponse({'saved': [
            {'key': s.key, 'saved_at': s.saved_at.isoformat()}
            for s in request.user.saved_destinations.all()
        ]})

    data = _json_body(request)
    key = data.get('key') if data else None
    if key not in live_keys():
        return _bad('Unknown destination.')

    obj, created = SavedDestination.objects.get_or_create(user=request.user, key=key)
    if not created:                      # already saved -> this click removes it
        obj.delete()
        return JsonResponse({'ok': True, 'saved': False})
    return JsonResponse({'ok': True, 'saved': True, 'saved_at': obj.saved_at.isoformat()})


@api_login_required
@require_http_methods(['GET'])
def place_info_api(request, key):
    dest = get_destination(key, live_only=True)
    if dest is None:
        return _bad('Unknown destination.', status=404)
    return JsonResponse({'ok': True, **get_place_info(dest)})


@api_login_required
@require_http_methods(['GET'])
def rentals_api(request, key):
    """Typical rental rates and real rental shops near a destination (Bookings tab > Vehicle rentals)."""
    dest = get_destination(key, live_only=True)
    if dest is None:
        return _bad('Unknown destination.', status=404)
    return JsonResponse({'ok': True, **rental_info(dest)})


# ---------------------------------------------------------------- traveler profile

def _profile_for(user):
    profile, _ = TravelerProfile.objects.get_or_create(user=user)
    return profile


def _split_tags(text):
    return [t for t in (text or '').split(',') if t]


def _profile_dict(profile, user):
    return {
        'name': user.first_name or '',
        'email': user.email,
        'home_city': profile.home_city,
        'default_travelers': profile.default_travelers,
        'budget_limit': _money_out(profile.budget_limit),
        'pace': profile.pace,
        'dietary': _split_tags(profile.dietary),
        'dietary_notes': profile.dietary_notes,
        'interests': _split_tags(profile.interests),
        'travel_notes': profile.travel_notes,
    }


@api_login_required
@require_http_methods(['GET', 'POST'])
def profile_api(request):
    profile = _profile_for(request.user)
    if request.method == 'GET':
        return JsonResponse({'ok': True, 'profile': _profile_dict(profile, request.user)})

    data = _json_body(request)
    if data is None:
        return _bad('Invalid request.')
    try:
        travelers = int(data.get('default_travelers', 1))
    except (TypeError, ValueError):
        return _bad('Travelers must be a number.')
    if not 1 <= travelers <= 50:
        return _bad('Travelers must be between 1 and 50.')
    pace = data.get('pace')
    if pace not in dict(PACE_CHOICES):
        return _bad('Pick a travel pace.')
    try:
        budget = _money(data.get('budget_limit'), 'Budget limit')
        dietary = _ids_or_keys(data.get('dietary'), {k for k, _ in DIETARY_OPTIONS})
        interests = _ids_or_keys(data.get('interests'), set(CATEGORY_LABELS))
    except Invalid as exc:
        return _bad(str(exc))

    profile.home_city = _clean_text(data.get('home_city'), 80)
    profile.default_travelers = travelers
    profile.budget_limit = budget
    profile.pace = pace
    profile.dietary = ','.join(dietary)
    profile.dietary_notes = _clean_text(data.get('dietary_notes'), 200)
    profile.interests = ','.join(interests)
    profile.travel_notes = _clean_text(data.get('travel_notes'), 300)
    profile.save()
    return JsonResponse({'ok': True, 'profile': _profile_dict(profile, request.user)})


def _ids_or_keys(value, allowed):
    """A list of option keys from JSON; unknown keys are an error, duplicates are dropped."""
    if value in (None, ''):
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise Invalid('Invalid selection.')
    if any(v not in allowed for v in value):
        raise Invalid('Unknown option selected.')
    return list(dict.fromkeys(value))


# ---------------------------------------------------------------- trip workspace

def _coords(data):
    lat, lng = data.get('lat'), data.get('lng')
    if lat in (None, '') and lng in (None, ''):
        return None, None
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        raise Invalid('The map location is not valid.')
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise Invalid('The map location is not valid.')
    return lat, lng


def _item_parse(data, trip, obj):
    title = _clean_text(data.get('title'), 120)
    if not title:
        raise Invalid('Enter what you will do.')
    day = _date(data.get('day'), 'a day')
    if not trip.start_date <= day <= trip.end_date:
        raise Invalid('Pick a day within the trip dates.')
    start = _time(data.get('start_time'), 'a start time', required=True)
    end = _time(data.get('end_time'), 'an end time')
    if end is not None and end <= start:
        raise Invalid('End time must be after the start time.')
    lat, lng = _coords(data)
    return {'day': day, 'start_time': start, 'end_time': end, 'title': title,
            'location_name': _clean_text(data.get('location_name'), 120),
            'lat': lat, 'lng': lng, 'notes': _clean_text(data.get('notes'), 300)}


def _item_dict(i):
    return {'id': i.id, 'day': i.day.isoformat(), 'start_time': _hhmm(i.start_time), 'end_time': _hhmm(i.end_time),
            'title': i.title, 'location_name': i.location_name, 'lat': i.lat, 'lng': i.lng, 'notes': i.notes}


BOOKING_EXPENSE_CATEGORY = {'flight': 'transport', 'car': 'transport', 'hotel': 'lodging', 'tour': 'activities'}


def _booking_parse(data, trip, obj):
    kind = data.get('kind')
    if kind not in dict(BOOKING_KINDS):
        raise Invalid('Pick a booking type.')
    title = _clean_text(data.get('title'), 120)
    if not title:
        raise Invalid('Enter a title, for example the hotel or flight name.')
    start_date = _date(data.get('start_date'), 'a start date')
    end_date = _date(data.get('end_date'), 'an end date') if data.get('end_date') else None
    if end_date is not None and end_date < start_date:
        raise Invalid('The end date cannot be before the start date.')
    url = _clean_text(data.get('url'), 300)
    if url:
        if not url.lower().startswith(('http://', 'https://')):
            raise Invalid('The link must start with http:// or https://')
        try:
            URLValidator(schemes=['http', 'https'])(url)
        except ValidationError:
            raise Invalid('Enter a valid link.')
    return {'kind': kind, 'title': title, 'provider': _clean_text(data.get('provider'), 80),
            'confirmation': _clean_text(data.get('confirmation'), 60),
            'start_date': start_date, 'start_time': _time(data.get('start_time'), 'a start time'),
            'end_date': end_date, 'end_time': _time(data.get('end_time'), 'an end time'),
            'cost': _money(data.get('cost'), 'Cost'), 'url': url,
            'notes': _clean_text(data.get('notes'), 300),
            '_add_expense': bool(data.get('add_expense'))}


def _booking_after_save(obj, extras, trip, created):
    if created and extras.get('_add_expense') and obj.cost:
        owner = trip.members.filter(is_owner=True).first()
        Expense.objects.create(trip=trip, category=BOOKING_EXPENSE_CATEGORY[obj.kind], description=obj.title[:120],
                               estimated=obj.cost, actual=obj.cost, paid_by=owner, date=obj.start_date)


def _booking_dict(b):
    return {'id': b.id, 'kind': b.kind, 'kind_label': b.get_kind_display(), 'title': b.title, 'provider': b.provider,
            'confirmation': b.confirmation, 'start_date': b.start_date.isoformat(), 'start_time': _hhmm(b.start_time),
            'end_date': b.end_date.isoformat() if b.end_date else '', 'end_time': _hhmm(b.end_time),
            'cost': _money_out(b.cost), 'url': b.url, 'notes': b.notes}


def _member_parse(data, trip, obj):
    name = _clean_text(data.get('name'), 60)
    if not name:
        raise Invalid('Enter a name.')
    clash = trip.members.filter(name__iexact=name)
    if obj is not None:
        clash = clash.exclude(pk=obj.pk)
    if clash.exists():
        raise Invalid('Someone with that name is already on this trip.')
    return {'name': name}


def _member_dict(m):
    return {'id': m.id, 'name': m.name, 'is_owner': m.is_owner}


def _expense_parse(data, trip, obj):
    category = data.get('category')
    if category not in dict(EXPENSE_CATEGORIES):
        raise Invalid('Pick a category.')
    description = _clean_text(data.get('description'), 120)
    if not description:
        raise Invalid('Enter a description.')
    estimated = _money(data.get('estimated'), 'Estimated cost') or to_money(0)
    actual = _money(data.get('actual'), 'Actual cost')
    if estimated == 0 and actual is None:
        raise Invalid('Enter an estimated or an actual amount.')

    members = {m.id: m for m in trip.members.all()}
    paid_by = None
    if data.get('paid_by') not in (None, ''):
        try:
            paid_by = members[int(data.get('paid_by'))]
        except (KeyError, TypeError, ValueError):
            raise Invalid('Pick who paid from the trip members.')
    split_ids = _ids(data.get('split_with'))
    if any(i not in members for i in split_ids):
        raise Invalid('Pick people from the trip members.')
    when = _date(data.get('date'), 'a valid date') if data.get('date') else None
    return {'category': category, 'description': description, 'estimated': estimated, 'actual': actual,
            'paid_by': paid_by, 'date': when, '_split': [members[i] for i in dict.fromkeys(split_ids)]}


def _expense_after_save(obj, extras, trip, created):
    obj.split_with.set(extras.get('_split', []))


def _expense_dict(e):
    return {'id': e.id, 'category': e.category, 'description': e.description, 'estimated': _money_out(e.estimated),
            'actual': _money_out(e.actual), 'paid_by': e.paid_by_id,
            'split_with': [m.id for m in e.split_with.all()], 'date': e.date.isoformat() if e.date else ''}


CHILD_KINDS = {
    'items': {'model': ItineraryItem, 'related': 'items', 'parse': _item_parse, 'limit': 300},
    'bookings': {'model': Booking, 'related': 'bookings', 'parse': _booking_parse, 'limit': 100,
                 'after_save': _booking_after_save},
    'members': {'model': TripMember, 'related': 'members', 'parse': _member_parse, 'limit': 20},
    'expenses': {'model': Expense, 'related': 'expenses', 'parse': _expense_parse, 'limit': 500,
                 'after_save': _expense_after_save},
}


def _trip_full(trip):
    """Everything the trip workspace screens need, in one response."""
    _ensure_owner_member(trip)
    items = list(trip.items.all())
    bookings = list(trip.bookings.all())
    members = list(trip.members.all())
    expenses = list(trip.expenses.select_related('paid_by').prefetch_related('split_with'))

    summary = budget_summary([(e.category, e.estimated, e.actual) for e in expenses],
                             [k for k, _ in EXPENSE_CATEGORIES], trip.budget)
    balances, transfers = settle([m.id for m in members],
                                 [(e.actual, e.paid_by_id, [m.id for m in e.split_with.all()]) for e in expenses])
    labels = dict(EXPENSE_CATEGORIES)
    return {
        'trip': _trip_dict(trip, summary['actual']),
        'items': [_item_dict(i) for i in items],
        'bookings': [_booking_dict(b) for b in bookings],
        'members': [_member_dict(m) for m in members],
        'expenses': [_expense_dict(e) for e in expenses],
        'summary': {
            'estimated': _money_out(summary['estimated']),
            'actual': _money_out(summary['actual']),
            'limit': _money_out(summary['limit']),
            'remaining': _money_out(summary['remaining']),
            'projected_remaining': _money_out(summary['projected_remaining']),
            'by_category': [{'key': k, 'label': labels.get(k, k),
                             'estimated': _money_out(v['estimated']), 'actual': _money_out(v['actual'])}
                            for k, v in summary['by_category'].items()],
        },
        'settlement': {
            'balances': [{'member': m, 'amount': _money_out(b)} for m, b in balances.items()],
            'transfers': [{'from': a, 'to': b, 'amount': _money_out(x)} for a, b, x in transfers],
        },
    }


def _own_trip(request, pk):
    return Trip.objects.filter(pk=pk, user=request.user).first()


@api_login_required
@require_http_methods(['GET'])
def trip_detail(request, pk):
    trip = _own_trip(request, pk)
    if trip is None:
        return _bad('Trip not found.', status=404)
    return JsonResponse({'ok': True, **_trip_full(trip)})


@api_login_required
@require_POST
def trip_update(request, pk):
    trip = _own_trip(request, pk)
    if trip is None:
        return _bad('Trip not found.', status=404)
    data = _json_body(request)
    if data is None:
        return _bad('Invalid request.')
    try:
        if 'name' in data:
            name = _clean_text(data.get('name'), 120)
            if not name:
                raise Invalid('Enter a trip name.')
            trip.name = name
        if 'budget' in data:
            trip.budget = _money(data.get('budget'), 'Budget')
        if 'origin_key' in data:
            _apply_origin(trip, data.get('origin_key'))
        if data.get('end_early') is True:
            _end_early(trip)
    except Invalid as exc:
        return _bad(str(exc))
    trip.save()
    return JsonResponse({'ok': True, **_trip_full(trip)})


def _save_child(trip, spec, data, obj=None):
    fields = spec['parse'](data, trip, obj)
    extras = {k: fields.pop(k) for k in list(fields) if k.startswith('_')}
    created = obj is None
    if created:
        obj = spec['model'](trip=trip, **fields)
    else:
        for name, value in fields.items():
            setattr(obj, name, value)
    obj.save()
    if 'after_save' in spec:
        spec['after_save'](obj, extras, trip, created)
    return obj


@api_login_required
@require_POST
def child_create(request, pk, kind):
    trip, spec = _own_trip(request, pk), CHILD_KINDS.get(kind)
    if trip is None or spec is None:
        return _bad('Not found.', status=404)
    data = _json_body(request)
    if data is None:
        return _bad('Invalid request.')
    _ensure_owner_member(trip)
    if getattr(trip, spec['related']).count() >= spec['limit']:
        return _bad('You have reached the limit for this trip.')
    try:
        with transaction.atomic():
            _save_child(trip, spec, data)
    except Invalid as exc:
        return _bad(str(exc))
    return JsonResponse({'ok': True, **_trip_full(trip)}, status=201)


@api_login_required
@require_POST
def child_update(request, pk, kind, obj):
    trip, spec = _own_trip(request, pk), CHILD_KINDS.get(kind)
    if trip is None or spec is None:
        return _bad('Not found.', status=404)
    instance = getattr(trip, spec['related']).filter(pk=obj).first()
    if instance is None:
        return _bad('Not found.', status=404)
    data = _json_body(request)
    if data is None:
        return _bad('Invalid request.')
    try:
        with transaction.atomic():
            _save_child(trip, spec, data, instance)
    except Invalid as exc:
        return _bad(str(exc))
    return JsonResponse({'ok': True, **_trip_full(trip)})


@api_login_required
@require_POST
def child_delete(request, pk, kind, obj):
    trip, spec = _own_trip(request, pk), CHILD_KINDS.get(kind)
    if trip is None or spec is None:
        return _bad('Not found.', status=404)
    instance = getattr(trip, spec['related']).filter(pk=obj).first()
    if instance is None:
        return _bad('Not found.', status=404)
    if kind == 'members' and instance.is_owner:
        return _bad('The trip owner cannot be removed.')
    instance.delete()
    return JsonResponse({'ok': True, **_trip_full(trip)})


# ---------------------------------------------------------------- weather and printable itinerary

def _trip_weather(trip):
    """Forecast for the trip's days (core/weather.py), or None when the trip has no known destination."""
    dest = get_destination(trip.destination_key)
    if not dest:
        return None
    return weather.trip_weather(dest['lat'], dest['lng'], trip.start_date, trip.end_date,
                                today=timezone.localdate())


@api_login_required
@require_http_methods(['GET'])
def trip_weather(request, pk):
    trip = _own_trip(request, pk)
    if trip is None:
        return _bad('Trip not found.', status=404)
    data = _trip_weather(trip)
    if data is None:
        return JsonResponse({'ok': True, 'days': {}, 'available': False, 'season': '', 'error': False,
                             'forecast_from': None,
                             'note': 'Weather is shown for destinations picked from the list.'})
    return JsonResponse({'ok': True, **data})


def _peso(value):
    """1234.5 -> '₱1,234.50', 1200 -> '₱1,200', None -> '–'."""
    if value is None:
        return '–'
    value = float(value)
    sign = '−' if value < 0 else ''
    value = abs(value)
    text = f'{value:,.2f}' if value % 1 else f'{value:,.0f}'
    return f'{sign}₱{text}'


@app_login_required
def trip_print(request, pk):
    """A clean day-by-day page of the whole trip, made to be printed or saved as a PDF from the browser."""
    trip = Trip.objects.filter(pk=pk, user=request.user).first()
    if trip is None:
        raise Http404('Trip not found.')
    full = _trip_full(trip)
    forecast = _trip_weather(trip) or {'days': {}, 'note': '', 'season': ''}
    bookings = list(trip.bookings.all())
    items = list(trip.items.all())
    days = []
    d, number = trip.start_date, 1
    while d <= trip.end_date:
        events = [{'time': i.start_time, 'end': i.end_time, 'title': i.title, 'place': i.location_name,
                   'notes': i.notes, 'kind': 'activity'} for i in items if i.day == d]
        for b in bookings:
            if b.start_date == d:
                label = {'hotel': 'Check-in', 'flight': 'Departure', 'car': 'Pick-up', 'tour': 'Starts'}[b.kind]
                events.append({'time': b.start_time, 'title': f'{label}: {b.title}', 'place': b.provider,
                               'notes': f'Confirmation {b.confirmation}' if b.confirmation else '', 'kind': 'booking'})
            if b.end_date == d and (b.end_date != b.start_date or b.end_time):
                label = {'hotel': 'Check-out', 'flight': 'Arrival', 'car': 'Drop-off', 'tour': 'Ends'}[b.kind]
                events.append({'time': b.end_time, 'title': f'{label}: {b.title}', 'place': b.provider,
                               'notes': '', 'kind': 'booking'})
        events.sort(key=lambda e: (e['time'] is None, e['time'] or time(0)))
        days.append({'number': number, 'date': d, 'events': events,
                     'weather': forecast['days'].get(d.isoformat())})
        d += timedelta(days=1)
        number += 1
    members = {m['id']: m['name'] for m in full['members']}
    expenses = list(trip.expenses.select_related('paid_by').order_by('date', 'id'))
    for b in bookings:
        b.cost_text = _peso(b.cost)
    for e in expenses:
        e.estimated_text, e.actual_text = _peso(e.estimated), _peso(e.actual)
    s = full['summary']
    summary = {k: _peso(s[k]) for k in ('estimated', 'actual', 'limit', 'remaining')}
    summary['over'] = s['remaining'] is not None and s['remaining'] < 0
    summary['categories'] = [{'label': c['label'], 'estimated': _peso(c['estimated']), 'actual': _peso(c['actual'])}
                             for c in s['by_category'] if c['estimated'] or c['actual']]
    return render(request, 'core/trip_print.html', {
        'trip': trip,
        'days': days,
        'bookings': bookings,
        'summary': summary,
        'expenses': expenses,
        'transfers': [{'from': members.get(t['from'], '?'), 'to': members.get(t['to'], '?'), 'amount': _peso(t['amount'])}
                      for t in full['settlement']['transfers']],
        'members': [m['name'] for m in full['members']],
        'forecast': forecast,
        'printed': timezone.localtime(),
    })
