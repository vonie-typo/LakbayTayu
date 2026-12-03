"""
Live destination info.

* About text + 2 extra photos -> Wikipedia REST API (free, no key)
* Restaurants and hotels, best rated first -> Foursquare Places API (needs FOURSQUARE_API_KEY)
* Without a Foursquare key (or when it finds nothing) -> OpenStreetMap Nominatim (free, no key):
  named restaurants and hotels around the destination, best-documented first. OpenStreetMap has
  no star ratings from visitors, so the page labels these "nearby" instead of "top rated".

Everything is fetched on the SERVER, so the API key never reaches the browser, and results
are cached so each destination hits the APIs at most once per PLACES_CACHE_SECONDS.
If an API is down or has no key, that section is simply left empty and the page still works.
"""

import json
import logging
import math
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

TIMEOUT = 6                       # seconds per outgoing request
USER_AGENT = 'LakbayTayu/1.0 (https://vonie.pythonanywhere.com; school project; Django)'   # Wikimedia asks for a contact link
FSQ_URL = 'https://places-api.foursquare.com/places/search'
FSQ_VERSION = '2025-06-17'
NOMINATIM_URL = 'https://nominatim.openstreetmap.org/search'
NOMINATIM_GAP = 1.1               # seconds between calls: Nominatim allows at most 1 request per second
WIKI_URL = 'https://en.wikipedia.org/api/rest_v1/page/summary/'
WIKI_MEDIA_URL = 'https://en.wikipedia.org/api/rest_v1/page/media-list/'
PHOTO_WIDTH = 1280                # width asked for, so the cover stays sharp on a big screen
EXTRA_PHOTOS = 2                  # photos added to every destination, on top of the ones in /static
PHOTO_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.webp')
# Wikimedia serves thumbnails from thumb.wikimedia.org (newer) or upload.wikimedia.org (older)
WIKIMEDIA_PHOTO_HOSTS = ('https://upload.wikimedia.org/', 'https://thumb.wikimedia.org/')
PHOTO_SKIP_WORDS = ('map', 'flag', 'seal', 'logo', 'coat_of_arms', 'locator', 'location', 'icon',
                    'diagram', 'chart', 'graph', 'symbol', 'emblem', 'poster', 'portrait')
STALE_SECONDS = 30 * 24 * 60 * 60   # keep an old copy around to fall back on
INCOMPLETE_CACHE_SECONDS = 10 * 60  # a copy without the Wikipedia part is retried after 10 minutes


def _ssl_context():
    """Verify HTTPS with certifi's up-to-date certificate list.

    Python on Windows otherwise uses the Windows certificate store, which on some PCs is missing
    newer root certificates (for example Let's Encrypt's, used by Wikipedia) and then fails with
    "certificate has expired". Falls back to the system store if certifi is not installed.
    """
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


_SSL_CONTEXT = _ssl_context()


def _get_json(url, headers):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_SSL_CONTEXT) as resp:   # noqa: S310 (fixed https URLs)
        return json.loads(resp.read().decode('utf-8'))


# ---------------------------------------------------------------- Wikipedia

def fetch_wikipedia(title):
    """Returns {'extract', 'url'} or None."""
    if not title:
        return None
    url = WIKI_URL + urllib.parse.quote(title.replace(' ', '_'), safe='')
    try:
        data = _get_json(url, {'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log.warning('Wikipedia lookup failed for %s: %s', title, exc)
        return None
    extract = (data.get('extract') or '').strip()
    if not extract or data.get('type') == 'disambiguation':
        return None
    page = ((data.get('content_urls') or {}).get('desktop') or {}).get('page', '')
    return {'extract': extract, 'url': page}


def fetch_wikipedia_photos(title, limit=EXTRA_PHOTOS):
    """Up to `limit` real photos from the destination's Wikipedia article (free-licensed, Wikimedia).

    Returns a list of https URLs. Maps, flags, logos and other non-photos are skipped.
    """
    if not title:
        return []
    url = WIKI_MEDIA_URL + urllib.parse.quote(title.replace(' ', '_'), safe='')
    try:
        data = _get_json(url, {'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log.warning('Wikipedia photo lookup failed for %s: %s', title, exc)
        return []
    photos = []
    for item in (data.get('items') or []):
        if item.get('type') != 'image' or item.get('showInGallery') is False:
            continue
        name = (item.get('title') or '').lower()
        if not name.endswith(PHOTO_EXTENSIONS) or any(w in name for w in PHOTO_SKIP_WORDS):
            continue
        srcset = item.get('srcset') or []
        if not srcset:
            continue
        src = (srcset[-1].get('src') or '').strip()          # the largest size Wikipedia prepared
        if src.startswith('//'):
            src = 'https:' + src
        if not src.startswith(WIKIMEDIA_PHOTO_HOSTS):
            continue
        # ask for a sharper 1280px copy; the page falls back to the small one if Wikimedia has no such size
        src = re.sub(r'/(\d+)px-([^/]+)$', lambda m: f'/{max(int(m.group(1)), PHOTO_WIDTH)}px-{m.group(2)}', src)
        if src in photos:
            continue
        photos.append(src)
        if len(photos) >= limit:
            break
    return photos


# ---------------------------------------------------------------- Foursquare

def _parse_places(payload):
    out = []
    for r in (payload.get('results') or []):
        name = r.get('name')
        if not name:
            continue
        loc = r.get('location') or {}
        cats = r.get('categories') or []
        rating = r.get('rating')
        out.append({
            'name': name,
            'rating': round(float(rating), 1) if isinstance(rating, (int, float)) else None,
            'address': loc.get('formatted_address') or loc.get('address') or '',
            'category': (cats[0].get('name') if cats and isinstance(cats[0], dict) else '') or '',
            'distance': r.get('distance'),
            'website': r.get('website') or '',
        })
    return out


def _fsq_search(lat, lng, query, radius, limit, with_rating):
    params = {
        'll': f'{lat},{lng}',
        'radius': radius,
        'query': query,
        'limit': limit,
        'fields': 'fsq_place_id,name,location,categories,distance,website' + (',rating' if with_rating else ''),
    }
    if with_rating:
        params['sort'] = 'RATING'
    headers = {
        'Authorization': f'Bearer {settings.FOURSQUARE_API_KEY}',
        'X-Places-Api-Version': FSQ_VERSION,
        'Accept': 'application/json',
        'User-Agent': USER_AGENT,
    }
    return _parse_places(_get_json(FSQ_URL + '?' + urllib.parse.urlencode(params), headers))


def fetch_top_places(lat, lng, query, radius=15000, limit=5):
    """Best-rated places near a point. Returns a list (possibly empty)."""
    if not settings.FOURSQUARE_API_KEY:
        return []
    try:
        places = _fsq_search(lat, lng, query, radius, limit, with_rating=True)
    except urllib.error.HTTPError as exc:
        # Ratings are a premium field; if the plan does not include them, retry without.
        if exc.code in (400, 402, 403):
            try:
                places = _fsq_search(lat, lng, query, radius, limit, with_rating=False)
            except (urllib.error.URLError, OSError, ValueError) as exc2:
                log.warning('Foursquare %s lookup failed: %s', query, exc2)
                return []
        else:
            log.warning('Foursquare %s lookup failed: %s', query, exc)
            return []
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log.warning('Foursquare %s lookup failed: %s', query, exc)
        return []
    places.sort(key=lambda p: (p['rating'] is None, -(p['rating'] or 0)))
    return places[:limit]


# ---------------------------------------------------------------- OpenStreetMap (no key)

_nominatim_lock = threading.Lock()
_nominatim_last = 0.0
OSM_HOTEL_TYPES = {'hotel': 'Hotel', 'resort': 'Resort', 'guest_house': 'Guest house', 'hostel': 'Hostel',
                   'motel': 'Motel', 'apartment': 'Apartment', 'chalet': 'Chalet'}
OSM_DETAIL_TAGS = ('website', 'contact:website', 'phone', 'contact:phone', 'opening_hours', 'cuisine',
                   'stars', 'wikidata', 'wikipedia', 'email', 'facebook', 'contact:facebook')


def _distance_m(lat1, lng1, lat2, lng2):
    """Great-circle distance in metres."""
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)))


def _nominatim(params):
    """One Nominatim search, spaced at least NOMINATIM_GAP seconds from the previous one (usage policy)."""
    global _nominatim_last
    with _nominatim_lock:
        wait = NOMINATIM_GAP - (time.monotonic() - _nominatim_last)
        if wait > 0:
            time.sleep(wait)
        try:
            return _get_json(NOMINATIM_URL + '?' + urllib.parse.urlencode(params),
                             {'User-Agent': USER_AGENT, 'Accept': 'application/json', 'Accept-Language': 'en'})
        finally:
            _nominatim_last = time.monotonic()


def _parse_osm(rows, lat, lng, kind):
    out, seen = [], set()
    for row in rows if isinstance(rows, list) else []:
        name = (row.get('name') or '').strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        tags = row.get('extratags') or {}
        addr = row.get('address') or {}
        if kind == 'restaurant':
            cuisine = (tags.get('cuisine') or '').split(';')[0].replace('_', ' ').strip()
            category = f'{cuisine.title()} restaurant' if cuisine else 'Restaurant'
        else:
            category = OSM_HOTEL_TYPES.get(row.get('type'), 'Hotel')
        stars = tags.get('stars') or ''
        stars = int(float(stars)) if re.fullmatch(r'\d(\.\d)?', stars) else None
        if stars:
            category = f'{stars}-star {category.lower()}'
        parts = [addr.get('road'), addr.get('suburb') or addr.get('village') or addr.get('town') or addr.get('city')]
        try:
            dist = _distance_m(lat, lng, float(row['lat']), float(row['lon']))
        except (KeyError, TypeError, ValueError):
            dist = None
        out.append({
            'name': name, 'rating': None, 'stars': stars, 'category': category,
            'address': ', '.join(part for part in parts if part),
            'distance': dist,
            'website': next((w for w in (tags.get('website'), tags.get('contact:website'), tags.get('url'))
                             if w and w.startswith(('http://', 'https://'))), ''),
            'score': sum(1 for t in OSM_DETAIL_TAGS if tags.get(t)) + float(row.get('importance') or 0) * 10,
        })
    # best-documented places first (website, phone, hours, cuisine...), then the closest
    out.sort(key=lambda place: (-place['score'], place['distance'] if place['distance'] is not None else 10 ** 9))
    for place in out:
        del place['score']
    return out


def fetch_osm_places(lat, lng, kind, limit=5):
    """Named restaurants ('restaurant') or hotels ('hotel') around a point from OpenStreetMap.

    Returns a list (possibly empty). Looks about 6.5 km around the point first, then about 22 km.
    """
    found = []
    for half in (0.06, 0.2):
        params = {'amenity': kind, 'format': 'jsonv2', 'limit': 20, 'bounded': 1,
                  'extratags': 1, 'addressdetails': 1,
                  'viewbox': f'{lng - half},{lat + half},{lng + half},{lat - half}'}
        try:
            found = _parse_osm(_nominatim(params), lat, lng, kind)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            log.warning('OpenStreetMap %s lookup failed: %s', kind, exc)
            return []
        if len(found) >= 3:
            break
    return found[:limit]


# ---------------------------------------------------------------- public entry point

def get_place_info(dest):
    """Wikipedia summary + top restaurants + top hotels for a destination dict, cached."""
    key = f'place-info-v4:{dest["key"]}'
    fresh = cache.get(key)
    if fresh is not None:
        return fresh

    restaurants = fetch_top_places(dest['lat'], dest['lng'], 'restaurant')
    hotels = fetch_top_places(dest['lat'], dest['lng'], 'hotel')
    source = 'foursquare' if (restaurants or hotels) else ''
    if not source:                                 # no Foursquare key, or it found nothing: OpenStreetMap
        restaurants = fetch_osm_places(dest['lat'], dest['lng'], 'restaurant')
        hotels = fetch_osm_places(dest['lat'], dest['lng'], 'hotel')
        source = 'openstreetmap' if (restaurants or hotels) else ''
    info = {
        'wikipedia': fetch_wikipedia(dest.get('wiki')),
        'photos': fetch_wikipedia_photos(dest.get('wiki')),
        'restaurants': restaurants,
        'hotels': hotels,
        'places_source': source,                   # 'foursquare' (rated), 'openstreetmap' (no ratings) or ''
        'ratings_enabled': source == 'foursquare',
    }

    stale_key = key + ':stale'
    got_anything = info['wikipedia'] or info['photos'] or info['restaurants'] or info['hotels']
    if got_anything:
        # Wikipedia sometimes refuses a burst of requests; then keep this copy only briefly and try again soon.
        complete = info['wikipedia'] is not None or not dest.get('wiki')
        cache.set(key, info, settings.PLACES_CACHE_SECONDS if complete else INCOMPLETE_CACHE_SECONDS)
        cache.set(stale_key, info, STALE_SECONDS)
        return info

    # Nothing came back (offline / quota used up): reuse an older copy if we have one,
    # and only retry after a short pause instead of hammering the APIs.
    old = cache.get(stale_key)
    result = old if old is not None else info
    cache.set(key, result, 5 * 60)
    return result
