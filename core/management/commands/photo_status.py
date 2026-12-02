from django.core.management.base import BaseCommand

from core.catalog import live_destinations
from core.photos import place_image_names


class Command(BaseCommand):
    help = 'Shows how many photos each destination has (4 or more is the goal).'

    def handle(self, *args, **options):
        missing = 0
        DESTINATIONS = live_destinations()
        for d in DESTINATIONS:
            count = len(place_image_names(d))
            note = 'ok' if count >= 4 else f'needs {4 - count} more'
            missing += count < 4
            self.stdout.write(f"{d['key']:<16} {d['name']:<18} {count} photo(s)  {note}")
        self.stdout.write(f'\n{missing} of {len(DESTINATIONS)} places have fewer than 4 photos.')
        self.stdout.write('Name files like  <key>-1.jpg ... <key>-4.jpg  in core/static/core/Images/places/')
