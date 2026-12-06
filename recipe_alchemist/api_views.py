from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotAuthenticated
from rest_framework.permissions import AllowAny, IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from death_clock.models import PantryItem
from .forms import SaveApiRecipeForm, SearchForm
from .models import Recipe
from .serializers import RecipeSerializer
from .services import SpoonacularError, find_by_ingredients
from .views import local_matches


def _visible(request):
    """Publik, atau milik sendiri bila sudah login."""
    visible = Q(is_public=True)
    if request.user.is_authenticated:
        visible |= Q(user=request.user)
    return visible


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticatedOrReadOnly])
def recipe_list(request):
    context = {'request': request}

    if request.method == 'POST':
        serializer = RecipeSerializer(data=request.data, context=context)
        serializer.is_valid(raise_exception=True)
        serializer.save(user=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    scope = request.query_params.get('scope', 'community')
    if scope == 'mine':
        if not request.user.is_authenticated:
            raise NotAuthenticated('Silakan masuk terlebih dahulu.')
        queryset = Recipe.objects.filter(user=request.user)
    elif scope == 'community':
        queryset = Recipe.objects.filter(is_public=True)
    else:
        return Response({'detail': "Parameter scope harus 'mine' atau 'community'."},
                        status=status.HTTP_400_BAD_REQUEST)

    q = request.query_params.get('q', '').strip()
    if q:
        queryset = queryset.filter(Q(title__icontains=q) | Q(ingredients__icontains=q))

    queryset = queryset.select_related('user')
    return Response(RecipeSerializer(queryset, many=True, context=context).data)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticatedOrReadOnly])
def recipe_detail(request, pk):
    context = {'request': request}

    if request.method == 'GET':
        recipe = get_object_or_404(Recipe.objects.select_related('user').filter(_visible(request)), pk=pk)
        return Response(RecipeSerializer(recipe, context=context).data)

    recipe = get_object_or_404(Recipe, pk=pk, user=request.user)

    if request.method == 'DELETE':
        recipe.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = RecipeSerializer(recipe, data=request.data, partial=request.method == 'PATCH', context=context)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)


def _form_errors(form):
    """Error form Django -> `{field: [pesan]}`, bentuk yang sama dengan error DRF."""
    return {field: [str(error) for error in errors] for field, errors in form.errors.items()}


@api_view(['GET'])
@permission_classes([AllowAny])
def recipe_search(request):
    """Cari resep dari bahan: Spoonacular + resep lokal (koleksi sendiri dan komunitas).

    Kegagalan Spoonacular (kuota habis, tanpa API key) tidak menggagalkan request:
    pesannya ada di `error` dan `local_results` tetap terisi, seperti di halaman web.
    """
    form = SearchForm(request.query_params)
    if not form.is_valid():
        return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)

    names = form.cleaned_data['ingredients'].split(',')
    authenticated = request.user.is_authenticated
    if form.cleaned_data['use_pantry'] and authenticated:
        names += list(PantryItem.objects.filter(user=request.user).active().values_list('name', flat=True))
    max_minutes = form.cleaned_data['max_minutes']
    diet = form.cleaned_data['diet']

    local_results = local_matches(request, names, max_minutes, diet)
    results, error = [], None
    try:
        results = find_by_ingredients(names, max_minutes=max_minutes, diet=diet)
    except SpoonacularError as exc:
        error = str(exc)

    api_ids = {r['id'] for r in results}
    local_results = [r for r in local_results if r.spoonacular_id not in api_ids]
    local_data = RecipeSerializer(local_results, many=True, context={'request': request}).data
    for item, recipe in zip(local_data, local_results):
        item['matched'] = recipe.matched  # bahan yang cocok; hanya ada di hasil pencarian

    saved_ids = []
    if authenticated:
        saved_ids = list(
            Recipe.objects.filter(user=request.user, spoonacular_id__isnull=False)
            .values_list('spoonacular_id', flat=True)
        )
    return Response({'results': results, 'local_results': local_data, 'error': error, 'saved_ids': saved_ids})


@api_view(['POST'])
def recipe_save(request):
    """Simpan resep Spoonacular ke koleksi pengguna (tamu: 403, default proyek `IsAuthenticated`).

    `ingredients` boleh berupa list atau teks dipisah `|` (format form web). 201 bila baru
    disimpan, 200 bila sudah ada di koleksi; keduanya membalas objek resep.
    """
    data = request.data
    ingredients = data.get('ingredients')
    if isinstance(ingredients, (list, tuple)):
        ingredients = '|'.join(str(item).replace('|', '/') for item in ingredients)

    form = SaveApiRecipeForm({
        'spoonacular_id': data.get('spoonacular_id'),
        'title': data.get('title'),
        'source_url': data.get('source_url'),
        'image_url': data.get('image_url'),
        'ingredients': ingredients,
        'cook_time_minutes': data.get('cook_time_minutes'),
    })
    if not form.is_valid():
        return Response(_form_errors(form), status=status.HTTP_400_BAD_REQUEST)

    cleaned = form.cleaned_data
    recipe, created = Recipe.objects.get_or_create(
        user=request.user,
        spoonacular_id=cleaned['spoonacular_id'],
        defaults={**{k: v for k, v in cleaned.items() if k != 'spoonacular_id'},
                  'source': Recipe.Source.SPOONACULAR},
    )
    return Response(RecipeSerializer(recipe, context={'request': request}).data,
                    status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)