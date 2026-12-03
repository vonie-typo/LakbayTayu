from django.conf import settings
from django.db import models
from django.utils import timezone

from .destinations import CATEGORY_CHOICES, CATEGORY_LABELS

STATUS_CHOICES = [('live', 'Live'), ('draft', 'Draft')]

PACE_CHOICES = [('relaxed', 'Relaxed'), ('balanced', 'Balanced'), ('packed', 'Packed')]

EXPENSE_CATEGORIES = [
    ('lodging', 'Lodging'),
    ('food', 'Food'),
    ('transport', 'Transport'),
    ('activities', 'Activities'),
    ('other', 'Other'),
]

BOOKING_KINDS = [
    ('flight', 'Flight'),
    ('hotel', 'Hotel'),
    ('car', 'Vehicle rental'),
    ('tour', 'Local tour'),
]


class TravelerProfile(models.Model):
    """Saved traveler details and preferences, one per user. Created the first time it is needed."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='traveler_profile')
    home_city = models.CharField(max_length=80, blank=True)
    default_travelers = models.PositiveSmallIntegerField(default=1)
    budget_limit = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)   # per trip, PHP
    pace = models.CharField(max_length=10, choices=PACE_CHOICES, default='balanced')
    dietary = models.CharField(max_length=200, blank=True)        # comma-separated tags, see views.DIETARY_OPTIONS
    dietary_notes = models.CharField(max_length=200, blank=True)
    interests = models.CharField(max_length=200, blank=True)      # comma-separated category keys
    travel_notes = models.CharField(max_length=300, blank=True)

    def __str__(self):
        return f'Traveler profile of {self.user}'


class Trip(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='trips')
    name = models.CharField(max_length=120)
    destination = models.CharField(max_length=120)
    destination_key = models.CharField(max_length=40, blank=True)   # key in core/destinations.py when picked from the list
    start_date = models.DateField()
    end_date = models.DateField()
    travelers = models.PositiveSmallIntegerField(default=1)
    origin_name = models.CharField(max_length=80, blank=True)
    origin_lat = models.FloatField(null=True, blank=True)
    origin_lng = models.FloatField(null=True, blank=True)
    budget = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)   # PHP
    ended_early = models.BooleanField(default=False)   # the traveler pressed "End trip early"
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-start_date', '-id']

    @property
    def status(self):
        """Computed from the dates every time, so it can never go stale (or ended early by the traveler)."""
        return 'completed' if self.ended_early or self.end_date < timezone.localdate() else 'upcoming'

    def __str__(self):
        return f'{self.name} ({self.start_date} to {self.end_date})'


class ItineraryItem(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name='items')
    day = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField(null=True, blank=True)
    title = models.CharField(max_length=120)
    location_name = models.CharField(max_length=120, blank=True)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    notes = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ['day', 'start_time', 'id']

    def __str__(self):
        return f'{self.day} {self.start_time:%H:%M} {self.title}'


class Booking(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name='bookings')
    kind = models.CharField(max_length=10, choices=BOOKING_KINDS)
    title = models.CharField(max_length=120)
    provider = models.CharField(max_length=80, blank=True)
    confirmation = models.CharField(max_length=60, blank=True)
    start_date = models.DateField()
    start_time = models.TimeField(null=True, blank=True)       # check-in / departure / pick-up
    end_date = models.DateField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)         # check-out / arrival / drop-off
    cost = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    url = models.URLField(max_length=300, blank=True)
    notes = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ['start_date', 'start_time', 'id']

    def __str__(self):
        return f'{self.get_kind_display()}: {self.title}'


class TripMember(models.Model):
    """A person sharing the trip's costs. They do not need an account."""
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name='members')
    name = models.CharField(max_length=60)
    is_owner = models.BooleanField(default=False)

    class Meta:
        ordering = ['-is_owner', 'id']

    def __str__(self):
        return self.name


class Expense(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name='expenses')
    category = models.CharField(max_length=12, choices=EXPENSE_CATEGORIES, default='other')
    description = models.CharField(max_length=120)
    estimated = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    actual = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)   # blank = not spent yet
    paid_by = models.ForeignKey(TripMember, on_delete=models.SET_NULL, null=True, blank=True, related_name='paid_expenses')
    split_with = models.ManyToManyField(TripMember, blank=True, related_name='shared_expenses')   # none selected = everyone
    date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'{self.description} ({self.category})'


class SavedDestination(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved_destinations')
    key = models.CharField(max_length=40)          # matches a key in core/destinations.py
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-saved_at']
        constraints = [
            models.UniqueConstraint(fields=['user', 'key'], name='unique_saved_destination_per_user'),
        ]

    def __str__(self):
        return f'{self.user} saved {self.key}'


class Destination(models.Model):
    """A place people can explore. Only 'live' destinations show in the app; 'draft' ones are hidden."""
    key = models.SlugField(max_length=40, unique=True)             # short id used in URLs, saved places and photo names
    name = models.CharField(max_length=80)
    place = models.CharField(max_length=80)                        # province / city shown under the name
    category = models.CharField(max_length=12, choices=CATEGORY_CHOICES)
    status = models.CharField(max_length=5, choices=STATUS_CHOICES, default='draft')
    wiki = models.CharField(max_length=120, blank=True)            # Wikipedia title for live text and photos (blank = use the name)
    lat = models.FloatField()
    lng = models.FloatField()
    about = models.TextField(blank=True)
    chips = models.JSONField(default=list, blank=True)             # list of "things to do" highlights
    # popular tourist spots: [{'name', 'kind', 'note', 'lat', 'lng'}], see core/spots.py
    spots = models.JSONField(default=list, blank=True)
    # typical costs in pesos (estimates): {'hotel': {...}, 'food': [lo, hi], 'items': [...]}, see core/costs.py
    costs = models.JSONField(default=dict, blank=True)
    tips = models.TextField(blank=True)
    home_label = models.CharField(max_length=80, blank=True)       # label under the Home card (blank = "Name | Category")
    image = models.CharField(max_length=120, blank=True)           # file in core/static/core/Images/ (blank = none yet)
    extra_images = models.JSONField(default=list, blank=True)
    popular_rank = models.PositiveSmallIntegerField(null=True, blank=True, unique=True)   # 1-5 puts it in the Home "Top 5"
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.name} ({self.get_status_display()})'

    @property
    def is_live(self):
        return self.status == 'live'

    def to_dict(self):
        """The same shape the old DESTINATIONS list used, so templates, script.js and the services keep working."""
        label = CATEGORY_LABELS.get(self.category, self.category.title())
        return {
            'key': self.key, 'lat': self.lat, 'lng': self.lng,
            'wiki': self.wiki or self.name, 'name': self.name, 'place': self.place,
            'category': self.category, 'category_label': label,
            'home_label': self.home_label or f'{self.name} | {label}',
            'image': self.image, 'extra_images': list(self.extra_images or []),
            'popular_rank': self.popular_rank,
            'about': self.about, 'chips': list(self.chips or []), 'tips': self.tips,
            'spots': list(self.spots or []),
            'costs': dict(self.costs or {}),
        }


class TravelTip(models.Model):
    """A travel tip shown in the app (Travel Tips screen and the Home "Tip of the day"). Only 'live' tips are shown."""
    tag = models.CharField(max_length=40)                          # short label, e.g. Packing
    text = models.CharField(max_length=400)
    status = models.CharField(max_length=5, choices=STATUS_CHOICES, default='draft')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.tag}: {self.text[:40]}'

    @property
    def is_live(self):
        return self.status == 'live'

    def to_dict(self):
        return {'tag': self.tag, 'text': self.text}


class PackingItem(models.Model):
    """One line of the Packing Checklist on the Travel Tips screen. Only 'live' items are shown."""
    label = models.CharField(max_length=80)
    status = models.CharField(max_length=5, choices=STATUS_CHOICES, default='draft')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.label

    @property
    def is_live(self):
        return self.status == 'live'

    def to_dict(self):
        return {'id': self.pk, 'label': self.label}
