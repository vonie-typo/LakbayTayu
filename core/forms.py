from django import forms
from django.contrib.auth.models import User
from django.utils.text import slugify

from . import bad_words
from .destinations import POPULAR_LIMIT
from .models import Destination, PackingItem, TravelTip

MAX_CHIPS = 6
MAX_CHIP_LENGTH = 60


class MaskedPasswordInput(forms.TextInput):
    """A text box drawn as dots (class pw-mask) instead of type="password".

    Chrome ignores autocomplete="off" on password boxes and offers every login saved for the address;
    without a password box it offers none. Like PasswordInput, it never sends the typed value back.
    """

    def __init__(self, attrs=None):
        base = {'class': 'pw-mask', 'autocomplete': 'off', 'autocapitalize': 'off',
                'autocorrect': 'off', 'spellcheck': 'false'}
        super().__init__({**base, **(attrs or {})})

    def format_value(self, value):
        return None


def mask_password_fields(form):
    """Swap every password box in a form (e.g. Django's PasswordChangeForm) for MaskedPasswordInput."""
    for field in form.fields.values():
        if isinstance(field.widget, forms.PasswordInput):
            field.widget = MaskedPasswordInput({k: v for k, v in field.widget.attrs.items() if k != 'autocomplete'})
    return form


class NoBadWordsMixin:
    """Refuses offensive or vulgar words in any text field of the form (core/bad_words.py)."""
    def clean(self):
        cleaned = super().clean()
        for name, value in list(cleaned.items()):
            if isinstance(value, str) and name not in ('key', 'lat', 'lng'):
                check = value.partition('@')[0] if name == 'email' else value
                if bad_words.is_offensive(check):
                    self.add_error(name, bad_words.MESSAGE)
        return cleaned


class DestinationForm(NoBadWordsMixin, forms.ModelForm):
    chips_text = forms.CharField(
        label='Highlights', required=False,
        widget=forms.Textarea(attrs={'rows': 4, 'placeholder': 'Island hopping\nSunset sailing\nBeachfront dining'}),
        help_text=f'One per line, up to {MAX_CHIPS}. Shown as chips on the detail page and as ideas in the trip planner.')

    class Meta:
        model = Destination
        fields = ['name', 'key', 'place', 'category', 'status', 'lat', 'lng', 'about', 'tips',
                  'wiki', 'home_label', 'popular_rank']
        labels = {
            'place': 'Province / city', 'lat': 'Latitude', 'lng': 'Longitude',
            'wiki': 'Wikipedia title', 'home_label': 'Home card label',
            'popular_rank': 'Top 5 rank', 'tips': 'Travel tip',
        }
        help_texts = {
            'key': 'Short id, letters and numbers (e.g. elnido). Chosen once, so leave it blank to build it from the name.',
            'wiki': 'Used for the live description and extra photos. Blank = the name.',
            'home_label': 'Text under the Home card. Blank = "Name | Category".',
            'popular_rank': f'1 to {POPULAR_LIMIT} puts it in the Home "Top {POPULAR_LIMIT}" (only while Live). Blank = not featured.',
            'lat': 'Between -90 and 90.', 'lng': 'Between -180 and 180.',
        }
        widgets = {
            'status': forms.RadioSelect,
            'about': forms.Textarea(attrs={'rows': 3}),
            'tips': forms.Textarea(attrs={'rows': 2}),
            'lat': forms.NumberInput(attrs={'step': 'any'}),
            'lng': forms.NumberInput(attrs={'step': 'any'}),
            'popular_rank': forms.NumberInput(attrs={'min': 1, 'max': POPULAR_LIMIT}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['key'].required = False
        self.fields['about'].required = True
        self.fields['status'].choices = Destination._meta.get_field('status').choices
        if self.instance.pk:
            self.fields['key'].disabled = True        # saved places and photos point at the key
            self.fields['chips_text'].initial = '\n'.join(self.instance.chips or [])

    def clean_name(self):
        return self.cleaned_data['name'].strip()

    def clean_key(self):
        key = (self.cleaned_data.get('key') or '').strip().lower()
        if not key and not self.instance.pk:
            key = slugify(self.cleaned_data.get('name', '')).replace('-', '')[:40]
            if not key:
                raise forms.ValidationError('Could not build a key from the name. Type one in.')
        return key

    def clean_lat(self):
        lat = self.cleaned_data['lat']
        if not -90 <= lat <= 90:
            raise forms.ValidationError('Latitude must be between -90 and 90.')
        return lat

    def clean_lng(self):
        lng = self.cleaned_data['lng']
        if not -180 <= lng <= 180:
            raise forms.ValidationError('Longitude must be between -180 and 180.')
        return lng

    def clean_chips_text(self):
        chips = [line.strip() for line in (self.cleaned_data.get('chips_text') or '').splitlines() if line.strip()]
        if len(chips) > MAX_CHIPS:
            raise forms.ValidationError(f'Use at most {MAX_CHIPS} highlights.')
        if any(len(c) > MAX_CHIP_LENGTH for c in chips):
            raise forms.ValidationError(f'Keep each highlight under {MAX_CHIP_LENGTH} characters.')
        return chips

    def clean_popular_rank(self):
        rank = self.cleaned_data.get('popular_rank')
        if rank is None:
            return None
        if not 1 <= rank <= POPULAR_LIMIT:
            raise forms.ValidationError(f'Rank must be between 1 and {POPULAR_LIMIT}.')
        holder = Destination.objects.filter(popular_rank=rank).exclude(pk=self.instance.pk).first()
        if holder:
            raise forms.ValidationError(f'Rank {rank} is already used by {holder.name}. Clear it there first.')
        return rank

    def save(self, commit=True):
        self.instance.chips = self.cleaned_data['chips_text']
        return super().save(commit)


class TipForm(NoBadWordsMixin, forms.ModelForm):
    class Meta:
        model = TravelTip
        fields = ['tag', 'text', 'status']
        labels = {'tag': 'Label', 'text': 'Tip'}
        help_texts = {
            'tag': 'A short heading such as Packing, Booking or Safety.',
            'text': 'One or two sentences (up to 400 characters).',
        }
        widgets = {
            'text': forms.Textarea(attrs={'rows': 4, 'maxlength': 400}),
            'status': forms.RadioSelect,
        }

    def clean_tag(self):
        return self.cleaned_data['tag'].strip()

    def clean_text(self):
        return self.cleaned_data['text'].strip()


class PackingForm(NoBadWordsMixin, forms.ModelForm):
    class Meta:
        model = PackingItem
        fields = ['label', 'status']
        labels = {'label': 'Item'}
        help_texts = {'label': 'What to pack, e.g. Sunscreen (up to 80 characters).'}
        widgets = {'status': forms.RadioSelect}

    def clean_label(self):
        return self.cleaned_data['label'].strip()


class ProfileForm(NoBadWordsMixin, forms.ModelForm):
    """The admin's own username, display name and email."""
    class Meta:
        model = User
        fields = ['username', 'first_name', 'email']
        labels = {'username': 'Username', 'first_name': 'Display name', 'email': 'Email'}
        help_texts = {
            'username': 'What you type to log in. Letters, numbers and @ . + - _ only.',
            'first_name': 'Shown in the dashboard greeting. This is not your login name.',
            'email': 'You can also log in with this email.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['first_name'].required = True
        self.fields['email'].required = True

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        # Django only blocks an exact duplicate; also block one that differs only in upper/lower case.
        if User.objects.filter(username__iexact=username).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('That username is already taken.')
        return username

    def clean_first_name(self):
        return self.cleaned_data['first_name'].strip()

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()
