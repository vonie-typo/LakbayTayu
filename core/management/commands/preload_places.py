"""Fetches the live info (Wikipedia, photos, restaurants, hotels, rental shops) for every Live destination ahead of time.

    python manage.py preload_places            # fill the cache (skips places already cached)
    python manage.py preload_places --refresh  # fetch everything again

Without this, the first person to open each destination waits a few seconds while the server asks Wikipedia
and OpenStreetMap. Results stay cached for a week (PLACES_CACHE_SECONDS); on PythonAnywhere a daily scheduled
task can run this command so the cache never runs out. Requests are paced, and a destination that comes back
without its Wikipedia part (Wikipedia sometimes refuses a burst of requests) is tried again at the end.
"""
import time

from django.core.cache import cache
from django.core.management.base import BaseCommand

from core.catalog import live_destinations
from core import rentals
from core.places_service import get_place_info

PAUSE = 3.0            # seconds between destinations; Wikipedia limits shared hosting addresses strictly
RETRY_ROUNDS = 3
RETRY_WAIT = 60         # seconds to wait before trying the incomplete ones again


def _key(dest):
    return f'place-info-v4:{dest["key"]}'


def _complete(info, dest):
    return info is not None and (info['wikipedia'] is not None or not dest.get('wiki'))


class Command(BaseCommand):
    help = 'Pre-load the live info for every Live destination so destination pages open fast.'

    def add_arguments(self, parser):
        parser.add_argument('--refresh', action='store_true', help='fetch every destination again')

    def _load(self, dest):
        cache.delete(_key(dest))
        info = get_place_info(dest)
        self.stdout.write(f"  {dest['name']}: {'Wikipedia, ' if info['wikipedia'] else 'no Wikipedia, '}"
                          f"{len(info['photos'])} photos, {len(info['restaurants'])} restaurants, "
                          f"{len(info['hotels'])} hotels")
        time.sleep(PAUSE)
        return info

    def handle(self, *args, **options):
        started = time.monotonic()
        dests = live_destinations()
        todo = [d for d in dests if options['refresh'] or not _complete(cache.get(_key(d)), d)]
        skipped = len(dests) - len(todo)
        for dest in todo:
            self._load(dest)
        for round_no in range(RETRY_ROUNDS):
            incomplete = [d for d in todo if not _complete(cache.get(_key(d)), d)]
            if not incomplete:
                break
            self.stdout.write(f'Trying {len(incomplete)} again (round {round_no + 1})...')
            time.sleep(RETRY_WAIT)
            for dest in incomplete:
                self._load(dest)
        # vehicle rental shops (Bookings tab), cached separately
        for dest in dests:
            if options['refresh']:
                cache.delete(rentals.cache_key(dest['key']))
            if cache.get(rentals.cache_key(dest['key'])) is None:
                shops = rentals.get_shops(dest)
                self.stdout.write(f"  {dest['name']}: {len(shops)} rental shops")
                time.sleep(PAUSE)
        incomplete = [d['name'] for d in todo if not _complete(cache.get(_key(d)), d)]
        self.stdout.write(self.style.SUCCESS(
            f'Pre-loaded {len(todo)} destinations ({skipped} were already cached) in '
            f'{time.monotonic() - started:.0f} s.'
            + (f' Still without Wikipedia: {", ".join(incomplete)}; run the command again later.' if incomplete else '')))
