from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from django.core.cache import cache
from requests.exceptions import Timeout
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse
from urllib.parse import parse_qs, urlsplit
from rest_framework.test import APITestCase

from .models import FoodListing, ListingStatus
from .forms import FoodListingForm

class FoodListingModelTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="owner", password="test_password")

        self.listing = FoodListing.objects.create(
            owner = self.owner,
            food_name = "Kangkung",
            description="Kangkung tersimpan dengan baik",
            pickup_location="Depok",
            pickup_time=timezone.now() + timedelta(days=1),
            pickup_notes="Temui saya di gerbang",
            latitude=Decimal("-6.200000"),
            longitude=Decimal("106.816666"),
        )

    def test_new_listing_defaults_to_available(self):
        listing = FoodListing.objects.get(pk=self.listing.pk)

        self.assertEqual(listing.status, ListingStatus.AVAILABLE)
        self.assertIsNone(listing.reserved_by)

    def test_string_representation_is_food_name(self):
        self.assertEqual(str(self.listing), "Kangkung")

class FoodListingFormTests(TestCase):
    def valid_form_data(self):
        data = {
            "food_name": "Kangkung",
            "description": "Kangkung tersimpan dengan baik",
            "pickup_location": "Depok",
            "pickup_time": (timezone.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M"),
            "pickup_notes": "Temui saya di gerbang",
            "latitude": "-6.200000",
            "longitude": "106.816666",
        }

        return data

    def test_accepts_valid_listing(self):
        form = FoodListingForm(data=self.valid_form_data())

        self.assertTrue(form.is_valid(), form.errors)

    def test_rejects_latitude_above_maximum(self):
        data = self.valid_form_data()
        data["latitude"] = "91"
        form = FoodListingForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn("latitude", form.errors)

    def test_rejects_past_pickup_time(self):
        data = self.valid_form_data()
        data["pickup_time"] = (timezone.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
        form = FoodListingForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn("pickup_time", form.errors)

    def test_does_not_expose_server_managed_fields(self):
        form = FoodListingForm()
        self.assertNotIn("owner", form.fields)
        self.assertNotIn("reserved_by", form.fields)
        self.assertNotIn("status", form.fields)

    def test_pickup_time_uses_datetime_local_widget(self):
        form = FoodListingForm()

        self.assertEqual(
            form.fields["pickup_time"].widget.input_type,
            "datetime-local",
        )

class FoodListingBoardTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="owner", password="test_password")
        self.reserved_by = user_model.objects.create_user(username="reservationMaker", password="test_password")
        self.other_user = user_model.objects.create_user(username="otherUser", password="test_password")

        self.listing_available = FoodListing.objects.create(**self.valid_listing_data())

        reserved_data = self.valid_listing_data()
        reserved_data["reserved_by"] = self.reserved_by
        reserved_data["status"] = ListingStatus.RESERVED
        self.listing_reserved = FoodListing.objects.create(**reserved_data)

        claimed_data = self.valid_listing_data()
        claimed_data["reserved_by"] = self.reserved_by
        claimed_data["status"] = ListingStatus.CLAIMED
        claimed_data["claimed_at"] = timezone.now()
        self.listing_claimed = FoodListing.objects.create(**claimed_data)

    def valid_listing_data(self):
        data = {
            "owner": self.owner,
            "food_name": "Kangkung",
            "description": "Kangkung tersimpan dengan baik",
            "pickup_location": "Depok",
            "pickup_time": timezone.now() + timedelta(days=1),
            "pickup_notes": "Temui saya di gerbang",
            "latitude": Decimal("-6.200000"),
            "longitude": Decimal("106.816666"),
        }

        return data

    def test_anonymous_user_sees_available_listings_only(self):
        response = self.client.get(reverse("dead_drop:listing_board"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_status"], ListingStatus.AVAILABLE)
        self.assertEqual(list(response.context["active_listings"]), [self.listing_available])
        self.assertEqual([tab["count"] for tab in response.context["board_tabs"]], [1, 0, 0])
        self.assertContains(response, 'aria-current="page"')

        available_ids = {listing.pk for listing in response.context["available_listings"]}
        self.assertIn(self.listing_available.pk, available_ids)
        self.assertEqual(list(response.context["reserved_listings"]), [])
        self.assertEqual(list(response.context["claimed_listings"]), [])

    def test_owner_can_see_reserved_and_claimed_listings(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:listing_board"))
        self.assertEqual(response.status_code, 200)

        reserved_ids = {
            listing.pk
            for listing in response.context["reserved_listings"]
        }
        claimed_ids = {
            listing.pk
            for listing in response.context["claimed_listings"]
        }

        self.assertIn(self.listing_reserved.pk, reserved_ids)
        self.assertIn(self.listing_claimed.pk, claimed_ids)
        self.assertEqual([tab["count"] for tab in response.context["board_tabs"]], [1, 1, 1])

    def test_reservation_maker_can_see_reserved_and_claimed_listings(self):
        self.client.force_login(self.reserved_by)
        response = self.client.get(reverse("dead_drop:listing_board"))
        self.assertEqual(response.status_code, 200)

        reserved_ids = {
            listing.pk
            for listing in response.context["reserved_listings"]
        }
        claimed_ids = {
            listing.pk
            for listing in response.context["claimed_listings"]
        }

        self.assertIn(self.listing_reserved.pk, reserved_ids)
        self.assertIn(self.listing_claimed.pk, claimed_ids)

    def test_other_user_cannot_see_others_reserved_and_claimed_listings(self):
        self.client.force_login(self.other_user)
        response = self.client.get(reverse("dead_drop:listing_board"))
        self.assertEqual(response.status_code, 200)

        available_ids = [
            listing.pk
            for listing in response.context["available_listings"]
        ]
        reserved_ids = {
            listing.pk
            for listing in response.context["reserved_listings"]
        }
        claimed_ids = {
            listing.pk
            for listing in response.context["claimed_listings"]
        }

        self.assertIn(self.listing_available.pk, available_ids)
        self.assertNotIn(self.listing_reserved.pk, available_ids)
        self.assertNotIn(self.listing_claimed.pk, available_ids)
        self.assertNotIn(self.listing_reserved.pk, reserved_ids)
        self.assertNotIn(self.listing_claimed.pk, claimed_ids)

    def test_anonymous_map_markers_include_only_available_listings(self):
        response = self.client.get(reverse("dead_drop:listing_board"))
        self.assertEqual(response.status_code, 200)

        marker_ids = {marker["listing_id"] for marker in response.context["map_markers"]}
        self.assertEqual(marker_ids, {self.listing_available.pk})

    def test_owner_available_map_markers_include_available_listings_only(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:listing_board"))
        self.assertEqual(response.status_code, 200)

        marker_ids = {marker["listing_id"] for marker in response.context["map_markers"]}
        self.assertEqual(marker_ids, {self.listing_available.pk})
        self.assertNotIn(self.listing_reserved.pk, marker_ids)
        self.assertNotIn(self.listing_claimed.pk, marker_ids)

    def test_reserved_page_shows_only_reserved_listings_and_map(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:reserved_board"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_status"], ListingStatus.RESERVED)
        self.assertEqual(list(response.context["active_listings"]), [self.listing_reserved])
        self.assertContains(response, f'id="listing-card-{self.listing_reserved.pk}"')
        self.assertNotContains(response, f'id="listing-card-{self.listing_available.pk}"')
        marker_ids = {marker["listing_id"] for marker in response.context["map_markers"]}
        self.assertEqual(marker_ids, {self.listing_reserved.pk})

    def test_claimed_history_shows_only_claimed_listings_without_map(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:claimed_history"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_status"], ListingStatus.CLAIMED)
        self.assertEqual(list(response.context["active_listings"]), [self.listing_claimed])
        self.assertContains(response, f'id="listing-card-{self.listing_claimed.pk}"')
        self.assertNotContains(response, f'id="listing-card-{self.listing_available.pk}"')
        self.assertNotContains(response, 'id="dead-drop-map"')
        self.assertNotContains(response, "leaflet.js")
        self.assertEqual(response.context["map_markers"], [])

    def test_other_user_private_pages_show_no_other_users_cards(self):
        self.client.force_login(self.other_user)

        reserved_response = self.client.get(reverse("dead_drop:reserved_board"))
        history_response = self.client.get(reverse("dead_drop:claimed_history"))

        self.assertEqual(reserved_response.status_code, 200)
        self.assertEqual(history_response.status_code, 200)
        self.assertEqual(list(reserved_response.context["active_listings"]), [])
        self.assertEqual(list(history_response.context["active_listings"]), [])
        self.assertNotContains(
            reserved_response,
            f'id="listing-card-{self.listing_reserved.pk}"',
        )
        self.assertNotContains(
            history_response,
            f'id="listing-card-{self.listing_claimed.pk}"',
        )

    def test_board_renders_map_container_and_marker_data(self):
        response = self.client.get(reverse("dead_drop:listing_board"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="dead-drop-map"')
        self.assertContains(response, 'id="dead-drop-map-markers"')

    def test_board_loads_map_stylesheet_and_script(self):
        response = self.client.get(reverse("dead_drop:listing_board"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "leaflet.css")
        self.assertContains(response, "dead_drop/dead_drop.css")
        self.assertContains(response, "leaflet.js")
        self.assertContains(response, "dead_drop/dead_drop_map.js")

    def test_other_user_sees_htmx_reserve_button_for_available_listing(self):
        self.client.force_login(self.other_user)
        response = self.client.get(reverse("dead_drop:listing_board"))

        reserve_url = reverse(
            "dead_drop:reserve_listing",
            kwargs={"listing_id": self.listing_available.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'hx-post="{reserve_url}"')
        self.assertContains(response, 'hx-target="#dead-drop-board"')
        self.assertContains(response, "htmx.org")

    def test_owner_sees_htmx_claim_button_for_reserved_listing(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:reserved_board"))

        claim_url = reverse(
            "dead_drop:claim_listing",
            kwargs={"listing_id": self.listing_reserved.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'hx-post="{claim_url}"')
        self.assertContains(response, 'hx-target="#dead-drop-board"')

    def test_reserver_does_not_see_htmx_claim_button_for_reserved_listing(self):
        self.client.force_login(self.reserved_by)
        response = self.client.get(reverse("dead_drop:reserved_board"))

        claim_url = reverse(
            "dead_drop:claim_listing",
            kwargs={"listing_id": self.listing_reserved.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, f'hx-post="{claim_url}"')

    def test_reserver_sees_htmx_cancel_button_for_reserved_listing(self):
        self.client.force_login(self.reserved_by)
        response = self.client.get(reverse("dead_drop:reserved_board"))

        cancel_url = reverse(
            "dead_drop:cancel_reserve_listing",
            kwargs={"listing_id": self.listing_reserved.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'hx-post="{cancel_url}"')
        self.assertContains(response, 'hx-target="#dead-drop-board"')
        self.assertContains(response, "pn-btn pn-btn--danger pn-btn--sm")

    def test_owner_sees_htmx_cancel_button_for_reserved_listing(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:reserved_board"))

        cancel_url = reverse(
            "dead_drop:cancel_reserve_listing",
            kwargs={"listing_id": self.listing_reserved.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'hx-post="{cancel_url}"')
        self.assertContains(response, 'hx-target="#dead-drop-board"')

    def test_owner_sees_htmx_delete_form_for_available_listing(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:listing_board"))

        delete_url = reverse(
            "dead_drop:delete_listing",
            kwargs={"listing_id": self.listing_available.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'hx-post="{delete_url}"')
        self.assertContains(
            response,
            f'id="listing-card-{self.listing_available.pk}"',
        )

    def test_other_user_does_not_see_htmx_delete_form(self):
        self.client.force_login(self.other_user)
        response = self.client.get(reverse("dead_drop:listing_board"))

        delete_url = reverse(
            "dead_drop:delete_listing",
            kwargs={"listing_id": self.listing_available.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, f'hx-post="{delete_url}"')

    def test_authenticated_user_sees_create_listing_link(self):
        self.client.force_login(self.other_user)
        response = self.client.get(reverse("dead_drop:listing_board"))

        create_url = reverse("dead_drop:create_listing")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{create_url}"')

    def test_owner_sees_edit_link_for_available_listing(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:listing_board"))

        edit_url = reverse(
            "dead_drop:edit_listing",
            kwargs={"listing_id": self.listing_available.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{edit_url}"')

    def test_owner_sees_edit_link_for_reserved_listing(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:reserved_board"))

        edit_url = reverse(
            "dead_drop:edit_listing",
            kwargs={"listing_id": self.listing_reserved.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{edit_url}"')

class FoodListingCreateTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username="user", password="test_password")
        self.create_url = reverse("dead_drop:create_listing")
        self.form_data = {
            "food_name": "Kangkung",
            "description": "Kangkung masih segar",
            "pickup_location": "Depok",
            "pickup_time": (timezone.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M"),
            "pickup_notes": "Temui saya di gerbang",
            "latitude": "-6.200000",
            "longitude": "106.816666",
        }

    def test_anonymous_user_redirected_to_login_page(self):
        response = self.client.get(self.create_url)
        expected_url = reverse("main:login")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlsplit(response.url).path, expected_url)
        self.assertEqual(parse_qs(urlsplit(response.url).query).get("next"), [self.create_url])

    def test_logged_in_user_can_open_form(self):
        self.client.force_login(self.user)

        response = self.client.get(self.create_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dead_drop/food_listing_form.html")
        self.assertContains(response, ">Batal</a>")
        self.assertNotContains(response, "Kembali ke Dead Drop")

    def test_valid_post_can_create_listing_with_available_status(self):
        self.client.force_login(self.user)
        response = self.client.post(self.create_url, data=self.form_data)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))
        self.assertEqual(FoodListing.objects.count(), 1)

        listing = FoodListing.objects.get()
        self.assertEqual(listing.owner, self.user)
        self.assertEqual(listing.status, ListingStatus.AVAILABLE)
        self.assertIsNone(listing.reserved_by)

    def test_invalid_post_cannot_create_listing(self):
        self.client.force_login(self.user)
        invalid_data = self.form_data.copy()
        invalid_data["food_name"] = ""

        response = self.client.post(self.create_url, data=invalid_data)

        self.assertEqual(response.status_code, 200)
        self.assertIn("food_name", response.context["form"].errors)
        self.assertEqual(FoodListing.objects.count(), 0)

    def test_form_loads_htmx(self):
        self.client.force_login(self.user)
        response = self.client.get(self.create_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'hx-post="{self.create_url}"')

    def test_htmx_valid_post_creates_listing(self):
        self.client.force_login(self.user)

        response = self.client.post(
            self.create_url,
            data=self.form_data,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_form_result.html",
        )
        self.assertContains(response, "Kangkung berhasil dibagikan")

        listing = FoodListing.objects.get()
        self.assertEqual(listing.owner, self.user)
        self.assertEqual(listing.status, ListingStatus.AVAILABLE)

    def test_htmx_invalid_post_returns_form_errors_without_creating_listing(self):
        self.client.force_login(self.user)
        invalid_data = self.form_data.copy()
        invalid_data["food_name"] = ""

        response = self.client.post(
            self.create_url,
            data=invalid_data,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_form_fragment.html",
        )
        self.assertIn("food_name", response.context["form"].errors)
        self.assertEqual(FoodListing.objects.count(), 0)

class FoodListingReserveTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="owner", password="test_password")
        self.reserver = user_model.objects.create_user(username="reserver", password="test_password")
        self.other_user = user_model.objects.create_user(username="otherUser", password="test_password")

        self.listing = FoodListing.objects.create(
            owner=self.owner,
            food_name="Kangkung",
            description="Masih segar",
            pickup_location="Depok",
            pickup_time=timezone.now() + timedelta(days=1),
            pickup_notes="Temui saya di gerbang",
            latitude=Decimal("-6.200000"),
            longitude=Decimal("106.816666"),
        )

        self.reserve_url = reverse("dead_drop:reserve_listing", kwargs={"listing_id": self.listing.pk})

    def test_anonymous_user_redirected_to_login_page(self):
        response = self.client.get(self.reserve_url)
        expected_url = reverse("main:login")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlsplit(response.url).path, expected_url)
        self.assertEqual(parse_qs(urlsplit(response.url).query).get("next"), [self.reserve_url])

    def test_get_request_is_not_allowed(self):
        self.client.force_login(self.reserver)

        response = self.client.get(self.reserve_url)

        self.assertEqual(response.status_code, 405)

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.listing.reserved_by)

    def test_authenticated_user_can_reserve_available_listing(self):
        self.client.force_login(self.reserver)
        response = self.client.post(self.reserve_url)

        self.assertRedirects(response, reverse("dead_drop:reserved_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.RESERVED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

    def test_owner_cannot_reserve_own_listing(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.reserve_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.listing.reserved_by)

    def test_user_cannot_reserve_reserved_listing(self):
        self.listing.status = ListingStatus.RESERVED
        self.listing.reserved_by = self.reserver
        self.listing.save()

        self.client.force_login(self.other_user)
        response = self.client.post(self.reserve_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.RESERVED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

    def test_user_cannot_reserve_claimed_listing(self):
        self.listing.status = ListingStatus.CLAIMED
        self.listing.reserved_by = self.reserver
        self.listing.claimed_at = timezone.now()
        self.listing.save()

        self.client.force_login(self.other_user)
        response = self.client.post(self.reserve_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.CLAIMED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

    def test_reservation_uses_logged_in_user_not_posted_reserver(self):
        self.client.force_login(self.reserver)

        response = self.client.post(self.reserve_url, data={"reserved_by": self.other_user.pk})

        self.assertRedirects(response, reverse("dead_drop:reserved_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.RESERVED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

    def test_nonexistent_listing_returns_not_found(self):
        self.client.force_login(self.reserver)
        missing_url = reverse("dead_drop:reserve_listing", kwargs={"listing_id": self.listing.pk + 1})

        response = self.client.post(missing_url)

        self.assertEqual(response.status_code, 404)

    def test_htmx_user_can_reserve_available_listing(self):
        self.client.force_login(self.reserver)

        response = self.client.post(
            self.reserve_url,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_board_content.html",
        )
        self.assertContains(response, "Kangkung")
        self.assertContains(response, "Reservasi untuk Kangkung berhasil dibuat.")
        self.assertEqual(response.context["active_status"], ListingStatus.RESERVED)
        self.assertEqual(list(response.context["available_listings"]), [])
        self.assertEqual(list(response.context["reserved_listings"]), [self.listing])

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.RESERVED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

    def test_htmx_reservation_conflict_does_not_change_existing_reservation(self):
        self.listing.status = ListingStatus.RESERVED
        self.listing.reserved_by = self.reserver
        self.listing.save()

        self.client.force_login(self.other_user)
        response = self.client.post(
            self.reserve_url,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Makanan ini tidak dapat direservasi.")

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.RESERVED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

class FoodListingCancelReservationTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="owner", password="test_password")
        self.reserver = user_model.objects.create_user(username="reserver", password="test_password")
        self.other_user = user_model.objects.create_user(username="otherUser", password="test_password")

        self.listing = FoodListing.objects.create(
            owner=self.owner,
            food_name="Kangkung",
            description="Masih segar",
            pickup_location="Depok",
            pickup_time=timezone.now() + timedelta(days=1),
            pickup_notes="Temui saya di gerbang",
            latitude=Decimal("-6.200000"),
            longitude=Decimal("106.816666"),
            status= ListingStatus.RESERVED,
            reserved_by= self.reserver,
        )

        self.cancel_reserve_url = reverse("dead_drop:cancel_reserve_listing", kwargs={"listing_id": self.listing.pk})

    def test_anonymous_user_redirected_to_login_page(self):
        response = self.client.get(self.cancel_reserve_url)
        expected_url = reverse("main:login")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlsplit(response.url).path, expected_url)
        self.assertEqual(parse_qs(urlsplit(response.url).query).get("next"), [self.cancel_reserve_url])

    def test_get_request_is_not_allowed(self):
        self.client.force_login(self.reserver)

        response = self.client.get(self.cancel_reserve_url)

        self.assertEqual(response.status_code, 405)

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.RESERVED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

    def test_reserver_can_cancel_own_reservation(self):
        self.client.force_login(self.reserver)
        response = self.client.post(self.cancel_reserve_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.listing.reserved_by)

    def test_owner_can_cancel_reservation(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.cancel_reserve_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.listing.reserved_by)

    def test_other_user_cannot_cancel_reservation(self):
        self.client.force_login(self.other_user)
        response = self.client.post(self.cancel_reserve_url)

        self.assertRedirects(response, reverse("dead_drop:reserved_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.RESERVED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

    def test_owner_cannot_cancel_claimed_reservation(self):
        self.listing.status = ListingStatus.CLAIMED
        self.listing.claimed_at = timezone.now()
        self.listing.save()

        self.client.force_login(self.owner)
        response = self.client.post(self.cancel_reserve_url)

        self.assertRedirects(response, reverse("dead_drop:reserved_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.CLAIMED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

    def test_reserver_cannot_cancel_claimed_reservation(self):
        self.listing.status = ListingStatus.CLAIMED
        self.listing.claimed_at = timezone.now()
        self.listing.save()

        self.client.force_login(self.reserver)
        response = self.client.post(self.cancel_reserve_url)

        self.assertRedirects(response, reverse("dead_drop:reserved_board"))

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.CLAIMED)
        self.assertEqual(self.listing.reserved_by, self.reserver)

    def test_nonexistent_listing_returns_not_found(self):
        self.client.force_login(self.reserver)
        missing_url = reverse("dead_drop:cancel_reserve_listing", kwargs={"listing_id": self.listing.pk + 1})

        response = self.client.post(missing_url)

        self.assertEqual(response.status_code, 404)

    def test_htmx_reserver_can_cancel_own_reservation(self):
        self.client.force_login(self.reserver)

        response = self.client.post(
            self.cancel_reserve_url,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_board_content.html",
        )
        self.assertContains(
            response,
            "Reservasi untuk Kangkung berhasil dibatalkan.",
        )
        self.assertEqual(response.context["active_status"], ListingStatus.AVAILABLE)
        self.assertEqual(list(response.context["available_listings"]), [self.listing])
        self.assertEqual(list(response.context["reserved_listings"]), [])

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.listing.reserved_by)

class FoodListingClaimTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="owner", password="test_password")
        self.reserver = user_model.objects.create_user(username="reservationMaker", password="test_password")
        self.other_user = user_model.objects.create_user(username="otherUser", password="test_password")

        self.listing_available = FoodListing.objects.create(**self.valid_listing_data())

        reserved_data = self.valid_listing_data()
        reserved_data["reserved_by"] = self.reserver
        reserved_data["status"] = ListingStatus.RESERVED
        self.listing_reserved = FoodListing.objects.create(**reserved_data)

        claimed_data = self.valid_listing_data()
        claimed_data["reserved_by"] = self.reserver
        claimed_data["status"] = ListingStatus.CLAIMED
        claimed_data["claimed_at"] = timezone.now()
        self.listing_claimed = FoodListing.objects.create(**claimed_data)

        self.claim_url = reverse("dead_drop:claim_listing", kwargs={"listing_id": self.listing_reserved.pk})

    def valid_listing_data(self):
        data = {
            "owner": self.owner,
            "food_name": "Kangkung",
            "description": "Kangkung tersimpan dengan baik",
            "pickup_location": "Depok",
            "pickup_time": timezone.now() + timedelta(days=1),
            "pickup_notes": "Temui saya di gerbang",
            "latitude": Decimal("-6.200000"),
            "longitude": Decimal("106.816666"),
        }

        return data

    def test_anonymous_user_redirected_to_login_page(self):
        response = self.client.get(self.claim_url)
        expected_url = reverse("main:login")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlsplit(response.url).path, expected_url)
        self.assertEqual(parse_qs(urlsplit(response.url).query).get("next"), [self.claim_url])

    def test_get_request_is_not_allowed(self):
        self.client.force_login(self.reserver)

        response = self.client.get(self.claim_url)

        self.assertEqual(response.status_code, 405)

        self.listing_reserved.refresh_from_db()
        self.assertEqual(self.listing_reserved.status, ListingStatus.RESERVED)
        self.assertEqual(self.listing_reserved.reserved_by, self.reserver)

    def test_owner_can_mark_reserved_listing_as_claimed(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.claim_url)

        self.assertRedirects(response, reverse("dead_drop:claimed_history"))

        self.listing_reserved.refresh_from_db()
        self.assertEqual(self.listing_reserved.status, ListingStatus.CLAIMED)

    def test_htmx_owner_can_claim_reserved_listing(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            self.claim_url,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_board_content.html",
        )
        self.assertContains(
            response,
            "Kangkung berhasil ditandai sebagai sudah diklaim.",
        )
        self.assertEqual(response.context["active_status"], ListingStatus.CLAIMED)
        self.assertEqual(list(response.context["reserved_listings"]), [])
        self.assertIn(self.listing_reserved, response.context["claimed_listings"])
        marker_ids = {marker["listing_id"] for marker in response.context["map_markers"]}
        self.assertNotIn(self.listing_reserved.pk, marker_ids)
        self.assertContains(response, "Riwayat klaim")

        self.listing_reserved.refresh_from_db()
        self.assertEqual(self.listing_reserved.status, ListingStatus.CLAIMED)
        self.assertIsNotNone(self.listing_reserved.claimed_at)

    def test_claimed_listing_gets_claimed_at_timestamp(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.claim_url)

        self.assertRedirects(response, reverse("dead_drop:claimed_history"))

        self.listing_reserved.refresh_from_db()
        self.assertIsNotNone(self.listing_reserved.claimed_at)

    def test_reserver_cannot_mark_listing_as_claimed(self):
        self.client.force_login(self.reserver)
        response = self.client.post(self.claim_url)

        self.assertRedirects(response, reverse("dead_drop:reserved_board"))

        self.listing_reserved.refresh_from_db()
        self.assertEqual(self.listing_reserved.status, ListingStatus.RESERVED)
        self.assertIsNone(self.listing_reserved.claimed_at)

    def test_other_user_cannot_mark_listing_as_claimed(self):
        self.client.force_login(self.other_user)
        response = self.client.post(self.claim_url)

        self.assertRedirects(response, reverse("dead_drop:reserved_board"))

        self.listing_reserved.refresh_from_db()
        self.assertEqual(self.listing_reserved.status, ListingStatus.RESERVED)
        self.assertIsNone(self.listing_reserved.claimed_at)

    def test_owner_cannot_claim_available_listing(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("dead_drop:claim_listing", kwargs={"listing_id": self.listing_available.pk}))

        self.assertRedirects(response, reverse("dead_drop:reserved_board"))

        self.listing_available.refresh_from_db()
        self.assertEqual(self.listing_available.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.listing_available.claimed_at)

    def test_owner_cannot_claim_claimed_listing(self):
        original_claimed_at = self.listing_claimed.claimed_at
        self.client.force_login(self.owner)
        response = self.client.post(reverse("dead_drop:claim_listing", kwargs={"listing_id": self.listing_claimed.pk}))

        self.assertRedirects(response, reverse("dead_drop:reserved_board"))

        self.listing_claimed.refresh_from_db()
        self.assertEqual(self.listing_claimed.status, ListingStatus.CLAIMED)
        self.assertEqual(self.listing_claimed.claimed_at, original_claimed_at)

    def test_nonexistent_listing_returns_not_found(self):
        self.client.force_login(self.reserver)
        missing_url = reverse("dead_drop:claim_listing", kwargs={"listing_id": self.listing_claimed.pk + 1})

        response = self.client.post(missing_url)

        self.assertEqual(response.status_code, 404)

class FoodListingEditTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="owner", password="test_password")
        self.reserver = user_model.objects.create_user(username="reservationMaker", password="test_password")
        self.other_user = user_model.objects.create_user(username="otherUser", password="test_password")

        self.listing_available = FoodListing.objects.create(**self.valid_listing_data())

        claimed_data = self.valid_listing_data()
        claimed_data["reserved_by"] = self.reserver
        claimed_data["status"] = ListingStatus.CLAIMED
        claimed_data["claimed_at"] = timezone.now()
        self.listing_claimed = FoodListing.objects.create(**claimed_data)

        self.edit_url = reverse("dead_drop:edit_listing", kwargs={"listing_id": self.listing_available.pk})

    def valid_listing_data(self):
        data = {
            "owner": self.owner,
            "food_name": "Kangkung",
            "description": "Kangkung tersimpan dengan baik",
            "pickup_location": "Depok",
            "pickup_time": timezone.now() + timedelta(days=1),
            "pickup_notes": "Temui saya di gerbang",
            "latitude": Decimal("-6.200000"),
            "longitude": Decimal("106.816666"),
        }

        return data

    def edited_valid_listing_data(self):
        data = {
            "food_name": "Bayam",
            "description": "Bayam tersimpan dengan baik",
            "pickup_location": "Puncak",
            "pickup_time": timezone.now() + timedelta(days=2),
            "pickup_notes": "Temui saya di lapangan",
            "latitude": Decimal("6.200000"),
            "longitude": Decimal("-106.816666"),
        }

        return data

    def test_anonymous_user_redirected_to_login_page(self):
        response = self.client.get(self.edit_url)
        expected_url = reverse("main:login")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlsplit(response.url).path, expected_url)
        self.assertEqual(parse_qs(urlsplit(response.url).query).get("next"), [self.edit_url])

    def test_owner_can_open_edit_form(self):
        self.client.force_login(self.owner)

        response = self.client.get(self.edit_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dead_drop/food_listing_form.html")

    def test_owner_can_edit_listing(self):
        self.client.force_login(self.owner)
        edited_data = self.edited_valid_listing_data()
        response = self.client.post(self.edit_url, data=edited_data)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))

        self.listing_available.refresh_from_db()
        self.assertEqual(self.listing_available.food_name, edited_data["food_name"])
        self.assertEqual(self.listing_available.description, edited_data["description"])
        self.assertEqual(self.listing_available.pickup_location, edited_data["pickup_location"])
        self.assertEqual(self.listing_available.pickup_time, edited_data["pickup_time"])
        self.assertEqual(self.listing_available.pickup_notes, edited_data["pickup_notes"])
        self.assertEqual(self.listing_available.latitude, edited_data["latitude"])
        self.assertEqual(self.listing_available.longitude, edited_data["longitude"])

    def test_edit_preserves_status_and_reserver(self):
        reserved_data = self.valid_listing_data()
        reserved_data["status"] = ListingStatus.RESERVED
        reserved_data["reserved_by"] = self.reserver
        reserved_listing = FoodListing.objects.create(**reserved_data)

        edit_url = reverse("dead_drop:edit_listing", kwargs={"listing_id": reserved_listing.pk})

        self.client.force_login(self.owner)
        edited_data = self.edited_valid_listing_data()
        response = self.client.post(edit_url, data=edited_data)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))

        reserved_listing.refresh_from_db()
        self.assertEqual(reserved_listing.status, ListingStatus.RESERVED)
        self.assertEqual(reserved_listing.reserved_by, self.reserver)

    def test_invalid_edit_does_not_change_listing(self):
        self.client.force_login(self.owner)
        invalid_data = self.edited_valid_listing_data()
        invalid_data["pickup_time"] = (timezone.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")

        response = self.client.post(self.edit_url, data=invalid_data)

        self.assertEqual(response.status_code, 200)
        self.assertIn("pickup_time", response.context["form"].errors)

        self.listing_available.refresh_from_db()
        self.assertEqual(self.listing_available.food_name, "Kangkung")
        self.assertEqual(self.listing_available.description, "Kangkung tersimpan dengan baik")

    def test_non_owner_cannot_edit_listing(self):
        original_values = {
            "food_name": self.listing_available.food_name,
            "description": self.listing_available.description,
            "pickup_location": self.listing_available.pickup_location,
            "pickup_time": self.listing_available.pickup_time,
            "pickup_notes": self.listing_available.pickup_notes,
            "latitude": self.listing_available.latitude,
            "longitude": self.listing_available.longitude,
            "status": self.listing_available.status,
            "reserved_by": self.listing_available.reserved_by,
        }

        self.client.force_login(self.other_user)
        edited_data = self.edited_valid_listing_data()
        response = self.client.post(self.edit_url, data=edited_data)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))

        self.listing_available.refresh_from_db()
        for field, original_value in original_values.items():
            with self.subTest(field=field):
                self.assertEqual(getattr(self.listing_available, field), original_value)

    def test_claimed_listing_cannot_be_edited(self):
        fields = (
            "food_name",
            "description",
            "pickup_location",
            "pickup_time",
            "pickup_notes",
            "latitude",
            "longitude",
            "status",
            "reserved_by",
            "claimed_at",
        )
        original_values = {
            field: getattr(self.listing_claimed, field)
            for field in fields
        }

        self.client.force_login(self.owner)
        edited_data = self.edited_valid_listing_data()
        response = self.client.post(reverse("dead_drop:edit_listing", kwargs={"listing_id": self.listing_claimed.pk}), data=edited_data)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))

        self.listing_claimed.refresh_from_db()
        for field, original_value in original_values.items():
            with self.subTest(field=field):
                self.assertEqual(getattr(self.listing_claimed, field), original_value)

    def test_nonexistent_listing_returns_not_found(self):
        self.client.force_login(self.owner)
        missing_url = reverse("dead_drop:edit_listing", kwargs={"listing_id": self.listing_claimed.pk + 1})

        response = self.client.post(missing_url)

        self.assertEqual(response.status_code, 404)

    def test_edit_form_loads_htmx(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.edit_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'hx-post="{self.edit_url}"')

    def test_htmx_owner_can_edit_listing(self):
        self.client.force_login(self.owner)
        edited_data = self.edited_valid_listing_data()

        response = self.client.post(
            self.edit_url,
            data=edited_data,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_form_result.html",
        )
        self.assertContains(response, "Bayam berhasil diperbarui")

        self.listing_available.refresh_from_db()
        self.assertEqual(self.listing_available.food_name, "Bayam")
        self.assertEqual(self.listing_available.pickup_location, "Puncak")

    def test_htmx_invalid_edit_returns_errors_without_saving(self):
        self.client.force_login(self.owner)
        invalid_data = self.edited_valid_listing_data()
        invalid_data["pickup_time"] = (
            timezone.now() - timedelta(days=1)
        ).strftime("%Y-%m-%d %H:%M")

        response = self.client.post(
            self.edit_url,
            data=invalid_data,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_form_fragment.html",
        )
        self.assertIn("pickup_time", response.context["form"].errors)

        self.listing_available.refresh_from_db()
        self.assertEqual(self.listing_available.food_name, "Kangkung")

    def test_htmx_non_owner_cannot_edit_listing(self):
        self.client.force_login(self.other_user)

        response = self.client.post(
            self.edit_url,
            data=self.edited_valid_listing_data(),
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_form_result.html",
        )
        self.assertContains(response, "Listing ini tidak dapat diedit.")

        self.listing_available.refresh_from_db()
        self.assertEqual(self.listing_available.food_name, "Kangkung")

class FoodListingDeleteTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="owner", password="test_password")
        self.reserver = user_model.objects.create_user(username="reservationMaker", password="test_password")
        self.other_user = user_model.objects.create_user(username="otherUser", password="test_password")

        self.listing_available = FoodListing.objects.create(**self.valid_listing_data())

        reserved_data = self.valid_listing_data()
        reserved_data["reserved_by"] = self.reserver
        reserved_data["status"] = ListingStatus.RESERVED
        self.listing_reserved = FoodListing.objects.create(**reserved_data)

        claimed_data = self.valid_listing_data()
        claimed_data["reserved_by"] = self.reserver
        claimed_data["status"] = ListingStatus.CLAIMED
        claimed_data["claimed_at"] = timezone.now()
        self.listing_claimed = FoodListing.objects.create(**claimed_data)

        self.delete_available_url = reverse("dead_drop:delete_listing", kwargs={"listing_id": self.listing_available.pk})
        self.delete_reserved_url = reverse("dead_drop:delete_listing", kwargs={"listing_id": self.listing_reserved.pk})
        self.delete_claimed_url = reverse("dead_drop:delete_listing", kwargs={"listing_id": self.listing_claimed.pk})

    def valid_listing_data(self):
        data = {
            "owner": self.owner,
            "food_name": "Kangkung",
            "description": "Kangkung tersimpan dengan baik",
            "pickup_location": "Depok",
            "pickup_time": timezone.now() + timedelta(days=1),
            "pickup_notes": "Temui saya di gerbang",
            "latitude": Decimal("-6.200000"),
            "longitude": Decimal("106.816666"),
        }

        return data

    def test_anonymous_user_redirected_to_login_page(self):
        response = self.client.get(self.delete_available_url)
        expected_url = reverse("main:login")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlsplit(response.url).path, expected_url)
        self.assertEqual(parse_qs(urlsplit(response.url).query).get("next"), [self.delete_available_url])

    def test_get_request_is_not_allowed(self):
        self.client.force_login(self.reserver)

        response = self.client.get(self.delete_reserved_url)

        self.assertEqual(response.status_code, 405)

        self.listing_reserved.refresh_from_db()
        self.assertEqual(self.listing_reserved.status, ListingStatus.RESERVED)
        self.assertEqual(self.listing_reserved.reserved_by, self.reserver)

    def test_owner_can_delete_available_listing(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.delete_available_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))
        self.assertFalse(FoodListing.objects.filter(pk=self.listing_available.pk).exists())

    def test_non_owner_cannot_delete_listing(self):
        self.client.force_login(self.other_user)
        response = self.client.post(self.delete_available_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))
        self.assertTrue(FoodListing.objects.filter(pk=self.listing_available.pk).exists())

    def test_reserver_cannot_delete_reserved_listing(self):
        self.client.force_login(self.reserver)
        response = self.client.post(self.delete_reserved_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))
        self.assertTrue(FoodListing.objects.filter(pk=self.listing_reserved.pk).exists())

    def test_owner_cannot_delete_reserved_listing(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.delete_reserved_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))
        self.assertTrue(FoodListing.objects.filter(pk=self.listing_reserved.pk).exists())

    def test_owner_cannot_delete_claimed_listing(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.delete_claimed_url)

        self.assertRedirects(response, reverse("dead_drop:listing_board"))
        self.assertTrue(FoodListing.objects.filter(pk=self.listing_claimed.pk).exists())

    def test_nonexistent_listing_returns_not_found(self):
        self.client.force_login(self.owner)
        missing_url = reverse("dead_drop:delete_listing", kwargs={"listing_id": self.listing_claimed.pk + 1})

        response = self.client.post(missing_url)

        self.assertEqual(response.status_code, 404)

    def test_htmx_owner_can_delete_available_listing(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            self.delete_available_url,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_board_content.html",
        )
        self.assertContains(response, "Kangkung berhasil dihapus.")
        self.assertNotIn(
            self.listing_available.pk,
            [listing.pk for listing in response.context["available_listings"]],
        )
        self.assertFalse(
            FoodListing.objects.filter(pk=self.listing_available.pk).exists()
        )

    def test_htmx_non_owner_cannot_delete_listing(self):
        self.client.force_login(self.other_user)

        response = self.client.post(
            self.delete_available_url,
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "dead_drop/partials/listing_board_content.html",
        )
        self.assertContains(response, "Listing ini tidak dapat dihapus.")
        self.assertTrue(
            FoodListing.objects.filter(pk=self.listing_available.pk).exists()
        )

class FoodListingGeocodingTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="geocoder",
            password="test_password",
        )
        self.client.force_login(self.user)
        self.url = reverse("dead_drop:geocode_location")
        cache.clear()

    def test_rejects_empty_search_query(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())

    @patch("dead_drop.views.requests.get")
    def test_returns_coordinates_for_found_location(self, mock_get):
        api_response = Mock()
        api_response.json.return_value = [{
            "lat": "-6.4025",
            "lon": "106.7942",
            "display_name": "Depok, Jawa Barat, Indonesia",
        }]
        mock_get.return_value = api_response

        response = self.client.get(self.url, {"q": "Depok"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["latitude"], -6.4025)
        self.assertEqual(response.json()["longitude"], 106.7942)
        self.assertEqual(
            response.json()["display_name"],
            "Depok, Jawa Barat, Indonesia",
        )
        api_response.raise_for_status.assert_called_once()

    @patch("dead_drop.views.requests.get")
    def test_returns_not_found_when_location_does_not_exist(self, mock_get):
        api_response = Mock()
        api_response.json.return_value = []
        mock_get.return_value = api_response

        response = self.client.get(self.url, {"q": "tempat yang tidak ada"})

        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.json())

    @patch("dead_drop.views.requests.get", side_effect=Timeout)
    def test_handles_nominatim_timeout(self, mock_get):
        response = self.client.get(self.url, {"q": "Depok"})

        self.assertEqual(response.status_code, 503)
        self.assertIn("error", response.json())

    @patch("dead_drop.views.requests.get")
    def test_caches_successful_location_search(self, mock_get):
        api_response = Mock()
        api_response.json.return_value = [{
            "lat": "-6.4025",
            "lon": "106.7942",
            "display_name": "Depok, Jawa Barat, Indonesia",
        }]
        mock_get.return_value = api_response

        first_response = self.client.get(self.url, {"q": "Depok"})
        second_response = self.client.get(self.url, {"q": "  Depok  "})

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        mock_get.assert_called_once()

    @patch("dead_drop.views.requests.get")
    def test_limits_uncached_requests_to_one_per_second(self, mock_get):
        api_response = Mock()
        api_response.json.return_value = [{
            "lat": "-6.4025",
            "lon": "106.7942",
            "display_name": "Depok, Jawa Barat, Indonesia",
        }]
        mock_get.return_value = api_response

        first_response = self.client.get(self.url, {"q": "Depok"})
        second_response = self.client.get(self.url, {"q": "Beji, Depok"})

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 429)
        mock_get.assert_called_once()

    @patch("dead_drop.views.requests.get")
    def test_rounds_geocoded_coordinates_to_six_decimal_places(self, mock_get):
        api_response = Mock()
        api_response.json.return_value = [{
            "lat": "-6.4071942",
            "lon": "106.8158371",
            "display_name": "Depok, Jawa Barat, Indonesia",
        }]
        mock_get.return_value = api_response

        response = self.client.get(self.url, {"q": "Depok"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["latitude"], -6.407194)
        self.assertEqual(response.json()["longitude"], 106.815837)

class FoodListingJsonTests(FoodListingBoardTests):
    """Web service JSON memakai aturan visibilitas yang sama dengan papan listing."""

    def ids(self, response):
        return [item["id"] for item in response.json()["listings"]]

    def test_guest_sees_only_available_listings(self):
        response = self.client.get(reverse("dead_drop:listings_json"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.ids(response), [self.listing_available.pk])
        item = response.json()["listings"][0]
        self.assertEqual(item["food_name"], "Kangkung")
        self.assertEqual(item["owner"], "owner")
        self.assertEqual(item["status"], ListingStatus.AVAILABLE)

    def test_owner_and_reserver_see_their_reserved_and_claimed(self):
        for user in (self.owner, self.reserved_by):
            self.client.force_login(user)
            self.assertCountEqual(
                self.ids(self.client.get(reverse("dead_drop:listings_json"))),
                [self.listing_available.pk, self.listing_reserved.pk, self.listing_claimed.pk],
            )

    def test_other_user_cannot_see_others_reservations(self):
        self.client.force_login(self.other_user)
        self.assertEqual(self.ids(self.client.get(reverse("dead_drop:listings_json"))), [self.listing_available.pk])
        response = self.client.get(reverse("dead_drop:listing_json", args=[self.listing_reserved.pk]))
        self.assertEqual(response.status_code, 404)

    def test_status_filter_and_detail(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("dead_drop:listings_json"), {"status": ListingStatus.RESERVED})
        self.assertEqual(self.ids(response), [self.listing_reserved.pk])
        detail = self.client.get(reverse("dead_drop:listing_json", args=[self.listing_reserved.pk])).json()
        self.assertEqual(detail["reserved_by"], "reservationMaker")


class DeadDropGuestHtmxTests(FoodListingBoardTests):
    """Tamu yang menekan tombol HTMX dibawa ke halaman masuk (bukan halaman login di dalam papan)."""

    def test_guest_htmx_action_gets_hx_redirect_to_login(self):
        response = self.client.post(
            reverse("dead_drop:reserve_listing", args=[self.listing_available.pk]),
            HTTP_HX_REQUEST="true",
            HTTP_HX_CURRENT_URL="http://testserver/dead-drop/",
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response["HX-Redirect"], f"{reverse('main:login')}?next=/dead-drop/")
        self.listing_available.refresh_from_db()
        self.assertEqual(self.listing_available.status, ListingStatus.AVAILABLE)

    def test_external_current_url_is_ignored(self):
        url = reverse("dead_drop:reserve_listing", args=[self.listing_available.pk])
        response = self.client.post(url, HTTP_HX_REQUEST="true", HTTP_HX_CURRENT_URL="https://contoh-jahat.example/x")
        self.assertNotIn("contoh-jahat", response["HX-Redirect"])

    def test_guest_plain_request_still_redirects_to_login(self):
        response = self.client.get(reverse("dead_drop:create_listing"))
        self.assertRedirects(response, f"{reverse('main:login')}?next={reverse('dead_drop:create_listing')}",
                             fetch_redirect_response=False)


class FoodListingAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.owner = user_model.objects.create_user(username="api_owner", password="test_password")
        cls.reserver = user_model.objects.create_user(username="api_reserver", password="test_password")
        cls.other_user = user_model.objects.create_user(username="api_other", password="test_password")

    def create_listing(self, **overrides):
        data = {
            "owner": self.owner,
            "food_name": "Kangkung",
            "description": "Masih segar",
            "pickup_location": "Depok",
            "pickup_time": timezone.now() + timedelta(days=1),
            "pickup_notes": "Temui saya di gerbang",
            "latitude": Decimal("-6.200000"),
            "longitude": Decimal("106.816666"),
        }
        data.update(overrides)
        return FoodListing.objects.create(**data)

    def setUp(self):
        self.list_url = reverse("dead_drop_api:listing-list")
        self.available = self.create_listing()
        self.reserved = self.create_listing(
            status=ListingStatus.RESERVED,
            reserved_by=self.reserver,
        )
        self.claimed = self.create_listing(
            status=ListingStatus.CLAIMED,
            reserved_by=self.reserver,
            claimed_at=timezone.now(),
        )

    def test_guest_list_contains_available_only(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.json()], [self.available.pk])

    def test_owner_and_reserver_can_see_their_reserved_and_claimed_listings(self):
        for user in (self.owner, self.reserver):
            self.client.force_authenticate(user=user)
            response = self.client.get(self.list_url)
            self.assertEqual(response.status_code, 200)
            self.assertCountEqual(
                [item["id"] for item in response.json()],
                [self.available.pk, self.reserved.pk, self.claimed.pk],
            )

    def test_other_user_only_sees_available_and_private_detail_is_404(self):
        self.client.force_authenticate(user=self.other_user)
        response = self.client.get(self.list_url)

        self.assertEqual([item["id"] for item in response.json()], [self.available.pk])
        detail = self.client.get(
            reverse("dead_drop_api:listing-detail", args=[self.reserved.pk])
        )
        self.assertEqual(detail.status_code, 404)

    def test_status_filter_and_response_shape(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get(self.list_url, {"status": ListingStatus.RESERVED})

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.json()], [self.reserved.pk])
        item = response.json()[0]
        self.assertEqual(item["owner"], "api_owner")
        self.assertEqual(item["reserved_by"], "api_reserver")
        self.assertEqual(item["status_label"], "Reserved")

    def test_guest_cannot_reserve_listing(self):
        response = self.client.post(
            reverse("dead_drop_api:listing-reserve", args=[self.available.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.available.refresh_from_db()
        self.assertEqual(self.available.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.available.reserved_by)

    def test_owner_cannot_reserve_own_listing(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            reverse("dead_drop_api:listing-reserve", args=[self.available.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.available.refresh_from_db()
        self.assertEqual(self.available.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.available.reserved_by)

    def test_authenticated_user_can_reserve_available_listing(self):
        self.client.force_authenticate(user=self.reserver)

        response = self.client.post(
            reverse("dead_drop_api:listing-reserve", args=[self.available.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], ListingStatus.RESERVED)
        self.assertEqual(response.json()["reserved_by"], self.reserver.username)
        self.available.refresh_from_db()
        self.assertEqual(self.available.status, ListingStatus.RESERVED)
        self.assertEqual(self.available.reserved_by, self.reserver)

    def test_only_first_user_can_reserve_listing(self):
        self.client.force_authenticate(user=self.reserver)
        reserve_url = reverse(
            "dead_drop_api:listing-reserve", args=[self.available.pk]
        )
        first_response = self.client.post(reserve_url)

        self.client.force_authenticate(user=self.other_user)
        second_response = self.client.post(reserve_url)

        self.assertEqual(first_response.status_code, 200)
        # Once reserved, it is private to the poster and first reserver, so
        # another user receives 404 without learning the listing's new state.
        self.assertEqual(second_response.status_code, 404)
        self.available.refresh_from_db()
        self.assertEqual(self.available.reserved_by, self.reserver)

    def test_cannot_reserve_claimed_listing(self):
        self.client.force_authenticate(user=self.reserver)

        response = self.client.post(
            reverse("dead_drop_api:listing-reserve", args=[self.claimed.pk])
        )

        self.assertEqual(response.status_code, 409)
        self.claimed.refresh_from_db()
        self.assertEqual(self.claimed.status, ListingStatus.CLAIMED)

    def test_reserving_missing_listing_returns_404(self):
        self.client.force_authenticate(user=self.reserver)

        response = self.client.post(
            reverse("dead_drop_api:listing-reserve", args=[999999])
        )

        self.assertEqual(response.status_code, 404)

    def test_reserver_can_cancel_reservation(self):
        self.client.force_authenticate(user=self.reserver)

        response = self.client.post(
            reverse("dead_drop_api:listing-cancel", args=[self.reserved.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], ListingStatus.AVAILABLE)
        self.assertIsNone(response.json()["reserved_by"])
        self.reserved.refresh_from_db()
        self.assertEqual(self.reserved.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.reserved.reserved_by)

    def test_owner_can_cancel_reservation(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            reverse("dead_drop_api:listing-cancel", args=[self.reserved.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.reserved.refresh_from_db()
        self.assertEqual(self.reserved.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.reserved.reserved_by)

    def test_other_user_cannot_access_reservation_to_cancel_it(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(
            reverse("dead_drop_api:listing-cancel", args=[self.reserved.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.reserved.refresh_from_db()
        self.assertEqual(self.reserved.status, ListingStatus.RESERVED)
        self.assertEqual(self.reserved.reserved_by, self.reserver)

    def test_cannot_cancel_claimed_listing(self):
        self.client.force_authenticate(user=self.reserver)

        response = self.client.post(
            reverse("dead_drop_api:listing-cancel", args=[self.claimed.pk])
        )

        self.assertEqual(response.status_code, 409)
        self.claimed.refresh_from_db()
        self.assertEqual(self.claimed.status, ListingStatus.CLAIMED)

    def test_cancelling_missing_listing_returns_404(self):
        self.client.force_authenticate(user=self.reserver)

        response = self.client.post(
            reverse("dead_drop_api:listing-cancel", args=[999999])
        )

        self.assertEqual(response.status_code, 404)

    def test_guest_cannot_claim_listing(self):
        response = self.client.post(
            reverse("dead_drop_api:listing-claim", args=[self.reserved.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.reserved.refresh_from_db()
        self.assertEqual(self.reserved.status, ListingStatus.RESERVED)
        self.assertIsNone(self.reserved.claimed_at)

    def test_owner_can_claim_reserved_listing(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            reverse("dead_drop_api:listing-claim", args=[self.reserved.pk])
        )

        self.assertEqual(response.status_code, 200)
        item = response.json()
        self.assertEqual(item["status"], ListingStatus.CLAIMED)
        self.assertEqual(item["status_label"], "Claimed")
        self.assertEqual(item["reserved_by"], self.reserver.username)
        self.assertIsNotNone(item["claimed_at"])
        self.reserved.refresh_from_db()
        self.assertEqual(self.reserved.status, ListingStatus.CLAIMED)
        self.assertIsNotNone(self.reserved.claimed_at)

    def test_reserver_cannot_claim_reserved_listing(self):
        self.client.force_authenticate(user=self.reserver)

        response = self.client.post(
            reverse("dead_drop_api:listing-claim", args=[self.reserved.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.reserved.refresh_from_db()
        self.assertEqual(self.reserved.status, ListingStatus.RESERVED)
        self.assertIsNone(self.reserved.claimed_at)

    def test_other_user_cannot_access_reservation_to_claim_it(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(
            reverse("dead_drop_api:listing-claim", args=[self.reserved.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.reserved.refresh_from_db()
        self.assertEqual(self.reserved.status, ListingStatus.RESERVED)
        self.assertIsNone(self.reserved.claimed_at)

    def test_owner_cannot_claim_available_listing(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            reverse("dead_drop_api:listing-claim", args=[self.available.pk])
        )

        self.assertEqual(response.status_code, 409)
        self.available.refresh_from_db()
        self.assertEqual(self.available.status, ListingStatus.AVAILABLE)
        self.assertIsNone(self.available.claimed_at)

    def test_owner_cannot_claim_already_claimed_listing(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            reverse("dead_drop_api:listing-claim", args=[self.claimed.pk])
        )

        self.assertEqual(response.status_code, 409)
        self.claimed.refresh_from_db()
        self.assertEqual(self.claimed.status, ListingStatus.CLAIMED)

    def test_claiming_missing_listing_returns_404(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(
            reverse("dead_drop_api:listing-claim", args=[999999])
        )

        self.assertEqual(response.status_code, 404)

    def test_unknown_status_returns_400(self):
        response = self.client.get(self.list_url, {"status": "missing"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.json())

    def test_detail_returns_public_listing_shape(self):
        response = self.client.get(
            reverse("dead_drop_api:listing-detail", args=[self.available.pk])
        )

        self.assertEqual(response.status_code, 200)
        item = response.json()
        self.assertEqual(item["food_name"], "Kangkung")
        self.assertEqual(item["owner"], "api_owner")
        self.assertIsInstance(item["latitude"], float)
        self.assertIn("claimed_at", item)

    def valid_create_payload(self, **overrides):
        data = {
            "food_name": "Nasi Uduk",
            "description": "Masih hangat, sisa 2 porsi",
            "pickup_location": "Kutek Depok",
            "pickup_time": (timezone.now() + timedelta(hours=3)).isoformat(),
            "pickup_notes": "Ketemu di depan gerbang kos",
            "latitude": -6.364512,
            "longitude": 106.828689,
        }
        data.update(overrides)
        return data

    def test_guest_cannot_create_listing(self):
        before = FoodListing.objects.count()

        response = self.client.post(
            self.list_url,
            self.valid_create_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(FoodListing.objects.count(), before)

    def test_authenticated_user_can_create_listing(self):
        self.client.force_authenticate(user=self.other_user)
        payload = self.valid_create_payload()

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.status_code, 201)
        item = response.json()
        self.assertEqual(item["food_name"], "Nasi Uduk")
        self.assertEqual(item["owner"], self.other_user.username)
        self.assertEqual(item["status"], ListingStatus.AVAILABLE)
        self.assertEqual(item["status_label"], "Available")
        self.assertIsNone(item["reserved_by"])
        self.assertIsNone(item["claimed_at"])
        self.assertIsInstance(item["latitude"], float)
        self.assertIsInstance(item["longitude"], float)
        created = FoodListing.objects.get(pk=item["id"])
        self.assertEqual(created.owner, self.other_user)
        self.assertEqual(created.status, ListingStatus.AVAILABLE)

    def test_create_listing_ignores_posted_owner_and_status(self):
        self.client.force_authenticate(user=self.other_user)
        payload = self.valid_create_payload(
            owner=self.owner.username,
            reserved_by=self.reserver.username,
            status=ListingStatus.CLAIMED,
        )

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.status_code, 201)
        created = FoodListing.objects.get(pk=response.json()["id"])
        self.assertEqual(created.owner, self.other_user)
        self.assertEqual(created.status, ListingStatus.AVAILABLE)
        self.assertIsNone(created.reserved_by)

    def test_create_listing_rejects_past_pickup_time(self):
        self.client.force_authenticate(user=self.owner)
        payload = self.valid_create_payload(
            pickup_time=(timezone.now() - timedelta(minutes=5)).isoformat(),
        )

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("pickup_time", response.json())

    def test_create_listing_rejects_out_of_range_coordinates(self):
        self.client.force_authenticate(user=self.owner)
        payload = self.valid_create_payload(latitude=95.0, longitude=-185.0)

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("latitude", response.json())
        self.assertIn("longitude", response.json())

    def test_create_listing_rejects_missing_required_fields(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.post(self.list_url, {}, format="json")

        self.assertEqual(response.status_code, 400)
        for field in (
            "food_name",
            "description",
            "pickup_location",
            "pickup_time",
            "pickup_notes",
            "latitude",
            "longitude",
        ):
            self.assertIn(field, response.json())

    def test_guest_cannot_update_listing(self):
        response = self.client.put(
            reverse("dead_drop_api:listing-detail", args=[self.available.pk]),
            self.valid_create_payload(food_name="Bayam"),
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.available.refresh_from_db()
        self.assertEqual(self.available.food_name, "Kangkung")

    def test_owner_can_update_available_listing_with_put(self):
        self.client.force_authenticate(user=self.owner)
        payload = self.valid_create_payload(
            food_name="Bayam Organik",
            pickup_location="Margonda Depok",
        )

        response = self.client.put(
            reverse("dead_drop_api:listing-detail", args=[self.available.pk]),
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        item = response.json()
        self.assertEqual(item["food_name"], "Bayam Organik")
        self.assertEqual(item["pickup_location"], "Margonda Depok")
        self.assertEqual(item["owner"], self.owner.username)
        self.assertEqual(item["status"], ListingStatus.AVAILABLE)
        self.available.refresh_from_db()
        self.assertEqual(self.available.food_name, "Bayam Organik")

    def test_owner_can_update_reserved_listing_with_patch(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            reverse("dead_drop_api:listing-detail", args=[self.reserved.pk]),
            {"pickup_notes": "Ketemu di lobby gedung A"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        item = response.json()
        self.assertEqual(item["pickup_notes"], "Ketemu di lobby gedung A")
        self.assertEqual(item["status"], ListingStatus.RESERVED)
        self.assertEqual(item["reserved_by"], self.reserver.username)
        self.reserved.refresh_from_db()
        self.assertEqual(self.reserved.pickup_notes, "Ketemu di lobby gedung A")
        self.assertEqual(self.reserved.reserved_by, self.reserver)

    def test_update_listing_ignores_read_only_fields(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            reverse("dead_drop_api:listing-detail", args=[self.reserved.pk]),
            {
                "food_name": "Kangkung Rebus",
                "owner": self.other_user.username,
                "reserved_by": self.other_user.username,
                "status": ListingStatus.CLAIMED,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.reserved.refresh_from_db()
        self.assertEqual(self.reserved.food_name, "Kangkung Rebus")
        self.assertEqual(self.reserved.owner, self.owner)
        self.assertEqual(self.reserved.reserved_by, self.reserver)
        self.assertEqual(self.reserved.status, ListingStatus.RESERVED)

    def test_non_owner_cannot_update_listing(self):
        self.client.force_authenticate(user=self.other_user)
        available_response = self.client.patch(
            reverse("dead_drop_api:listing-detail", args=[self.available.pk]),
            {"food_name": "Diubah"},
            format="json",
        )
        reserved_hidden_response = self.client.patch(
            reverse("dead_drop_api:listing-detail", args=[self.reserved.pk]),
            {"food_name": "Diubah"},
            format="json",
        )

        self.client.force_authenticate(user=self.reserver)
        reserver_response = self.client.patch(
            reverse("dead_drop_api:listing-detail", args=[self.reserved.pk]),
            {"food_name": "Diubah"},
            format="json",
        )

        self.assertEqual(available_response.status_code, 403)
        self.assertEqual(reserved_hidden_response.status_code, 404)
        self.assertEqual(reserver_response.status_code, 403)

    def test_owner_cannot_update_claimed_listing(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            reverse("dead_drop_api:listing-detail", args=[self.claimed.pk]),
            {"food_name": "Terlambat"},
            format="json",
        )

        self.assertEqual(response.status_code, 409)
        self.claimed.refresh_from_db()
        self.assertEqual(self.claimed.food_name, "Kangkung")

    def test_update_listing_rejects_past_pickup_time(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.patch(
            reverse("dead_drop_api:listing-detail", args=[self.available.pk]),
            {"pickup_time": (timezone.now() - timedelta(hours=1)).isoformat()},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("pickup_time", response.json())

    def test_guest_cannot_delete_listing(self):
        response = self.client.delete(
            reverse("dead_drop_api:listing-detail", args=[self.available.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(FoodListing.objects.filter(pk=self.available.pk).exists())

    def test_owner_can_delete_available_listing(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.delete(
            reverse("dead_drop_api:listing-detail", args=[self.available.pk])
        )

        self.assertEqual(response.status_code, 204)
        self.assertFalse(FoodListing.objects.filter(pk=self.available.pk).exists())

    def test_non_owner_cannot_delete_available_listing(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.delete(
            reverse("dead_drop_api:listing-detail", args=[self.available.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(FoodListing.objects.filter(pk=self.available.pk).exists())

    def test_owner_cannot_delete_reserved_or_claimed_listing(self):
        self.client.force_authenticate(user=self.owner)

        reserved_response = self.client.delete(
            reverse("dead_drop_api:listing-detail", args=[self.reserved.pk])
        )
        claimed_response = self.client.delete(
            reverse("dead_drop_api:listing-detail", args=[self.claimed.pk])
        )

        self.assertEqual(reserved_response.status_code, 409)
        self.assertEqual(claimed_response.status_code, 409)
        self.assertTrue(FoodListing.objects.filter(pk=self.reserved.pk).exists())
        self.assertTrue(FoodListing.objects.filter(pk=self.claimed.pk).exists())

    def test_other_user_cannot_access_reserved_listing_to_delete_it(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.delete(
            reverse("dead_drop_api:listing-detail", args=[self.reserved.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(FoodListing.objects.filter(pk=self.reserved.pk).exists())

    def test_deleting_missing_listing_returns_404(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.delete(
            reverse("dead_drop_api:listing-detail", args=[999999])
        )

        self.assertEqual(response.status_code, 404)

    def test_guest_cannot_geocode_location(self):
        response = self.client.get(
            reverse("dead_drop_api:geocode"),
            {"q": "Asrama UI"},
        )

        self.assertEqual(response.status_code, 403)

    @patch("dead_drop.views.requests.get")
    def test_authenticated_user_can_geocode_location(self, mock_get):
        cache.clear()
        self.client.force_authenticate(user=self.owner)
        api_response = Mock()
        api_response.json.return_value = [
            {
                "lat": "-6.3483504",
                "lon": "106.8297716",
                "display_name": "Asrama UI, Depok, Jawa Barat",
            }
        ]
        api_response.raise_for_status.return_value = None
        mock_get.return_value = api_response

        response = self.client.get(
            reverse("dead_drop_api:geocode"),
            {"q": "Asrama UI"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "latitude": -6.34835,
                "longitude": 106.829772,
                "display_name": "Asrama UI, Depok, Jawa Barat",
            },
        )

    def test_geocode_rejects_empty_query(self):
        cache.clear()
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(reverse("dead_drop_api:geocode"), {"q": "   "})

        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.json())

    @patch("dead_drop.views.requests.get")
    def test_geocode_returns_404_when_location_not_found(self, mock_get):
        cache.clear()
        self.client.force_authenticate(user=self.owner)
        api_response = Mock()
        api_response.json.return_value = []
        api_response.raise_for_status.return_value = None
        mock_get.return_value = api_response

        response = self.client.get(
            reverse("dead_drop_api:geocode"),
            {"q": "Tempat Tidak Ada"},
        )

        self.assertEqual(response.status_code, 404)
        self.assertIn("detail", response.json())

    @patch("dead_drop.views.requests.get")
    def test_geocode_returns_429_when_rate_limited(self, mock_get):
        cache.clear()
        self.client.force_authenticate(user=self.owner)
        api_response = Mock()
        api_response.json.return_value = [
            {
                "lat": "-6.34835",
                "lon": "106.829771",
                "display_name": "Asrama UI, Depok",
            }
        ]
        api_response.raise_for_status.return_value = None
        mock_get.return_value = api_response

        first = self.client.get(reverse("dead_drop_api:geocode"), {"q": "Asrama UI"})
        second = self.client.get(reverse("dead_drop_api:geocode"), {"q": "Kutek Depok"})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)
        self.assertIn("detail", second.json())

    @patch("dead_drop.views.requests.get", side_effect=Timeout)
    def test_geocode_returns_503_on_upstream_timeout(self, mock_get):
        cache.clear()
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(reverse("dead_drop_api:geocode"), {"q": "Depok"})

        self.assertEqual(response.status_code, 503)
        self.assertIn("detail", response.json())

    def test_guest_summary_counts_available_only(self):
        response = self.client.get(reverse("dead_drop_api:summary"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"counts": {"available": 1, "reserved": 0, "claimed": 0}},
        )

    def test_owner_and_reserver_summary_include_private_counts(self):
        for user in (self.owner, self.reserver):
            self.client.force_authenticate(user=user)
            response = self.client.get(reverse("dead_drop_api:summary"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.json(),
                {"counts": {"available": 1, "reserved": 1, "claimed": 1}},
            )

    def test_other_user_summary_excludes_others_private_listings(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get(reverse("dead_drop_api:summary"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"counts": {"available": 1, "reserved": 0, "claimed": 0}},
        )

    def test_guest_cannot_reverse_geocode_location(self):
        response = self.client.get(
            reverse("dead_drop_api:reverse-geocode"),
            {"lat": "-6.34835", "lon": "106.829771"},
        )

        self.assertEqual(response.status_code, 403)

    @patch("dead_drop.views.requests.get")
    def test_authenticated_user_can_reverse_geocode_location(self, mock_get):
        cache.clear()
        self.client.force_authenticate(user=self.owner)
        api_response = Mock()
        api_response.json.return_value = {
            "lat": "-6.3483504",
            "lon": "106.8297716",
            "display_name": "Asrama UI, Depok, Jawa Barat",
        }
        api_response.raise_for_status.return_value = None
        mock_get.return_value = api_response

        response = self.client.get(
            reverse("dead_drop_api:reverse-geocode"),
            {"lat": "-6.3483504", "lon": "106.8297716"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "latitude": -6.34835,
                "longitude": 106.829772,
                "display_name": "Asrama UI, Depok, Jawa Barat",
            },
        )
        mock_get.assert_called_once()
        self.assertEqual(
            mock_get.call_args.args[0],
            "https://nominatim.openstreetmap.org/reverse",
        )

    def test_reverse_geocode_rejects_missing_or_invalid_coordinates(self):
        cache.clear()
        self.client.force_authenticate(user=self.owner)

        for params in (
            {},
            {"lat": "-6.34835"},
            {"lat": "abc", "lon": "106.82"},
            {"lat": "95", "lon": "106.82"},
            {"lat": "-6.34", "lon": "190"},
        ):
            with self.subTest(params=params):
                response = self.client.get(
                    reverse("dead_drop_api:reverse-geocode"),
                    params,
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("detail", response.json())

    @patch("dead_drop.views.requests.get")
    def test_reverse_geocode_returns_404_when_address_not_found(self, mock_get):
        cache.clear()
        self.client.force_authenticate(user=self.owner)
        api_response = Mock()
        api_response.json.return_value = {"error": "Unable to geocode"}
        api_response.raise_for_status.return_value = None
        mock_get.return_value = api_response

        response = self.client.get(
            reverse("dead_drop_api:reverse-geocode"),
            {"lat": "0.0", "lon": "0.0"},
        )

        self.assertEqual(response.status_code, 404)
        self.assertIn("detail", response.json())

    @patch("dead_drop.views.requests.get")
    def test_reverse_geocode_caches_nearby_coordinates(self, mock_get):
        cache.clear()
        self.client.force_authenticate(user=self.owner)
        api_response = Mock()
        api_response.json.return_value = {
            "display_name": "Asrama UI, Depok, Jawa Barat",
        }
        api_response.raise_for_status.return_value = None
        mock_get.return_value = api_response

        first = self.client.get(
            reverse("dead_drop_api:reverse-geocode"),
            {"lat": "-6.348351", "lon": "106.829771"},
        )
        second = self.client.get(
            reverse("dead_drop_api:reverse-geocode"),
            {"lat": "-6.348352", "lon": "106.829772"},
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["display_name"], "Asrama UI, Depok, Jawa Barat")
        self.assertEqual(second.json()["latitude"], -6.348352)
        mock_get.assert_called_once()

    @patch("dead_drop.views.requests.get")
    def test_reverse_geocode_returns_429_when_rate_limited(self, mock_get):
        cache.clear()
        self.client.force_authenticate(user=self.owner)
        api_response = Mock()
        api_response.json.return_value = {"display_name": "Asrama UI, Depok"}
        api_response.raise_for_status.return_value = None
        mock_get.return_value = api_response

        first = self.client.get(
            reverse("dead_drop_api:reverse-geocode"),
            {"lat": "-6.34835", "lon": "106.829771"},
        )
        second = self.client.get(
            reverse("dead_drop_api:reverse-geocode"),
            {"lat": "-6.20000", "lon": "106.816666"},
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)
        self.assertIn("detail", second.json())

    @patch("dead_drop.views.requests.get", side_effect=Timeout)
    def test_reverse_geocode_returns_503_on_upstream_timeout(self, mock_get):
        cache.clear()
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            reverse("dead_drop_api:reverse-geocode"),
            {"lat": "-6.34835", "lon": "106.829771"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn("detail", response.json())
