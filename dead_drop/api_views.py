"""Endpoint DRF modul The Dead Drop (prefiks /api/dead-drop/). Diisi oleh: Joshua.

Checkpoint 1 (wajib sudah jalan, sebaiknya juga di PWS):
    GET    /api/dead-drop/listings/             -> listing_list: Daftar listing ?status=
    POST   /api/dead-drop/listings/             -> listing_list: Buat listing baru (201)
    GET    /api/dead-drop/listings/<id>/        -> listing_detail: Detail listing
    PUT    /api/dead-drop/listings/<id>/        -> listing_detail: Ubah listing (hanya owner, non-claimed)
    PATCH  /api/dead-drop/listings/<id>/        -> listing_detail: Ubah sebagian listing (hanya owner, non-claimed)
    DELETE /api/dead-drop/listings/<id>/        -> listing_detail: Hapus listing (hanya owner, available) (204)
    POST   /api/dead-drop/listings/<id>/reserve/ -> listing_reserve: Buat reservasi
    POST   /api/dead-drop/listings/<id>/cancel/  -> listing_cancel: Batalkan reservasi
    POST   /api/dead-drop/listings/<id>/claim/   -> listing_claim: Tandai sudah diklaim
    GET    /api/dead-drop/geocode/?q=            -> listing_geocode: Pencarian koordinat OpenStreetMap
    GET    /api/dead-drop/reverse-geocode/?lat=&lon= -> listing_reverse_geocode: Alamat dari koordinat GPS
    GET    /api/dead-drop/summary/               -> listing_summary: Jumlah listing per status

Aturan bersama (lihat docs/API_MOBILE.md):
- Pakai pola fungsi @api_view seperti Tutorial 07; route didaftarkan di api_urls.py modul ini.
- Default proyek: SessionAuthentication + IsAuthenticated (REST_FRAMEWORK di settings.py).
- Akses data: Listing boleh dibaca tamu: tulis @permission_classes([IsAuthenticatedOrReadOnly])
    (atau AllowAny untuk view yang hanya GET). Ubah/hapus hanya oleh owner.
- Jangan pakai @csrf_exempt. Request tulis dari Flutter membawa token CSRF (docs/API_MOBILE.md).
- Error memakai format bawaan DRF: {"detail": "..."} atau {"nama_field": ["pesan"]}.
"""
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from dead_drop.models import FoodListing, ListingStatus
from dead_drop.serializers import FoodListingSerializer
from dead_drop.views import lookup_location, reverse_lookup_location


def visible_listings_for(user):
    """Match the web board's visibility: available is public; other states are private."""
    queryset = FoodListing.objects.all()
    if not user.is_authenticated:
        return queryset.filter(status=ListingStatus.AVAILABLE)

    return queryset.filter(
        Q(status=ListingStatus.AVAILABLE)
        | (
            Q(status__in=(ListingStatus.RESERVED, ListingStatus.CLAIMED))
            & (Q(owner=user) | Q(reserved_by=user))
        )
    )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticatedOrReadOnly])
def listing_list(request):
    if request.method == "POST":
        serializer = FoodListingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        listing = serializer.save(owner=request.user)
        return Response(
            FoodListingSerializer(listing).data,
            status=status.HTTP_201_CREATED,
        )

    queryset = visible_listings_for(request.user).select_related("owner", "reserved_by")
    requested_status = request.query_params.get("status", "").strip().lower()

    if requested_status:
        if requested_status not in ListingStatus.values:
            return Response(
                {"detail": "Status listing tidak dikenal."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        queryset = queryset.filter(status=requested_status)

    serializer = FoodListingSerializer(queryset, many=True)
    return Response(serializer.data)


@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([IsAuthenticatedOrReadOnly])
def listing_detail(request, pk):
    listing = get_object_or_404(
        visible_listings_for(request.user).select_related("owner", "reserved_by"),
        pk=pk,
    )
    if request.method == "GET":
        return Response(FoodListingSerializer(listing).data)

    if listing.owner_id != request.user.pk:
        message = (
            "Hanya pemilik yang dapat menghapus listing ini."
            if request.method == "DELETE"
            else "Hanya pemilik yang dapat mengubah listing ini."
        )
        return Response({"detail": message}, status=status.HTTP_403_FORBIDDEN)

    if request.method == "DELETE":
        if listing.status != ListingStatus.AVAILABLE:
            return Response(
                {"detail": "Hanya listing yang masih tersedia yang dapat dihapus."},
                status=status.HTTP_409_CONFLICT,
            )
        deleted_count, _ = FoodListing.objects.filter(
            pk=pk,
            owner=request.user,
            status=ListingStatus.AVAILABLE,
        ).delete()
        if not deleted_count:
            return Response(
                {"detail": "Listing ini sudah berubah dan tidak dapat dihapus."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    if listing.status == ListingStatus.CLAIMED:
        return Response(
            {"detail": "Listing yang sudah diklaim tidak dapat diubah."},
            status=status.HTTP_409_CONFLICT,
        )

    serializer = FoodListingSerializer(
        listing,
        data=request.data,
        partial=request.method == "PATCH",
    )
    serializer.is_valid(raise_exception=True)
    updated_listing = serializer.save()
    return Response(FoodListingSerializer(updated_listing).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def listing_reserve(request, pk):
    listing = get_object_or_404(visible_listings_for(request.user), pk=pk)

    if listing.owner_id == request.user.pk:
        return Response(
            {"detail": "Pemilik tidak dapat mereservasi makanannya sendiri."},
            status=status.HTTP_403_FORBIDDEN,
        )

    updated_count = (
        FoodListing.objects.filter(pk=pk, status=ListingStatus.AVAILABLE)
        .exclude(owner=request.user)
        .update(
            status=ListingStatus.RESERVED,
            reserved_by=request.user,
            updated_at=timezone.now(),
        )
    )
    if not updated_count:
        return Response(
            {"detail": "Makanan ini tidak tersedia untuk direservasi."},
            status=status.HTTP_409_CONFLICT,
        )

    listing.refresh_from_db()
    return Response(FoodListingSerializer(listing).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def listing_cancel(request, pk):
    listing = get_object_or_404(visible_listings_for(request.user), pk=pk)

    if request.user.pk not in (listing.owner_id, listing.reserved_by_id):
        return Response(
            {"detail": "Kamu tidak berhak membatalkan reservasi ini."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if listing.status != ListingStatus.RESERVED:
        return Response(
            {"detail": "Hanya reservasi aktif yang dapat dibatalkan."},
            status=status.HTTP_409_CONFLICT,
        )

    updated_count = (
        FoodListing.objects.filter(pk=pk, status=ListingStatus.RESERVED)
        .filter(Q(owner=request.user) | Q(reserved_by=request.user))
        .update(
            status=ListingStatus.AVAILABLE,
            reserved_by=None,
            updated_at=timezone.now(),
        )
    )
    if not updated_count:
        return Response(
            {"detail": "Reservasi ini sudah berubah dan tidak dapat dibatalkan."},
            status=status.HTTP_409_CONFLICT,
        )

    listing.refresh_from_db()
    return Response(FoodListingSerializer(listing).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def listing_claim(request, pk):
    listing = get_object_or_404(visible_listings_for(request.user), pk=pk)

    if listing.owner_id != request.user.pk:
        return Response(
            {"detail": "Hanya pemilik yang dapat menandai makanan sebagai diklaim."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if listing.status != ListingStatus.RESERVED:
        return Response(
            {"detail": "Hanya reservasi aktif yang dapat ditandai sebagai diklaim."},
            status=status.HTTP_409_CONFLICT,
        )

    now = timezone.now()
    updated_count = (
        FoodListing.objects.filter(
            pk=pk,
            owner=request.user,
            status=ListingStatus.RESERVED,
        ).update(
            status=ListingStatus.CLAIMED,
            updated_at=now,
            claimed_at=now,
        )
    )
    if not updated_count:
        return Response(
            {"detail": "Listing ini sudah berubah dan tidak dapat ditandai sebagai diklaim."},
            status=status.HTTP_409_CONFLICT,
        )

    listing.refresh_from_db()
    return Response(FoodListingSerializer(listing).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def listing_geocode(request):
    result, error, status_code = lookup_location(request.query_params.get("q", ""))
    if error is not None:
        return Response({"detail": error}, status=status_code)
    return Response(result, status=status_code)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def listing_reverse_geocode(request):
    result, error, status_code = reverse_lookup_location(
        request.query_params.get("lat", ""),
        request.query_params.get("lon", ""),
    )
    if error is not None:
        return Response({"detail": error}, status=status_code)
    return Response(result, status=status_code)


@api_view(["GET"])
@permission_classes([AllowAny])
def listing_summary(request):
    counts = {status_value: 0 for status_value in ListingStatus.values}
    rows = (
        visible_listings_for(request.user)
        .values("status")
        .annotate(total=Count("id"))
    )
    for row in rows:
        counts[row["status"]] = row["total"]
    return Response({"counts": counts})
