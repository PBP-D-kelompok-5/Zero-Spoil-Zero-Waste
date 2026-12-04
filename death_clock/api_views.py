"""Endpoint DRF modul Pantry Death Clock (prefiks /api/death-clock/). Diisi oleh: Michael Evan.

    GET    items/                 daftar bahan, filter ?status=&category=&storage=&q=
    POST   items/                 tambah bahan (expiry_date kosong -> perkiraan otomatis)   201
    GET    items/<id>/            detail bahan
    PUT    items/<id>/            ubah semua field (sama dengan form ubah di situs web)
    PATCH  items/<id>/            ubah sebagian field
    DELETE items/<id>/            hapus bahan                                                204
    POST   items/<id>/resurrect/  tandai sudah diolah/dikonsumsi (Resurrected)
    POST   items/<id>/revive/     batalkan tanda itu, bahan kembali ke inventaris aktif
    POST   items/<id>/quantity/   {"delta": 1 | -1 | n}, jumlah dijaga di antara 1-9999
    GET    summary/               jumlah bahan per status untuk kotak ringkasan
    POST   demo-data/             isi 50 bahan contoh, hanya untuk inventaris kosong          201

Aturan akses: data privat per pengguna. Semua endpoint wajib login (403 untuk tamu), dan bahan
milik pengguna lain dibalas 404 supaya keberadaannya tidak bocor, sama seperti situs web.
Request tulis lewat session wajib membawa token CSRF (lihat docs/API_MOBILE.md).

Rate limit request tulis per pengguna sama dengan situs web: 60/menit untuk aksi biasa dan
3/menit untuk data contoh. Kalau terlampaui, DRF membalas 429 dengan header Retry-After.
"""
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from death_clock.forms import FilterForm
from death_clock.models import CRITICAL_DAYS, PantryItem
from death_clock.seed import seed_items
from death_clock.serializers import PantryItemSerializer, QuantityChangeSerializer
from death_clock.views import filter_items


class WriteThrottle(UserRateThrottle):
    """Batas request tulis per pengguna. GET tidak dihitung, jadi memuat ulang daftar selalu boleh."""

    scope = 'death_clock_write'
    rate = '60/min'

    def allow_request(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return super().allow_request(request, view)


class SeedThrottle(WriteThrottle):
    scope = 'death_clock_seed'
    rate = '3/min'  # tiap request membuat 50 bahan


def user_items(request):
    return PantryItem.objects.filter(user=request.user)


def get_user_item(request, pk):
    return get_object_or_404(PantryItem, pk=pk, user=request.user)


def item_response(item, status_code=status.HTTP_200_OK):
    return Response(PantryItemSerializer(item).data, status=status_code)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([WriteThrottle])
def item_list(request):
    """GET: daftar bahan. Tanpa ?status= hanya bahan aktif (belum diolah), sama dengan situs web.

    status: FLATLINING | CRITICAL | STABLE | RESURRECTED
    category: VEG | MEAT | DAIRY | GRAIN | OTHER
    storage: FRIDGE | FREEZER | PANTRY
    q: cari di nama bahan atau catatan

    POST: tambah bahan. Wajib ``name``; field lain memakai bawaan model (kategori Lainnya,
    1 buah, kulkas, dibeli hari ini) dan kedaluwarsa diperkirakan bila tidak diisi.
    """
    if request.method == 'POST':
        serializer = PantryItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = serializer.save(user=request.user)
        return item_response(item, status.HTTP_201_CREATED)

    filter_form = FilterForm(request.query_params)
    if not filter_form.is_valid():
        errors = {
            field: [str(message) for message in messages]
            for field, messages in filter_form.errors.items()
        }
        return Response(errors, status=status.HTTP_400_BAD_REQUEST)

    items = filter_items(user_items(request), filter_form.values)
    return Response(PantryItemSerializer(items, many=True).data)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
@throttle_classes([WriteThrottle])
def item_detail(request, pk):
    item = get_user_item(request, pk)
    if request.method == 'GET':
        return item_response(item)
    if request.method == 'DELETE':
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = PantryItemSerializer(item, data=request.data, partial=request.method == 'PATCH')
    serializer.is_valid(raise_exception=True)
    return item_response(serializer.save())


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([WriteThrottle])
def item_resurrect(request, pk):
    """Idempoten: bahan yang sudah diolah tidak diubah lagi, jadi ketukan ganda aman."""
    item = get_user_item(request, pk)
    if not item.is_resurrected:
        item.resurrect()
    return item_response(item)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([WriteThrottle])
def item_revive(request, pk):
    item = get_user_item(request, pk)
    if item.is_resurrected:
        item.revive()
    return item_response(item)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([WriteThrottle])
def item_quantity(request, pk):
    item = get_user_item(request, pk)
    serializer = QuantityChangeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    item.quantity = max(1, min(9999, item.quantity + serializer.validated_data['delta']))
    item.save(update_fields=['quantity', 'updated_at'])
    return item_response(item)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def summary(request):
    """Angka kotak ringkasan: FLATLINING, CRITICAL, STABLE, RESURRECTED, dan ACTIVE (tiga pertama)."""
    return Response({
        'counts': user_items(request).status_counts(),
        'critical_days': CRITICAL_DAYS,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([SeedThrottle])
def demo_data(request):
    """Sama dengan tombol "Isi data contoh" di situs web: hanya untuk inventaris yang masih kosong."""
    if user_items(request).exists():
        return Response(
            {'detail': 'Data contoh hanya bisa diisi saat inventarismu masih kosong.'},
            status=status.HTTP_409_CONFLICT,
        )
    items = seed_items(request.user)
    return Response(
        {'created': len(items), 'counts': user_items(request).status_counts()},
        status=status.HTTP_201_CREATED,
    )
