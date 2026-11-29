from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Custom user model for the Warehouse Management System.
    Preserves Django's built-in authentication while adding
    application-level roles (admin, technician, auditor).
    """

    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        TECHNICIAN = "technician", "Technician"
        AUDITOR = "auditor", "Auditor"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.AUDITOR,
        help_text="Application role determining warehouse operation permissions.",
    )

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN

    @property
    def is_technician_role(self) -> bool:
        return self.role == self.Role.TECHNICIAN

    @property
    def is_auditor_role(self) -> bool:
        return self.role == self.Role.AUDITOR

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"
