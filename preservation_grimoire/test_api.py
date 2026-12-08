"""Tes endpoint DRF Preservation Grimoire untuk aplikasi Flutter (/api/grimoire/)."""
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from preservation_grimoire.models import PreservationGuide

LIST_URL = reverse('preservation_grimoire_api:api_guide_list')
PASSWORD = 'Acar-Bawang-2026'


def detail_url(pk):
    return reverse('preservation_grimoire_api:api_guide_detail', args=[pk])


def upvote_url(pk):
    return reverse('preservation_grimoire_api:api_guide_upvote', args=[pk])


def make_guide(author, title='Membekukan Daging Ayam', **extra):
    data = {
        'author': author,
        'title': title,
        'category': 'MEAT',
        'preservation_method': 'Freezing',
        'content': 'Potong, bungkus rapat, lalu bekukan.',
        'smell_indicator': 'Segar vs asam.',
        'texture_indicator': 'Kenyal vs berlendir.',
        'visual_indicator': 'Merah muda vs keabuan.',
    }
    data.update(extra)
    return PreservationGuide.objects.create(**data)


def payload(**extra):
    data = {
        'title': 'Acar Timun Kilat',
        'category': 'VEG',
        'preservation_method': 'Pickling',
        'content': 'Rendam timun dalam larutan cuka, garam, dan gula.',
        'smell_indicator': 'Asam segar vs bau busuk.',
        'texture_indicator': 'Renyah vs lembek.',
        'visual_indicator': 'Larutan jernih vs keruh berjamur.',
    }
    data.update(extra)
    return data


class GrimoireApiTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.author = User.objects.create_user('syarif', password=PASSWORD)
        self.other = User.objects.create_user('tetangga', password=PASSWORD)
        self.client = APIClient()
        self.client.force_authenticate(self.author)
        self.guest = APIClient()

    def titles(self, response):
        self.assertEqual(response.status_code, 200)
        return [guide['title'] for guide in response.json()]


class ReadTest(GrimoireApiTestCase):
    def test_guest_can_list_and_read_detail(self):
        guide = make_guide(self.author)
        self.assertEqual(self.titles(self.guest.get(LIST_URL)), ['Membekukan Daging Ayam'])
        response = self.guest.get(detail_url(guide.pk))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['author'], 'syarif')
        self.assertEqual(data['category_label'], 'Daging & Protein')
        self.assertEqual(data['total_upvotes'], 0)
        self.assertFalse(data['is_upvoted'])

    def test_list_is_newest_first(self):
        make_guide(self.author, title='Lama')
        make_guide(self.author, title='Baru')
        self.assertEqual(self.titles(self.guest.get(LIST_URL)), ['Baru', 'Lama'])

    def test_filter_by_category_is_case_insensitive(self):
        make_guide(self.author, title='Daging')
        make_guide(self.author, title='Sayur', category='VEG')
        self.assertEqual(self.titles(self.guest.get(LIST_URL, {'category': 'veg'})), ['Sayur'])

    def test_filter_by_method(self):
        make_guide(self.author, title='Beku')
        make_guide(self.author, title='Acar', preservation_method='Pickling')
        self.assertEqual(self.titles(self.guest.get(LIST_URL, {'method': 'pick'})), ['Acar'])

    def test_search_matches_title_method_and_content(self):
        make_guide(self.author, title='Kaldu Beku')
        make_guide(self.author, title='Cabai', preservation_method='Dehydration', content='Jemur cabai.')
        make_guide(self.author, title='Roti', category='GRAIN', content='Simpan di wadah kedap udara.')
        self.assertEqual(self.titles(self.guest.get(LIST_URL, {'q': 'kaldu'})), ['Kaldu Beku'])
        self.assertEqual(self.titles(self.guest.get(LIST_URL, {'q': 'dehydra'})), ['Cabai'])
        self.assertEqual(self.titles(self.guest.get(LIST_URL, {'q': 'kedap'})), ['Roti'])
        self.assertEqual(self.titles(self.guest.get(LIST_URL, {'q': 'tidak-ada'})), [])

    def test_is_upvoted_follows_logged_in_user(self):
        guide = make_guide(self.author)
        guide.upvotes.add(self.author)
        mine = self.client.get(LIST_URL).json()[0]
        self.assertTrue(mine['is_upvoted'])
        self.assertEqual(mine['total_upvotes'], 1)
        self.assertFalse(self.guest.get(LIST_URL).json()[0]['is_upvoted'])

    def test_unknown_guide_is_404(self):
        self.assertEqual(self.guest.get(detail_url(999)).status_code, 404)


class CreateTest(GrimoireApiTestCase):
    def test_guest_cannot_create(self):
        response = self.guest.post(LIST_URL, payload(), format='json')
        self.assertEqual(response.status_code, 403)
        self.assertFalse(PreservationGuide.objects.exists())

    def test_create_sets_author_from_session(self):
        response = self.client.post(LIST_URL, payload(author='orang-lain'), format='json')
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['author'], 'syarif')
        self.assertEqual(data['category_label'], 'Sayur & Buah')
        guide = PreservationGuide.objects.get(pk=data['id'])
        self.assertEqual(guide.author, self.author)
        self.assertEqual(guide.title, 'Acar Timun Kilat')

    def test_missing_fields_return_field_errors(self):
        response = self.client.post(LIST_URL, {'title': ''}, format='json')
        self.assertEqual(response.status_code, 400)
        errors = response.json()
        for field in ('title', 'preservation_method', 'content', 'smell_indicator',
                      'texture_indicator', 'visual_indicator'):
            self.assertIn(field, errors)
        self.assertFalse(PreservationGuide.objects.exists())

    def test_invalid_category_is_rejected(self):
        response = self.client.post(LIST_URL, payload(category='SNACK'), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('category', response.json())

    def test_title_longer_than_model_limit_is_rejected(self):
        response = self.client.post(LIST_URL, payload(title='x' * 201), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('title', response.json())

    def test_read_only_counters_are_ignored(self):
        response = self.client.post(LIST_URL, payload(total_upvotes=99, is_upvoted=True), format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['total_upvotes'], 0)
        self.assertFalse(response.json()['is_upvoted'])


class UpdateDeleteTest(GrimoireApiTestCase):
    def setUp(self):
        super().setUp()
        self.guide = make_guide(self.author)

    def test_author_can_patch_one_field(self):
        response = self.client.patch(detail_url(self.guide.pk), {'title': 'Ayam Beku Tahan Lama'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.guide.refresh_from_db()
        self.assertEqual(self.guide.title, 'Ayam Beku Tahan Lama')
        self.assertEqual(self.guide.preservation_method, 'Freezing')

    def test_author_can_put_whole_guide(self):
        response = self.client.put(detail_url(self.guide.pk), payload(), format='json')
        self.assertEqual(response.status_code, 200)
        self.guide.refresh_from_db()
        self.assertEqual(self.guide.category, 'VEG')
        self.assertEqual(self.guide.preservation_method, 'Pickling')

    def test_put_with_missing_fields_is_rejected(self):
        response = self.client.put(detail_url(self.guide.pk), {'title': 'Baru'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.guide.refresh_from_db()
        self.assertEqual(self.guide.title, 'Membekukan Daging Ayam')

    def test_patch_with_invalid_value_is_rejected(self):
        response = self.client.patch(detail_url(self.guide.pk), {'category': 'SNACK'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('category', response.json())

    def test_other_user_cannot_change_or_delete(self):
        self.client.force_authenticate(self.other)
        patch = self.client.patch(detail_url(self.guide.pk), {'title': 'Diambil alih'}, format='json')
        delete = self.client.delete(detail_url(self.guide.pk))
        self.assertEqual(patch.status_code, 403)
        self.assertEqual(delete.status_code, 403)
        self.assertIn('detail', patch.json())
        self.guide.refresh_from_db()
        self.assertEqual(self.guide.title, 'Membekukan Daging Ayam')

    def test_guest_cannot_change_or_delete(self):
        self.assertEqual(self.guest.patch(detail_url(self.guide.pk), {'title': 'x'}, format='json').status_code, 403)
        self.assertEqual(self.guest.delete(detail_url(self.guide.pk)).status_code, 403)
        self.assertTrue(PreservationGuide.objects.filter(pk=self.guide.pk).exists())

    def test_author_can_delete(self):
        response = self.client.delete(detail_url(self.guide.pk))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(PreservationGuide.objects.filter(pk=self.guide.pk).exists())
        self.assertEqual(self.client.get(detail_url(self.guide.pk)).status_code, 404)


class UpvoteTest(GrimoireApiTestCase):
    def setUp(self):
        super().setUp()
        self.guide = make_guide(self.author)

    def test_guest_cannot_upvote(self):
        self.assertEqual(self.guest.post(upvote_url(self.guide.pk)).status_code, 403)
        self.assertEqual(self.guide.upvotes.count(), 0)

    def test_upvote_toggles_on_and_off(self):
        self.client.force_authenticate(self.other)
        first = self.client.post(upvote_url(self.guide.pk))
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json(), {'id': self.guide.pk, 'is_upvoted': True, 'total_upvotes': 1})
        self.assertTrue(self.client.get(detail_url(self.guide.pk)).json()['is_upvoted'])

        second = self.client.post(upvote_url(self.guide.pk))
        self.assertEqual(second.json(), {'id': self.guide.pk, 'is_upvoted': False, 'total_upvotes': 0})

    def test_upvotes_from_different_users_add_up(self):
        self.client.post(upvote_url(self.guide.pk))
        self.client.force_authenticate(self.other)
        response = self.client.post(upvote_url(self.guide.pk))
        self.assertEqual(response.json()['total_upvotes'], 2)

    def test_upvote_only_accepts_post(self):
        self.assertEqual(self.client.get(upvote_url(self.guide.pk)).status_code, 405)

    def test_upvote_unknown_guide_is_404(self):
        self.assertEqual(self.client.post(upvote_url(999)).status_code, 404)


class SessionLoginFlowTest(TestCase):
    """Alur yang sama dengan aplikasi Flutter: login lewat /api/auth/login/, lalu tulis dengan CSRF + Origin."""

    def setUp(self):
        cache.clear()
        User.objects.create_user('syarif', password=PASSWORD)
        self.client = APIClient(enforce_csrf_checks=True)
        login = self.client.post(
            reverse('auth_api:login'), {'username': 'syarif', 'password': PASSWORD}, format='json',
        )
        self.assertEqual(login.status_code, 200)
        self.csrf_token = login.json()['csrf_token']

    def test_write_without_csrf_token_is_rejected(self):
        response = self.client.post(LIST_URL, payload(), format='json')
        self.assertEqual(response.status_code, 403)
        self.assertIn('CSRF', response.json()['detail'])
        self.assertFalse(PreservationGuide.objects.exists())

    def test_write_with_csrf_header_and_origin_like_flutter(self):
        headers = {'HTTP_X_CSRFTOKEN': self.csrf_token, 'HTTP_ORIGIN': 'http://testserver'}
        created = self.client.post(LIST_URL, payload(), format='json', **headers)
        self.assertEqual(created.status_code, 201)
        pk = created.json()['id']
        self.assertEqual(self.client.post(upvote_url(pk), **headers).status_code, 200)
        self.assertEqual(self.client.delete(detail_url(pk), **headers).status_code, 204)

    def test_write_from_foreign_origin_is_rejected(self):
        headers = {'HTTP_X_CSRFTOKEN': self.csrf_token, 'HTTP_ORIGIN': 'https://jahat.example'}
        response = self.client.post(LIST_URL, payload(), format='json', **headers)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(PreservationGuide.objects.exists())
