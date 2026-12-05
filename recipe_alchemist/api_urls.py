from django.urls import path

from . import api_views

urlpatterns = [
    path('', api_views.recipe_list, name='recipe_list'),
    path('search/', api_views.recipe_search, name='recipe_search'),
    path('save/', api_views.recipe_save, name='recipe_save'),
    path('<int:pk>/', api_views.recipe_detail, name='recipe_detail'),
]