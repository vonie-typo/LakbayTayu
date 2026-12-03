"""Blocks vulgar words, slurs and curse words (English and Filipino) in what people type.

Used for every piece of text a traveler saves (trip names, activities, notes, bookings, expenses,
companions, profile), the sign-up name and email, and the admin forms. The word lists are stored
ROT13-scrambled so the slurs do not appear as plain text in the source code.

Text is compared word by word after common tricks are undone: capital letters, numbers and symbols used
as letters (f*ck, sh1t, @ss, n1gg@), stretched letters (fuuuuck), and letters spaced or dotted apart
(f u c k, f.u.c.k). Whole words are compared, so place names that only contain a bad word inside another
word (Scunthorpe, Puerto Princesa, Tagaytay) are not blocked.
"""

import codecs
import re
import unicodedata

def _decode(text):
    return [codecs.decode(w, 'rot13') for w in text.split()]

WORDS = set(_decode('shpx shpxf shpxrq shpxre shpxref shpxvat shpxva spx shx shd cuhpx zbgureshpxre zbgureshpxref zs zsre fuvg fuvgf fuvggl fuvgurnq ohyyfuvg ubefrfuvg ovgpu ovgpurf ovgpul ovngpu nffubyr nffubyrf nefrubyr wnpxnff qhzonff phag phagf gjng gjngf jnaxre jnaxref qvpxurnq qvpxurnqf pbpxfhpxre pbpxfhpxref chffl chffvrf juber juberf fyhg fyhgf ubr avttre avttref avttn avttnf avtthu avtn avttre avtf arteb snttbg snttbgf snt sntf ergneq ergneqf ergneqrq genaal genaavrf puvax puvaxf fcvp fcvpf xvxr xvxrf jrgonpx jrgonpxf tbbx tbbxf cbea cbeab chgnatvan chgnatvanzb chgnatlan gnatvan gnatvanzb xvatvan xvatvanzb chxvatvan chxvatvanzb chxv chgn cbgn cbgnatvan chgn chgentvf chalrgn tntb tntn tnth hyby byby hyhy gnenagnqb gnenagnqn gnatn obob obovgn vahgvy cnxlh cnxlb cnxfurg cnxvatfurg xhcny oheng gvgv chxr crxcrx xnagbg xnaghgna wnxby uvaqbg gnzbq ovyng'))
PHRASES = [p.replace('_', ' ') for p in _decode('chgnat_van gnat_van chgn_at_van nanx_at_chgn unlbc_xn fba_bs_n_ovgpu cnx_lh cnx_furg xvat_van')]
STEMS = tuple(_decode('shpx avtt zbgures pbpxfhpx fuvgurnq ovgpu snttbg phag chgnatva gnatva chxvatva'))      # any word starting with these
ALLOWED = set(_decode('avttyr avttyrf avttyvat avttyrq avttneq avttneqyl ovgpuva'))       # real words that start with a stem

MESSAGE = 'Please remove offensive or vulgar words. LakbayTayu PH does not allow them.'

LEET = str.maketrans({'0': 'o', '1': 'i', '!': 'i', '|': 'i', '3': 'e', '4': 'a', '@': 'a', '5': 's', '$': 's',
                      '7': 't', '+': 't', '8': 'b', '9': 'g', '*': 'u'})
_SQUEEZE = re.compile(r'(.)\1+')


def _letters(text):
    text = unicodedata.normalize('NFKD', str(text)).encode('ascii', 'ignore').decode().lower()
    return text.translate(LEET)


def _bad_word(word):
    if not word or word in ALLOWED:
        return False
    squeezed = _SQUEEZE.sub(r'\1', word)
    for w in (word, squeezed):
        if w in WORDS or (w.startswith(STEMS) and w not in ALLOWED):
            return True
    return False


def is_offensive(text):
    """True when the text contains a blocked word or phrase."""
    if not text:
        return False
    text = _letters(text)
    tokens = re.findall(r'[a-z]+', text)
    if any(_bad_word(t) for t in tokens):
        return True
    # letters typed apart: "f u c k", "f.u.c.k", "f-u-c-k"
    run = ''
    for t in tokens + ['']:
        if len(t) == 1:
            run += t
            continue
        if len(run) >= 3 and (_bad_word(run) or any(w in run for w in WORDS if len(w) >= 4)):
            return True
        run = ''
    spaced = ' ' + ' '.join(tokens) + ' '
    squeezed = ' ' + ' '.join(_SQUEEZE.sub(r'\1', t) for t in tokens) + ' '
    return any(f' {p} ' in spaced or f' {p} ' in squeezed for p in PHRASES)


SKIP_KEYS = ('url', 'website', 'password', 'code', 'confirmation', 'lat', 'lng')


def find_in(data, label=''):
    """The first offensive string inside a JSON value (dicts and lists are searched), or None."""
    if isinstance(data, str):
        return data if is_offensive(data) else None
    if isinstance(data, dict):
        for key, value in data.items():
            if any(s in str(key).lower() for s in SKIP_KEYS):
                continue
            hit = find_in(value)
            if hit is not None:
                return hit
    if isinstance(data, list):
        for value in data:
            hit = find_in(value)
            if hit is not None:
                return hit
    return None
