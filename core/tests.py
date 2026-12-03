import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Booking, Expense, ItineraryItem, SavedDestination, TravelerProfile, Trip, TripMember

PASSWORD = 'Str0ng-Pass-Example!'


def post_json(client, url, payload):
    return client.post(url, data=json.dumps(payload), content_type='application/json')


class AuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD, first_name='Ana')

    def test_home_requires_login(self):
        self.assertEqual(self.client.get(reverse('home')).status_code, 302)

    def test_signup_creates_account_after_email_code(self):
        from django.core import mail
        response = self.client.post(reverse('signup'), {
            'name': 'Ben', 'email': 'Ben@Example.com', 'password': PASSWORD, 'confirm': PASSWORD})
        self.assertRedirects(response, reverse('signup_verify'))
        self.assertFalse(User.objects.filter(username='ben@example.com').exists())   # not until verified
        code = mail.outbox[0].subject.split()[0]
        response = self.client.post(reverse('signup_verify'), {'code': code})
        self.assertRedirects(response, reverse('login'))
        self.assertTrue(User.objects.filter(username='ben@example.com').exists())

    def test_signup_rejects_duplicate_email(self):
        self.client.post(reverse('signup'), {
            'name': 'Ana2', 'email': 'ana@example.com', 'password': PASSWORD, 'confirm': PASSWORD})
        self.assertEqual(User.objects.filter(username='ana@example.com').count(), 1)

    def test_login_and_home_renders(self):
        response = self.client.post(reverse('login'), {'email': 'ana@example.com', 'password': PASSWORD})
        self.assertRedirects(response, reverse('home'))
        home = self.client.get(reverse('home'))
        self.assertEqual(home.status_code, 200)
        self.assertContains(home, 'dest-data')
        self.assertContains(home, 'Boracay')
        self.assertContains(home, 'Top 5 in the Philippines')
        self.assertEqual(len(home.context['popular']), 5)
        self.assertEqual(home.context['popular'][0]['key'], 'boracay')

    def test_login_wrong_password(self):
        response = self.client.post(reverse('login'), {'email': 'ana@example.com', 'password': 'nope'})
        self.assertContains(response, 'Incorrect email or password.')


class TripApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.other = User.objects.create_user('bo@example.com', 'bo@example.com', PASSWORD)
        self.client.force_login(self.user)
        self.url = reverse('trips_api')

    def test_anonymous_gets_401(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_new_user_has_no_trips(self):
        self.assertEqual(self.client.get(self.url).json()['trips'], [])

    def test_create_trip_and_status_from_dates(self):
        today = timezone.localdate()
        future = post_json(self.client, self.url, {
            'destination': 'Siargao', 'name': 'Surf', 'travelers': 2,
            'start': (today + timedelta(days=5)).isoformat(), 'end': (today + timedelta(days=8)).isoformat()})
        self.assertEqual(future.status_code, 201)
        self.assertEqual(future.json()['trip']['status'], 'upcoming')

        past = post_json(self.client, self.url, {
            'destination': 'Bohol', 'travelers': 1,
            'start': (today - timedelta(days=9)).isoformat(), 'end': (today - timedelta(days=6)).isoformat()})
        self.assertEqual(past.json()['trip']['status'], 'completed')
        self.assertEqual(past.json()['trip']['name'], 'Bohol trip')

    def test_validation(self):
        today = timezone.localdate().isoformat()
        for payload in [
            {'destination': '', 'start': today, 'end': today, 'travelers': 1},
            {'destination': 'Cebu', 'start': 'x', 'end': today, 'travelers': 1},
            {'destination': 'Cebu', 'start': today, 'end': '2000-01-01', 'travelers': 1},
            {'destination': 'Cebu', 'start': today, 'end': today, 'travelers': 0},
        ]:
            self.assertEqual(post_json(self.client, self.url, payload).status_code, 400, payload)

    def test_cannot_delete_someone_elses_trip(self):
        today = timezone.localdate()
        trip = Trip.objects.create(user=self.other, name='x', destination='y', start_date=today, end_date=today)
        self.assertEqual(self.client.post(reverse('trip_delete', args=[trip.id])).status_code, 404)
        self.assertTrue(Trip.objects.filter(pk=trip.id).exists())

    def test_delete_own_trip(self):
        today = timezone.localdate()
        trip = Trip.objects.create(user=self.user, name='x', destination='y', start_date=today, end_date=today)
        self.assertEqual(self.client.post(reverse('trip_delete', args=[trip.id])).status_code, 200)
        self.assertFalse(Trip.objects.filter(pk=trip.id).exists())


class SavedApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(self.user)
        self.url = reverse('saved_api')

    def test_toggle_on_and_off(self):
        self.assertTrue(post_json(self.client, self.url, {'key': 'palawan'}).json()['saved'])
        self.assertEqual(SavedDestination.objects.filter(user=self.user).count(), 1)
        self.assertFalse(post_json(self.client, self.url, {'key': 'palawan'}).json()['saved'])
        self.assertEqual(SavedDestination.objects.filter(user=self.user).count(), 0)

    def test_unknown_destination_rejected(self):
        self.assertEqual(post_json(self.client, self.url, {'key': 'atlantis'}).status_code, 400)

    def test_delete_account_removes_data(self):
        post_json(self.client, self.url, {'key': 'cebu'})
        self.client.post(reverse('delete_account'))
        self.assertEqual(SavedDestination.objects.count(), 0)


# ---------------------------------------------------------------- live place info

from unittest import mock                                    # noqa: E402

from django.core.cache import cache                          # noqa: E402
from django.test import override_settings                    # noqa: E402

from . import places_service                                 # noqa: E402
from .destinations import DESTINATIONS_BY_KEY                # noqa: E402

FSQ_SAMPLE = {'results': [
    {'name': 'Okay Resto', 'rating': 7.4, 'distance': 900,
     'location': {'formatted_address': 'Station 2, Boracay'}, 'categories': [{'name': 'Restaurant'}]},
    {'name': 'Best Resto', 'rating': 9.1, 'distance': 500,
     'location': {'formatted_address': 'Station 1, Boracay'}, 'categories': [{'name': 'Seafood Restaurant'}]},
    {'name': 'Unrated Place', 'distance': 100, 'location': {}, 'categories': []},
]}
WIKI_SAMPLE = {'extract': 'Boracay is a small island.', 'type': 'standard',
               'content_urls': {'desktop': {'page': 'https://en.wikipedia.org/wiki/Boracay'}}}


OSM_SAMPLE = [
    {'name': 'Quiet Diner', 'type': 'restaurant', 'lat': '11.9700', 'lon': '121.9248', 'importance': 0,
     'extratags': {}, 'address': {'road': 'Main Road'}},
    {'name': 'Well Known Grill', 'type': 'restaurant', 'lat': '11.9800', 'lon': '121.9248', 'importance': 0,
     'extratags': {'cuisine': 'filipino', 'website': 'https://grill.example', 'phone': '+63 900 000 0000'},
     'address': {'road': 'Beach Road', 'village': 'Balabag'}},
    {'name': '', 'type': 'restaurant', 'lat': '11.97', 'lon': '121.92', 'extratags': {}},
    {'name': 'Seaside Resort', 'type': 'resort', 'lat': '11.9680', 'lon': '121.9250', 'importance': 0,
     'extratags': {'stars': '4'}, 'address': {'road': 'White Beach Path'}},
]


def fake_get_json(url, headers):
    if 'wikipedia.org' in url:
        return WIKI_SAMPLE
    if 'nominatim.openstreetmap.org' in url:
        return OSM_SAMPLE
    return FSQ_SAMPLE


class PlaceInfoServiceTests(TestCase):
    def setUp(self):
        cache.clear()
        gap = mock.patch.object(places_service, 'NOMINATIM_GAP', 0)    # no 1-second spacing in tests
        gap.start()
        self.addCleanup(gap.stop)

    @override_settings(FOURSQUARE_API_KEY='test-key')
    def test_results_sorted_by_rating_and_cached(self):
        dest = DESTINATIONS_BY_KEY['boracay']
        with mock.patch.object(places_service, '_get_json', side_effect=fake_get_json) as m:
            info = places_service.get_place_info(dest)
            first_calls = m.call_count
            places_service.get_place_info(dest)           # second call must come from the cache
            self.assertEqual(m.call_count, first_calls)
        self.assertEqual([p['name'] for p in info['restaurants']], ['Best Resto', 'Okay Resto', 'Unrated Place'])
        self.assertEqual(info['restaurants'][0]['rating'], 9.1)
        self.assertIn('small island', info['wikipedia']['extract'])

    @override_settings(FOURSQUARE_API_KEY='test-key')
    def test_foursquare_results_are_marked_as_rated(self):
        with mock.patch.object(places_service, '_get_json', side_effect=fake_get_json):
            info = places_service.get_place_info(DESTINATIONS_BY_KEY['boracay'])
        self.assertEqual(info['places_source'], 'foursquare')
        self.assertTrue(info['ratings_enabled'])

    @override_settings(FOURSQUARE_API_KEY='')
    def test_no_key_uses_openstreetmap_and_wikipedia_still_works(self):
        with mock.patch.object(places_service, '_get_json', side_effect=fake_get_json) as m:
            info = places_service.get_place_info(DESTINATIONS_BY_KEY['baguio'])
        self.assertFalse(any('foursquare' in c.args[0] for c in m.call_args_list))   # no key: Foursquare is not asked
        self.assertEqual(info['places_source'], 'openstreetmap')
        self.assertFalse(info['ratings_enabled'])                                     # OpenStreetMap has no ratings
        self.assertTrue(info['restaurants'])
        self.assertIsNotNone(info['wikipedia'])

    def test_openstreetmap_places_best_documented_first(self):
        rows = places_service._parse_osm(OSM_SAMPLE, 11.9674, 121.9248, 'restaurant')
        names = [r['name'] for r in rows]
        self.assertEqual(names[0], 'Well Known Grill')          # has cuisine, website and phone
        self.assertNotIn('', names)                             # places without a name are skipped
        self.assertEqual(rows[0]['category'], 'Filipino restaurant')
        self.assertEqual(rows[0]['address'], 'Beach Road, Balabag')
        self.assertIsNone(rows[0]['rating'])
        self.assertTrue(1000 < rows[0]['distance'] < 1500)       # metres from the destination

    def test_openstreetmap_hotel_stars(self):
        rows = places_service._parse_osm(OSM_SAMPLE, 11.9674, 121.9248, 'hotel')
        resort = [r for r in rows if r['name'] == 'Seaside Resort'][0]
        self.assertEqual(resort['stars'], 4)
        self.assertEqual(resort['category'], '4-star resort')

    @override_settings(FOURSQUARE_API_KEY='')
    def test_openstreetmap_failure_does_not_crash(self):
        def only_wiki(url, headers):
            if 'nominatim' in url:
                raise OSError('offline')
            return WIKI_SAMPLE
        with mock.patch.object(places_service, '_get_json', side_effect=only_wiki):
            info = places_service.get_place_info(DESTINATIONS_BY_KEY['cebu'])
        self.assertEqual(info['restaurants'], [])
        self.assertEqual(info['places_source'], '')
        self.assertIsNotNone(info['wikipedia'])

    @override_settings(FOURSQUARE_API_KEY='test-key')
    def test_api_failure_does_not_crash(self):
        with mock.patch.object(places_service, '_get_json', side_effect=OSError('offline')):
            info = places_service.get_place_info(DESTINATIONS_BY_KEY['cebu'])
        self.assertEqual(info['restaurants'], [])
        self.assertIsNone(info['wikipedia'])


class PlaceInfoApiTests(TestCase):
    def setUp(self):
        cache.clear()
        gap = mock.patch.object(places_service, 'NOMINATIM_GAP', 0)
        gap.start()
        self.addCleanup(gap.stop)
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)

    def test_requires_login(self):
        self.assertEqual(self.client.get(reverse('place_info_api', args=['boracay'])).status_code, 401)

    def test_unknown_destination_404(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('place_info_api', args=['atlantis'])).status_code, 404)

    @override_settings(FOURSQUARE_API_KEY='test-key')
    def test_returns_info(self):
        self.client.force_login(self.user)
        with mock.patch.object(places_service, '_get_json', side_effect=fake_get_json):
            data = self.client.get(reverse('place_info_api', args=['boracay'])).json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['restaurants'][0]['name'], 'Best Resto')


# ---------------------------------------------------------------- planner

from decimal import Decimal                                  # noqa: E402

from .planner_utils import budget_summary, settle, split_amount   # noqa: E402


class PlannerUtilsTests(TestCase):
    def test_split_adds_up_exactly(self):
        self.assertEqual(sum(split_amount(Decimal('100.00'), 3)), Decimal('100.00'))

    def test_settle_up(self):
        balances, transfers = settle([1, 2, 3], [(Decimal('300'), 1, []), (Decimal('90'), 2, [2, 3])])
        self.assertEqual(balances[1], Decimal('200'))
        self.assertEqual(sum(t[2] for t in transfers), Decimal('200'))
        self.assertTrue(all(t[1] == 1 for t in transfers))

    def test_settle_ignores_unpaid_expenses(self):
        _, transfers = settle([1, 2], [(Decimal('50'), None, []), (None, 1, [])])
        self.assertEqual(transfers, [])

    def test_budget_summary(self):
        s = budget_summary([('food', Decimal('100'), Decimal('80')), ('food', Decimal('50'), None)],
                           ['food', 'lodging'], Decimal('500'))
        self.assertEqual(s['by_category']['food']['estimated'], Decimal('150'))
        self.assertEqual(s['remaining'], Decimal('420'))


class PlannerApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD, first_name='Ana')
        self.other = User.objects.create_user('bo@example.com', 'bo@example.com', PASSWORD)
        self.client.force_login(self.user)
        today = timezone.localdate()
        self.start, self.end = today + timedelta(days=3), today + timedelta(days=5)
        res = post_json(self.client, reverse('trips_api'), {
            'destination': 'Boracay, Aklan', 'destination_key': 'boracay', 'name': 'Beach', 'travelers': 2,
            'start': self.start.isoformat(), 'end': self.end.isoformat(),
            'origin_key': 'manila', 'budget': '20000'})
        self.assertEqual(res.status_code, 201)
        self.trip_id = res.json()['trip']['id']
        self.base = f'/api/trips/{self.trip_id}/'

    def test_trip_created_with_budget_origin_and_owner_member(self):
        data = self.client.get(self.base).json()
        self.assertEqual(data['trip']['budget'], 20000.0)
        self.assertEqual(data['trip']['origin']['name'], 'Manila (NAIA)')
        self.assertEqual(data['trip']['dest']['name'], 'Boracay')
        self.assertEqual([m['name'] for m in data['members']], ['Ana'])
        self.assertTrue(data['members'][0]['is_owner'])

    def test_unknown_origin_rejected(self):
        res = post_json(self.client, reverse('trips_api'), {
            'destination': 'Cebu', 'travelers': 1, 'origin_key': 'mars',
            'start': self.start.isoformat(), 'end': self.end.isoformat()})
        self.assertEqual(res.status_code, 400)

    def test_cannot_open_someone_elses_trip(self):
        trip = Trip.objects.create(user=self.other, name='x', destination='y', start_date=self.start, end_date=self.end)
        self.assertEqual(self.client.get(f'/api/trips/{trip.id}/').status_code, 404)
        res = post_json(self.client, f'/api/trips/{trip.id}/items/', {'title': 'x', 'day': self.start.isoformat(), 'start_time': '09:00'})
        self.assertEqual(res.status_code, 404)

    def test_profile_roundtrip_and_validation(self):
        url = reverse('profile_api')
        self.assertEqual(self.client.get(url).json()['profile']['pace'], 'balanced')
        res = post_json(self.client, url, {
            'home_city': 'Davao City', 'default_travelers': 2, 'budget_limit': '30000', 'pace': 'relaxed',
            'dietary': ['vegetarian', 'halal'], 'dietary_notes': 'no peanuts', 'interests': ['beach', 'city'], 'travel_notes': ''})
        self.assertEqual(res.status_code, 200)
        profile = self.client.get(url).json()['profile']
        self.assertEqual(profile['pace'], 'relaxed')
        self.assertEqual(profile['dietary'], ['vegetarian', 'halal'])
        self.assertEqual(profile['budget_limit'], 30000.0)
        for bad in [{'pace': 'warp', 'default_travelers': 1}, {'pace': 'relaxed', 'default_travelers': 0},
                    {'pace': 'relaxed', 'default_travelers': 1, 'dietary': ['rocks']},
                    {'pace': 'relaxed', 'default_travelers': 1, 'budget_limit': '-5'}]:
            self.assertEqual(post_json(self.client, url, bad).status_code, 400, bad)
        self.assertEqual(TravelerProfile.objects.filter(user=self.user).count(), 1)

    def test_itinerary_item_rules(self):
        url = self.base + 'items/'
        good = {'title': 'Island hopping', 'day': self.start.isoformat(), 'start_time': '09:00', 'end_time': '12:00',
                'location_name': 'Puka Beach', 'lat': 11.99, 'lng': 121.91}
        res = post_json(self.client, url, good)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()['items'][0]['title'], 'Island hopping')
        self.assertEqual(res.json()['items'][0]['start_time'], '09:00')
        for change in [{'title': ''}, {'day': (self.end + timedelta(days=1)).isoformat()}, {'start_time': ''},
                       {'end_time': '08:00'}, {'lat': 200, 'lng': 10}, {'lat': 11.9, 'lng': None}]:
            self.assertEqual(post_json(self.client, url, {**good, **change}).status_code, 400, change)

    def test_items_come_back_in_time_order_and_can_be_edited_and_deleted(self):
        url = self.base + 'items/'
        day = self.start.isoformat()
        post_json(self.client, url, {'title': 'Dinner', 'day': day, 'start_time': '19:00'})
        data = post_json(self.client, url, {'title': 'Breakfast', 'day': day, 'start_time': '08:00'}).json()
        self.assertEqual([i['title'] for i in data['items']], ['Breakfast', 'Dinner'])
        item_id = data['items'][0]['id']
        data = post_json(self.client, f'{url}{item_id}/', {'title': 'Brunch', 'day': day, 'start_time': '10:00'}).json()
        self.assertEqual([i['title'] for i in data['items']], ['Brunch', 'Dinner'])
        data = post_json(self.client, f'{url}{item_id}/delete/', {}).json()
        self.assertEqual([i['title'] for i in data['items']], ['Dinner'])

    def test_booking_validation_and_add_to_expenses(self):
        url = self.base + 'bookings/'
        good = {'kind': 'hotel', 'title': 'Beach Hotel', 'confirmation': 'ABC123', 'start_date': self.start.isoformat(),
                'start_time': '14:00', 'end_date': self.end.isoformat(), 'cost': '6500', 'url': 'https://example.com/b',
                'add_expense': True}
        res = post_json(self.client, url, good)
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data['bookings'][0]['confirmation'], 'ABC123')
        self.assertEqual(data['expenses'][0]['category'], 'lodging')
        self.assertEqual(data['summary']['actual'], 6500.0)
        for change in [{'kind': 'boat'}, {'title': ''}, {'url': 'javascript:alert(1)'}, {'url': 'ftp://x.com'},
                       {'end_date': (self.start - timedelta(days=1)).isoformat()}, {'cost': 'abc'}]:
            self.assertEqual(post_json(self.client, url, {**good, **change}).status_code, 400, change)

    def test_expenses_budget_and_settlement(self):
        post_json(self.client, self.base + 'members/', {'name': 'Ben'})
        data = self.client.get(self.base).json()
        ana, ben = data['members'][0]['id'], data['members'][1]['id']
        res = post_json(self.client, self.base + 'expenses/', {
            'category': 'food', 'description': 'Dinner', 'estimated': '1000', 'actual': '1200', 'paid_by': ana})
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data['summary']['actual'], 1200.0)
        self.assertEqual(data['summary']['remaining'], 18800.0)
        food = [c for c in data['summary']['by_category'] if c['key'] == 'food'][0]
        self.assertEqual((food['estimated'], food['actual']), (1000.0, 1200.0))
        self.assertEqual(data['settlement']['transfers'], [{'from': ben, 'to': ana, 'amount': 600.0}])

        # split between Ana only: Ben owes nothing
        exp_id = data['expenses'][0]['id']
        data = post_json(self.client, f'{self.base}expenses/{exp_id}/', {
            'category': 'food', 'description': 'Dinner', 'estimated': '1000', 'actual': '1200', 'paid_by': ana,
            'split_with': [ana]}).json()
        self.assertEqual(data['settlement']['transfers'], [])

    def test_expense_validation(self):
        url = self.base + 'expenses/'
        owner = self.client.get(self.base).json()['members'][0]['id']
        foreign = TripMember.objects.create(
            trip=Trip.objects.create(user=self.other, name='x', destination='y', start_date=self.start, end_date=self.end),
            name='Zed')
        good = {'category': 'food', 'description': 'Lunch', 'estimated': '300', 'paid_by': owner}
        for change in [{'category': 'gold'}, {'description': ''}, {'estimated': '', 'actual': ''}, {'estimated': '-1'},
                       {'paid_by': foreign.id}, {'split_with': [foreign.id]}]:
            self.assertEqual(post_json(self.client, url, {**good, **change}).status_code, 400, change)

    def test_members_unique_and_owner_cannot_be_removed(self):
        url = self.base + 'members/'
        self.assertEqual(post_json(self.client, url, {'name': 'Ben'}).status_code, 201)
        self.assertEqual(post_json(self.client, url, {'name': 'ben'}).status_code, 400)
        data = self.client.get(self.base).json()
        owner = [m for m in data['members'] if m['is_owner']][0]['id']
        self.assertEqual(post_json(self.client, f'{url}{owner}/delete/', {}).status_code, 400)

    def test_update_budget_and_origin(self):
        res = post_json(self.client, self.base + 'update/', {'budget': '', 'origin_key': 'cebu'})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIsNone(data['trip']['budget'])
        self.assertEqual(data['trip']['origin']['name'], 'Cebu (Mactan)')
        self.assertEqual(post_json(self.client, self.base + 'update/', {'budget': 'lots'}).status_code, 400)

    def test_deleting_trip_removes_everything_under_it(self):
        post_json(self.client, self.base + 'items/', {'title': 'x', 'day': self.start.isoformat(), 'start_time': '09:00'})
        post_json(self.client, self.base + 'expenses/', {'category': 'food', 'description': 'x', 'estimated': '1'})
        self.client.post(reverse('trip_delete', args=[self.trip_id]))
        self.assertEqual(ItineraryItem.objects.count() + Expense.objects.count() + TripMember.objects.count() + Booking.objects.count(), 0)

    def test_old_trip_without_members_gets_owner_on_open(self):
        trip = Trip.objects.create(user=self.user, name='old', destination='Cebu', start_date=self.start, end_date=self.end)
        data = self.client.get(f'/api/trips/{trip.id}/').json()
        self.assertEqual(len(data['members']), 1)


# ---------------------------------------------------------------- photo slideshows

from .photos import place_image_names                        # noqa: E402


class PhotoTests(TestCase):
    def test_existing_photos_are_found_in_order(self):
        names = place_image_names(DESTINATIONS_BY_KEY['boracay'])
        self.assertEqual(names[:2], ['places/boracay-1.jpg', 'places/boracay-2.jpg'])

    def test_place_without_photos_gives_empty_list(self):
        self.assertEqual(place_image_names({'key': 'nowhere', 'image': ''}), [])

    def test_home_page_has_slideshow_markup_for_boracay(self):
        user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(user)
        home = self.client.get(reverse('home'))
        self.assertContains(home, 'data-slides')
        boracay = [d for d in home.context['destinations'] if d['key'] == 'boracay'][0]
        expected = len(place_image_names(DESTINATIONS_BY_KEY['boracay']))
        self.assertGreaterEqual(expected, 2)
        self.assertEqual(len(boracay['imgs']), expected)


    def test_places_tiles_are_static_but_home_cards_still_slide(self):
        user = User.objects.create_user('ben@example.com', 'ben@example.com', PASSWORD)
        self.client.force_login(user)
        html = self.client.get(reverse('home')).content.decode()
        tiles = html.split('id="places-grid"')[1].split('id="places-empty"')[0]
        self.assertNotIn('data-slides', tiles)          # no crossfade on the Places tab
        self.assertIn('data-slides', html)              # Home cards keep it


# ---------------------------------------------------------------- extra photos from Wikipedia

from unittest import mock                                    # noqa: E402
from . import places_service                                 # noqa: E402


class ExtraPhotoTests(TestCase):
    PAYLOAD = {'items': [
        {'type': 'image', 'title': 'File:Boracay_map.png', 'showInGallery': True,
         'srcset': [{'src': '//upload.wikimedia.org/wikipedia/commons/thumb/a/a1/Boracay_map.png/320px-Boracay_map.png'}]},
        {'type': 'image', 'title': 'File:White_Beach.jpg', 'showInGallery': True,
         'srcset': [{'src': '//upload.wikimedia.org/wikipedia/commons/thumb/b/b2/White_Beach.jpg/640px-White_Beach.jpg'}]},
        {'type': 'image', 'title': 'File:Sunset.jpg', 'showInGallery': True,
         'srcset': [{'src': '//upload.wikimedia.org/wikipedia/commons/thumb/c/c3/Sunset.jpg/640px-Sunset.jpg'}]},
        {'type': 'image', 'title': 'File:Third.jpg', 'showInGallery': True,
         'srcset': [{'src': '//upload.wikimedia.org/wikipedia/commons/t/third.jpg'}]},
    ]}

    def test_picks_two_real_photos_and_skips_maps(self):
        with mock.patch.object(places_service, '_get_json', return_value=self.PAYLOAD):
            urls = places_service.fetch_wikipedia_photos('Boracay')
        self.assertEqual(len(urls), 2)
        self.assertTrue(all(u.startswith(('https://upload.wikimedia.org/', 'https://thumb.wikimedia.org/')) for u in urls))
        self.assertFalse(any('map' in u.lower() for u in urls))

    def test_offline_gives_empty_list(self):
        with mock.patch.object(places_service, '_get_json', side_effect=OSError('offline')):
            self.assertEqual(places_service.fetch_wikipedia_photos('Boracay'), [])


# ---------------------------------------------------------------- destination manager (Live / Draft)

from .models import Destination                              # noqa: E402


def dest_payload(**over):
    data = {'name': 'Zamboanga', 'key': '', 'place': 'Zamboanga del Sur', 'category': 'city', 'status': 'draft',
            'lat': '6.9214', 'lng': '122.0790', 'about': 'A coastal city with Spanish-era Fort Pilar.',
            'tips': 'Try the curacha.', 'wiki': '', 'home_label': '', 'popular_rank': '',
            'chips_text': 'Fort Pilar\nSanta Cruz Island'}
    data.update(over)
    return data


class DestinationSeedTests(TestCase):
    def test_all_24_start_live(self):
        self.assertEqual(Destination.objects.count(), 24)
        self.assertEqual(Destination.objects.filter(status='live').count(), 24)


class DestinationManagerTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('admin@example.com', 'admin@example.com', PASSWORD, is_staff=True)
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(self.staff)

    def test_anonymous_goes_to_admin_login(self):
        self.client.logout()
        response = self.client.get(reverse('dest_list'))
        self.assertRedirects(response, reverse('admin_login') + '?next=%2Fmanage%2Fdestinations%2F')
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 302)

    def test_regular_user_is_sent_to_admin_login_and_changes_nothing(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse('dest_list')), reverse('admin_login'))
        boracay = Destination.objects.get(key='boracay')
        self.assertEqual(self.client.post(reverse('dest_toggle', args=[boracay.pk])).status_code, 302)
        self.assertEqual(self.client.post(reverse('dest_delete', args=[boracay.pk])).status_code, 302)
        boracay.refresh_from_db()
        self.assertTrue(boracay.is_live)

    def test_list_shows_destinations_and_counts(self):
        response = self.client.get(reverse('dest_list'))
        self.assertContains(response, 'Boracay')
        self.assertEqual(response.context['total'], 24)
        self.assertEqual(response.context['draft'], 0)

    def test_list_search_and_status_filter(self):
        Destination.objects.filter(key='cebu').update(status='draft')
        drafts = self.client.get(reverse('dest_list'), {'status': 'draft'})
        self.assertEqual([d.key for d in drafts.context['destinations']], ['cebu'])
        found = self.client.get(reverse('dest_list'), {'q': 'palawan'})
        self.assertIn('palawan', [d.key for d in found.context['destinations']])

    def test_add_builds_key_and_chips_and_defaults(self):
        response = self.client.post(reverse('dest_add'), dest_payload())
        self.assertRedirects(response, reverse('dest_list'))
        d = Destination.objects.get(key='zamboanga')
        self.assertEqual(d.status, 'draft')
        self.assertEqual(d.chips, ['Fort Pilar', 'Santa Cruz Island'])
        self.assertEqual(d.to_dict()['home_label'], 'Zamboanga | City')

    def test_add_rejects_bad_input(self):
        for bad in ({'lat': '120'}, {'lng': '-200'}, {'name': ''}, {'about': ''}, {'category': 'volcano'},
                    {'chips_text': '\n'.join(f'tip {i}' for i in range(7))}):
            response = self.client.post(reverse('dest_add'), dest_payload(**bad))
            self.assertEqual(response.status_code, 200, bad)
        self.assertEqual(Destination.objects.count(), 24)

    def test_duplicate_key_is_rejected(self):
        response = self.client.post(reverse('dest_add'), dest_payload(name='Another Boracay', key='boracay'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Destination.objects.filter(key='boracay').count(), 1)

    def test_rank_already_used_is_rejected(self):
        response = self.client.post(reverse('dest_add'), dest_payload(popular_rank='1'))
        self.assertContains(response, 'already used by Boracay')

    def test_edit_updates_fields_but_not_key(self):
        d = Destination.objects.get(key='baguio')
        response = self.client.post(reverse('dest_edit', args=[d.pk]), dest_payload(
            name='Baguio City', key='hacked', place='Benguet', category='mountain', status='live',
            lat='16.4', lng='120.6', popular_rank=''))
        self.assertRedirects(response, reverse('dest_list'))
        d.refresh_from_db()
        self.assertEqual(d.name, 'Baguio City')
        self.assertEqual(d.key, 'baguio')

    def test_toggle_flips_status(self):
        d = Destination.objects.get(key='cebu')
        self.client.post(reverse('dest_toggle', args=[d.pk]))
        d.refresh_from_db()
        self.assertEqual(d.status, 'draft')
        self.client.post(reverse('dest_toggle', args=[d.pk]))
        d.refresh_from_db()
        self.assertEqual(d.status, 'live')

    def test_toggle_needs_post(self):
        d = Destination.objects.get(key='cebu')
        self.assertEqual(self.client.get(reverse('dest_toggle', args=[d.pk])).status_code, 405)

    def test_toggle_ignores_offsite_next(self):
        d = Destination.objects.get(key='cebu')
        response = self.client.post(reverse('dest_toggle', args=[d.pk]), {'next': 'https://evil.example/'})
        self.assertRedirects(response, reverse('dest_list'))

    def test_delete_confirm_then_delete_cleans_saved(self):
        d = Destination.objects.get(key='cebu')
        SavedDestination.objects.create(user=self.user, key='cebu')
        page = self.client.get(reverse('dest_delete', args=[d.pk]))
        self.assertContains(page, 'Delete Cebu?')
        self.assertTrue(Destination.objects.filter(key='cebu').exists())     # GET never deletes
        self.client.post(reverse('dest_delete', args=[d.pk]))
        self.assertFalse(Destination.objects.filter(key='cebu').exists())
        self.assertEqual(SavedDestination.objects.filter(key='cebu').count(), 0)


class DraftIsHiddenTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(self.user)

    def test_draft_is_hidden_from_home_and_places(self):
        Destination.objects.filter(key='cebu').update(status='draft')
        home = self.client.get(reverse('home'))
        self.assertNotIn('cebu', [d['key'] for d in home.context['destinations']])
        self.assertNotIn('cebu', [d['key'] for d in home.context['popular']])
        self.assertEqual(len(home.context['destinations']), 23)

    def test_top5_skips_a_draft_rank(self):
        Destination.objects.filter(key='boracay').update(status='draft')
        home = self.client.get(reverse('home'))
        self.assertNotIn('boracay', [d['key'] for d in home.context['popular']])

    def test_new_live_destination_appears(self):
        Destination.objects.create(key='zambo', name='Zamboanga', place='Zamboanga del Sur', category='city',
                                   status='live', lat=6.9, lng=122.1, about='x')
        home = self.client.get(reverse('home'))
        self.assertIn('zambo', [d['key'] for d in home.context['destinations']])

    def test_draft_cannot_be_saved_or_looked_up(self):
        Destination.objects.filter(key='cebu').update(status='draft')
        saved = post_json(self.client, reverse('saved_api'), {'key': 'cebu'})
        self.assertEqual(saved.status_code, 400)
        self.assertEqual(self.client.get(reverse('place_info_api', args=['cebu'])).status_code, 404)

    def test_existing_trip_keeps_its_place_when_draft(self):
        Destination.objects.filter(key='cebu').update(status='draft')
        trip = Trip.objects.create(user=self.user, name='Cebu', destination='Cebu', destination_key='cebu',
                                   start_date=timezone.localdate(), end_date=timezone.localdate())
        data = self.client.get(reverse('trip_detail', args=[trip.pk])).json()
        self.assertEqual(data['trip']['dest']['name'], 'Cebu')


class AdminLoginAndDashboardTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('boss', 'boss@example.com', PASSWORD, is_staff=True)
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)

    def test_staff_can_log_in_and_reach_dashboard(self):
        response = self.client.post(reverse('admin_login'), {'username': 'boss', 'password': PASSWORD})
        self.assertRedirects(response, reverse('admin_dashboard'))

    def test_login_is_forgiving_about_username_case(self):
        response = self.client.post(reverse('admin_login'), {'username': 'BOSS', 'password': PASSWORD})
        self.assertRedirects(response, reverse('admin_dashboard'))

    def test_wrong_password_is_rejected(self):
        response = self.client.post(reverse('admin_login'), {'username': 'boss', 'password': 'nope'})
        self.assertContains(response, 'Incorrect username or password.')

    def test_regular_user_cannot_use_admin_login(self):
        response = self.client.post(reverse('admin_login'), {'username': 'ana@example.com', 'password': PASSWORD})
        self.assertContains(response, 'does not have admin access')
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 302)

    def test_next_is_followed_only_when_local(self):
        ok = self.client.post(reverse('admin_login'), {
            'username': 'boss', 'password': PASSWORD, 'next': reverse('dest_list')})
        self.assertRedirects(ok, reverse('dest_list'))
        self.client.logout()
        bad = self.client.post(reverse('admin_login'), {
            'username': 'boss', 'password': PASSWORD, 'next': 'https://evil.example/'})
        self.assertRedirects(bad, reverse('admin_dashboard'))

    def test_logout_needs_post_and_signs_out(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('admin_logout')).status_code, 405)
        self.assertRedirects(self.client.post(reverse('admin_logout')), reverse('admin_login'))
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 302)

    def test_dashboard_numbers(self):
        self.client.force_login(self.staff)
        Destination.objects.filter(key='cebu').update(status='draft')
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_users'], 1)          # staff are not counted
        self.assertEqual(response.context['new_signups'], 1)
        self.assertEqual(response.context['dest_total'], 24)
        self.assertEqual(response.context['dest_draft'], 1)
        self.assertEqual(response.context['tips_live'], 6)
        self.assertEqual(len(response.context['bars']), 8)                # signups per week, last 8 weeks
        self.assertEqual(sum(b['count'] for b in response.context['bars']), 1)
        self.assertEqual(response.context['bars'][-1]['count'], 1)       # joined this week
        self.assertEqual(response.context['grid'], [4, 2, 0])
        self.assertEqual(len(response.context['destinations']), 5)
        self.assertEqual(len(response.context['recent_users']), 1)
        self.assertContains(response, 'Signups per week')


# ---------------------------------------------------------------- admin: users, tips, reports, settings

import csv as csv_module                                     # noqa: E402
import io                                                    # noqa: E402

from .models import TravelTip                                # noqa: E402


class AdminAreaBase(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('boss', 'boss@example.com', PASSWORD, is_staff=True, first_name='Boss')
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD, first_name='Ana')
        self.client.force_login(self.staff)


class AdminPagesNeedStaffTests(AdminAreaBase):
    def test_every_admin_page_redirects_anonymous_and_regular_users(self):
        names = ['admin_dashboard', 'user_list', 'tip_list', 'tip_add', 'admin_reports', 'admin_reports_csv',
                 'admin_settings', 'dest_list', 'pack_list', 'pack_add']
        for who in (None, self.user):
            self.client.logout()
            if who:
                self.client.force_login(who)
            for name in names:
                self.assertEqual(self.client.get(reverse(name)).status_code, 302, name)

    def test_every_admin_page_renders_for_staff(self):
        for name in ['admin_dashboard', 'user_list', 'tip_list', 'tip_add', 'admin_reports', 'admin_settings',
                     'dest_list', 'dest_add', 'pack_list', 'pack_add']:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)


class TravelTipTests(AdminAreaBase):
    def test_six_tips_are_seeded_live(self):
        self.assertEqual(TravelTip.objects.filter(status='live').count(), 6)

    def test_add_edit_toggle_delete(self):
        self.client.post(reverse('tip_add'), {'tag': 'Food', 'text': 'Try the local halo-halo.', 'status': 'draft'})
        tip = TravelTip.objects.get(tag='Food')
        self.assertEqual(tip.status, 'draft')
        self.client.post(reverse('tip_edit', args=[tip.pk]), {'tag': 'Food', 'text': 'Try the halo-halo.', 'status': 'live'})
        tip.refresh_from_db()
        self.assertEqual((tip.text, tip.status), ('Try the halo-halo.', 'live'))
        self.client.post(reverse('tip_toggle', args=[tip.pk]))
        tip.refresh_from_db()
        self.assertEqual(tip.status, 'draft')
        self.assertContains(self.client.get(reverse('tip_delete', args=[tip.pk])), 'Delete the Food tip?')
        self.assertTrue(TravelTip.objects.filter(pk=tip.pk).exists())
        self.client.post(reverse('tip_delete', args=[tip.pk]))
        self.assertFalse(TravelTip.objects.filter(pk=tip.pk).exists())

    def test_validation(self):
        for bad in ({'tag': ''}, {'text': ''}, {'text': 'x' * 401}, {'status': 'maybe'}):
            data = {'tag': 'Food', 'text': 'ok', 'status': 'live'}
            data.update(bad)
            self.assertEqual(self.client.post(reverse('tip_add'), data).status_code, 200, bad)
        self.assertEqual(TravelTip.objects.count(), 6)

    def test_app_only_shows_live_tips(self):
        TravelTip.objects.filter(tag='Safety').update(status='draft')
        self.client.force_login(self.user)
        home = self.client.get(reverse('home'))
        self.assertEqual(len(home.context['tips']), 5)
        self.assertNotContains(home, 'Keep a photo of your ID')

    def test_app_copes_with_no_live_tips(self):
        TravelTip.objects.update(status='draft')
        self.client.force_login(self.user)
        home = self.client.get(reverse('home'))
        self.assertEqual(home.context['tips'], [])
        self.assertContains(home, 'No travel tips yet')


class UserManagementTests(AdminAreaBase):
    def test_list_shows_users_with_trip_counts(self):
        Trip.objects.create(user=self.user, name='T', destination='Cebu', start_date=timezone.localdate(),
                            end_date=timezone.localdate())
        response = self.client.get(reverse('user_list'))
        row = [u for u in response.context['users'] if u.pk == self.user.pk][0]
        self.assertEqual(row.trip_count, 1)
        self.assertEqual(response.context['total'], 1)

    def test_search_and_filter(self):
        User.objects.create_user('bo@example.com', 'bo@example.com', PASSWORD, first_name='Bo', is_active=False)
        found = self.client.get(reverse('user_list'), {'q': 'ana'})
        self.assertEqual([u.pk for u in found.context['users']], [self.user.pk])
        inactive = self.client.get(reverse('user_list'), {'filter': 'inactive'})
        self.assertEqual([u.username for u in inactive.context['users']], ['bo@example.com'])
        admins = self.client.get(reverse('user_list'), {'filter': 'admin'})
        self.assertEqual([u.username for u in admins.context['users']], ['boss'])

    def test_deactivate_blocks_login_and_reactivate_restores_it(self):
        self.client.post(reverse('user_toggle', args=[self.user.pk]))
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        other = self.client_class()
        self.assertFalse(other.login(username='ana@example.com', password=PASSWORD))
        self.client.post(reverse('user_toggle', args=[self.user.pk]))
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_delete_removes_user_and_their_data(self):
        Trip.objects.create(user=self.user, name='T', destination='Cebu', start_date=timezone.localdate(),
                            end_date=timezone.localdate())
        page = self.client.get(reverse('user_delete', args=[self.user.pk]))
        self.assertContains(page, 'Delete Ana?')
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())        # GET never deletes
        self.client.post(reverse('user_delete', args=[self.user.pk]))
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        self.assertEqual(Trip.objects.count(), 0)

    def test_staff_accounts_cannot_be_changed_here(self):
        other_admin = User.objects.create_user('admin2', 'a2@example.com', PASSWORD, is_staff=True)
        self.assertEqual(self.client.post(reverse('user_toggle', args=[other_admin.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('user_delete', args=[other_admin.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('user_delete', args=[self.staff.pk])).status_code, 404)
        self.assertTrue(User.objects.filter(pk=self.staff.pk).exists())

    def test_toggle_needs_post(self):
        self.assertEqual(self.client.get(reverse('user_toggle', args=[self.user.pk])).status_code, 405)


class ReportsTests(AdminAreaBase):
    def test_reports_numbers_and_top_lists(self):
        today = timezone.localdate()
        Trip.objects.create(user=self.user, name='A', destination='Cebu', destination_key='cebu',
                            start_date=today, end_date=today)
        Trip.objects.create(user=self.user, name='B', destination='Cebu', destination_key='cebu',
                            start_date=today - timedelta(days=9), end_date=today - timedelta(days=8))
        SavedDestination.objects.create(user=self.user, key='boracay')
        response = self.client.get(reverse('admin_reports'))
        self.assertEqual(response.context['trips_total'], 2)
        self.assertEqual(response.context['trips_upcoming'], 1)
        self.assertEqual(response.context['trips_completed'], 1)
        self.assertEqual(response.context['saved_total'], 1)
        self.assertEqual(response.context['top_planned'][0]['name'], 'Cebu')
        self.assertEqual(response.context['top_planned'][0]['n'], 2)
        self.assertEqual(response.context['top_saved'][0]['name'], 'Boracay')
        self.assertEqual(len(response.context['bars']), 30)

    def test_csv_download(self):
        User.objects.create_user('x@example.com', 'x@example.com', PASSWORD, first_name='=HYPERLINK("http://evil")')
        response = self.client.get(reverse('admin_reports_csv'))
        self.assertEqual(response['Content-Type'].split(';')[0], 'text/csv')
        rows = list(csv_module.reader(io.StringIO(response.content.decode('utf-8'))))
        self.assertEqual(rows[0], ['Name', 'Email', 'Joined', 'Trips', 'Active'])
        self.assertEqual(len(rows), 3)                                   # header + 2 regular users, no staff
        names = [r[0] for r in rows[1:]]
        self.assertIn("'=HYPERLINK(\"http://evil\")", names)             # formulas are defused
        self.assertNotIn('Boss', names)


class AdminSettingsTests(AdminAreaBase):
    def test_profile_update(self):
        response = self.client.post(reverse('admin_settings'), {
            'which': 'profile', 'profile-username': 'boss', 'profile-first_name': 'Vonie',
            'profile-email': 'Vonie@Example.com'})
        self.assertRedirects(response, reverse('admin_settings'))
        self.staff.refresh_from_db()
        self.assertEqual((self.staff.first_name, self.staff.email), ('Vonie', 'vonie@example.com'))

    def test_username_can_be_changed_and_used_to_log_in(self):
        response = self.client.post(reverse('admin_settings'), {
            'which': 'profile', 'profile-username': 'vonie', 'profile-first_name': 'Boss',
            'profile-email': 'boss@example.com'})
        self.assertRedirects(response, reverse('admin_settings'))
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.username, 'vonie')
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 200)   # still signed in
        self.client.logout()
        login = self.client.post(reverse('admin_login'), {'username': 'vonie', 'password': PASSWORD})
        self.assertRedirects(login, reverse('admin_dashboard'))

    def test_username_must_be_valid_and_unused(self):
        for bad in ('', 'has space', 'ANA@example.com', 'x' * 151):
            response = self.client.post(reverse('admin_settings'), {
                'which': 'profile', 'profile-username': bad, 'profile-first_name': 'Boss',
                'profile-email': 'boss@example.com'})
            self.assertEqual(response.status_code, 200, bad)
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.username, 'boss')

    def test_profile_requires_name_and_valid_email(self):
        for bad in ({'profile-first_name': ''}, {'profile-email': 'nope'}):
            data = {'which': 'profile', 'profile-username': 'boss', 'profile-first_name': 'Vonie',
                    'profile-email': 'v@example.com'}
            data.update(bad)
            self.assertEqual(self.client.post(reverse('admin_settings'), data).status_code, 200, bad)
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.first_name, 'Boss')

    def _start_change(self, new='An0ther-Str0ng-Pass!'):
        from django.core import mail
        from django.core.cache import cache
        cache.clear()
        mail.outbox.clear()
        response = self.client.post(reverse('admin_settings'), {
            'which': 'password', 'pw-old_password': PASSWORD, 'pw-new_password1': new, 'pw-new_password2': new})
        self.assertRedirects(response, reverse('admin_settings'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.staff.email])
        import re
        return re.match(r'(\d{6}) ', mail.outbox[0].subject).group(1)

    def test_password_change_needs_the_emailed_code(self):
        new = 'An0ther-Str0ng-Pass!'
        code = self._start_change(new)
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password(PASSWORD))          # nothing changed yet
        page = self.client.get(reverse('admin_settings')).content.decode()
        self.assertIn('enter the code', page)
        self.assertIn('name="code"', page)
        response = self.client.post(reverse('admin_settings'), {'which': 'password_code', 'code': code})
        self.assertRedirects(response, reverse('admin_settings'))
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password(new))
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 200)   # still logged in

    def test_wrong_code_keeps_the_old_password(self):
        code = self._start_change()
        wrong = '000000' if code != '000000' else '111111'
        response = self.client.post(reverse('admin_settings'), {'which': 'password_code', 'code': wrong})
        self.assertContains(response, 'That code is not right')
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password(PASSWORD))

    def test_cancel_keeps_the_old_password(self):
        code = self._start_change()
        self.client.post(reverse('admin_settings'), {'which': 'password_cancel'})
        self.client.post(reverse('admin_settings'), {'which': 'password_code', 'code': code})
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password(PASSWORD))
        self.assertNotIn('name="code"', self.client.get(reverse('admin_settings')).content.decode())

    @override_settings(EMAIL_MAILBOX_CHECK=True)
    def test_profile_refuses_a_made_up_gmail(self):
        from django.core.cache import cache
        cache.clear()
        data = {'which': 'profile', 'profile-username': 'boss', 'profile-first_name': 'Boss'}
        with otp_mock.patch('core.email_check.smtplib.SMTP', _FakeGmail):
            response = self.client.post(reverse('admin_settings'), dict(data, **{'profile-email': 'nobody.here.42@gmail.com'}))
            self.assertContains(response, 'Gmail account doesn')
            response = self.client.post(reverse('admin_settings'), dict(data, **{'profile-email': 'boss@gmial.com'}))
            self.assertContains(response, 'Did you mean boss@gmail.com')
            response = self.client.post(reverse('admin_settings'), dict(data, **{'profile-email': _FakeGmail.REAL}))
            self.assertRedirects(response, reverse('admin_settings'))
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.email, _FakeGmail.REAL)

    def test_new_code_waits_a_minute(self):
        self._start_change()
        response = self.client.post(reverse('admin_settings'), {'which': 'password_resend'}, follow=True)
        self.assertContains(response, 'Please wait')

    def test_password_change_rejects_wrong_old_password_and_weak_new(self):
        self.client.post(reverse('admin_settings'), {
            'which': 'password', 'pw-old_password': 'wrong', 'pw-new_password1': 'An0ther-Str0ng-Pass!',
            'pw-new_password2': 'An0ther-Str0ng-Pass!'})
        self.client.post(reverse('admin_settings'), {
            'which': 'password', 'pw-old_password': PASSWORD, 'pw-new_password1': '12345678', 'pw-new_password2': '12345678'})
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password(PASSWORD))


# ---------------------------------------------------------------- admin accounts are separate from app users

class AdminSeparationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('boss', 'boss@example.com', PASSWORD, is_staff=True)
        self.superuser = User.objects.create_superuser('root', 'root@example.com', PASSWORD)
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)

    def test_admin_cannot_log_in_to_the_app(self):
        for name in ('boss', 'root'):
            response = self.client.post(reverse('login'), {'email': name, 'password': PASSWORD})
            self.assertContains(response, 'This is an admin account')
            self.assertContains(response, reverse('admin_login'))
            self.assertNotIn('_auth_user_id', self.client.session)

    def test_wrong_password_for_admin_gives_the_normal_error(self):
        response = self.client.post(reverse('login'), {'email': 'boss', 'password': 'nope'})
        self.assertContains(response, 'Incorrect email or password.')

    def test_regular_user_login_is_unchanged(self):
        response = self.client.post(reverse('login'), {'email': 'ana@example.com', 'password': PASSWORD})
        self.assertRedirects(response, reverse('home'))

    def test_signed_in_admin_is_sent_from_the_app_to_the_dashboard(self):
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse('home')), reverse('admin_dashboard'))
        self.assertRedirects(self.client.get(reverse('login')), reverse('home'), fetch_redirect_response=False)

    def test_admin_cannot_use_app_api_or_account_actions(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('trips_api')).status_code, 403)
        self.assertEqual(self.client.get(reverse('saved_api')).status_code, 403)
        self.assertEqual(self.client.post(reverse('delete_account')).status_code, 302)
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())

    def test_regular_user_cannot_enter_the_admin_area(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 302)
        response = self.client.post(reverse('admin_login'), {'username': 'ana@example.com', 'password': PASSWORD})
        self.assertContains(response, 'does not have admin access')


# ---------------------------------------------------------------- admin: packing list + dashboard tips panel

from .models import PackingItem                              # noqa: E402


class PackingItemTests(AdminAreaBase):
    def test_ten_items_are_seeded_live(self):
        self.assertEqual(PackingItem.objects.filter(status='live').count(), 10)

    def test_add_edit_toggle_delete(self):
        self.client.post(reverse('pack_add'), {'label': 'Umbrella', 'status': 'draft'})
        item = PackingItem.objects.get(label='Umbrella')
        self.assertEqual(item.status, 'draft')
        self.client.post(reverse('pack_edit', args=[item.pk]), {'label': 'Compact umbrella', 'status': 'live'})
        item.refresh_from_db()
        self.assertEqual((item.label, item.status), ('Compact umbrella', 'live'))
        self.client.post(reverse('pack_toggle', args=[item.pk]))
        item.refresh_from_db()
        self.assertEqual(item.status, 'draft')
        self.assertContains(self.client.get(reverse('pack_delete', args=[item.pk])), 'Compact umbrella')
        self.assertTrue(PackingItem.objects.filter(pk=item.pk).exists())
        self.client.post(reverse('pack_delete', args=[item.pk]))
        self.assertFalse(PackingItem.objects.filter(pk=item.pk).exists())

    def test_validation(self):
        for bad in ({'label': ''}, {'label': 'x' * 81}, {'status': 'maybe'}):
            data = {'label': 'Hat', 'status': 'live'}
            data.update(bad)
            self.assertEqual(self.client.post(reverse('pack_add'), data).status_code, 200, bad)
        self.assertEqual(PackingItem.objects.count(), 10)

    def test_regular_user_cannot_change_items(self):
        self.client.logout()
        self.client.force_login(self.user)
        item = PackingItem.objects.first()
        self.client.post(reverse('pack_toggle', args=[item.pk]))
        self.client.post(reverse('pack_delete', args=[item.pk]))
        item.refresh_from_db()
        self.assertEqual(item.status, 'live')

    def test_app_only_shows_live_items(self):
        PackingItem.objects.filter(label='Sunscreen').update(status='draft')
        self.client.force_login(self.user)
        home = self.client.get(reverse('home'))
        self.assertEqual(len(home.context['packing']), 9)
        self.assertNotContains(home, 'Sunscreen')

    def test_app_copes_with_no_live_items(self):
        PackingItem.objects.update(status='draft')
        self.client.force_login(self.user)
        home = self.client.get(reverse('home'))
        self.assertEqual(home.context['packing'], [])
        self.assertNotContains(home, 'Reset checklist')


class DashboardTipsPanelTests(AdminAreaBase):
    def test_dashboard_lists_five_tips_with_view_all(self):
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(len(response.context['recent_tips']), 5)
        self.assertEqual(response.context['tips_more'], 1)
        self.assertEqual(response.context['pack_live'], 10)
        self.assertContains(response, 'Add tip')
        self.assertContains(response, 'View all tips')

    def test_toggle_from_dashboard_returns_to_dashboard(self):
        tip = TravelTip.objects.first()
        response = self.client.post(reverse('tip_toggle', args=[tip.pk]), {'next': reverse('admin_dashboard')})
        self.assertRedirects(response, reverse('admin_dashboard'))
        tip.refresh_from_db()
        self.assertEqual(tip.status, 'draft')


class AdminLoginByEmailTests(AdminAreaBase):
    def test_admin_can_log_in_with_email(self):
        self.client.logout()
        response = self.client.post(reverse('admin_login'), {'username': 'BOSS@example.com', 'password': PASSWORD})
        self.assertRedirects(response, reverse('admin_dashboard'))

    def test_wrong_password_with_email_fails(self):
        self.client.logout()
        response = self.client.post(reverse('admin_login'), {'username': 'boss@example.com', 'password': 'nope'})
        self.assertContains(response, 'Incorrect username or password.')

    def test_regular_user_email_is_not_an_admin_login(self):
        self.client.logout()
        response = self.client.post(reverse('admin_login'), {'username': 'ana@example.com', 'password': PASSWORD})
        self.assertContains(response, 'does not have admin access')


# ---------------------------------------------------------------- forgot password email

from django.core import mail                                 # noqa: E402


class PasswordResetEmailTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD, first_name='Ana')

    def test_reset_sends_branded_email_with_working_link(self):
        response = self.client.post(reverse('password_reset'), {'email': 'ana@example.com'})
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, 'LakbayTayu PH: reset your password')
        self.assertEqual(message.to, ['ana@example.com'])
        self.assertIn('Hi Ana', message.body)
        link = next(line for line in message.body.splitlines() if '/reset/' in line).strip()
        path = link.split('://', 1)[1].split('/', 1)[1]
        follow = self.client.get('/' + path, follow=True)
        self.assertEqual(follow.status_code, 200)
        self.assertContains(follow, 'new_password1')

    def test_unknown_email_sends_nothing_but_looks_the_same(self):
        response = self.client.post(reverse('password_reset'), {'email': 'nobody@example.com'})
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)


# ---------------------------------------------------------------- failed log-in limit

import time                                                    # noqa: E402

from . import login_limits                                    # noqa: E402


class LoginLimitTests(TestCase):
    def setUp(self):
        cache.clear()                      # counts live in the cache; start each test from zero
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.staff = User.objects.create_user('boss', 'boss@example.com', PASSWORD, is_staff=True)

    def tearDown(self):
        cache.clear()                      # do not leave locks behind for other tests

    def fail_app(self, email='ana@example.com', times=1):
        for _ in range(times):
            response = self.client.post(reverse('login'), {'email': email, 'password': 'wrong-pass'})
        return response

    def test_account_locks_after_five_failures_even_for_the_right_password(self):
        self.assertContains(self.fail_app(times=4), 'Incorrect email or password.')
        self.fail_app()                                          # 5th failure locks it
        response = self.client.post(reverse('login'), {'email': 'ana@example.com', 'password': PASSWORD})
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, 'Too many failed log-in attempts. Please wait 15 minutes', status_code=429)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_lock_message_is_the_same_for_unknown_emails(self):
        self.fail_app('nobody@example.com', times=5)
        response = self.fail_app('nobody@example.com')
        self.assertContains(response, 'Too many failed log-in attempts', status_code=429)

    def test_other_accounts_are_not_locked(self):
        User.objects.create_user('ben@example.com', 'ben@example.com', PASSWORD)
        self.fail_app(times=5)
        response = self.client.post(reverse('login'), {'email': 'ben@example.com', 'password': PASSWORD})
        self.assertRedirects(response, reverse('home'))

    def test_success_resets_the_account_count(self):
        self.fail_app(times=4)
        self.client.post(reverse('login'), {'email': 'ana@example.com', 'password': PASSWORD})
        self.client.logout()
        self.fail_app(times=4)                                   # 4 more: would be 8 without the reset
        response = self.client.post(reverse('login'), {'email': 'ana@example.com', 'password': PASSWORD})
        self.assertRedirects(response, reverse('home'))

    def test_one_ip_guessing_many_accounts_is_locked(self):
        for n in range(login_limits.MAX_FAILS_PER_IP):
            self.fail_app(f'guess{n}@example.com')
        response = self.client.post(reverse('login'), {'email': 'ana@example.com', 'password': PASSWORD})
        self.assertContains(response, 'Too many failed log-in attempts', status_code=429)

    def test_lock_expires_after_fifteen_minutes(self):
        self.fail_app(times=5)
        later = time.time() + login_limits.LOCK_SECONDS + 1
        with mock.patch('core.login_limits.time.time', return_value=later):
            response = self.client.post(reverse('login'), {'email': 'ana@example.com', 'password': PASSWORD})
        self.assertRedirects(response, reverse('home'))

    def test_admin_login_is_limited_too(self):
        for _ in range(5):
            self.client.post(reverse('admin_login'), {'username': 'boss', 'password': 'wrong-pass'})
        response = self.client.post(reverse('admin_login'), {'username': 'boss', 'password': PASSWORD})
        self.assertContains(response, 'Too many failed log-in attempts', status_code=429)
        self.assertNotIn('_auth_user_id', self.client.session)
        # the app login keeps its own count, so a locked admin page does not lock app users
        self.assertRedirects(self.client.post(reverse('login'), {'email': 'ana@example.com', 'password': PASSWORD}),
                             reverse('home'))


# ---------------------------------------------------------------- browser autofill hints

class AutofillHintTests(TestCase):
    """Browsers must not drop a saved login into the sign-up or new-password boxes."""

    def test_signup_has_no_password_box_for_chrome_to_fill(self):
        page = self.client.get(reverse('signup')).content.decode()
        self.assertNotIn('type="password"', page)                 # Chrome offers saved logins on those
        self.assertEqual(page.count('class="pw-mask"'), 2)        # password + confirm, drawn as dots
        self.assertIn('name="email" value="" autocomplete="off"', page)

    def test_login_pages_open_empty(self):
        for name in ('login', 'admin_login'):
            page = self.client.get(reverse(name)).content.decode()
            self.assertEqual(page.count('data-fresh'), 2, name)          # username/email + password
            self.assertNotIn('autocomplete="current-password"', page)
            self.assertIn('core/fresh-login.js', page)

    def test_login_pages_have_no_password_box_for_chrome_to_fill(self):
        # Chrome ignores autocomplete="off" on type="password" and offers every saved login;
        # the login pages use a text box drawn as dots (pw-mask) so it offers none.
        for name in ('login', 'admin_login'):
            page = self.client.get(reverse(name)).content.decode()
            self.assertNotIn('type="password"', page, name)
            self.assertIn('id="id_password" name="password" class="pw-mask"', page, name)
            self.assertNotIn('Chrome ignores', page, name)                  # template comments stay hidden

    def test_admin_login_keeps_a_typed_username_after_a_failed_try(self):
        page = self.client.post(reverse('admin_login'), {'username': 'boss', 'password': 'nope'}).content.decode()
        self.assertIn('value="boss"', page)
        self.assertEqual(page.count('data-fresh'), 1)                      # only the password is cleared

    def test_change_password_in_settings_uses_masked_boxes(self):
        user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(user)
        page = self.client.get(reverse('home')).content.decode()
        for box in ('cp-current', 'cp-new', 'cp-confirm'):
            self.assertIn(f'id="{box}" class="pw-mask"', page)
        self.assertNotIn('type="password"', page)

    def test_admin_settings_password_boxes_are_masked(self):
        admin = User.objects.create_user('boss', 'boss@example.com', PASSWORD, is_staff=True)
        self.client.force_login(admin)
        page = self.client.get(reverse('admin_settings')).content.decode()
        self.assertNotIn('type="password"', page)
        self.assertEqual(page.count('class="pw-mask"'), 3)        # old, new, confirm
        response = self.client.post(reverse('admin_settings'), {
            'which': 'password', 'pw-old_password': 'wrong-one', 'pw-new_password1': 'x', 'pw-new_password2': 'x'})
        self.assertNotIn('wrong-one', response.content.decode())   # typed passwords are never sent back


from django.core.management import call_command              # noqa: E402


class SeedDemoUsersTests(TestCase):
    """python manage.py seed_demo_users adds a few demo travelers for the charts, and --remove deletes them."""

    def test_adds_refreshes_and_removes_demo_travelers(self):
        call_command('seed_demo_users', stdout=io.StringIO())
        demo = User.objects.filter(username__endswith='@example.com')
        self.assertEqual(demo.count(), 8)
        self.assertFalse(any(u.has_usable_password() for u in demo))     # nobody can log in as them
        self.assertFalse(demo.filter(is_staff=True).exists())
        self.assertTrue(Trip.objects.filter(user__in=demo).exists())
        self.assertTrue(SavedDestination.objects.filter(user__in=demo).exists())

        trips = Trip.objects.count()
        call_command('seed_demo_users', stdout=io.StringIO())             # running again adds nothing new
        self.assertEqual(demo.count(), 8)
        self.assertEqual(Trip.objects.count(), trips)

        call_command('seed_demo_users', '--remove', stdout=io.StringIO())
        self.assertFalse(User.objects.filter(username__endswith='@example.com').exists())


class CreateDemoAccountTests(TestCase):
    """python manage.py create_demo_account makes the Christian Jade traveler from README.md."""

    def test_creates_a_complete_demo_traveler_and_can_run_again(self):
        from .management.commands import create_demo_account as demo
        call_command('create_demo_account', stdout=io.StringIO())
        user = User.objects.get(username=demo.EMAIL)
        self.assertEqual(user.first_name, 'Christian Jade')
        self.assertFalse(user.is_staff)
        self.assertTrue(self.client.login(username=demo.EMAIL, password=demo.PASSWORD))
        self.assertEqual(user.saved_destinations.count(), 6)
        self.assertTrue(TravelerProfile.objects.filter(user=user).exists())

        upcoming = user.trips.get(name='El Nido Island Hopping')
        self.assertEqual(upcoming.status, 'upcoming')
        self.assertIsNotNone(upcoming.origin_lat)
        self.assertGreaterEqual(upcoming.items.exclude(lat=None).count(), 5)       # itinerary stops on the map
        self.assertEqual(set(upcoming.bookings.values_list('kind', flat=True)), {'flight', 'hotel', 'car', 'tour'})
        self.assertEqual(upcoming.members.count(), 3)
        self.assertTrue(upcoming.expenses.filter(actual=None).exists())            # some costs not spent yet
        self.assertEqual(user.trips.get(name='Boracay Weekend').status, 'completed')

        call_command('create_demo_account', stdout=io.StringIO())                  # again: reset, not duplicated
        self.assertEqual(User.objects.filter(username=demo.EMAIL).count(), 1)
        self.assertEqual(user.trips.count(), 2)
        self.assertEqual(user.saved_destinations.count(), 6)

    def test_trip_page_data_loads_for_the_demo_traveler(self):
        from .management.commands import create_demo_account as demo
        call_command('create_demo_account', stdout=io.StringIO())
        self.client.login(username=demo.EMAIL, password=demo.PASSWORD)
        trips = self.client.get(reverse('trips_api')).json()['trips']
        self.assertEqual(len(trips), 2)
        self.assertTrue(all(t['dest'] for t in trips))


class PreloadPlacesTests(TestCase):
    """python manage.py preload_places fills the place-info cache for every Live destination."""

    def setUp(self):
        from .management.commands import preload_places
        cache.clear()
        for target, name in ((places_service, 'NOMINATIM_GAP'), (preload_places, 'PAUSE'), (preload_places, 'RETRY_WAIT')):
            patcher = mock.patch.object(target, name, 0)
            patcher.start()
            self.addCleanup(patcher.stop)

    @override_settings(FOURSQUARE_API_KEY='')
    def test_preloads_every_live_destination_once(self):
        Destination.objects.filter(key='cebu').update(status='draft')          # drafts are skipped
        with mock.patch.object(places_service, '_get_json', side_effect=fake_get_json) as m:
            call_command('preload_places', stdout=io.StringIO())
            first = m.call_count
            call_command('preload_places', stdout=io.StringIO())               # already cached: no new calls
            self.assertEqual(m.call_count, first)
        self.assertIsNotNone(cache.get('place-info-v4:boracay'))
        self.assertIsNone(cache.get('place-info-v4:cebu'))


class LoginSwitchTests(TestCase):
    """The traveler and admin login pages link to each other."""

    def test_traveler_login_has_admin_button_and_admin_login_links_back(self):
        traveler = self.client.get(reverse('login')).content.decode()
        self.assertIn(f'class="admin-switch-btn" href="{reverse("admin_login")}"', traveler)
        admin = self.client.get(reverse('admin_login')).content.decode()
        self.assertIn(f'href="{reverse("login")}">Log in as a traveler', admin)
        self.assertNotIn('vonieadmin', admin)                     # no real admin name shown on the public page


IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1'
ANDROID = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36'
DESKTOP = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36'


class DesktopOnlyAdminTests(TestCase):
    """Phones and tablets cannot open /manage/ or /admin/ (core/device.py)."""

    def test_phones_see_the_use_a_computer_page(self):
        for ua in (IPHONE, ANDROID):
            for url in (reverse('admin_login'), reverse('admin_dashboard'), '/admin/'):
                response = self.client.get(url, HTTP_USER_AGENT=ua)
                self.assertEqual(response.status_code, 403, (ua[:30], url))
                self.assertContains(response, 'Open the admin dashboard on a computer', status_code=403)

    def test_phones_cannot_post_to_the_admin_login(self):
        User.objects.create_user('boss', 'boss@example.com', PASSWORD, is_staff=True)
        response = self.client.post(reverse('admin_login'), {'username': 'boss', 'password': PASSWORD}, HTTP_USER_AGENT=IPHONE)
        self.assertEqual(response.status_code, 403)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_computers_still_open_the_admin_login(self):
        self.assertEqual(self.client.get(reverse('admin_login'), HTTP_USER_AGENT=DESKTOP).status_code, 200)

    def test_admin_button_is_hidden_on_phones_only(self):
        phone = self.client.get(reverse('login'), HTTP_USER_AGENT=IPHONE).content.decode()
        desktop = self.client.get(reverse('login'), HTTP_USER_AGENT=DESKTOP).content.decode()
        self.assertNotIn('admin-switch-btn', phone)
        self.assertIn('admin-switch-btn', desktop)
        self.assertNotIn('not shown on phones', desktop)               # template comments stay hidden


class EndTripEarlyTests(TestCase):
    """A trip in progress can be ended early: the end date becomes today and it is Completed at once."""

    def setUp(self):
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(self.user)
        self.today = timezone.localdate()

    def _trip(self, starts_in, nights):
        start = self.today + timedelta(days=starts_in)
        return Trip.objects.create(user=self.user, name='Test trip', destination='Bohol', destination_key='bohol',
                                   start_date=start, end_date=start + timedelta(days=nights))

    def _end(self, trip):
        return self.client.post(reverse('trip_update', args=[trip.pk]), data=json.dumps({'end_early': True}),
                                content_type='application/json')

    def test_trip_in_progress_ends_today_and_is_completed(self):
        trip = self._trip(-2, 5)
        response = self._end(trip)
        self.assertEqual(response.status_code, 200)
        data = response.json()['trip']
        self.assertEqual(data['status'], 'completed')
        self.assertTrue(data['ended_early'])
        trip.refresh_from_db()
        self.assertEqual(trip.end_date, self.today)

    def test_trip_not_started_cannot_end_early(self):
        trip = self._trip(3, 2)
        response = self._end(trip)
        self.assertEqual(response.status_code, 400)
        self.assertIn('has not started', response.json()['error'])
        trip.refresh_from_db()
        self.assertFalse(trip.ended_early)

    def test_completed_trip_cannot_end_again(self):
        trip = self._trip(-10, 2)
        self.assertEqual(self._end(trip).status_code, 400)

    def test_cannot_end_someone_elses_trip(self):
        other = User.objects.create_user('ben@example.com', 'ben@example.com', PASSWORD)
        trip = Trip.objects.create(user=other, name='Ben trip', destination='Cebu', start_date=self.today,
                                   end_date=self.today + timedelta(days=3))
        self.assertEqual(self._end(trip).status_code, 404)
        trip.refresh_from_db()
        self.assertFalse(trip.ended_early)


class TouristSpotTests(TestCase):
    """Every starting destination has popular tourist spots with map coordinates (migration 0007, core/spots.py)."""

    def test_every_destination_has_spots_near_it(self):
        from .spots import SPOTS
        for dest in Destination.objects.all():
            self.assertGreaterEqual(len(dest.spots), 4, dest.key)
            self.assertEqual(dest.spots, SPOTS[dest.key])
            for sp in dest.spots:
                self.assertTrue(sp['name'] and sp['kind'] and sp['note'], (dest.key, sp))
                self.assertLess(abs(sp['lat'] - dest.lat), 1.2, (dest.key, sp['name']))     # within about 130 km
                self.assertLess(abs(sp['lng'] - dest.lng), 1.2, (dest.key, sp['name']))

    def test_spots_reach_the_app_page(self):
        user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(user)
        response = self.client.get(reverse('home'))
        elnido = [d for d in response.context['destinations'] if d['key'] == 'elnido'][0]
        self.assertIn('Big Lagoon', [s['name'] for s in elnido['spots']])
        self.assertContains(response, 'id="detail-spots"')
        self.assertContains(response, 'Popular tourist spots')


class SystemNameTests(TestCase):
    def test_pages_say_lakbaytayu_ph(self):
        self.assertContains(self.client.get(reverse('login')), 'LakbayTayu PH')
        self.assertContains(self.client.get(reverse('login')), '<title>Login · LakbayTayu PH</title>')
        self.assertContains(self.client.get(reverse('admin_login')), 'Admin login · LakbayTayu PH')


class TypicalCostTests(TestCase):
    """Every destination has typical costs (estimates) for hotels, food, transport, tours and fees (migration 0008)."""

    def test_every_destination_has_sensible_costs(self):
        from .costs import COSTS
        for dest in Destination.objects.all():
            c = dest.costs
            self.assertEqual(c, COSTS[dest.key])
            b, m, u = c['hotel']['budget'], c['hotel']['mid'], c['hotel']['upscale']
            self.assertTrue(0 < b[0] <= b[1] < m[1] < u[1], dest.key)            # budget < mid-range < upscale
            self.assertLessEqual(c['food'][0], c['food'][1])
            cats = {it['category'] for it in c['items']}
            self.assertIn('transport', cats, dest.key)
            self.assertIn('activities', cats, dest.key)
            for it in c['items']:
                self.assertLessEqual(it['low'], it['high'], (dest.key, it['label']))
                self.assertTrue(it['unit'].startswith('per '), (dest.key, it['label']))

    def test_costs_reach_the_app_page(self):
        user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(user)
        response = self.client.get(reverse('home'))
        boracay = [d for d in response.context['destinations'] if d['key'] == 'boracay'][0]
        self.assertIn('mid', boracay['costs']['hotel'])
        self.assertContains(response, 'id="detail-costs"')

    def test_estimated_expense_is_saved_like_any_expense(self):
        user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(user)
        today = timezone.localdate()
        trip = Trip.objects.create(user=user, name='Boracay', destination='Boracay', destination_key='boracay',
                                   start_date=today, end_date=today + timedelta(days=3), travelers=2)
        response = self.client.post(f'/api/trips/{trip.pk}/expenses/', data=json.dumps(
            {'category': 'lodging', 'description': 'Hotel, mid-range, 3 nights (estimate)', 'estimated': 14250}),
            content_type='application/json')
        self.assertEqual(response.status_code, 201 if response.status_code == 201 else 200)
        self.assertEqual(trip.expenses.get().description, 'Hotel, mid-range, 3 nights (estimate)')


class HotelWebsiteTests(TestCase):
    def test_openstreetmap_hotel_website_is_kept(self):
        rows = [{'name': 'Shore Inn', 'type': 'hotel', 'lat': '11.97', 'lon': '121.92',
                 'extratags': {'website': 'https://shoreinn.example', 'stars': '3'}, 'address': {}},
                {'name': 'No Site Lodge', 'type': 'hotel', 'lat': '11.97', 'lon': '121.92',
                 'extratags': {'website': 'shoreinn.example'}, 'address': {}}]
        out = {r['name']: r for r in places_service._parse_osm(rows, 11.9674, 121.9248, 'hotel')}
        self.assertEqual(out['Shore Inn']['website'], 'https://shoreinn.example')
        self.assertEqual(out['No Site Lodge']['website'], '')                  # not a full web address: no link


class DetailPanelLayoutTests(TestCase):
    """On a computer the destination panel must start at the top when its content is long.
    Centring it with justify-content made the top (About, tourist spots) impossible to scroll to."""

    def test_detail_body_is_not_centred_with_justify_content(self):
        from pathlib import Path
        css = (Path(__file__).parent / 'static' / 'core' / 'styles.css').read_text(encoding='utf8')
        rules = [line for line in css.splitlines() if '#screen-detail .detail-body{' in line.replace(' {', '{')]
        self.assertTrue(rules)
        for line in rules:
            self.assertNotIn('justify-content:center', line.replace(' ', ''))


# ---------------------------------------------------------------- sign-up email code (OTP)

from unittest import mock as otp_mock                          # noqa: E402

from django.core.cache import cache as otp_cache              # noqa: E402

from . import email_otp                                        # noqa: E402


class SignupEmailCodeTests(TestCase):
    def setUp(self):
        otp_cache.clear()

    def sign_up(self, email='new.traveler@gmail.com'):
        return self.client.post(reverse('signup'), {
            'name': 'Nina', 'email': email, 'password': PASSWORD, 'confirm': PASSWORD})

    def code(self, n=-1):
        return mail.outbox[n].subject.split()[0]

    def test_code_is_emailed_and_page_shows_address(self):
        self.sign_up()
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ['new.traveler@gmail.com'])
        code = self.code()
        self.assertRegex(code, r'^\d{6}$')
        self.assertIn(code, msg.body)
        self.assertIn('Hi Nina', msg.body)
        page = self.client.get(reverse('signup_verify'))
        self.assertContains(page, 'new.traveler@gmail.com')
        self.assertContains(page, 'autocomplete="one-time-code"')

    def test_password_and_code_are_not_stored_in_plain_text(self):
        self.sign_up()
        data = self.client.session[email_otp.SESSION_KEY]
        self.assertNotIn(PASSWORD, json.dumps(data))
        self.assertNotIn(self.code(), json.dumps(data))

    def test_wrong_code_does_not_create_account_and_counts_down(self):
        self.sign_up()
        wrong = '000000' if self.code() != '000000' else '111111'
        response = self.client.post(reverse('signup_verify'), {'code': wrong})
        self.assertContains(response, '4 tries left')
        self.assertFalse(User.objects.filter(username='new.traveler@gmail.com').exists())

    def test_five_wrong_codes_cancel_the_code(self):
        self.sign_up()
        right = self.code()
        wrong = '000000' if right != '000000' else '111111'
        for _ in range(5):
            self.client.post(reverse('signup_verify'), {'code': wrong})
        response = self.client.post(reverse('signup_verify'), {'code': right})
        self.assertContains(response, 'no longer be used')
        self.assertFalse(User.objects.filter(username='new.traveler@gmail.com').exists())

    def test_expired_code_is_refused(self):
        self.sign_up()
        right = self.code()
        with otp_mock.patch('core.email_otp.time.time', return_value=email_otp.time.time() + 11 * 60):
            response = self.client.post(reverse('signup_verify'), {'code': right})
        self.assertContains(response, 'expired')
        self.assertFalse(User.objects.filter(username='new.traveler@gmail.com').exists())

    def test_resend_waits_a_minute_then_sends_a_new_code(self):
        self.sign_up()
        first = self.code()
        response = self.client.post(reverse('signup_verify'), {'action': 'resend'}, follow=True)
        self.assertContains(response, 'Please wait')
        self.assertEqual(len(mail.outbox), 1)
        later = email_otp.time.time() + 61
        with otp_mock.patch('core.email_otp.time.time', return_value=later):
            self.client.post(reverse('signup_verify'), {'action': 'resend'})
        self.assertEqual(len(mail.outbox), 2)
        second = self.code()
        if second != first:      # the old code stops working
            with otp_mock.patch('core.email_otp.time.time', return_value=later + 1):
                self.client.post(reverse('signup_verify'), {'code': first})
            self.assertFalse(User.objects.filter(username='new.traveler@gmail.com').exists())
        with otp_mock.patch('core.email_otp.time.time', return_value=later + 2):
            response = self.client.post(reverse('signup_verify'), {'code': second})
        self.assertRedirects(response, reverse('login'))
        user = User.objects.get(username='new.traveler@gmail.com')
        self.assertEqual(user.first_name, 'Nina')
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotIn(email_otp.SESSION_KEY, self.client.session)

    def test_one_address_gets_at_most_five_codes_an_hour(self):
        for _ in range(5):
            self.client.cookies.clear()
            self.sign_up()
        self.assertEqual(len(mail.outbox), 5)
        self.client.cookies.clear()
        response = self.sign_up()
        self.assertContains(response, 'Too many codes were sent to this email')
        self.assertEqual(len(mail.outbox), 5)

    def test_email_failure_shows_message_and_keeps_form(self):
        with otp_mock.patch('core.email_otp.send_mail', side_effect=OSError('smtp down')):
            response = self.sign_up()
        self.assertContains(response, "couldn&#x27;t send the code")
        self.assertContains(response, 'value="new.traveler@gmail.com"')
        self.assertNotIn(email_otp.SESSION_KEY, self.client.session)

    def test_verify_page_needs_a_pending_signup(self):
        response = self.client.get(reverse('signup_verify'))
        self.assertRedirects(response, reverse('signup'))

    def test_new_account_can_log_in(self):
        self.sign_up()
        self.client.post(reverse('signup_verify'), {'code': self.code()})
        response = self.client.post(reverse('login'), {'email': 'new.traveler@gmail.com', 'password': PASSWORD})
        self.assertRedirects(response, reverse('home'))


class PasswordChangeEmailCodeTests(TestCase):
    NEW = 'Brand-New-Pass-2026'

    def setUp(self):
        otp_cache.clear()
        self.user = User.objects.create_user('ana@gmail.com', 'ana@gmail.com', PASSWORD, first_name='Ana')
        self.client.force_login(self.user)

    def step1(self, current=PASSWORD, new=None):
        new = new or self.NEW
        return self.client.post(reverse('password_change'), {'current': current, 'new': new, 'confirm': new})

    def verify(self, code):
        return self.client.post(reverse('password_change'), {'action': 'verify', 'code': code})

    def code(self):
        return mail.outbox[-1].subject.split()[0]

    def test_password_is_not_changed_until_the_emailed_code_is_entered(self):
        data = self.step1().json()
        self.assertTrue(data['ok'] and data['code_sent'])
        self.assertEqual(data['email'], 'ana@gmail.com')
        self.assertEqual(mail.outbox[0].to, ['ana@gmail.com'])
        self.assertIn('change your password', mail.outbox[0].subject)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))            # still the old one
        self.assertEqual(self.verify(self.code()).json(), {'ok': True, 'changed': True})
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.NEW))
        self.assertEqual(self.client.get(reverse('home')).status_code, 200)   # still logged in

    def test_wrong_current_password_sends_no_code(self):
        response = self.step1(current='wrong-password')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(mail.outbox), 0)

    def test_wrong_code_keeps_old_password(self):
        self.step1()
        wrong = '000000' if self.code() != '000000' else '111111'
        response = self.verify(wrong)
        self.assertEqual(response.status_code, 400)
        self.assertIn('tries left', response.json()['error'])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_new_password_is_not_kept_in_plain_text(self):
        self.step1()
        stored = json.dumps(self.client.session[email_otp.PASSWORD_SESSION_KEY])
        self.assertNotIn(self.NEW, stored)
        self.assertNotIn(self.code(), stored)

    def test_cancel_drops_the_request(self):
        self.step1()
        code = self.code()
        self.client.post(reverse('password_change'), {'action': 'cancel'})
        self.assertEqual(self.verify(code).status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_code_fails_if_password_changed_another_way_meanwhile(self):
        self.step1()
        code = self.code()
        self.user.set_password('Changed-Elsewhere-1')
        self.user.save()
        self.client.force_login(self.user)
        self.assertEqual(self.verify(code).status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Changed-Elsewhere-1'))

    def test_resend_waits_a_minute(self):
        self.step1()
        response = self.client.post(reverse('password_change'), {'action': 'resend'})
        self.assertIn('Please wait', response.json()['error'])
        with otp_mock.patch('core.email_otp.time.time', return_value=email_otp.time.time() + 61):
            response = self.client.post(reverse('password_change'), {'action': 'resend'})
        self.assertTrue(response.json()['code_sent'])
        self.assertEqual(len(mail.outbox), 2)

    def test_verify_without_a_request_fails(self):
        self.assertEqual(self.verify('123456').status_code, 400)

    def test_settings_page_has_code_step(self):
        page = self.client.get(reverse('home')).content.decode()
        self.assertIn('id="cp-step2"', page)
        self.assertIn('autocomplete="one-time-code"', page)


# ---------------------------------------------------------------- vehicle rentals (Bookings tab)

from . import rentals                                          # noqa: E402


class VehicleRentalTests(TestCase):
    ROWS = [
        {'name': 'Pitstop', 'type': 'car_rental', 'lat': '11.19', 'lon': '119.40', 'extratags': {'website': 'https://pitstop.example'},
         'address': {'road': 'Rizal St', 'town': 'El Nido'}},
        {'name': "Bella's Motorbike Rental", 'type': 'motorcycle', 'lat': '11.18', 'lon': '119.39',
         'extratags': {'phone': '+63 912 345 6789'}, 'address': {}},
        {'name': 'Honda Dealer', 'type': 'motorcycle', 'lat': '11.18', 'lon': '119.39', 'address': {}},   # sells, not rents
        {'name': 'Bike Hub', 'type': 'bicycle_rental', 'lat': '11.17', 'lon': '119.38', 'address': {}},
        {'name': "Richard's motor/car & van rental", 'type': 'car_rental', 'lat': '11.17', 'lon': '119.38', 'address': {}},
    ]

    def setUp(self):
        otp_cache.clear()
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(self.user)

    def test_rates_follow_the_destination_price_level(self):
        boracay = {v['key']: v for v in rentals.rates('boracay')}
        vigan = {v['key']: v for v in rentals.rates('vigan')}
        self.assertEqual(set(boracay), set(rentals.VEHICLE_KEYS))
        self.assertGreater(boracay['motorbike']['day'][0], vigan['motorbike']['day'][0])
        for v in boracay.values():
            self.assertLessEqual(v['hour'][0], v['hour'][1])
            self.assertLessEqual(v['day'][0], v['day'][1])
            self.assertLess(v['hour'][1], v['day'][1])

    def test_shops_are_sorted_by_distance_and_dealers_are_skipped(self):
        shops = rentals._parse_shops(self.ROWS, 11.19, 119.40)
        names = [s['name'] for s in shops]
        self.assertNotIn('Honda Dealer', names)
        self.assertEqual(names[0], 'Pitstop')
        by_name = {s['name']: s for s in shops}
        self.assertEqual(by_name['Pitstop']['vehicles'], ['car', 'car_driver', 'van'])
        self.assertEqual(by_name["Bella's Motorbike Rental"]['vehicles'], ['motorbike'])
        self.assertEqual(by_name['Bike Hub']['vehicles'], ['bicycle'])
        self.assertIn('motorbike', by_name["Richard's motor/car & van rental"]['vehicles'])
        self.assertEqual(by_name["Richard's motor/car & van rental"]['kind'], 'Car, van and motorbike rental')
        self.assertEqual(by_name['Pitstop']['website'], 'https://pitstop.example')
        self.assertEqual(by_name["Bella's Motorbike Rental"]['phone'], '+63 912 345 6789')

    def test_api_returns_rates_shops_and_search_link_and_caches(self):
        with otp_mock.patch('core.places_service._nominatim', return_value=self.ROWS) as nom:
            data = self.client.get(reverse('rentals_api', args=['elnido'])).json()
            self.client.get(reverse('rentals_api', args=['elnido']))
        self.assertTrue(data['ok'])
        self.assertEqual(len(data['vehicles']), len(rentals.VEHICLES))
        self.assertTrue(data['shops'])
        self.assertIn('google.com/maps/search', data['search_url'])
        self.assertEqual(nom.call_count, 3)                      # second request came from the cache

    def test_failed_lookup_still_returns_rates(self):
        import urllib.error
        with otp_mock.patch('core.places_service._nominatim', side_effect=urllib.error.URLError('offline')):
            data = self.client.get(reverse('rentals_api', args=['vigan'])).json()
        self.assertEqual(data['shops'], [])
        self.assertTrue(data['vehicles'])

    def test_api_needs_login_and_a_real_destination(self):
        self.assertEqual(self.client.get(reverse('rentals_api', args=['nowhere'])).status_code, 404)
        self.client.logout()
        self.assertNotEqual(self.client.get(reverse('rentals_api', args=['elnido'])).status_code, 200)

    def test_booking_type_is_called_vehicle_rental(self):
        page = self.client.get(reverse('home')).content.decode()
        self.assertIn('Vehicle rental', page)
        self.assertIn('api/rentals/', page)


# ---------------------------------------------------------------- weather forecast and printable itinerary

from datetime import date as _date, time as _time            # noqa: E402
from pathlib import Path                                       # noqa: E402

from . import weather                                          # noqa: E402


def _open_meteo(start, days=3, rain=(10, 85, 20), mm=(0, 12, 40), gust=(20, 30, 80), code=(1, 61, 95)):
    dates = [(start + timedelta(days=i)).isoformat() for i in range(days)]
    return {'daily': {
        'time': dates, 'weather_code': list(code)[:days], 'temperature_2m_max': [31.4] * days,
        'temperature_2m_min': [24.6] * days, 'precipitation_probability_max': list(rain)[:days],
        'precipitation_sum': list(mm)[:days], 'wind_speed_10m_max': [12, 18, 45][:days],
        'wind_gusts_10m_max': list(gust)[:days],
    }}


class WeatherTests(TestCase):
    def setUp(self):
        otp_cache.clear()
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD)
        self.client.force_login(self.user)
        self.today = timezone.localdate()

    def _trip(self, start_in=2, days=3, key='elnido'):
        start = self.today + timedelta(days=start_in)
        return Trip.objects.create(user=self.user, name='El Nido', destination='El Nido', destination_key=key,
                                   start_date=start, end_date=start + timedelta(days=days - 1))

    def test_days_get_text_icons_and_warnings(self):
        days = weather.parse_daily(_open_meteo(self.today))
        sunny, rainy, stormy = (days[(self.today + timedelta(days=i)).isoformat()] for i in range(3))
        self.assertEqual(sunny['text'], 'Mostly sunny')
        self.assertEqual(sunny['warnings'], [])
        self.assertEqual(sunny['max'], 31)
        self.assertEqual([w['level'] for w in rainy['warnings']], ['rain'])
        self.assertEqual({w['level'] for w in stormy['warnings']}, {'storm', 'rain'})
        self.assertIn('Boat trips', stormy['warnings'][0]['text'])

    def test_api_returns_the_trip_days_and_caches_the_forecast(self):
        trip = self._trip()
        with otp_mock.patch('core.places_service._get_json', return_value=_open_meteo(self.today, days=6,
                            rain=(0,) * 6, mm=(0,) * 6, gust=(10,) * 6, code=(0,) * 6)) as get:
            data = self.client.get(reverse('trip_weather', args=[trip.pk])).json()
            self.client.get(reverse('trip_weather', args=[trip.pk]))
        self.assertTrue(data['ok'])
        self.assertTrue(data['available'])
        self.assertEqual(sorted(data['days']), [(trip.start_date + timedelta(days=i)).isoformat() for i in range(3)])
        self.assertEqual(get.call_count, 1)
        self.assertIn('api.open-meteo.com', get.call_args[0][0])

    def test_trip_too_far_ahead_gets_a_note_and_the_season(self):
        trip = self._trip(start_in=60)
        with otp_mock.patch('core.places_service._get_json') as get:
            data = self.client.get(reverse('trip_weather', args=[trip.pk])).json()
        get.assert_not_called()
        self.assertFalse(data['available'])
        self.assertIn('16 days before', data['note'])
        self.assertTrue(data['season'])

    def test_rainy_season_mentions_typhoons(self):
        self.assertIn('typhoon', weather.SEASONS[8])
        self.assertIn('dry season', weather.SEASONS[3])

    def test_failed_forecast_says_so(self):
        import urllib.error
        trip = self._trip()
        with otp_mock.patch('core.places_service._get_json', side_effect=urllib.error.URLError('offline')):
            data = self.client.get(reverse('trip_weather', args=[trip.pk])).json()
        self.assertTrue(data['error'])
        self.assertFalse(data['available'])

    def test_only_the_owner_can_see_it(self):
        trip = self._trip()
        other = User.objects.create_user('ben@example.com', 'ben@example.com', PASSWORD)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('trip_weather', args=[trip.pk])).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('trip_weather', args=[trip.pk])).status_code, 401)

    def test_trip_screen_loads_weather_and_typhoon_alerts(self):
        js = open(Path(__file__).parent / 'static/core/planner.js', encoding='utf-8').read()
        self.assertIn("'/weather/'", js)
        self.assertIn('gdacs.org/gdacsapi', js)
        self.assertIn('cycloneNearPhilippines', js)


class PrintItineraryTests(TestCase):
    def setUp(self):
        otp_cache.clear()
        self.user = User.objects.create_user('ana@example.com', 'ana@example.com', PASSWORD, first_name='Ana')
        self.client.force_login(self.user)
        start = timezone.localdate() + timedelta(days=100)       # too far ahead for a forecast: no web request
        self.trip = Trip.objects.create(user=self.user, name='El Nido Island Hopping', destination='El Nido',
                                        destination_key='elnido', start_date=start, end_date=start + timedelta(days=2),
                                        travelers=2, budget=Decimal('20000'))
        ItineraryItem.objects.create(trip=self.trip, day=start, start_time=_time(14, 0), title='Nacpan Beach',
                                     location_name='Nacpan Beach, El Nido')
        Booking.objects.create(trip=self.trip, kind='hotel', title='Seaside Inn', provider='Seaside',
                               confirmation='SEA-123', start_date=start, start_time=_time(12, 0),
                               end_date=start + timedelta(days=2), end_time=_time(11, 0), cost=Decimal('7500'))
        owner = TripMember.objects.create(trip=self.trip, name='Ana', is_owner=True)
        Expense.objects.create(trip=self.trip, category='food', description='Seafood dinner', estimated=Decimal('1500'),
                               actual=Decimal('1234.50'), paid_by=owner, date=start)

    def test_page_has_days_bookings_codes_and_budget(self):
        res = self.client.get(reverse('trip_print', args=[self.trip.pk]))
        self.assertEqual(res.status_code, 200)
        page = res.content.decode()
        for text in ('El Nido Island Hopping', 'Day 1', 'Day 3', 'Nacpan Beach', '2:00 PM', 'Check-in: Seaside Inn',
                     'Check-out: Seaside Inn', 'SEA-123', '₱7,500', '₱20,000', '₱1,234.50', 'Seafood dinner',
                     'window.print()', 'Free day', '911'):
            self.assertIn(text, page)
        self.assertIn('print.css', page)

    def test_check_in_comes_before_the_afternoon_activity(self):
        page = self.client.get(reverse('trip_print', args=[self.trip.pk])).content.decode()
        self.assertLess(page.index('Check-in: Seaside Inn'), page.index('Nacpan Beach'))

    def test_other_people_cannot_print_it(self):
        other = User.objects.create_user('ben@example.com', 'ben@example.com', PASSWORD)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('trip_print', args=[self.trip.pk])).status_code, 404)
        self.client.logout()
        res = self.client.get(reverse('trip_print', args=[self.trip.pk]))
        self.assertEqual(res.status_code, 302)
        self.assertIn('/login/', res['Location'])

    def test_trip_screen_has_the_print_button(self):
        page = self.client.get(reverse('home')).content.decode()
        self.assertIn('/trips/0/print/', page)
        js = open(Path(__file__).parent / 'static/core/planner.js', encoding='utf-8').read()
        self.assertIn('Print itinerary', js)

    def test_forecast_shows_on_the_printed_days(self):
        start = timezone.localdate() + timedelta(days=1)
        self.trip.start_date, self.trip.end_date = start, start + timedelta(days=2)
        self.trip.save()
        with otp_mock.patch('core.places_service._get_json', return_value=_open_meteo(start)):
            page = self.client.get(reverse('trip_print', args=[self.trip.pk])).content.decode()
        self.assertIn('Mostly sunny, 25–31°C', page)
        self.assertIn('Storm-strength winds', page)


class NearbyPlacesMapLinkTests(TestCase):
    def test_restaurants_and_hotels_open_in_google_maps(self):
        js = (Path(__file__).parent / 'static' / 'core' / 'script.js').read_text(encoding='utf8')
        body = js[js.index('function renderPlaceList'):js.index('async function loadLiveInfo')]
        self.assertIn('<a class="place-item" href=', body)
        self.assertIn('target="_blank" rel="noopener"', body)
        self.assertIn('https://www.google.com/maps/search/?api=1&query=', body)
        self.assertIn('encodeURIComponent(query)', body)


class NoSideStripeTests(TestCase):
    def test_no_colored_side_stripes_on_cards(self):
        import re
        for name in ('styles.css', 'manage.css', 'print.css'):
            css = (Path(__file__).parent / 'static' / 'core' / name).read_text(encoding='utf8')
            self.assertNotRegex(css, r'border-left\s*:', name)
            self.assertNotRegex(css, r'border-left-color', name)
            self.assertNotRegex(css, r'inset\s+[1-9]\d*px\s+0\s+0', name)


# ---------------------------------------------------------------- real Gmail address check before sign-up codes

from . import email_check                                       # noqa: E402


class _FakeGmail:
    """Stands in for smtplib.SMTP: knows one real mailbox."""
    REAL = 'juan.realperson@gmail.com'
    calls = 0

    def __init__(self, host, port, timeout=None):
        _FakeGmail.calls += 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self, name):
        return 250, b'ok'

    def mail(self, sender):
        return 250, b'2.1.0 OK'

    def rcpt(self, address):
        if address == self.REAL:
            return 250, b'2.1.5 OK'
        return 550, b'5.1.1 The email account that you tried to reach does not exist.'


@override_settings(EMAIL_MAILBOX_CHECK=True)
class GmailAddressCheckTests(TestCase):
    def setUp(self):
        otp_cache.clear()
        _FakeGmail.calls = 0

    def _signup(self, email):
        with otp_mock.patch('core.email_check.smtplib.SMTP', _FakeGmail):
            return self.client.post(reverse('signup'), {'name': 'Juan', 'email': email,
                                                        'password': PASSWORD, 'confirm': PASSWORD}, follow=True)

    def test_made_up_gmail_is_refused_and_no_code_is_sent(self):
        from django.core import mail
        res = self._signup('qzxvkjhwqpl.nope@gmail.com')
        self.assertContains(res, 'Gmail account doesn')
        self.assertEqual(len(mail.outbox), 0)
        self.assertIsNone(self.client.session.get(email_otp.SESSION_KEY))

    def test_real_gmail_gets_the_code(self):
        from django.core import mail
        res = self._signup(_FakeGmail.REAL)
        self.assertRedirects(res, reverse('signup_verify'))
        self.assertEqual(len(mail.outbox), 1)

    def test_gmail_typos_and_bad_names_are_caught_without_asking_gmail(self):
        self.assertIn('Did you mean juan@gmail.com', email_check.gmail_problem('juan@gmial.com'))
        self.assertIn('Did you mean', email_check.gmail_problem('juan.cruz@gmail.co'))
        self.assertIn('6 to 30', email_check.gmail_problem('abc@gmail.com'))
        self.assertIn('letters, numbers and dots', email_check.gmail_problem('juan..cruz@gmail.com'))
        self.assertIn('letters, numbers and dots', email_check.gmail_problem('.juancruz@gmail.com'))
        self.assertIn('letters, numbers and dots', email_check.gmail_problem('juan_cruz@gmail.com'))
        self.assertIsNone(email_check.gmail_problem('juan.dela.cruz@gmail.com'))
        self.assertIsNone(email_check.gmail_problem('juan.cruz+trips@gmail.com'))
        self.assertIsNone(email_check.gmail_problem('ana@school.edu.ph'))
        res = self._signup('juan@gmial.com')
        self.assertContains(res, 'Did you mean juan@gmail.com')
        self.assertEqual(_FakeGmail.calls, 0)

    def test_other_email_providers_are_not_asked(self):
        self._signup('ana@yahoo.com')
        self.assertEqual(_FakeGmail.calls, 0)

    def test_answers_are_cached(self):
        self._signup('qzxvkjhwqpl.nope@gmail.com')
        self._signup('qzxvkjhwqpl.nope@gmail.com')
        self.assertEqual(_FakeGmail.calls, 1)

    def test_when_gmail_cannot_be_reached_the_code_is_still_sent(self):
        from django.core import mail
        with otp_mock.patch('core.email_check.smtplib.SMTP', side_effect=OSError('port 25 blocked')):
            res = self.client.post(reverse('signup'), {'name': 'Juan', 'email': 'someone.new.traveler@gmail.com',
                                                       'password': PASSWORD, 'confirm': PASSWORD}, follow=True)
        self.assertRedirects(res, reverse('signup_verify'))
        self.assertEqual(len(mail.outbox), 1)

    def test_try_again_later_answers_do_not_block(self):
        class Busy(_FakeGmail):
            def rcpt(self, address):
                return 450, b'4.2.1 try again later'
        with otp_mock.patch('core.email_check.smtplib.SMTP', Busy):
            self.assertEqual(email_check.mailbox_status('someone.new.traveler@gmail.com'), email_check.UNKNOWN)

    def test_one_visitor_can_only_check_a_few_addresses_an_hour(self):
        with otp_mock.patch('core.email_check.smtplib.SMTP', _FakeGmail):
            for i in range(email_check.MAX_CHECKS_PER_HOUR + 3):
                email_check.mailbox_status(f'made.up.person{i}@gmail.com', '1.2.3.4')
        self.assertEqual(_FakeGmail.calls, email_check.MAX_CHECKS_PER_HOUR)

    @override_settings(EMAIL_MAILBOX_CHECK=False)
    def test_can_be_switched_off(self):
        with otp_mock.patch('core.email_check.smtplib.SMTP', _FakeGmail):
            self.assertEqual(email_check.mailbox_status('qzxvkjhwqpl.nope@gmail.com'), email_check.UNKNOWN)
        self.assertEqual(_FakeGmail.calls, 0)


class BadWordFilterTests(AdminAreaBase):
    """Offensive and vulgar words (English and Filipino, including disguised spellings) are refused."""
    # Kept encoded so the test file itself has no slurs in plain text
    import codecs as _codecs
    SLUR = _codecs.decode('avttre', 'rot13')
    CURSE = _codecs.decode('shhhhpx', 'rot13')            # stretched spelling
    TAGALOG = _codecs.decode('chgnat vanz b', 'rot13').replace(' ', '')

    def _trip(self, **extra):
        today = timezone.localdate()
        payload = {'destination': 'Siargao', 'travelers': 1, 'start': (today + timedelta(days=5)).isoformat(),
                   'end': (today + timedelta(days=7)).isoformat(), **extra}
        return post_json(self.client, reverse('trips_api'), payload)

    def test_checker(self):
        from . import bad_words
        for text in [self.SLUR, self.CURSE, self.TAGALOG, 'sh1t', 'b i t c h']:
            self.assertTrue(bad_words.is_offensive(text), text)
        for text in ['Puerto Princesa', 'Negros Occidental', 'Tangalan', 'Bobon Beach', 'Shiitake ramen',
                     'Dick Gordon Ave', 'Hitchcock', 'Assistance desk', 'Cockfighting arena', 'Scunthorpe']:
            self.assertFalse(bad_words.is_offensive(text), text)

    def test_api_refuses_offensive_trip_name(self):
        user = User.objects.create_user('cy@example.com', 'cy@example.com', PASSWORD)
        self.client.force_login(user)
        res = self._trip(name=f'{self.CURSE} trip')
        self.assertEqual(res.status_code, 400)
        self.assertIn('offensive', res.json()['error'])
        self.assertFalse(Trip.objects.filter(user=user).exists())
        self.assertEqual(self._trip(name='Surf week').status_code, 201)

    def test_urls_and_confirmation_codes_are_not_checked(self):
        from . import bad_words
        self.assertIsNone(bad_words.find_in({'url': f'https://x.ph/{self.CURSE}', 'confirmation': 'FCK123'}))
        self.assertIsNotNone(bad_words.find_in({'items': [{'notes': self.SLUR}]}))

    def test_signup_refuses_offensive_name(self):
        from django.core import mail
        self.client.logout()
        res = self.client.post(reverse('signup'), {'name': self.TAGALOG, 'email': 'dee@example.com',
                                                   'password': PASSWORD, 'confirm': PASSWORD}, follow=True)
        self.assertContains(res, 'offensive')
        self.assertEqual(len(mail.outbox), 0)

    def test_admin_tip_refuses_offensive_text(self):
        res = self.client.post(reverse('tip_add'), {'tag': 'Food', 'text': f'The {self.SLUR} food', 'status': 'live'})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'offensive')
        self.assertFalse(TravelTip.objects.filter(tag='Food').exists())
