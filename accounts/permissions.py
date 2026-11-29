from rest_framework.permissions import BasePermission, SAFE_METHODS
from .models import User


class IsAdminRole(BasePermission):
    """
    Grants access only to authenticated users with the Administrator role.
    Note: Evaluated against user.role, independent of is_staff/is_superuser.
    """
    message = "Administrator privileges are required for this action."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role == User.Role.ADMIN
        )


class IsTechnicianRole(BasePermission):
    """
    Grants access only to authenticated users with the Technician role.
    """
    message = "Technician privileges are required for this action."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role == User.Role.TECHNICIAN
        )


class IsAuditorRole(BasePermission):
    """
    Grants access only to authenticated users with the Auditor role.
    """
    message = "Auditor privileges are required for this action."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role == User.Role.AUDITOR
        )


class IsAdminOrTechnicianRole(BasePermission):
    """
    Grants access to users with either Admin or Technician role.
    Required for warehouse operations such as loading and unloading pallets.
    """
    message = "Administrator or Technician privileges are required for this operation."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role in (User.Role.ADMIN, User.Role.TECHNICIAN)
        )


class IsAdminOrReadOnly(BasePermission):
    """
    Allows safe read methods (GET, HEAD, OPTIONS) to all authenticated users,
    but restricts write operations to users with the Administrator role.
    """
    message = "Administrator privileges are required to modify this resource."

    def has_permission(self, request, view) -> bool:
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role == User.Role.ADMIN
