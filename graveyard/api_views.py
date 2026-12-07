"""Endpoint DRF modul The Graveyard & Waste Analytics (prefiks /api/graveyard/). Diisi oleh: Adam.

    GET        items/                       Riwayat ?category=&reason=&q=&date_from=&date_to=
    POST       items/                       Catat limbah baru (201)
    GET        items/<id>/                  Detail satu catatan
    PUT/PATCH  items/<id>/                  Perbarui catatan
    DELETE     items/<id>/                  Hapus catatan (204)
    GET        analytics/                   Ringkasan analitik & slide Haunting Wrapped
    POST       move/<pantry_item_id>/       Pindahkan item aktif dari Death Clock ke Graveyard (201)

Aturan bersama (lihat docs/API_MOBILE.md):
- Pakai pola fungsi @api_view seperti Tutorial 07; route didaftarkan di api_urls.py modul ini.
- Default proyek: SessionAuthentication + IsAuthenticated (REST_FRAMEWORK di settings.py).
- Akses data: Data privat per pengguna: GET pun wajib login (default IsAuthenticated sudah sesuai).
    Ambil data lewat GraveyardItem.objects.filter(user=request.user); milik orang lain -> 404.
- Jangan pakai @csrf_exempt. Request tulis dari Flutter membawa token CSRF (docs/API_MOBILE.md).
- Error memakai format bawaan DRF: {"detail": "..."} atau {"nama_field": ["pesan"]}.
- Rate limit request tulis per pengguna: 60/menit (GET tidak dihitung).
"""
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from death_clock.models import PantryItem
from graveyard.models import DisposalReason, GraveyardItem
from graveyard.serializers import GraveyardItemSerializer, GraveyardMoveSerializer
from graveyard.views import calculate_analytics, parse_date_param
from graveyard.wrapped import generate_haunting_wrapped


class WriteThrottle(UserRateThrottle):
    """Batas request tulis per pengguna. GET tidak dihitung agar pemuatan daftar/analitik selalu bebas."""

    scope = 'graveyard_write'
    rate = '60/min'

    def allow_request(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return super().allow_request(request, view)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([WriteThrottle])
def item_list(request):
    """Mengambil daftar catatan Graveyard milik pengguna (beserta filter) atau membuat baru."""
    if request.method == 'GET':
        user_items = GraveyardItem.objects.filter(user=request.user)

        category_filter = request.query_params.get('category', '').strip()
        reason_filter = request.query_params.get('reason', '').strip()
        query = request.query_params.get('q', '').strip()

        if category_filter:
            user_items = user_items.filter(category=category_filter)
        if reason_filter:
            user_items = user_items.filter(reason=reason_filter)
        if query:
            user_items = user_items.filter(
                Q(name__icontains=query) | Q(notes__icontains=query)
            )

        date_from = parse_date_param(request.query_params.get('date_from'))
        date_to = parse_date_param(request.query_params.get('date_to'))
        if date_from and date_to and date_from > date_to:
            date_from, date_to = date_to, date_from
        if date_from:
            user_items = user_items.filter(disposed_at__gte=date_from)
        if date_to:
            user_items = user_items.filter(disposed_at__lte=date_to)

        serializer = GraveyardItemSerializer(user_items, many=True)
        return Response(serializer.data)

    serializer = GraveyardItemSerializer(data=request.data)
    if serializer.is_valid():
        serializer.save(user=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
@throttle_classes([WriteThrottle])
def item_detail(request, pk):
    """Membaca, memperbarui, atau menghapus satu catatan Graveyard milik pengguna."""
    item = get_object_or_404(GraveyardItem, pk=pk, user=request.user)

    if request.method == 'GET':
        serializer = GraveyardItemSerializer(item)
        return Response(serializer.data)

    if request.method in ('PUT', 'PATCH'):
        serializer = GraveyardItemSerializer(
            item,
            data=request.data,
            partial=(request.method == 'PATCH'),
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    item.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def analytics(request):
    """Mengembalikan ringkasan analitik limbah dan slide Haunting Wrapped milik pengguna."""
    user_items = GraveyardItem.objects.filter(user=request.user)
    analytics_data = calculate_analytics(user_items)
    wrapped_slides = generate_haunting_wrapped(user_items, analytics_data)
    return Response({
        'analytics': analytics_data,
        'wrapped': wrapped_slides,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([WriteThrottle])
def move_from_death_clock(request, pantry_item_id):
    """Memindahkan bahan aktif dari Death Clock ke Graveyard secara atomik."""
    pantry_item = get_object_or_404(PantryItem, pk=pantry_item_id, user=request.user)

    serializer = GraveyardMoveSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    validated = serializer.validated_data
    reason = validated.get('reason') or DisposalReason.EXPIRED
    estimated_loss = (
        validated.get('estimated_loss')
        if validated.get('estimated_loss') is not None
        else Decimal('0.00')
    )
    weight_g = (
        validated.get('weight_g')
        if validated.get('weight_g') is not None
        else Decimal('0.00')
    )
    disposed_at = validated.get('disposed_at') or timezone.localdate()
    notes = (
        (pantry_item.notes or '')
        if validated.get('notes') is None
        else validated['notes']
    )

    with transaction.atomic():
        graveyard_item = GraveyardItem.objects.create(
            user=request.user,
            name=pantry_item.name,
            category=pantry_item.category,
            reason=reason,
            notes=notes,
            expiry_date=pantry_item.expiry_date,
            disposed_at=disposed_at,
            quantity=pantry_item.quantity,
            unit=pantry_item.unit,
            weight_g=weight_g,
            estimated_loss=estimated_loss,
        )
        pantry_item.delete()

    return Response(
        GraveyardItemSerializer(graveyard_item).data,
        status=status.HTTP_201_CREATED,
    )
