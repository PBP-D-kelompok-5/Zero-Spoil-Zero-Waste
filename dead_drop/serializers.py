"""Serializer DRF modul The Dead Drop untuk aplikasi Flutter.

Diisi oleh: Joshua. Acuan: Tutorial 07, bagian "Implementasi Serializer".

Bentuk field ikuti FoodListing.to_dict() yang dipakai endpoint /json/ lama, supaya model Dart
di Flutter sama dengan data situs web. Field hasil hitungan (label, status, dsb.) dibuat
read-only lewat SerializerMethodField atau read_only_fields.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math

from django.utils import timezone
from rest_framework import serializers

from dead_drop.models import FoodListing


class FoodListingSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    owner = serializers.CharField(source="owner.username", read_only=True)
    reserved_by = serializers.CharField(
        source="reserved_by.username", read_only=True, allow_null=True
    )
    latitude = serializers.FloatField(min_value=-90.0, max_value=90.0)
    longitude = serializers.FloatField(min_value=-180.0, max_value=180.0)

    class Meta:
        model = FoodListing
        fields = [
            "id",
            "food_name",
            "description",
            "pickup_location",
            "pickup_time",
            "pickup_notes",
            "latitude",
            "longitude",
            "status",
            "status_label",
            "owner",
            "reserved_by",
            "created_at",
            "updated_at",
            "claimed_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "status_label",
            "owner",
            "reserved_by",
            "created_at",
            "updated_at",
            "claimed_at",
        ]

    @staticmethod
    def _quantize_coordinate(value):
        if not math.isfinite(value):
            raise serializers.ValidationError("Koordinat harus berupa angka yang valid.")
        try:
            return Decimal(str(value)).quantize(
                Decimal("0.000001"),
                rounding=ROUND_HALF_UP,
            )
        except InvalidOperation as exc:
            raise serializers.ValidationError("Koordinat harus berupa angka yang valid.") from exc

    def validate_latitude(self, value):
        return self._quantize_coordinate(value)

    def validate_longitude(self, value):
        return self._quantize_coordinate(value)

    def validate_pickup_time(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError(
                "Jadwal penjemputan harus di waktu mendatang."
            )
        return value
