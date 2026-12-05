"""Tes endpoint DRF Death Clock untuk aplikasi Flutter (/api/death-clock/)."""
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from death_clock.models import Category, PantryItem, Status, Storage, Unit, estimate_expiry
from death_clock.seed import DEFAULT_COUNT
from death_clock.tests.helpers import DeathClockTestCase, days, make_item, make_user, today

LIST_URL = reverse('death_clock_api:item-list')
SUMMARY_URL = reverse('death_clock_api:summary')
DEMO_URL = reverse('death_clock_api:demo-data')


def detail_url(pk):
    return reverse('death_clock_api:item-detail', args=[pk])


def action_url(name, pk):
    return reverse(f'death_clock_api:{name}', args=[pk])


class DeathClockApiTestCase(DeathClockTestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user()
        self.other = make_user('tetangga')
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def names(self, response):
        self.assertEqual(response.status_code, 200)
        return [item['name'] for item in response.json()]


class AccessTest(DeathClockApiTestCase):
    def test_guest_gets_403(self):
        item = make_item(self.user)
        guest = APIClient()
        for url in (LIST_URL, detail_url(item.pk)):
            response = guest.get(url)
            self.assertEqual(response.status_code, 403)
            self.assertIn('detail', response.json())

    def test_list_only_contains_own_items(self):
        make_item(self.user, name='Bayam Milikku')
        make_item(self.other, name='Tempe Tetangga')
        self.assertEqual(self.names(self.client.get(LIST_URL)), ['Bayam Milikku'])

    def test_detail_of_other_users_item_is_404(self):
        item = make_item(self.other)
        self.assertEqual(self.client.get(detail_url(item.pk)).status_code, 404)

    def test_detail_of_missing_item_is_404(self):
        self.assertEqual(self.client.get(detail_url(9999)).status_code, 404)

    def test_guest_cannot_write(self):
        item = make_item(self.user)
        guest = APIClient()
        requests = [
            guest.post(LIST_URL, {'name': 'Tempe'}, format='json'),
            guest.patch(detail_url(item.pk), {'quantity': 3}, format='json'),
            guest.delete(detail_url(item.pk)),
            guest.post(action_url('item-resurrect', item.pk)),
            guest.post(action_url('item-quantity', item.pk), {'delta': 1}, format='json'),
            guest.get(SUMMARY_URL),
            guest.post(DEMO_URL),
        ]
        for response in requests:
            self.assertEqual(response.status_code, 403)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 1)
        self.assertFalse(item.is_resurrected)
        self.assertEqual(PantryItem.objects.count(), 1)

    def test_other_users_item_is_404_for_every_action(self):
        item = make_item(self.other, quantity=2)
        requests = [
            self.client.put(detail_url(item.pk), {'name': 'Punyaku'}, format='json'),
            self.client.patch(detail_url(item.pk), {'quantity': 9}, format='json'),
            self.client.delete(detail_url(item.pk)),
            self.client.post(action_url('item-resurrect', item.pk)),
            self.client.post(action_url('item-revive', item.pk)),
            self.client.post(action_url('item-quantity', item.pk), {'delta': 1}, format='json'),
        ]
        for response in requests:
            self.assertEqual(response.status_code, 404)
        item.refresh_from_db()
        self.assertEqual((item.name, item.quantity, item.is_resurrected), ('Bayam', 2, False))

    def test_unsupported_methods_are_405(self):
        item = make_item(self.user)
        self.assertEqual(self.client.delete(LIST_URL).status_code, 405)
        self.assertEqual(self.client.get(action_url('item-resurrect', item.pk)).status_code, 405)
        self.assertEqual(self.client.post(SUMMARY_URL).status_code, 405)


class PayloadTest(DeathClockApiTestCase):
    def test_detail_matches_legacy_to_dict(self):
        """Bentuk JSON API sama dengan endpoint /json/ lama, jadi model Dart cukup satu."""
        item = make_item(
            self.user, name='Susu UHT', expires_in=2, bought_ago=4,
            category=Category.DAIRY, quantity=2, unit='l', notes='Buka segel kemarin',
        )
        response = self.client.get(detail_url(item.pk))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        legacy = item.to_dict()

        self.assertEqual(set(data), set(legacy))
        datetime_fields = {'created_at', 'updated_at', 'resurrected_at'}
        for key in set(legacy) - datetime_fields:
            self.assertEqual(data[key], legacy[key], key)
        for key in datetime_fields - {'resurrected_at'}:
            self.assertEqual(parse_datetime(data[key]), parse_datetime(legacy[key]), key)
        self.assertIsNone(data['resurrected_at'])

    def test_computed_fields(self):
        item = make_item(self.user, name='Ayam', expires_in=1, bought_ago=1, category=Category.MEAT)
        data = self.client.get(detail_url(item.pk)).json()
        self.assertEqual(data['status'], Status.CRITICAL)
        self.assertEqual(data['status_label'], 'Critical')
        self.assertEqual(data['days_left'], 1)
        self.assertEqual(data['countdown_label'], 'Besok')
        self.assertEqual(data['life_percent'], 50)
        self.assertEqual(data['category_label'], 'Daging & Protein')
        self.assertIs(data['is_resurrected'], False)

    def test_resurrected_item(self):
        item = make_item(self.user, resurrected_at=timezone.now())
        data = self.client.get(detail_url(item.pk)).json()
        self.assertEqual(data['status'], Status.RESURRECTED)
        self.assertIs(data['is_resurrected'], True)
        self.assertIsNotNone(parse_datetime(data['resurrected_at']))


class FilterTest(DeathClockApiTestCase):
    def setUp(self):
        super().setUp()
        make_item(self.user, name='Tahu', expires_in=0)                     # Flatlining
        make_item(self.user, name='Bayam', expires_in=2)                    # Critical
        make_item(self.user, name='Beras', expires_in=60, category=Category.GRAIN,
                  storage=Storage.PANTRY, notes='karung 5 kg')              # Stable
        make_item(self.user, name='Kaldu', expires_in=30, storage=Storage.FREEZER,
                  resurrected_at=timezone.now())                            # Resurrected

    def test_default_lists_active_items_sorted_by_expiry(self):
        self.assertEqual(self.names(self.client.get(LIST_URL)), ['Tahu', 'Bayam', 'Beras'])

    def test_filter_by_status(self):
        expected = {
            'FLATLINING': ['Tahu'],
            'CRITICAL': ['Bayam'],
            'STABLE': ['Beras'],
            'RESURRECTED': ['Kaldu'],
        }
        for status, names in expected.items():
            self.assertEqual(self.names(self.client.get(LIST_URL, {'status': status})), names, status)

    def test_filter_by_category_and_storage(self):
        self.assertEqual(self.names(self.client.get(LIST_URL, {'category': 'GRAIN'})), ['Beras'])
        self.assertEqual(self.names(self.client.get(LIST_URL, {'storage': 'PANTRY'})), ['Beras'])
        self.assertEqual(
            self.names(self.client.get(LIST_URL, {'status': 'RESURRECTED', 'storage': 'FREEZER'})),
            ['Kaldu'],
        )

    def test_search_name_and_notes(self):
        self.assertEqual(self.names(self.client.get(LIST_URL, {'q': 'baya'})), ['Bayam'])
        self.assertEqual(self.names(self.client.get(LIST_URL, {'q': 'karung'})), ['Beras'])

    def test_empty_filter_values_are_ignored(self):
        response = self.client.get(LIST_URL, {'status': '', 'category': '', 'storage': '', 'q': ''})
        self.assertEqual(self.names(response), ['Tahu', 'Bayam', 'Beras'])

    def test_invalid_filter_returns_field_errors(self):
        response = self.client.get(LIST_URL, {'status': 'ZOMBIE', 'storage': 'GUDANG'})
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertIn('status', body)
        self.assertIn('storage', body)
        self.assertIsInstance(body['status'][0], str)

    def test_empty_inventory_returns_empty_list(self):
        PantryItem.objects.all().delete()
        response = self.client.get(LIST_URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])


class CreateTest(DeathClockApiTestCase):
    def test_only_name_uses_model_defaults_and_estimates_expiry(self):
        response = self.client.post(LIST_URL, {'name': '  Kecap  '}, format='json')
        self.assertEqual(response.status_code, 201)
        data = response.json()
        item = PantryItem.objects.get(pk=data['id'])
        self.assertEqual(item.user, self.user)
        self.assertEqual(item.name, 'Kecap')
        self.assertEqual(
            (item.category, item.quantity, item.unit, item.storage, item.purchase_date),
            (Category.OTHER, 1, Unit.PIECE, Storage.FRIDGE, today()),
        )
        self.assertEqual(item.expiry_date, estimate_expiry(Category.OTHER, Storage.FRIDGE, today()))
        self.assertIs(data['expiry_is_estimate'], True)
        self.assertEqual(set(data), set(item.to_dict()))

    def test_full_payload(self):
        payload = {
            'name': 'Susu UHT', 'category': 'DAIRY', 'quantity': 2, 'unit': 'l', 'storage': 'PANTRY',
            'purchase_date': days(-2).isoformat(), 'expiry_date': days(5).isoformat(), 'notes': 'promo',
        }
        response = self.client.post(LIST_URL, payload, format='json')
        self.assertEqual(response.status_code, 201)
        data = response.json()
        for key, value in payload.items():
            self.assertEqual(data[key], value, key)
        self.assertIs(data['expiry_is_estimate'], False)
        self.assertEqual(data['status'], Status.STABLE)

    def test_null_expiry_is_estimated_from_category_and_storage(self):
        response = self.client.post(LIST_URL, {
            'name': 'Ayam', 'category': 'MEAT', 'storage': 'FREEZER',
            'purchase_date': days(-1).isoformat(), 'expiry_date': None,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['expiry_date'], days(89).isoformat())
        self.assertIs(response.json()['expiry_is_estimate'], True)

    def test_form_encoded_body_is_accepted(self):
        response = self.client.post(LIST_URL, {'name': 'Tempe', 'category': 'MEAT'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['category'], 'MEAT')

    def test_owner_and_read_only_fields_cannot_be_set(self):
        response = self.client.post(LIST_URL, {
            'name': 'Tahu', 'user': self.other.pk, 'expiry_is_estimate': False,
            'status': 'STABLE', 'resurrected_at': timezone.now().isoformat(),
        }, format='json')
        self.assertEqual(response.status_code, 201)
        item = PantryItem.objects.get(pk=response.json()['id'])
        self.assertEqual(item.user, self.user)
        self.assertTrue(item.expiry_is_estimate)
        self.assertIsNone(item.resurrected_at)

    def test_validation_errors_are_per_field(self):
        cases = [
            ({}, 'name'),
            ({'name': '   '}, 'name'),
            ({'name': 'x' * 101}, 'name'),
            ({'name': 'Tahu', 'category': 'ZOMBIE'}, 'category'),
            ({'name': 'Tahu', 'storage': 'GUDANG'}, 'storage'),
            ({'name': 'Tahu', 'unit': 'ton'}, 'unit'),
            ({'name': 'Tahu', 'quantity': 0}, 'quantity'),
            ({'name': 'Tahu', 'quantity': 10000}, 'quantity'),
            ({'name': 'Tahu', 'purchase_date': days(1).isoformat()}, 'purchase_date'),
            ({'name': 'Tahu', 'purchase_date': '20-11-2026'}, 'purchase_date'),
            ({'name': 'Tahu', 'purchase_date': days(-1).isoformat(), 'expiry_date': days(-2).isoformat()},
             'expiry_date'),
            ({'name': 'Tahu', 'notes': 'x' * 201}, 'notes'),
        ]
        for payload, field in cases:
            response = self.client.post(LIST_URL, payload, format='json')
            self.assertEqual(response.status_code, 400, payload)
            body = response.json()
            self.assertIn(field, body, payload)
            self.assertIsInstance(body[field][0], str)
        self.assertEqual(PantryItem.objects.count(), 0)

    def test_error_messages_are_indonesian(self):
        body = self.client.post(LIST_URL, {'name': 'Tahu', 'purchase_date': days(1).isoformat()}, format='json').json()
        self.assertEqual(body['purchase_date'], ['Tanggal beli tidak boleh di masa depan.'])
        body = self.client.post(LIST_URL, {
            'name': 'Tahu', 'purchase_date': today().isoformat(), 'expiry_date': days(-1).isoformat(),
        }, format='json').json()
        self.assertEqual(body['expiry_date'], ['Tanggal kedaluwarsa tidak boleh sebelum tanggal beli.'])

    def test_created_item_appears_in_list(self):
        self.client.post(LIST_URL, {'name': 'Wortel', 'expiry_date': days(10).isoformat()}, format='json')
        self.assertEqual(self.names(self.client.get(LIST_URL)), ['Wortel'])


class UpdateTest(DeathClockApiTestCase):
    def setUp(self):
        super().setUp()
        # Sengaja berbeda dari perkiraan VEG/kulkas (hari ke-4) supaya perkiraan ulang terdeteksi.
        self.estimated = make_item(
            self.user, name='Bayam', category=Category.VEG, storage=Storage.FRIDGE,
            bought_ago=1, expires_in=6, expiry_is_estimate=True,
        )
        self.labelled = make_item(self.user, name='Keju', category=Category.DAIRY, bought_ago=1, expires_in=20)

    def patch(self, item, payload):
        return self.client.patch(detail_url(item.pk), payload, format='json')

    def test_patch_one_field_keeps_the_rest(self):
        response = self.patch(self.labelled, {'quantity': 5, 'notes': 'sisa separuh'})
        self.assertEqual(response.status_code, 200)
        self.labelled.refresh_from_db()
        self.assertEqual((self.labelled.quantity, self.labelled.notes), (5, 'sisa separuh'))
        self.assertEqual(self.labelled.expiry_date, days(20))
        self.assertFalse(self.labelled.expiry_is_estimate)
        self.assertEqual(response.json()['quantity'], 5)

    def test_patch_storage_reestimates_an_estimated_expiry(self):
        response = self.patch(self.estimated, {'storage': 'FREEZER'})
        self.assertEqual(response.status_code, 200)
        self.estimated.refresh_from_db()
        self.assertEqual(self.estimated.expiry_date, estimate_expiry(Category.VEG, Storage.FREEZER, days(-1)))
        self.assertTrue(self.estimated.expiry_is_estimate)

    def test_patch_storage_keeps_a_user_entered_expiry(self):
        self.patch(self.labelled, {'storage': 'FREEZER', 'category': 'OTHER'})
        self.labelled.refresh_from_db()
        self.assertEqual(self.labelled.storage, Storage.FREEZER)
        self.assertEqual(self.labelled.expiry_date, days(20))

    def test_patch_same_values_does_not_reestimate(self):
        self.patch(self.estimated, {'storage': 'FRIDGE', 'purchase_date': days(-1).isoformat(), 'name': 'Bayam Hijau'})
        self.estimated.refresh_from_db()
        self.assertEqual(self.estimated.name, 'Bayam Hijau')
        self.assertEqual(self.estimated.expiry_date, days(6))

    def test_patch_expiry_date(self):
        response = self.patch(self.estimated, {'expiry_date': days(2).isoformat()})
        self.assertEqual(response.json()['expiry_date'], days(2).isoformat())
        self.assertIs(response.json()['expiry_is_estimate'], False)
        self.assertEqual(response.json()['status'], Status.CRITICAL)

    def test_patch_unchanged_expiry_keeps_estimate_flag(self):
        response = self.patch(self.estimated, {'expiry_date': days(6).isoformat()})
        self.assertIs(response.json()['expiry_is_estimate'], True)

    def test_patch_null_expiry_switches_to_estimate(self):
        response = self.patch(self.labelled, {'expiry_date': None})
        self.assertEqual(response.json()['expiry_date'], estimate_expiry(Category.DAIRY, Storage.FRIDGE, days(-1)).isoformat())
        self.assertIs(response.json()['expiry_is_estimate'], True)

    def test_patch_purchase_date_after_user_expiry_is_rejected(self):
        item = make_item(self.user, name='Roti', bought_ago=5, expires_in=-2)
        response = self.patch(item, {'purchase_date': today().isoformat()})
        self.assertEqual(response.status_code, 400)
        self.assertIn('purchase_date', response.json())
        item.refresh_from_db()
        self.assertEqual(item.purchase_date, days(-5))

    def test_put_replaces_fields_and_blank_expiry_is_estimated(self):
        response = self.client.put(detail_url(self.labelled.pk), {
            'name': 'Keju Parut', 'category': 'DAIRY', 'quantity': 3, 'unit': 'g',
            'storage': 'FREEZER', 'purchase_date': days(-1).isoformat(), 'notes': '',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data['name'], data['quantity'], data['unit']), ('Keju Parut', 3, 'g'))
        self.assertEqual(data['expiry_date'], estimate_expiry(Category.DAIRY, Storage.FREEZER, days(-1)).isoformat())
        self.assertIs(data['expiry_is_estimate'], True)

    def test_put_requires_name(self):
        response = self.client.put(detail_url(self.labelled.pk), {'quantity': 2}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('name', response.json())

    def test_invalid_update_changes_nothing(self):
        response = self.patch(self.labelled, {'quantity': 3, 'expiry_date': days(-9).isoformat()})
        self.assertEqual(response.status_code, 400)
        self.assertIn('expiry_date', response.json())
        self.labelled.refresh_from_db()
        self.assertEqual(self.labelled.quantity, 1)

    def test_update_resurrected_item_keeps_it_resurrected(self):
        item = make_item(self.user, resurrected_at=timezone.now())
        response = self.patch(item, {'name': 'Bayam Rebus'})
        self.assertEqual(response.json()['status'], Status.RESURRECTED)


class DeleteTest(DeathClockApiTestCase):
    def test_delete_returns_204_without_body(self):
        item = make_item(self.user)
        response = self.client.delete(detail_url(item.pk))
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b'')
        self.assertFalse(PantryItem.objects.filter(pk=item.pk).exists())
        self.assertEqual(self.client.get(detail_url(item.pk)).status_code, 404)


class ResurrectReviveTest(DeathClockApiTestCase):
    def test_resurrect_moves_item_out_of_active_list(self):
        item = make_item(self.user, name='Tahu', expires_in=0)
        response = self.client.post(action_url('item-resurrect', item.pk))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], Status.RESURRECTED)
        self.assertIsNotNone(response.json()['resurrected_at'])
        self.assertEqual(self.names(self.client.get(LIST_URL)), [])
        self.assertEqual(self.names(self.client.get(LIST_URL, {'status': 'RESURRECTED'})), ['Tahu'])

    def test_resurrect_twice_keeps_first_timestamp(self):
        item = make_item(self.user)
        first = self.client.post(action_url('item-resurrect', item.pk)).json()['resurrected_at']
        second = self.client.post(action_url('item-resurrect', item.pk))
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()['resurrected_at'], first)

    def test_revive_returns_item_to_active_list(self):
        item = make_item(self.user, name='Kaldu', expires_in=2, resurrected_at=timezone.now())
        response = self.client.post(action_url('item-revive', item.pk))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], Status.CRITICAL)
        self.assertIsNone(response.json()['resurrected_at'])
        self.assertEqual(self.names(self.client.get(LIST_URL)), ['Kaldu'])

    def test_revive_active_item_is_a_no_op(self):
        item = make_item(self.user)
        response = self.client.post(action_url('item-revive', item.pk))
        self.assertEqual(response.status_code, 200)
        self.assertIs(response.json()['is_resurrected'], False)


class QuantityTest(DeathClockApiTestCase):
    def change(self, item, payload):
        return self.client.post(action_url('item-quantity', item.pk), payload, format='json')

    def test_increment_and_decrement(self):
        item = make_item(self.user, quantity=2)
        self.assertEqual(self.change(item, {'delta': 1}).json()['quantity'], 3)
        self.assertEqual(self.change(item, {'delta': -1}).json()['quantity'], 2)
        self.assertEqual(self.change(item, {'delta': 5}).json()['quantity'], 7)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 7)

    def test_quantity_stays_between_1_and_9999(self):
        item = make_item(self.user, quantity=1)
        self.assertEqual(self.change(item, {'delta': -1}).json()['quantity'], 1)
        self.assertEqual(self.change(item, {'delta': 9999}).json()['quantity'], 9999)

    def test_invalid_delta(self):
        item = make_item(self.user, quantity=2)
        for payload in ({}, {'delta': 0}, {'delta': 'banyak'}, {'delta': 10000}):
            response = self.change(item, payload)
            self.assertEqual(response.status_code, 400, payload)
            self.assertIn('delta', response.json())
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)


class SummaryTest(DeathClockApiTestCase):
    def test_counts_per_status_for_own_items_only(self):
        make_item(self.user, expires_in=0)
        make_item(self.user, expires_in=-3)
        make_item(self.user, expires_in=2)
        make_item(self.user, expires_in=10)
        make_item(self.user, resurrected_at=timezone.now())
        make_item(self.other, expires_in=0)
        response = self.client.get(SUMMARY_URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'counts': {'FLATLINING': 2, 'CRITICAL': 1, 'STABLE': 1, 'RESURRECTED': 1, 'ACTIVE': 4},
            'critical_days': 3,
        })

    def test_empty_inventory(self):
        counts = self.client.get(SUMMARY_URL).json()['counts']
        self.assertEqual(set(counts.values()), {0})


class DemoDataTest(DeathClockApiTestCase):
    def test_seeds_empty_inventory(self):
        response = self.client.post(DEMO_URL)
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body['created'], DEFAULT_COUNT)
        self.assertEqual(sum(body['counts'][key] for key in ('ACTIVE', 'RESURRECTED')), DEFAULT_COUNT)
        self.assertEqual(PantryItem.objects.filter(user=self.user).count(), DEFAULT_COUNT)
        self.assertEqual(PantryItem.objects.filter(user=self.other).count(), 0)

    def test_refuses_when_inventory_not_empty(self):
        make_item(self.user, resurrected_at=timezone.now())
        response = self.client.post(DEMO_URL)
        self.assertEqual(response.status_code, 409)
        self.assertIn('detail', response.json())
        self.assertEqual(PantryItem.objects.filter(user=self.user).count(), 1)


class ThrottleTest(DeathClockApiTestCase):
    def test_writes_limited_to_60_per_minute_per_user(self):
        item = make_item(self.user)
        for _ in range(60):
            self.assertEqual(self.client.post(action_url('item-quantity', item.pk), {'delta': 1}, format='json').status_code, 200)
        response = self.client.patch(detail_url(item.pk), {'quantity': 1}, format='json')
        self.assertEqual(response.status_code, 429)
        self.assertIn('Retry-After', response.headers)
        self.assertIn('detail', response.json())
        item.refresh_from_db()
        self.assertEqual(item.quantity, 61)

        # GET tidak dihitung, dan pengguna lain punya kuota sendiri.
        self.assertEqual(self.client.get(LIST_URL).status_code, 200)
        self.assertEqual(self.client.get(detail_url(item.pk)).status_code, 200)
        other = APIClient()
        other.force_authenticate(self.other)
        self.assertEqual(other.post(LIST_URL, {'name': 'Tempe'}, format='json').status_code, 201)

    def test_demo_data_limited_to_3_per_minute(self):
        statuses = [self.client.post(DEMO_URL).status_code for _ in range(4)]
        self.assertEqual(statuses, [201, 409, 409, 429])


class SessionLoginFlowTest(DeathClockTestCase):
    """Alur yang sama dengan aplikasi Flutter: login lewat /api/auth/login/, lalu request dengan cookie."""

    def setUp(self):
        super().setUp()
        self.user = make_user()
        self.client = APIClient(enforce_csrf_checks=True)
        login = self.client.post(
            reverse('auth_api:login'),
            {'username': 'necro', 'password': 'Kulkas-Bersama-2026'},
            format='json',
        )
        self.assertEqual(login.status_code, 200)
        self.csrf_token = login.json()['csrf_token']

    def test_list_after_api_login(self):
        make_item(self.user, name='Telur')
        response = self.client.get(LIST_URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['name'] for item in response.json()], ['Telur'])

    def test_write_without_csrf_token_is_rejected(self):
        response = self.client.post(LIST_URL, {'name': 'Tempe'}, format='json')
        self.assertEqual(response.status_code, 403)
        self.assertIn('CSRF', response.json()['detail'])
        self.assertFalse(PantryItem.objects.exists())

    def test_write_with_csrf_header_and_origin_like_flutter(self):
        headers = {'HTTP_X_CSRFTOKEN': self.csrf_token, 'HTTP_ORIGIN': 'http://testserver'}
        created = self.client.post(LIST_URL, {'name': 'Tempe'}, format='json', **headers)
        self.assertEqual(created.status_code, 201)
        pk = created.json()['id']
        resurrected = self.client.post(action_url('item-resurrect', pk), **headers)
        self.assertEqual(resurrected.status_code, 200)
        self.assertEqual(self.client.delete(detail_url(pk), **headers).status_code, 204)

    def test_write_from_foreign_origin_is_rejected(self):
        headers = {'HTTP_X_CSRFTOKEN': self.csrf_token, 'HTTP_ORIGIN': 'https://jahat.example'}
        response = self.client.post(LIST_URL, {'name': 'Tempe'}, format='json', **headers)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(PantryItem.objects.exists())
