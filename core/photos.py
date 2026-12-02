"""
Finds the photos for a destination.

Drop up to 6 photos per place into  core/static/core/Images/places/  named after the destination key:

    boracay-1.jpg  boracay-2.jpg  boracay-3.jpg  boracay-4.jpg   (.jpg .jpeg .png .webp all work)

The pages crossfade through whatever exists, in number order. Nothing else to edit.
Run  python manage.py photo_status  to see which places still need photos.
"""

from django.contrib.staticfiles import finders
from django.templatetags.static import static

PLACES_DIR = 'core/Images/places/'
EXTENSIONS = ('jpg', 'jpeg', 'png', 'webp')
MAX_PHOTOS = 6


def _exists(name):
    return finders.find('core/Images/' + name) is not None


def place_image_names(dest):
    """File names (relative to core/Images/) that exist for this destination, in display order."""
    names = []
    if dest.get('image') and _exists(dest['image']):
        names.append(dest['image'])
    for extra in dest.get('extra_images', []):
        if _exists(extra):
            names.append(extra)
    for n in range(1, MAX_PHOTOS + 1):
        for ext in EXTENSIONS:
            rel = f"places/{dest['key']}-{n}.{ext}"
            if _exists(rel):
                names.append(rel)
                break
    return names


def place_images(dest):
    """Static URLs for this destination's photos."""
    return [static('core/Images/' + name) for name in place_image_names(dest)]
