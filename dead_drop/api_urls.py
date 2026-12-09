"""Route API modul The Dead Drop. Di-include di PantryNecromancer/urls.py pada /api/dead-drop/."""
from django.urls import path

from dead_drop import api_views

app_name = 'dead_drop_api'

urlpatterns = [
    path('listings/', api_views.listing_list, name='listing-list'),
    path('listings/<int:pk>/', api_views.listing_detail, name='listing-detail'),
    path('listings/<int:pk>/reserve/', api_views.listing_reserve, name='listing-reserve'),
    path('listings/<int:pk>/cancel/', api_views.listing_cancel, name='listing-cancel'),
    path('listings/<int:pk>/claim/', api_views.listing_claim, name='listing-claim'),
    path('geocode/', api_views.listing_geocode, name='geocode'),
    path('reverse-geocode/', api_views.listing_reverse_geocode, name='reverse-geocode'),
    path('summary/', api_views.listing_summary, name='summary'),
]
