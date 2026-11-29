from django.urls import path
from .views import (
    UserListCreateView,
    UserDetailView,
    UserResetPasswordView,
    UserDeactivateView,
    UserReactivateView,
)

urlpatterns = [
    path("users/", UserListCreateView.as_view(), name="user-list-create"),
    path("users/<int:pk>/", UserDetailView.as_view(), name="user-detail"),
    path("users/<int:pk>/reset-password/", UserResetPasswordView.as_view(), name="user-reset-password"),
    path("users/<int:pk>/deactivate/", UserDeactivateView.as_view(), name="user-deactivate"),
    path("users/<int:pk>/reactivate/", UserReactivateView.as_view(), name="user-reactivate"),
]
