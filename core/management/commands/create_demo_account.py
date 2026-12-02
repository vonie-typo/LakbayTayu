"""Creates the ready-to-use demo traveler "Christian Jade" (login details are in README.md).

    python manage.py create_demo_account

The account gets a traveler profile, six saved destinations, a complete upcoming trip (El Nido: itinerary
with map stops, bookings, group members, budget and expenses) and a finished trip (Boracay) for Trip History.
Trip dates are counted from today, so run the command again before a demo to keep the El Nido trip "upcoming".
Running it again also resets the password and rebuilds the trips; nothing else in the database is touched.
"""
from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.destinations import GATEWAYS_BY_KEY
from core.models import Booking, Destination, Expense, ItineraryItem, SavedDestination, TravelerProfile, Trip, TripMember

EMAIL = 'christian.jade@example.com'
PASSWORD = 'LakbayTayu-Demo-2026'          # demo account only; also written in README.md
NAME = 'Christian Jade'
SAVED = ['elnido', 'coron', 'siargao', 'batanes', 'bohol', 'vigan']


def _money(value):
    return Decimal(str(value))


class Command(BaseCommand):
    help = 'Create (or reset) the demo traveler Christian Jade with a complete trip plan and saved destinations.'

    @transaction.atomic
    def handle(self, *args, **options):
        missing = [k for k in SAVED + ['boracay'] if not Destination.objects.filter(key=k).exists()]
        if missing:
            raise CommandError(f'These destinations are missing, run "python manage.py migrate" first: {missing}')

        user, created = User.objects.get_or_create(username=EMAIL, defaults={'email': EMAIL, 'first_name': NAME})
        if user.is_staff or user.is_superuser:
            raise CommandError(f'{EMAIL} is an admin account; the demo traveler must be a regular user.')
        user.email, user.first_name, user.is_active = EMAIL, NAME, True
        user.set_password(PASSWORD)
        user.save()

        TravelerProfile.objects.update_or_create(user=user, defaults={
            'home_city': 'Quezon City', 'default_travelers': 3, 'budget_limit': _money(55000), 'pace': 'balanced',
            'dietary': 'no_shellfish', 'dietary_notes': 'Mika is allergic to shrimp and crab.',
            'interests': 'beach,island,nature',
            'travel_notes': 'Prefers morning flights and island hopping; likes sunset spots and local food.',
        })

        for key in SAVED:
            SavedDestination.objects.get_or_create(user=user, key=key)

        user.trips.all().delete()               # rebuilt on every run so the dates stay relative to today
        today = timezone.localdate()
        self._el_nido_trip(user, today + timedelta(days=21))
        self._boracay_trip(user, today - timedelta(days=45))

        self.stdout.write(self.style.SUCCESS(
            f'{"Created" if created else "Reset"} {NAME} ({EMAIL}): 6 saved destinations, '
            f'an upcoming El Nido trip and a completed Boracay trip. Password: see README.md.'))

    # ------------------------------------------------------------------ upcoming, fully planned trip
    def _el_nido_trip(self, user, start):
        manila = GATEWAYS_BY_KEY['manila']
        trip = Trip.objects.create(
            user=user, name='El Nido Island Hopping', destination='El Nido', destination_key='elnido',
            start_date=start, end_date=start + timedelta(days=4), travelers=3, budget=_money(55000),
            origin_name=manila['name'], origin_lat=manila['lat'], origin_lng=manila['lng'],
        )
        day = [start + timedelta(days=i) for i in range(5)]
        stops = [
            (0, time(6, 30), time(8, 0), 'Flight Manila to El Nido', 'Lio Airport, El Nido', 11.2026, 119.4164,
             'Check in at the airport 1 hour before. 10 kg baggage each.'),
            (0, time(9, 0), time(10, 0), 'Check in and drop the bags', 'El Nido town proper', 11.1797, 119.3906,
             'Early check-in requested; bags can stay at the front desk.'),
            (0, time(16, 30), time(18, 30), 'Sunset at Las Cabanas Beach', 'Las Cabanas Beach', 11.1528, 119.3854,
             'Zipline is optional. Bring cash for drinks.'),
            (1, time(8, 30), time(16, 0), 'Island hopping Tour A', 'Big Lagoon, Miniloc Island', 11.0727, 119.3315,
             'Big Lagoon, Small Lagoon, Secret Lagoon, Shimizu Island. Lunch on the boat.'),
            (1, time(19, 0), time(20, 30), 'Dinner in town', 'El Nido town proper', 11.1797, 119.3906,
             'No shellfish for Mika.'),
            (2, time(8, 30), time(16, 0), 'Island hopping Tour C', 'Matinloc Island', 11.1210, 119.3112,
             'Hidden Beach, Secret Beach, Matinloc Shrine. Bring water shoes.'),
            (3, time(9, 0), time(15, 0), 'Beach day at Nacpan', 'Nacpan Beach', 11.3227, 119.4174,
             'Tricycle there and back, about 45 minutes each way.'),
            (4, time(9, 0), time(11, 0), 'Pasalubong shopping and check out', 'El Nido town proper', 11.1797, 119.3906,
             'Check out by 11:00.'),
            (4, time(13, 30), time(15, 0), 'Flight El Nido to Manila', 'Lio Airport, El Nido', 11.2026, 119.4164, ''),
        ]
        for d, t1, t2, title, place, lat, lng, notes in stops:
            ItineraryItem.objects.create(trip=trip, day=day[d], start_time=t1, end_time=t2, title=title,
                                         location_name=place, lat=lat, lng=lng, notes=notes)

        Booking.objects.create(trip=trip, kind='flight', title='Manila to El Nido, round trip', provider='AirSWIFT',
                               confirmation='DEMO7KQ2', start_date=day[0], start_time=time(6, 30),
                               end_date=day[4], end_time=time(15, 0), cost=_money(19500),
                               notes='3 passengers, 10 kg checked baggage each.')
        Booking.objects.create(trip=trip, kind='hotel', title='Lagoon View Inn, family room', provider='Booking.com',
                               confirmation='DEMO-BK-48213', start_date=day[0], start_time=time(14, 0),
                               end_date=day[4], end_time=time(11, 0), cost=_money(14400),
                               notes='4 nights, breakfast included. Early check-in requested.')
        Booking.objects.create(trip=trip, kind='car', title='Airport van transfer', provider='El Nido Transfers',
                               confirmation='DEMO-VAN-311', start_date=day[0], start_time=time(8, 15),
                               end_date=day[4], end_time=time(12, 0), cost=_money(1800),
                               notes='Pick-up at Lio Airport arrivals.')
        Booking.objects.create(trip=trip, kind='tour', title='Tour A and Tour C island hopping', provider='Island Hoppers',
                               confirmation='DEMO-TOUR-A-C', start_date=day[1], start_time=time(8, 30),
                               end_date=day[2], end_time=time(16, 0), cost=_money(7200),
                               notes='Includes lunch, snorkel gear and environmental fees.')

        owner = TripMember.objects.create(trip=trip, name=NAME, is_owner=True)
        paolo = TripMember.objects.create(trip=trip, name='Paolo')
        mika = TripMember.objects.create(trip=trip, name='Mika')
        expenses = [
            ('transport', 'Round-trip flights', 19500, 19500, owner, day[0]),
            ('lodging', 'Lagoon View Inn, 4 nights', 14400, 14400, paolo, day[0]),
            ('activities', 'Tour A and Tour C', 7200, 7200, mika, day[1]),
            ('transport', 'Airport van transfer', 1800, 1800, owner, day[0]),
            ('food', 'Meals and snacks', 6000, None, None, None),
            ('activities', 'Las Cabanas zipline', 1650, None, None, None),
            ('other', 'Environmental fees and tips', 1200, None, None, None),
        ]
        for category, text, estimated, actual, paid_by, when in expenses:
            Expense.objects.create(trip=trip, category=category, description=text, estimated=_money(estimated),
                                   actual=_money(actual) if actual is not None else None, paid_by=paid_by, date=when)
        return trip

    # ------------------------------------------------------------------ finished trip for Trip History
    def _boracay_trip(self, user, start):
        manila = GATEWAYS_BY_KEY['manila']
        trip = Trip.objects.create(
            user=user, name='Boracay Weekend', destination='Boracay', destination_key='boracay',
            start_date=start, end_date=start + timedelta(days=2), travelers=2, budget=_money(20000),
            origin_name=manila['name'], origin_lat=manila['lat'], origin_lng=manila['lng'],
        )
        items = [
            (0, time(13, 0), 'Check in near Station 2', 'Station 2, White Beach', 11.9606, 121.9269),
            (0, time(17, 30), 'Sunset sailing (paraw)', 'White Beach', 11.9640, 121.9245),
            (1, time(9, 0), 'Puka Shell Beach', 'Puka Shell Beach', 12.0006, 121.9116),
            (2, time(10, 0), 'Check out and fly home', 'Godofredo P. Ramos Airport, Caticlan', 11.9245, 121.9540),
        ]
        for d, t1, title, place, lat, lng in items:
            ItineraryItem.objects.create(trip=trip, day=start + timedelta(days=d), start_time=t1, title=title,
                                         location_name=place, lat=lat, lng=lng)
        Booking.objects.create(trip=trip, kind='hotel', title='White Beach Hostel, double room', provider='Agoda',
                               confirmation='DEMO-AG-90142', start_date=start, start_time=time(14, 0),
                               end_date=start + timedelta(days=2), end_time=time(11, 0), cost=_money(7800))
        owner = TripMember.objects.create(trip=trip, name=NAME, is_owner=True)
        ana = TripMember.objects.create(trip=trip, name='Ana')
        for category, text, amount, paid_by in [
            ('lodging', 'White Beach Hostel, 2 nights', 7800, owner),
            ('transport', 'Flights and boat transfer', 8600, ana),
            ('food', 'Meals', 2900, owner),
            ('activities', 'Sunset sailing', 1500, ana),
        ]:
            Expense.objects.create(trip=trip, category=category, description=text, estimated=_money(amount),
                                   actual=_money(amount), paid_by=paid_by, date=start)
        return trip
