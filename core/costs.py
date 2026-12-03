"""Typical travel costs for each starting destination, in Philippine pesos.

These are ESTIMATES of usual price ranges (not live prices): the app shows them as "typical costs" and uses them to
pre-fill bookings and the trip budget, always saying to check the real price with the provider.
Migration 0008 copies them into Destination.costs once; after that the database is the source.

Shape of one destination:
    {'hotel': {'budget': [low, high], 'mid': [...], 'upscale': [...]},   # per room per night
     'food': [low, high],                                                # per person per day
     'items': [{'category': 'transport' | 'activities' | 'other', 'label', 'low', 'high', 'unit'}, ...]}
unit is one of: 'per person', 'per person one way', 'per ride', 'per day', 'per boat', 'per group', 'per car', 'per hour'.
"""

BASE_HOTEL = {'budget': (800, 1800), 'mid': (2200, 4500), 'upscale': (5500, 12000)}
BASE_FOOD = (500, 1200)

# destination key: (price level, [(category, label, low, high, unit), ...])
_DATA = {
    'boracay': (1.4, [
        ('transport', 'Flight Manila to Caticlan', 2500, 6000, 'per person one way'),
        ('transport', 'Boat transfer Caticlan to Boracay with terminal fees', 300, 450, 'per person one way'),
        ('transport', 'E-trike ride around the island', 30, 150, 'per ride'),
        ('activities', 'Island hopping tour (shared)', 800, 1500, 'per person'),
        ('activities', 'Sunset paraw sailing', 1000, 2500, 'per boat'),
        ('activities', 'Helmet diving', 600, 1000, 'per person'),
        ('other', 'Environmental fee', 150, 150, 'per person'),
    ]),
    'elnido': (1.35, [
        ('transport', 'Flight Manila to El Nido', 5500, 9000, 'per person one way'),
        ('transport', 'Van Puerto Princesa to El Nido', 500, 700, 'per person one way'),
        ('transport', 'Tricycle ride in town', 50, 200, 'per ride'),
        ('activities', 'Island hopping Tour A or C', 1200, 1600, 'per person'),
        ('activities', 'Island hopping Tour B or D', 1200, 1500, 'per person'),
        ('activities', 'Kayak rental at Big Lagoon', 300, 300, 'per boat'),
        ('other', 'Eco-tourism development fee (valid 10 days)', 400, 400, 'per person'),
    ]),
    'coron': (1.25, [
        ('transport', 'Flight Manila to Busuanga', 2500, 6000, 'per person one way'),
        ('transport', 'Van Busuanga airport to Coron town', 150, 250, 'per person one way'),
        ('transport', 'Tricycle ride in town', 20, 150, 'per ride'),
        ('activities', 'Coron Island tour (Kayangan, Twin Lagoon)', 1300, 1800, 'per person'),
        ('activities', 'Reefs and wrecks tour', 1400, 2000, 'per person'),
        ('activities', 'Maquinit Hot Spring entrance', 200, 200, 'per person'),
        ('other', 'Kayangan Lake entrance', 300, 300, 'per person'),
    ]),
    'siargao': (1.3, [
        ('transport', 'Flight Manila to Siargao', 3000, 7000, 'per person one way'),
        ('transport', 'Van airport to General Luna', 300, 400, 'per person one way'),
        ('transport', 'Motorbike rental', 350, 600, 'per day'),
        ('activities', 'Three-island hopping (Naked, Daku, Guyam)', 1500, 2500, 'per person'),
        ('activities', 'Sugba Lagoon tour', 1700, 2500, 'per person'),
        ('activities', 'Surf lesson with board', 500, 1000, 'per hour'),
        ('other', 'Island and environmental fees', 50, 200, 'per person'),
    ]),
    'palawan': (1.1, [
        ('transport', 'Flight Manila to Puerto Princesa', 2000, 5000, 'per person one way'),
        ('transport', 'Tricycle ride in the city', 20, 150, 'per ride'),
        ('activities', 'Underground River tour with permit', 2000, 2800, 'per person'),
        ('activities', 'Honda Bay island hopping', 1500, 2000, 'per person'),
        ('activities', 'City tour', 600, 1000, 'per person'),
        ('other', 'Environmental fee', 40, 150, 'per person'),
    ]),
    'bohol': (1.0, [
        ('transport', 'Flight Manila to Panglao (Bohol)', 2000, 5000, 'per person one way'),
        ('transport', 'Fast ferry Cebu to Tagbilaran', 800, 1200, 'per person one way'),
        ('transport', 'Car with driver for the countryside', 2500, 3500, 'per car'),
        ('activities', 'Loboc River lunch cruise', 850, 1000, 'per person'),
        ('activities', 'Panglao island hopping and dolphin watching', 1500, 2500, 'per boat'),
        ('other', 'Chocolate Hills entrance', 100, 100, 'per person'),
        ('other', 'Tarsier Sanctuary entrance', 150, 150, 'per person'),
    ]),
    'cebu': (1.0, [
        ('transport', 'Flight Manila to Cebu', 1500, 4500, 'per person one way'),
        ('transport', 'Taxi or Grab in the city', 150, 400, 'per ride'),
        ('activities', 'City and highlands tour', 1500, 2500, 'per car'),
        ('activities', 'Kawasan Falls canyoneering', 1500, 2500, 'per person'),
        ('activities', 'Oslob whale shark watching', 500, 1000, 'per person'),
        ('other', 'Temple of Leah entrance', 100, 100, 'per person'),
        ('other', 'Sirao Flower Farm entrance', 50, 100, 'per person'),
    ]),
    'vigan': (0.9, [
        ('transport', 'Bus Manila to Vigan', 900, 1100, 'per person one way'),
        ('transport', 'Flight Manila to Laoag', 2000, 4500, 'per person one way'),
        ('transport', 'Tricycle ride in town', 20, 100, 'per ride'),
        ('activities', 'Kalesa ride around the heritage village', 300, 500, 'per hour'),
        ('activities', 'Pottery workshop', 100, 300, 'per person'),
        ('other', 'Museum entrance', 30, 50, 'per person'),
    ]),
    'baguio': (0.9, [
        ('transport', 'Bus Manila to Baguio', 750, 950, 'per person one way'),
        ('transport', 'Taxi in the city', 100, 250, 'per ride'),
        ('activities', 'Burnham Park boating', 150, 250, 'per boat'),
        ('activities', 'City tour by car', 1500, 2500, 'per car'),
        ('activities', 'Strawberry picking (La Trinidad)', 350, 500, 'per person'),
        ('other', 'Parking and park entrances', 20, 100, 'per person'),
    ]),
    'sagada': (0.85, [
        ('transport', 'Bus Manila to Sagada', 1100, 1300, 'per person one way'),
        ('transport', 'Van Baguio to Sagada', 400, 700, 'per person one way'),
        ('activities', 'Sumaguing Cave guided tour', 500, 800, 'per group'),
        ('activities', 'Kiltepan sunrise ride', 300, 500, 'per group'),
        ('activities', 'Echo Valley and hanging coffins guide', 200, 500, 'per group'),
        ('other', 'Environmental fee', 100, 100, 'per person'),
    ]),
    'banaue': (0.85, [
        ('transport', 'Bus Manila to Banaue', 900, 1100, 'per person one way'),
        ('transport', 'Ride to the Batad saddle', 1000, 1500, 'per car'),
        ('activities', 'Batad terraces and Tappiya Falls guide', 1000, 1500, 'per group'),
        ('activities', 'Viewpoints tour', 500, 800, 'per group'),
        ('other', 'Environmental fee', 50, 50, 'per person'),
    ]),
    'batanes': (1.5, [
        ('transport', 'Flight Manila to Basco', 6000, 12000, 'per person one way'),
        ('transport', 'Tricycle or van tour', 1500, 2500, 'per day'),
        ('activities', 'North Batan tour', 1500, 2500, 'per group'),
        ('activities', 'Sabtang Island tour with boat', 1500, 2500, 'per person'),
        ('activities', 'South Batan tour', 2000, 3000, 'per group'),
        ('other', 'Environmental fee', 500, 500, 'per person'),
    ]),
    'legazpi': (0.9, [
        ('transport', 'Flight Manila to Bicol (Daraga)', 2000, 5000, 'per person one way'),
        ('transport', 'Bus Manila to Legazpi', 900, 1200, 'per person one way'),
        ('transport', 'Tricycle ride in the city', 20, 100, 'per ride'),
        ('activities', 'Mayon ATV adventure', 800, 4000, 'per person'),
        ('activities', 'Sumlang Lake bamboo raft', 150, 150, 'per person'),
        ('other', 'Cagsawa Ruins entrance', 30, 50, 'per person'),
    ]),
    'donsol': (0.85, [
        ('transport', 'Flight Manila to Bicol (Daraga)', 2000, 5000, 'per person one way'),
        ('transport', 'Van Legazpi to Donsol', 150, 300, 'per person one way'),
        ('activities', 'Whale shark interaction boat (up to 6)', 3500, 4500, 'per boat'),
        ('activities', 'Firefly river cruise', 1250, 1250, 'per boat'),
        ('other', 'Registration fee', 100, 300, 'per person'),
    ]),
    'intramuros': (1.1, [
        ('transport', 'Grab or taxi in Manila', 150, 400, 'per ride'),
        ('transport', 'LRT train ride', 20, 35, 'per person one way'),
        ('activities', 'Bamboo bike tour', 1200, 1800, 'per person'),
        ('activities', 'Kalesa ride', 300, 500, 'per hour'),
        ('activities', 'Guided walking tour', 650, 1200, 'per person'),
        ('other', 'Fort Santiago entrance', 75, 75, 'per person'),
        ('other', 'San Agustin Museum entrance', 200, 200, 'per person'),
    ]),
    'hundredislands': (0.85, [
        ('transport', 'Bus Manila to Alaminos', 600, 800, 'per person one way'),
        ('transport', 'Tricycle ride', 20, 100, 'per ride'),
        ('activities', 'Island hopping boat', 1500, 3500, 'per boat'),
        ('activities', 'Zipline', 250, 300, 'per person'),
        ('other', 'Environmental and entrance fee', 100, 100, 'per person'),
    ]),
    'pagudpud': (0.95, [
        ('transport', 'Flight Manila to Laoag', 2000, 5000, 'per person one way'),
        ('transport', 'Van Laoag to Pagudpud', 100, 150, 'per person one way'),
        ('transport', 'Tricycle tour of the sights', 1500, 2500, 'per day'),
        ('activities', 'Blue Lagoon beach day (cottage)', 300, 800, 'per group'),
        ('other', 'Kapurpurawan entrance', 50, 50, 'per person'),
        ('other', 'Blue Lagoon environmental fee', 20, 50, 'per person'),
    ]),
    'tagaytay': (1.05, [
        ('transport', 'Bus Manila to Tagaytay', 150, 250, 'per person one way'),
        ('transport', 'Tricycle ride', 50, 150, 'per ride'),
        ('activities', 'Sky Ranch rides', 400, 700, 'per person'),
        ('activities', 'Taal Lake boat tour', 2500, 4000, 'per boat'),
        ('activities', 'Horseback ride at Picnic Grove', 300, 500, 'per person'),
        ('other', "People's Park entrance", 30, 30, 'per person'),
    ]),
    'puertogalera': (1.1, [
        ('transport', 'Bus and ferry Manila to Puerto Galera', 900, 1300, 'per person one way'),
        ('transport', 'Tricycle ride', 50, 200, 'per ride'),
        ('activities', 'Island hopping and snorkeling', 1500, 2500, 'per boat'),
        ('activities', 'Fun dive with gear', 1800, 2500, 'per person'),
        ('other', 'Environmental fee', 50, 100, 'per person'),
    ]),
    'dumaguete': (0.9, [
        ('transport', 'Flight Manila to Dumaguete', 2000, 5000, 'per person one way'),
        ('transport', 'Tricycle ride', 15, 100, 'per ride'),
        ('activities', 'Apo Island trip with boat', 2500, 3500, 'per person'),
        ('activities', 'Twin Lakes and Casaroro Falls tour', 1000, 2000, 'per car'),
        ('other', 'Apo Island fees', 300, 500, 'per person'),
    ]),
    'iloilo': (0.9, [
        ('transport', 'Flight Manila to Iloilo', 1500, 4500, 'per person one way'),
        ('transport', 'Grab or taxi in the city', 100, 300, 'per ride'),
        ('activities', 'Southern Iloilo churches tour', 2500, 3500, 'per car'),
        ('activities', 'Esplanade bike rental', 50, 100, 'per hour'),
        ('other', 'Garin Farm entrance', 150, 150, 'per person'),
    ]),
    'davao': (0.9, [
        ('transport', 'Flight Manila to Davao', 2000, 5000, 'per person one way'),
        ('transport', 'Taxi in the city', 100, 300, 'per ride'),
        ('activities', 'Eden Nature Park package', 300, 700, 'per person'),
        ('activities', 'Samal Island hopping', 2000, 3500, 'per boat'),
        ('other', 'Philippine Eagle Center entrance', 150, 150, 'per person'),
    ]),
    'siquijor': (0.95, [
        ('transport', 'Ferry Dumaguete to Siquijor', 250, 400, 'per person one way'),
        ('transport', 'Motorbike rental', 350, 500, 'per day'),
        ('activities', 'Tricycle island tour', 1200, 1500, 'per group'),
        ('other', 'Cambugahay Falls entrance', 50, 50, 'per person'),
        ('other', 'Salagdoong Beach entrance', 25, 50, 'per person'),
    ]),
    'camiguin': (0.95, [
        ('transport', 'Bus and ferry from Cagayan de Oro', 500, 800, 'per person one way'),
        ('transport', 'Motorbike rental', 400, 600, 'per day'),
        ('activities', 'Island tour by multicab', 2000, 3000, 'per day'),
        ('activities', 'White Island boat', 500, 500, 'per boat'),
        ('other', 'Falls and hot spring entrances', 50, 100, 'per person'),
    ]),
}


def _r(x):
    return int(round(x / 50.0) * 50) if x >= 100 else int(x)


def build(key):
    level, items = _DATA[key]
    return {
        'hotel': {tier: [_r(lo * level), _r(hi * level)] for tier, (lo, hi) in BASE_HOTEL.items()},
        'food': [_r(BASE_FOOD[0] * level), _r(BASE_FOOD[1] * level)],
        'items': [{'category': c, 'label': label, 'low': lo, 'high': hi, 'unit': unit} for c, label, lo, hi, unit in items],
    }


COSTS = {key: build(key) for key in _DATA}
