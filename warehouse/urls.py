from django.urls import path
from .views import (
    WarehouseOverviewView,
    WarehouseLocationListView,
    WarehouseLocationDetailView,
    PalletListView,
    PalletDetailView,
    ShuttleDetailView,
    LoadPalletView,
    UnloadPalletView,
    OccupancyHistoryView,
)

urlpatterns = [
    path("", WarehouseOverviewView.as_view(), name="warehouse-overview-root"),
    path("overview/", WarehouseOverviewView.as_view(), name="warehouse-overview"),
    path("locations/", WarehouseLocationListView.as_view(), name="warehouse-locations-list"),
    path("locations/<int:pk>/", WarehouseLocationDetailView.as_view(), name="warehouse-locations-detail"),
    path("pallets/", PalletListView.as_view(), name="warehouse-pallets-list"),
    path("pallets/<int:pk>/", PalletDetailView.as_view(), name="warehouse-pallets-detail"),
    path("shuttle/", ShuttleDetailView.as_view(), name="warehouse-shuttle-detail"),
    # Inventory operations
    path("load/", LoadPalletView.as_view(), name="warehouse-load"),
    path("unload/", UnloadPalletView.as_view(), name="warehouse-unload"),
    # Analytics
    path("analytics/history/", OccupancyHistoryView.as_view(), name="warehouse-analytics-history"),
]
