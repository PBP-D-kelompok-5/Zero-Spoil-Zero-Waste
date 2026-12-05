"""Route API modul Pantry Death Clock. Di-include di PantryNecromancer/urls.py pada /api/death-clock/."""
from django.urls import path

from death_clock import api_views

app_name = 'death_clock_api'

urlpatterns = [
    path('items/', api_views.item_list, name='item-list'),
    path('items/<int:pk>/', api_views.item_detail, name='item-detail'),
    path('items/<int:pk>/resurrect/', api_views.item_resurrect, name='item-resurrect'),
    path('items/<int:pk>/revive/', api_views.item_revive, name='item-revive'),
    path('items/<int:pk>/quantity/', api_views.item_quantity, name='item-quantity'),
    path('summary/', api_views.summary, name='summary'),
    path('demo-data/', api_views.demo_data, name='demo-data'),
]
