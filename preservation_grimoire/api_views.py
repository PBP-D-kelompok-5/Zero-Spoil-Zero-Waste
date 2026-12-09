"""Endpoint DRF modul Preservation Grimoire & Smell Test (prefiks /api/grimoire/)."""
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from preservation_grimoire.models import PreservationGuide
from preservation_grimoire.serializers import PreservationGuideSerializer


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticatedOrReadOnly])
def guide_list(request):
    if request.method == 'GET':
        queryset = (
            PreservationGuide.objects.select_related('author')
            .prefetch_related('upvotes')
            .all()
            .order_by('-created_at')
        )

        category = request.query_params.get('category', '').strip().upper()
        if category:
            queryset = queryset.filter(category=category)

        method = request.query_params.get('method', '').strip()
        if method:
            queryset = queryset.filter(preservation_method__icontains=method)

        q = request.query_params.get('q', '').strip()
        if q:
            queryset = queryset.filter(
                Q(title__icontains=q)
                | Q(preservation_method__icontains=q)
                | Q(content__icontains=q)
            )

        serializer = PreservationGuideSerializer(
            queryset, many=True, context={'request': request}
        )
        return Response(serializer.data)

    # POST: Buat panduan baru (wajib login)
    serializer = PreservationGuideSerializer(
        data=request.data, context={'request': request}
    )
    if serializer.is_valid():
        serializer.save(author=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticatedOrReadOnly])
def guide_detail(request, pk):
    guide = get_object_or_404(
        PreservationGuide.objects.select_related('author').prefetch_related('upvotes'),
        pk=pk,
    )

    if request.method == 'GET':
        serializer = PreservationGuideSerializer(
            guide, context={'request': request}
        )
        return Response(serializer.data)

    # Hanya author yang boleh mengubah atau menghapus
    if guide.author != request.user:
        return Response(
            {'detail': 'Anda tidak memiliki izin untuk mengubah atau menghapus panduan ini.'},
            status=status.HTTP_403_FORBIDDEN,
        )

    if request.method in ('PUT', 'PATCH'):
        serializer = PreservationGuideSerializer(
            guide,
            data=request.data,
            partial=(request.method == 'PATCH'),
            context={'request': request},
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    # DELETE
    guide.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def guide_upvote(request, pk):
    guide = get_object_or_404(PreservationGuide, pk=pk)
    user = request.user

    if guide.upvotes.filter(pk=user.pk).exists():
        guide.upvotes.remove(user)
        upvoted = False
    else:
        guide.upvotes.add(user)
        upvoted = True

    return Response(
        {
            'id': guide.pk,
            'is_upvoted': upvoted,
            'total_upvotes': guide.upvotes.count(),
        },
        status=status.HTTP_200_OK,
    )