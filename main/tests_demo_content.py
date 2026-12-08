"""Tes konten publik contoh (main/demo_content.py), perintah seed_public_content, dan migrasinya."""
from importlib import import_module
from io import StringIO

from django.apps import apps
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from dead_drop.forms import FoodListingForm
from dead_drop.models import FoodListing
from main.demo_content import DEMO_USERS, GUIDES, LISTINGS, RECIPES, seed_public_content
from preservation_grimoire.forms import PreservationGuideForm
from preservation_grimoire.models import PreservationGuide
from recipe_alchemist.forms import RecipeForm
from recipe_alchemist.models import Recipe

migration = import_module('main.migrations.0001_seed_public_content')


class SeedPublicContentTest(TestCase):
    def test_test_database_starts_empty(self):
        # Migrasi dilewati karena PRODUCTION=False, jadi tes lain tidak terganggu data contoh.
        self.assertFalse(User.objects.filter(username__in=DEMO_USERS).exists())
        self.assertFalse(PreservationGuide.objects.exists())

    def test_seed_creates_everything_once(self):
        created = seed_public_content()
        self.assertEqual(created, {'guides': len(GUIDES), 'recipes': len(RECIPES), 'listings': len(LISTINGS)})
        self.assertEqual(seed_public_content(), {'guides': 0, 'recipes': 0, 'listings': 0})
        self.assertEqual(PreservationGuide.objects.count(), len(GUIDES))
        self.assertEqual(Recipe.objects.count(), len(RECIPES))
        self.assertEqual(FoodListing.objects.count(), len(LISTINGS))
        self.assertEqual(User.objects.filter(username__in=DEMO_USERS).count(), len(DEMO_USERS))

    def test_demo_accounts_cannot_log_in(self):
        seed_public_content()
        for user in User.objects.filter(username__in=DEMO_USERS):
            self.assertFalse(user.has_usable_password())
            self.assertFalse(user.is_staff)

    def test_content_is_public_and_listings_are_upcoming(self):
        now = timezone.now()
        seed_public_content(now=now)
        self.assertFalse(Recipe.objects.filter(is_public=False).exists())
        self.assertFalse(FoodListing.objects.exclude(status='available').exists())
        self.assertFalse(FoodListing.objects.filter(pickup_time__lte=now).exists())
        self.assertTrue(PreservationGuide.objects.filter(upvotes__isnull=False).exists())

    def test_existing_content_is_not_overwritten(self):
        owner = User.objects.create_user('demo_kost_kukusan', password='Rahasia-2026')
        Recipe.objects.create(user=owner, title='Nasi Goreng Sisa Kulkas', ingredients='nasi', is_public=False)
        seed_public_content()
        owner.refresh_from_db()
        self.assertTrue(owner.check_password('Rahasia-2026'))
        recipe = Recipe.objects.get(user=owner, title='Nasi Goreng Sisa Kulkas')
        self.assertFalse(recipe.is_public)

    def test_seeded_content_passes_the_web_forms(self):
        """Isi contoh harus lolos validasi form yang sama dengan input pengguna."""
        seed_public_content()
        for guide in PreservationGuide.objects.all():
            form = PreservationGuideForm(data={f: getattr(guide, f) for f in PreservationGuideForm.Meta.fields})
            self.assertTrue(form.is_valid(), (guide.title, form.errors))
        for recipe in Recipe.objects.all():
            data = {f: getattr(recipe, f) for f in RecipeForm.Meta.fields}
            form = RecipeForm(data={k: v for k, v in data.items() if v is not None})
            self.assertTrue(form.is_valid(), (recipe.title, form.errors))
        for listing in FoodListing.objects.all():
            data = {f: getattr(listing, f) for f in FoodListingForm.Meta.fields}
            data['pickup_time'] = timezone.localtime(listing.pickup_time).strftime('%Y-%m-%dT%H:%M')
            form = FoodListingForm(data=data)
            self.assertTrue(form.is_valid(), (listing.food_name, form.errors))

    def test_command_reports_counts(self):
        out = StringIO()
        call_command('seed_public_content', stdout=out)
        self.assertIn(f'{len(GUIDES)} panduan', out.getvalue())
        call_command('seed_public_content', stdout=out)
        self.assertIn('Ditambahkan 0 panduan', out.getvalue())

    def test_migration_only_seeds_in_production(self):
        with override_settings(PRODUCTION=False):
            migration.seed(apps, None)
        self.assertFalse(PreservationGuide.objects.exists())
        with override_settings(PRODUCTION=True):
            migration.seed(apps, None)
        self.assertEqual(PreservationGuide.objects.count(), len(GUIDES))


class SeededContentInApiTest(TestCase):
    """Konten contoh langsung terlihat oleh tamu dan bisa dipakai akun asli di aplikasi."""

    def setUp(self):
        cache.clear()
        seed_public_content()
        self.guest = APIClient()
        self.client = APIClient()
        self.client.force_authenticate(User.objects.create_user('necro', password='Kulkas-Bersama-2026'))

    def test_guest_sees_public_content(self):
        guides = self.guest.get(reverse('preservation_grimoire_api:api_guide_list'))
        listings = self.guest.get('/api/dead-drop/listings/')
        recipes = self.guest.get('/api/recipes/', {'scope': 'community'})
        self.assertEqual(len(guides.json()), len(GUIDES))
        self.assertEqual(len(listings.json()), len(LISTINGS))
        self.assertEqual(len(recipes.json()), len(RECIPES))

    def test_real_account_can_upvote_and_reserve_demo_content(self):
        guide = PreservationGuide.objects.first()
        upvote = self.client.post(reverse('preservation_grimoire_api:api_guide_upvote', args=[guide.pk]))
        self.assertEqual(upvote.status_code, 200)
        self.assertTrue(upvote.json()['is_upvoted'])

        listing = FoodListing.objects.first()
        reserve = self.client.post(f'/api/dead-drop/listings/{listing.pk}/reserve/')
        self.assertEqual(reserve.status_code, 200)
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'reserved')
