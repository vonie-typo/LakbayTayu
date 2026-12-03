"""Vehicle rentals for the Bookings tab: typical rental rates and real rental shops near a destination.

* Rates are ESTIMATES of usual Philippine rental prices per hour and per day, scaled by the destination's price level
  (the same level core/costs.py uses), so Boracay costs more than Vigan. No shop publishes live prices, so the app
  always labels these as typical prices to confirm with the shop.
* Shops are real places from OpenStreetMap (car, motorbike and bicycle rentals within about 22 km), found with the
  same paced Nominatim search as the hotels and restaurants. They are cached like the other live info.
"""

import logging
import urllib.error
import urllib.parse

from django.conf import settings
from django.core.cache import cache

from . import places_service
from .costs import _DATA as COST_DATA

log = logging.getLogger(__name__)

CACHE_VERSION = 'rental-shops-v1'
RETRY_SECONDS = 10 * 60          # a failed lookup is tried again after 10 minutes
SEARCH_HALF_DEGREES = 0.2        # about 22 km around the destination
MAX_SHOPS = 12

# key, label, (per hour low, high), (per day low, high), what the day rate usually includes
VEHICLES = [
    ('motorbike', 'Motorbike / scooter', (100, 150), (350, 600),
     "24 hours; helmet usually included. A driver's license is needed."),
    ('car', 'Car, self-drive', (250, 400), (1800, 3000),
     '24 hours; fuel not included. Most shops ask for a license and a deposit.'),
    ('car_driver', 'Car with driver', (350, 500), (2500, 4000),
     "Up to 10 hours with a driver; fuel and the driver's meals may be extra."),
    ('van', 'Van with driver (10 to 14 seats)', (500, 800), (3500, 6000),
     'Up to 10 hours with a driver; good for groups and airport transfers.'),
    ('bicycle', 'Bicycle', (50, 100), (250, 500), 'Whole day; some shops include a lock and helmet.'),
]
VEHICLE_KEYS = [v[0] for v in VEHICLES]


def _round(value, step):
    return int(round(value / step) * step)


def rates(key):
    """Typical rental rates for a destination, in pesos."""
    level = COST_DATA.get(key, (1.0, []))[0]
    return [{
        'key': vkey, 'label': label,
        'hour': [_round(hour[0] * level, 10), _round(hour[1] * level, 10)],
        'day': [_round(day[0] * level, 50), _round(day[1] * level, 50)],
        'note': note,
    } for vkey, label, hour, day, note in VEHICLES]


def _shop_vehicles(row):
    """Which vehicle types a shop rents, from its OpenStreetMap type and name."""
    kind = row.get('type') or ''
    name = (row.get('name') or '').lower()
    if kind == 'car_rental':
        found = ['car', 'car_driver', 'van']
        if any(w in name for w in ('motor', 'scooter', 'bike')):
            found.insert(0, 'motorbike')
        return found
    if kind == 'bicycle_rental':
        return ['bicycle']
    if kind in ('motorcycle_rental', 'motorcycle') and ('rent' in name or kind == 'motorcycle_rental'):
        found = ['motorbike']
        if 'car' in name or 'van' in name:
            found += ['car', 'car_driver', 'van']
        return found
    return []


KIND_LABELS = {'motorbike': 'Motorbike rental', 'car': 'Car and van rental', 'bicycle': 'Bicycle rental'}


def _parse_shops(rows, lat, lng):
    out, seen = [], set()
    for row in rows:
        name = (row.get('name') or '').strip()
        vehicles = _shop_vehicles(row)
        if not name or not vehicles or name.lower() in seen:
            continue
        seen.add(name.lower())
        tags = row.get('extratags') or {}
        addr = row.get('address') or {}
        parts = [addr.get('road'), addr.get('suburb') or addr.get('village') or addr.get('town') or addr.get('city')]
        try:
            shop_lat, shop_lng = float(row['lat']), float(row['lon'])
            dist = places_service._distance_m(lat, lng, shop_lat, shop_lng)
        except (KeyError, TypeError, ValueError):
            shop_lat = shop_lng = dist = None
        if 'car' in vehicles and 'motorbike' in vehicles:
            kind_label = 'Car, van and motorbike rental'
        else:
            kind_label = KIND_LABELS.get('car' if 'car' in vehicles else vehicles[0], 'Rental shop')
        out.append({
            'name': name,
            'kind': kind_label,
            'vehicles': vehicles,
            'address': ', '.join(p for p in parts if p),
            'distance': dist,
            'lat': shop_lat, 'lng': shop_lng,
            'website': next((w for w in (tags.get('website'), tags.get('contact:website'), tags.get('url'))
                             if w and w.startswith(('http://', 'https://'))), ''),
            'phone': tags.get('phone') or tags.get('contact:phone') or '',
        })
    out.sort(key=lambda s: s['distance'] if s['distance'] is not None else 10 ** 9)
    return out[:MAX_SHOPS]


def fetch_shops(lat, lng):
    """Rental shops around a point. Returns (shops, ok); ok is False when OpenStreetMap could not be reached."""
    half = SEARCH_HALF_DEGREES
    box = {'format': 'jsonv2', 'limit': 25, 'bounded': 1, 'extratags': 1, 'addressdetails': 1,
           'viewbox': f'{lng - half},{lat + half},{lng + half},{lat - half}'}
    rows = []
    for search in ({'amenity': 'car_rental'}, {'q': 'motorbike rental'}, {'amenity': 'bicycle_rental'}):
        try:
            found = places_service._nominatim(dict(box, **search))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            log.warning('OpenStreetMap rental lookup failed: %s', exc)
            return [], False
        rows += found if isinstance(found, list) else []
    return _parse_shops(rows, lat, lng), True


def cache_key(dest_key):
    return f'{CACHE_VERSION}:{dest_key}'


def get_shops(dest):
    key = cache_key(dest['key'])
    shops = cache.get(key)
    if shops is None:
        shops, ok = fetch_shops(dest['lat'], dest['lng'])
        cache.set(key, shops, settings.PLACES_CACHE_SECONDS if ok else RETRY_SECONDS)
    return shops


def search_url(dest_name):
    """A Google Maps search for rental shops, for places OpenStreetMap does not list yet."""
    q = urllib.parse.quote(f'vehicle rental near {dest_name}, Philippines')
    return f'https://www.google.com/maps/search/{q}'


def rental_info(dest):
    return {
        'vehicles': rates(dest['key']),
        'shops': get_shops(dest),
        'search_url': search_url(dest['name']),
    }
