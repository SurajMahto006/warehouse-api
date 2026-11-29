"""
URL configuration for core project.
"""
from django.contrib import admin
from django.urls import include, path
from accounts.views import (
    UserListCreateView,
    UserDetailView,
    UserResetPasswordView,
    UserDeactivateView,
    UserReactivateView,
)
from warehouse.views import (
    PalletListView,
    PalletDetailView,
    ShuttleDetailView,
    LoadPalletView,
    UnloadPalletView,
    OccupancyHistoryView,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    # Authentication endpoints (/api/auth/login/, /api/auth/logout/, /api/auth/me/)
    path("api/auth/", include("accounts.urls")),
    # Account user management endpoints (/api/accounts/users/...)
    path("api/accounts/", include("accounts.user_urls")),
    # Warehouse endpoints (/api/warehouse/overview/, /api/warehouse/locations/, /api/warehouse/load/, /api/warehouse/unload/, /api/warehouse/analytics/history/)
    path("api/warehouse/", include("warehouse.urls")),
    # Top-level domain aliases matching PRD Section 9
    path("api/users/", UserListCreateView.as_view(), name="api-users-list-create"),
    path("api/users/<int:pk>/", UserDetailView.as_view(), name="api-users-detail"),
    path("api/users/<int:pk>/reset-password/", UserResetPasswordView.as_view(), name="api-users-reset-password"),
    path("api/users/<int:pk>/deactivate/", UserDeactivateView.as_view(), name="api-users-deactivate"),
    path("api/users/<int:pk>/reactivate/", UserReactivateView.as_view(), name="api-users-reactivate"),
    path("api/pallets/", PalletListView.as_view(), name="api-pallets-list"),
    path("api/pallets/<int:pk>/", PalletDetailView.as_view(), name="api-pallets-detail"),
    path("api/pallets/load/", LoadPalletView.as_view(), name="api-pallets-load"),
    path("api/pallets/unload/", UnloadPalletView.as_view(), name="api-pallets-unload"),
    path("api/shuttle/", ShuttleDetailView.as_view(), name="api-shuttle-detail"),
    path("api/analytics/occupancy-history/", OccupancyHistoryView.as_view(), name="api-analytics-occupancy-history"),
]

