"""
Starting data for destinations, plus a few constants.

Destinations now live in the database (core.models.Destination) and are managed from
/manage/destinations/ (add, edit, delete, Live/Draft). The DESTINATIONS list below is only
the SEED: migration 0003_destination copies it into the database once. Keep it in place so a
fresh database (and the tests) can be built, but day-to-day edits happen in the manager.
"""

# (key, label) pairs. The CSS has a placeholder colour for each of these (.cat-beach, ...).
CATEGORY_CHOICES = [
    ('beach', 'Beach'), ('mountain', 'Mountain'), ('surf', 'Surf'), ('island', 'Island'),
    ('heritage', 'Heritage'), ('nature', 'Nature'), ('city', 'City'),
]

DESTINATIONS = [
    {
        'key': 'boracay', 'lat': 11.9674, 'lng': 121.9248, 'wiki': 'Boracay', 'name': 'Boracay', 'place': 'Aklan', 'category': 'beach', 'category_label': 'Beach',
        'home_label': 'Boracay | Beach', 'image': 'boracay.jpg', 'extra_images': ['boracay2.jpg'], 'popular_rank': 1,
        'about': 'Powder-white sand and turquoise water on a small island famous for its laid-back, walkable shoreline.',
        'chips': ['Island hopping', 'Travel sailing', 'Beachfront dining'],
        'tips': 'Visit November to May for the driest weather, and book beachfront stays early during peak season.',
    },
    {
        'key': 'baguio', 'lat': 16.4023, 'lng': 120.596, 'wiki': 'Baguio', 'name': 'Baguio', 'place': 'Benguet', 'category': 'mountain', 'category_label': 'Mountain',
        'home_label': 'Baguio | Mountain', 'image': 'baguio.jpg', 'popular_rank': None,
        'about': 'A cool mountain city known as the Summer Capital, with pine-covered ridges and a lively night market.',
        'chips': ['Breezer road walk', 'Strawberry farm', 'Burnham Park boating'],
        'tips': 'Pack a light jacket, evenings drop noticeably cooler than the lowlands.',
    },
    {
        'key': 'siargao', 'lat': 9.786, 'lng': 126.159, 'wiki': 'Siargao', 'name': 'Siargao', 'place': 'Surigao del Norte', 'category': 'surf', 'category_label': 'Surf',
        'home_label': 'Siargao | Surf', 'image': 'siargao.jpg', 'popular_rank': 4,
        'about': "The country's surfing capital, ringed by lagoons and reef breaks like Cloud 9.",
        'chips': ['Surf lessons', 'Sohoton lagoon', 'Island hopping tour'],
        'tips': 'Rent a scooter for the coconut-lined roads and check swell forecasts before booking a surf slot.',
    },
    {
        'key': 'palawan', 'lat': 9.7392, 'lng': 118.7353, 'wiki': 'Palawan', 'name': 'Palawan', 'place': 'Puerto Princesa', 'category': 'beach', 'category_label': 'Beach',
        'home_label': 'Palawan | Beach', 'image': 'palawan.jpg', 'popular_rank': 2,
        'about': 'Limestone cliffs, hidden lagoons, and an underground river make this one of the most photographed provinces.',
        'chips': ['El Nido lagoon tour', 'Underground river', 'Coron shipwreck dive'],
        'tips': 'Domestic flights fill up fast, book El Nido or Coron routes several weeks ahead.',
    },
    {
        'key': 'sagada', 'lat': 17.0839, 'lng': 120.9006, 'wiki': 'Sagada', 'name': 'Sagada', 'place': 'Mountain Province', 'category': 'mountain', 'category_label': 'Mountain',
        'home_label': 'Mountain Province | Mountain', 'image': 'sagada.jpg', 'popular_rank': None,
        'about': 'A quiet highland town famous for hanging coffins, limestone caves, and misty pine ridgelines.',
        'chips': ['Hanging coffins tour', 'Sumaguing cave', 'Sunrise at Kiltepan'],
        'tips': 'Roads in are winding, expect a long bus ride, and bring warm layers for chilly mornings.',
    },
    {
        'key': 'cebu', 'lat': 10.3157, 'lng': 123.8854, 'wiki': 'Cebu', 'name': 'Cebu', 'place': 'Cebu', 'category': 'island', 'category_label': 'Island',
        'home_label': 'Cebu | Island', 'image': 'cebu.jpg', 'extra_images': ['cebu2.jpg'], 'popular_rank': 3,
        'about': 'A lively island province mixing historic city streets with waterfalls, canyoneering, and whale shark encounters.',
        'chips': ['Kawasan canyoneering', 'Whale shark watching', 'Heritage walk'],
        'tips': 'Base yourself in Moalboal or Oslob if beaches and marine life are the priority, not the city.',
    },
    {
        'key': 'vigan', 'lat': 17.5747, 'lng': 120.3869, 'wiki': 'Vigan', 'name': 'Vigan', 'place': 'Ilocos Sur', 'category': 'heritage', 'category_label': 'Heritage',
        'home_label': 'Ilocos Sur | Heritage', 'image': 'vigan.jpg', 'popular_rank': None,
        'about': 'A well-preserved Spanish colonial town of cobblestone streets, kalesa rides, and centuries-old houses.',
        'chips': ['Calle Crisologo walk', 'Kalesa ride', 'Local pottery tour'],
        'tips': 'Explore on foot or by kalesa, most of the historic core is compact and easy to cover in a day.',
    },
    {
        'key': 'bohol', 'lat': 9.65, 'lng': 123.854, 'wiki': 'Bohol', 'name': 'Bohol', 'place': 'Bohol', 'category': 'nature', 'category_label': 'Nature',
        'home_label': 'Bohol | Nature', 'image': 'bohol.jpg', 'popular_rank': 5,
        'about': 'Home to the famous Chocolate Hills, tiny tarsiers, and a scenic river winding through jungle.',
        'chips': ['Chocolate Hills viewpoint', 'Tarsier sanctuary', 'Loboc river cruise'],
        'tips': 'Rent a scooter or hire a tricycle for the day, the main sights are spread across the island.',
    },
    {
        'key': 'elnido', 'lat': 11.1784, 'lng': 119.3939, 'wiki': 'El Nido, Palawan', 'name': 'El Nido', 'place': 'Palawan', 'category': 'beach', 'category_label': 'Beach',
        'home_label': 'El Nido | Beach', 'image': '', 'popular_rank': None,
        'about': 'Karst cliffs, hidden lagoons, and clear bays that are best explored on a boat tour.',
        'chips': ['Island hopping Tour A', 'Big Lagoon kayaking', 'Nacpan Beach'],
        'tips': 'Book island-hopping tours a day ahead and bring cash, ATMs in town can run empty.',
    },
    {
        'key': 'coron', 'lat': 11.9986, 'lng': 120.2043, 'wiki': 'Coron, Palawan', 'name': 'Coron', 'place': 'Palawan', 'category': 'island', 'category_label': 'Island',
        'home_label': 'Coron | Island', 'image': '', 'popular_rank': None,
        'about': 'Lake and lagoon scenery plus some of the best wreck diving in the country.',
        'chips': ['Kayangan Lake', 'Twin Lagoon', 'WWII wreck dive'],
        'tips': 'Tours leave early in the morning, so book your boat the evening before.',
    },
    {
        'key': 'siquijor', 'lat': 9.2, 'lng': 123.5167, 'wiki': 'Siquijor', 'name': 'Siquijor', 'place': 'Siquijor', 'category': 'island', 'category_label': 'Island',
        'home_label': 'Siquijor | Island', 'image': '', 'popular_rank': None,
        'about': 'A small, slow-paced island known for waterfalls, white beaches, and folk-healing legends.',
        'chips': ['Cambugahay Falls', 'Salagdoong Beach', 'Island scooter loop'],
        'tips': 'The ring road is about 72 km, so a scooter can cover the main stops in one day.',
    },
    {
        'key': 'camiguin', 'lat': 9.1733, 'lng': 124.7299, 'wiki': 'Camiguin', 'name': 'Camiguin', 'place': 'Camiguin', 'category': 'nature', 'category_label': 'Nature',
        'home_label': 'Camiguin | Nature', 'image': '', 'popular_rank': None,
        'about': 'A volcanic island of hot springs, waterfalls, and a white sandbar in the middle of the sea.',
        'chips': ['White Island sandbar', 'Sunken Cemetery', 'Katibawasan Falls'],
        'tips': 'You reach it by ferry from Mindanao, so check the boat schedule before fixing your days.',
    },
    {
        'key': 'banaue', 'lat': 16.927, 'lng': 121.059, 'wiki': 'Banaue', 'name': 'Banaue', 'place': 'Ifugao', 'category': 'mountain', 'category_label': 'Mountain',
        'home_label': 'Ifugao | Mountain', 'image': '', 'popular_rank': None,
        'about': 'Centuries-old rice terraces carved into the Cordillera mountains.',
        'chips': ['Banaue viewpoint', 'Batad terraces hike', 'Tappiya Falls'],
        'tips': 'Batad needs a short trek from the road, so wear proper shoes and start in the morning.',
    },
    {
        'key': 'batanes', 'lat': 20.4487, 'lng': 121.9702, 'wiki': 'Batanes', 'name': 'Batanes', 'place': 'Basco', 'category': 'nature', 'category_label': 'Nature',
        'home_label': 'Batanes | Nature', 'image': '', 'popular_rank': None,
        'about': 'Rolling green hills, stone houses, and sea cliffs at the northern edge of the country.',
        'chips': ['Sabtang Island', 'Marlboro Country', 'Stone house tour'],
        'tips': 'Weather can cancel flights, so leave a spare day at the end of the trip.',
    },
    {
        'key': 'legazpi', 'lat': 13.1391, 'lng': 123.7438, 'wiki': 'Legazpi, Albay', 'name': 'Legazpi', 'place': 'Albay', 'category': 'nature', 'category_label': 'Nature',
        'home_label': 'Albay | Nature', 'image': '', 'popular_rank': None,
        'about': 'The gateway to Mayon Volcano, famous for its almost perfect cone.',
        'chips': ['Mayon viewpoint', 'Cagsawa Ruins', 'Bicol food trip'],
        'tips': 'Mayon is often cloudy by midday, so go for the view in the early morning.',
    },
    {
        'key': 'donsol', 'lat': 12.9061, 'lng': 123.5983, 'wiki': 'Donsol, Sorsogon', 'name': 'Donsol', 'place': 'Sorsogon', 'category': 'nature', 'category_label': 'Nature',
        'home_label': 'Donsol | Nature', 'image': '', 'popular_rank': None,
        'about': 'A quiet coastal town where you can swim with whale sharks in season.',
        'chips': ['Whale shark interaction', 'Firefly river tour', 'Manta Bowl'],
        'tips': 'Whale sharks are seen mostly from about December to May.',
    },
    {
        'key': 'intramuros', 'lat': 14.5896, 'lng': 120.9747, 'wiki': 'Intramuros', 'name': 'Intramuros', 'place': 'Manila', 'category': 'heritage', 'category_label': 'Heritage',
        'home_label': 'Manila | Heritage', 'image': '', 'popular_rank': None,
        'about': "Manila's walled Spanish-era city, with churches, forts, and museums close together.",
        'chips': ['Fort Santiago', 'San Agustin Church', 'Kalesa ride'],
        'tips': 'Go in the morning or late afternoon, since midday heat makes the walk tiring.',
    },
    {
        'key': 'hundredislands', 'lat': 16.2, 'lng': 120.0, 'wiki': 'Hundred Islands National Park', 'name': 'Hundred Islands', 'place': 'Pangasinan', 'category': 'island', 'category_label': 'Island',
        'home_label': 'Pangasinan | Island', 'image': '', 'popular_rank': None,
        'about': 'A cluster of small limestone islands in Lingayen Gulf, easy to reach from Manila.',
        'chips': ['Island hopping', 'Governor Island viewpoint', 'Snorkeling'],
        'tips': 'It works well as a weekend trip from Manila, so go on a weekday to avoid crowds.',
    },
    {
        'key': 'pagudpud', 'lat': 18.5606, 'lng': 120.787, 'wiki': 'Pagudpud', 'name': 'Pagudpud', 'place': 'Ilocos Norte', 'category': 'beach', 'category_label': 'Beach',
        'home_label': 'Ilocos Norte | Beach', 'image': '', 'popular_rank': None,
        'about': 'Long white beaches and windmills on the northern Ilocos coast.',
        'chips': ['Saud Beach', 'Bangui Windmills', 'Kapurpurawan Rock'],
        'tips': 'Pair it with Vigan for a north Luzon road trip, with about three hours of driving between them.',
    },
    {
        'key': 'tagaytay', 'lat': 14.1153, 'lng': 120.9621, 'wiki': 'Tagaytay', 'name': 'Tagaytay', 'place': 'Cavite', 'category': 'mountain', 'category_label': 'Mountain',
        'home_label': 'Cavite | Mountain', 'image': '', 'popular_rank': None,
        'about': 'A cool ridge city with views over Taal Lake and its volcano island.',
        'chips': ['Taal Lake view', 'Bulalo meal', 'Sky Ranch'],
        'tips': 'Weekends get heavy traffic, so leave Manila early.',
    },
    {
        'key': 'puertogalera', 'lat': 13.5017, 'lng': 120.9548, 'wiki': 'Puerto Galera', 'name': 'Puerto Galera', 'place': 'Oriental Mindoro', 'category': 'beach', 'category_label': 'Beach',
        'home_label': 'Mindoro | Beach', 'image': '', 'popular_rank': None,
        'about': 'A bay town with beaches and some of the closest good diving to Manila.',
        'chips': ['White Beach', 'Diving and snorkeling', 'Tamaraw Falls'],
        'tips': 'It is a bus plus ferry trip from Manila, so allow most of a day to get there.',
    },
    {
        'key': 'dumaguete', 'lat': 9.3068, 'lng': 123.3054, 'wiki': 'Dumaguete', 'name': 'Dumaguete', 'place': 'Negros Oriental', 'category': 'city', 'category_label': 'City',
        'home_label': 'Dumaguete | City', 'image': '', 'popular_rank': None,
        'about': 'A relaxed university city with a seaside promenade and easy trips to Apo Island.',
        'chips': ['Rizal Boulevard', 'Apo Island snorkeling', 'Twin Lakes'],
        'tips': 'Apo Island day trips need an early start, so arrange the boat the day before.',
    },
    {
        'key': 'iloilo', 'lat': 10.7202, 'lng': 122.5621, 'wiki': 'Iloilo City', 'name': 'Iloilo City', 'place': 'Iloilo', 'category': 'city', 'category_label': 'City',
        'home_label': 'Iloilo | City', 'image': '', 'popular_rank': None,
        'about': 'A food-focused city with old churches, a river esplanade, and Spanish-era streets.',
        'chips': ['Miag-ao Church', 'Esplanade walk', 'La Paz batchoy'],
        'tips': 'It is also the jumping-off point for Guimaras and Gigantes, so add a day if you want islands.',
    },
    {
        'key': 'davao', 'lat': 7.1907, 'lng': 125.4553, 'wiki': 'Davao City', 'name': 'Davao City', 'place': 'Davao del Sur', 'category': 'city', 'category_label': 'City',
        'home_label': 'Davao | City', 'image': '', 'popular_rank': None,
        'about': "Mindanao's largest city, with fruit markets, nature parks, and the base for Mt. Apo treks.",
        'chips': ['Eden Nature Park', 'Philippine Eagle Center', 'Durian tasting'],
        'tips': 'Fruit is in season at different times of the year, so ask locals what is fresh.',
    },
]

# Home shows these, ranked, as "Top 5 in the Philippines". To change the list, edit 'popular_rank'.
POPULAR_LIMIT = 5

# Starting points offered in the trip planner (airports / ports people usually leave from).
GATEWAYS = [
    {'key': 'manila', 'name': 'Manila (NAIA)', 'lat': 14.5086, 'lng': 121.0194},
    {'key': 'clark', 'name': 'Clark (Pampanga)', 'lat': 15.1859, 'lng': 120.5603},
    {'key': 'cebu', 'name': 'Cebu (Mactan)', 'lat': 10.3075, 'lng': 123.9794},
    {'key': 'davao', 'name': 'Davao', 'lat': 7.1255, 'lng': 125.6458},
    {'key': 'iloilo', 'name': 'Iloilo', 'lat': 10.8330, 'lng': 122.4930},
]
GATEWAYS_BY_KEY = {g['key']: g for g in GATEWAYS}

CATEGORY_LABELS = dict(CATEGORY_CHOICES)

DESTINATION_KEYS = {d['key'] for d in DESTINATIONS}
DESTINATIONS_BY_KEY = {d['key']: d for d in DESTINATIONS}
