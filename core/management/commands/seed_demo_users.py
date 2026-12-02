"""Adds a few demo travelers so the admin dashboard charts and reports have something to show.

    python manage.py seed_demo_users            # add them (or bring their dates up to date)
    python manage.py seed_demo_users --remove   # delete them again

The demo accounts use @example.com emails and have no usable password, so nobody can log in as them.
Running the command again moves their sign-up dates back to "recent", so the weekly chart stays filled.
"""
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import Destination, SavedDestination, Trip

# name, joined (days ago), saved destination keys, trips as (destination key, starts in N days, nights, travelers)
DEMO_USERS = [
    ('Maria Santos',     1,  ['boracay', 'elnido', 'siargao'], [('boracay', 24, 4, 2)]),
    ('Paolo Reyes',      2,  ['siargao', 'coron'],             [('siargao', 40, 5, 3)]),
    ('Andrea Cruz',      4,  ['bohol', 'cebu'],                [('bohol', 12, 3, 2), ('cebu', -60, 3, 2)]),
    ('Miguel Bautista',  6,  ['batanes'],                      [('batanes', 75, 6, 1)]),
    ('Camille Garcia',  11,  ['elnido', 'coron', 'palawan'],   [('elnido', -20, 4, 4)]),
    ('Joshua Mendoza',  18,  ['baguio', 'sagada'],             [('baguio', 9, 2, 5)]),
    ('Bea Villanueva',  27,  ['vigan', 'boracay'],             []),
    ('Rafael Aquino',   41,  ['davao', 'siargao'],             [('siargao', -95, 6, 2)]),
]


def demo_email(name):
    first, last = name.lower().split(' ', 1)
    return f"{first}.{last.replace(' ', '')}@example.com"


class Command(BaseCommand):
    help = 'Add (or refresh) a few demo travelers for the admin charts. Use --remove to delete them.'

    def add_arguments(self, parser):
        parser.add_argument('--remove', action='store_true', help='delete the demo travelers')

    @transaction.atomic
    def handle(self, *args, **options):
        emails = [demo_email(name) for name, *_ in DEMO_USERS]
        if options['remove']:
            deleted = User.objects.filter(username__in=emails, is_staff=False).delete()[1].get('auth.User', 0)
            self.stdout.write(self.style.SUCCESS(f'Removed {deleted} demo travelers.'))
            return

        known = dict(Destination.objects.values_list('key', 'name'))
        now = timezone.now()
        today = timezone.localdate()
        added = 0
        for (name, days_ago, saved, trips), email in zip(DEMO_USERS, emails):
            user, created = User.objects.get_or_create(username=email, defaults={'email': email, 'first_name': name})
            if not created and user.is_staff:          # never touch a real admin account
                continue
            if created:
                user.set_unusable_password()
                added += 1
            joined = now - timedelta(days=days_ago, hours=(days_ago * 5) % 9)
            user.date_joined = joined
            user.last_login = joined + timedelta(hours=2)
            user.save()

            for key in saved:
                if key in known:
                    SavedDestination.objects.get_or_create(user=user, key=key)

            user.trips.all().delete()                   # rebuilt each run so trip dates stay relative to today
            for key, starts_in, nights, travelers in trips:
                if key not in known:
                    continue
                start = today + timedelta(days=starts_in)
                Trip.objects.create(
                    user=user, name=f'{known[key]} trip', destination=known[key], destination_key=key,
                    start_date=start, end_date=start + timedelta(days=nights), travelers=travelers,
                )

        self.stdout.write(self.style.SUCCESS(
            f'{added} demo travelers added, {len(DEMO_USERS) - added} brought up to date '
            f'({len(DEMO_USERS)} in total, all @example.com, no usable password).'))
