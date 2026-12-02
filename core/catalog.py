"""Reads destinations from the database. Everything the app shows to visitors goes through here."""

from .destinations import CATEGORY_LABELS
from .models import Destination, PackingItem, TravelTip


def live_destinations():
    """Live destinations as dicts (the shape templates and script.js expect), in list order."""
    return [d.to_dict() for d in Destination.objects.filter(status='live')]


def live_keys():
    return set(Destination.objects.filter(status='live').values_list('key', flat=True))


def get_destination(key, live_only=False):
    """One destination as a dict, or None. Existing trips still resolve a place that is now a Draft."""
    qs = Destination.objects.filter(key=key)
    if live_only:
        qs = qs.filter(status='live')
    obj = qs.first()
    return obj.to_dict() if obj else None


def live_categories(destinations):
    """Category filter chips: only categories that have at least one live destination."""
    used = {d['category'] for d in destinations}
    return [{'key': k, 'label': v} for k, v in CATEGORY_LABELS.items() if k in used]


def live_tips():
    """Live travel tips as {'tag', 'text'} dicts."""
    return [t.to_dict() for t in TravelTip.objects.filter(status='live')]


def live_packing():
    """Live packing checklist items as {'id', 'label'} dicts."""
    return [i.to_dict() for i in PackingItem.objects.filter(status='live')]
