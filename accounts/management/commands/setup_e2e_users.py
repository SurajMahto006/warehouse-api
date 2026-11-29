import os
from django.core.management.base import BaseCommand, CommandError
from accounts.models import User


def validate_password_complexity(password: str, role_name: str) -> None:
    """
    Validates that a password satisfies the assessment compliance requirements:
    - Must be provided (non-empty).
    - Length must be between 12 and 128 characters.
    - Must not contain any whitespace characters.
    Does NOT leak the password value in any error message.
    """
    if not password:
        raise CommandError(
            f"Missing required password for role '{role_name}'. "
            f"Provide EVAL_{role_name.upper()}_PASSWORD or E2E_{role_name.upper()}_PASSWORD environment variable."
        )
    if len(password) < 12 or len(password) > 128:
        raise CommandError(
            f"Password for role '{role_name}' does not meet length requirements. "
            f"Expected between 12 and 128 characters, received {len(password)} characters."
        )
    if any(c.isspace() for c in password):
        raise CommandError(
            f"Password for role '{role_name}' must not contain any whitespace characters."
        )


class Command(BaseCommand):
    help = (
        "Idempotently provisions E2E test users (admin, technician, auditor) "
        "using credentials supplied via environment variables."
    )

    def handle(self, *args, **options):
        # Read admin credentials
        admin_username = os.environ.get("EVAL_ADMIN_USERNAME") or os.environ.get("E2E_ADMIN_USERNAME") or "admin"
        admin_password = os.environ.get("EVAL_ADMIN_PASSWORD") or os.environ.get("E2E_ADMIN_PASSWORD")
        validate_password_complexity(admin_password, "admin")

        # Read technician credentials
        tech_username = os.environ.get("EVAL_TECHNICIAN_USERNAME") or os.environ.get("E2E_TECHNICIAN_USERNAME") or "technician"
        tech_password = os.environ.get("EVAL_TECHNICIAN_PASSWORD") or os.environ.get("E2E_TECHNICIAN_PASSWORD")
        validate_password_complexity(tech_password, "technician")

        # Read auditor credentials
        auditor_username = os.environ.get("EVAL_AUDITOR_USERNAME") or os.environ.get("E2E_AUDITOR_USERNAME") or "auditor"
        auditor_password = os.environ.get("EVAL_AUDITOR_PASSWORD") or os.environ.get("E2E_AUDITOR_PASSWORD")
        validate_password_complexity(auditor_password, "auditor")

        users_config = [
            {
                "username": admin_username,
                "password": admin_password,
                "role": User.Role.ADMIN,
                "first_name": "System",
                "last_name": "Administrator",
                "email": f"{admin_username}@wms.local",
            },
            {
                "username": tech_username,
                "password": tech_password,
                "role": User.Role.TECHNICIAN,
                "first_name": "Field",
                "last_name": "Technician",
                "email": f"{tech_username}@wms.local",
            },
            {
                "username": auditor_username,
                "password": auditor_password,
                "role": User.Role.AUDITOR,
                "first_name": "Lead",
                "last_name": "Auditor",
                "email": f"{auditor_username}@wms.local",
            },
        ]

        for cfg in users_config:
            username = cfg["username"]
            role = cfg["role"]
            user = User.objects.filter(username=username).first()
            if not user:
                user = User(
                    username=username,
                    email=cfg["email"],
                    first_name=cfg["first_name"],
                    last_name=cfg["last_name"],
                    role=role,
                    is_active=True,
                )
                user.set_password(cfg["password"])
                user.save()
                self.stdout.write(self.style.SUCCESS(f"Created user: {username} ({role})"))
            else:
                user.role = role
                user.is_active = True
                user.first_name = cfg["first_name"]
                user.last_name = cfg["last_name"]
                user.email = cfg["email"]
                user.set_password(cfg["password"])
                user.save()
                self.stdout.write(self.style.SUCCESS(f"Updated user: {username} ({role})"))

        self.stdout.write(self.style.SUCCESS("E2E user provisioning completed."))
