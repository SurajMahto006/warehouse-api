from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from accounts.permissions import (
    IsAdminOrReadOnly,
    IsAdminOrTechnicianRole,
    IsAdminRole,
    IsAuditorRole,
    IsTechnicianRole,
)

User = get_user_model()


class AuthenticationAPITests(APITestCase):
    def setUp(self):
        self.password = "StrongPass123!"
        self.admin_user = User.objects.create_user(
            username="test_admin",
            email="admin@test.com",
            password=self.password,
            role=User.Role.ADMIN,
        )
        self.technician_user = User.objects.create_user(
            username="test_technician",
            email="tech@test.com",
            password=self.password,
            role=User.Role.TECHNICIAN,
        )
        self.auditor_user = User.objects.create_user(
            username="test_auditor",
            email="auditor@test.com",
            password=self.password,
            role=User.Role.AUDITOR,
        )
        self.inactive_user = User.objects.create_user(
            username="test_inactive",
            email="inactive@test.com",
            password=self.password,
            role=User.Role.TECHNICIAN,
            is_active=False,
        )

    def test_successful_login(self):
        """Valid credentials return 200, auth token, and user profile."""
        response = self.client.post(
            "/api/auth/login/",
            {"username": "test_admin", "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)
        self.assertIn("user", response.data)
        self.assertEqual(response.data["user"]["username"], "test_admin")
        self.assertEqual(response.data["user"]["role"], "admin")
        # Ensure password or password hash is not exposed
        self.assertNotIn("password", response.data["user"])
        self.assertNotIn("password_hash", response.data["user"])

    def test_invalid_password(self):
        """Invalid password returns 400 Bad Request with error detail."""
        response = self.client.post(
            "/api/auth/login/",
            {"username": "test_admin", "password": "WrongPassword!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("detail", response.data)

    def test_invalid_username(self):
        """Non-existent username returns 400 Bad Request."""
        response = self.client.post(
            "/api/auth/login/",
            {"username": "nonexistent_user", "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_inactive_user_login_rejection(self):
        """Inactive user account login is rejected with 403 Forbidden."""
        response = self.client.post(
            "/api/auth/login/",
            {"username": "test_inactive", "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("inactive", str(response.data).lower())

    def test_authenticated_me_endpoint(self):
        """Authenticated user can retrieve their profile details."""
        token, _ = Token.objects.get_or_create(user=self.technician_user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "test_technician")
        self.assertEqual(response.data["role"], "technician")
        self.assertNotIn("password", response.data)

    def test_unauthenticated_me_endpoint_rejected(self):
        """Unauthenticated requests to /api/auth/me/ receive 401 Unauthorized."""
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_successful_logout_and_token_invalidation(self):
        """Logout invalidates the token so it cannot be reused."""
        token, _ = Token.objects.get_or_create(user=self.auditor_user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        # Verify token works before logout
        me_response = self.client.get("/api/auth/me/")
        self.assertEqual(me_response.status_code, status.HTTP_200_OK)

        # Call logout
        logout_response = self.client.post("/api/auth/logout/")
        self.assertEqual(logout_response.status_code, status.HTTP_200_OK)
        self.assertEqual(logout_response.data["detail"], "Successfully logged out.")

        # Token should now be deleted from database
        self.assertFalse(Token.objects.filter(user=self.auditor_user).exists())

        # Subsequents requests using old token must fail
        subsequent_response = self.client.get("/api/auth/me/")
        self.assertEqual(subsequent_response.status_code, status.HTTP_401_UNAUTHORIZED)


class RolePermissionUnitTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.admin = User.objects.create_user(
            username="perm_admin",
            password="Password123!",
            role=User.Role.ADMIN,
        )
        self.technician = User.objects.create_user(
            username="perm_tech",
            password="Password123!",
            role=User.Role.TECHNICIAN,
        )
        self.auditor = User.objects.create_user(
            username="perm_auditor",
            password="Password123!",
            role=User.Role.AUDITOR,
        )
        self.inactive_admin = User.objects.create_user(
            username="perm_inactive_admin",
            password="Password123!",
            role=User.Role.ADMIN,
            is_active=False,
        )

    def test_is_admin_role_permission(self):
        perm = IsAdminRole()

        req_admin = self.factory.get("/")
        req_admin.user = self.admin
        self.assertTrue(perm.has_permission(req_admin, None))

        req_tech = self.factory.get("/")
        req_tech.user = self.technician
        self.assertFalse(perm.has_permission(req_tech, None))

        req_auditor = self.factory.get("/")
        req_auditor.user = self.auditor
        self.assertFalse(perm.has_permission(req_auditor, None))

        req_inactive = self.factory.get("/")
        req_inactive.user = self.inactive_admin
        self.assertFalse(perm.has_permission(req_inactive, None))

    def test_is_technician_role_permission(self):
        perm = IsTechnicianRole()

        req_tech = self.factory.get("/")
        req_tech.user = self.technician
        self.assertTrue(perm.has_permission(req_tech, None))

        req_admin = self.factory.get("/")
        req_admin.user = self.admin
        self.assertFalse(perm.has_permission(req_admin, None))

        req_auditor = self.factory.get("/")
        req_auditor.user = self.auditor
        self.assertFalse(perm.has_permission(req_auditor, None))

    def test_is_auditor_role_permission(self):
        perm = IsAuditorRole()

        req_auditor = self.factory.get("/")
        req_auditor.user = self.auditor
        self.assertTrue(perm.has_permission(req_auditor, None))

        req_tech = self.factory.get("/")
        req_tech.user = self.technician
        self.assertFalse(perm.has_permission(req_tech, None))

        req_admin = self.factory.get("/")
        req_admin.user = self.admin
        self.assertFalse(perm.has_permission(req_admin, None))

    def test_is_admin_or_technician_role_permission(self):
        perm = IsAdminOrTechnicianRole()

        req_admin = self.factory.get("/")
        req_admin.user = self.admin
        self.assertTrue(perm.has_permission(req_admin, None))

        req_tech = self.factory.get("/")
        req_tech.user = self.technician
        self.assertTrue(perm.has_permission(req_tech, None))

        req_auditor = self.factory.get("/")
        req_auditor.user = self.auditor
        self.assertFalse(perm.has_permission(req_auditor, None))

    def test_is_admin_or_read_only_permission(self):
        perm = IsAdminOrReadOnly()

        # Auditor can read (GET) but not write (POST)
        get_auditor = self.factory.get("/")
        get_auditor.user = self.auditor
        self.assertTrue(perm.has_permission(get_auditor, None))

        post_auditor = self.factory.post("/")
        post_auditor.user = self.auditor
        self.assertFalse(perm.has_permission(post_auditor, None))

        # Admin can read and write
        post_admin = self.factory.post("/")
        post_admin.user = self.admin
        self.assertTrue(perm.has_permission(post_admin, None))


class UserManagementAPITests(APITestCase):
    def setUp(self):
        self.password = "AdminPass123!"
        self.admin = User.objects.create_user(
            username="system_admin",
            email="admin@wms.local",
            password=self.password,
            role=User.Role.ADMIN,
        )
        self.admin_token, _ = Token.objects.get_or_create(user=self.admin)

        self.technician = User.objects.create_user(
            username="tech_worker",
            email="tech@wms.local",
            password=self.password,
            role=User.Role.TECHNICIAN,
        )
        self.technician_token, _ = Token.objects.get_or_create(user=self.technician)

        self.auditor = User.objects.create_user(
            username="audit_inspector",
            email="auditor@wms.local",
            password=self.password,
            role=User.Role.AUDITOR,
        )
        self.auditor_token, _ = Token.objects.get_or_create(user=self.auditor)

    def test_unauthenticated_request_rejected(self):
        """Unauthenticated requests to user management return 401."""
        response = self.client.get("/api/accounts/users/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_technician_cannot_manage_users(self):
        """Technician role receives 403 Forbidden on all management endpoints."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.technician_token.key}")

        list_res = self.client.get("/api/accounts/users/")
        self.assertEqual(list_res.status_code, status.HTTP_403_FORBIDDEN)

        create_res = self.client.post("/api/accounts/users/", {"username": "hack", "password": "pass", "role": "admin"})
        self.assertEqual(create_res.status_code, status.HTTP_403_FORBIDDEN)

        update_res = self.client.patch(f"/api/accounts/users/{self.technician.id}/", {"role": "admin"})
        self.assertEqual(update_res.status_code, status.HTTP_403_FORBIDDEN)

        reset_res = self.client.post(f"/api/accounts/users/{self.technician.id}/reset-password/", {"password": "pass"})
        self.assertEqual(reset_res.status_code, status.HTTP_403_FORBIDDEN)

        deact_res = self.client.post(f"/api/accounts/users/{self.technician.id}/deactivate/")
        self.assertEqual(deact_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_auditor_cannot_manage_users(self):
        """Auditor role receives 403 Forbidden on all management endpoints."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.auditor_token.key}")

        list_res = self.client.get("/api/accounts/users/")
        self.assertEqual(list_res.status_code, status.HTTP_403_FORBIDDEN)

        create_res = self.client.post("/api/accounts/users/", {"username": "hack", "password": "pass", "role": "admin"})
        self.assertEqual(create_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_list_users(self):
        """Admin can list all users and receive safe profile data without passwords."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")

        response = self.client.get("/api/accounts/users/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 3)

        usernames = [u["username"] for u in response.data]
        self.assertIn("system_admin", usernames)
        self.assertIn("tech_worker", usernames)
        self.assertIn("audit_inspector", usernames)

        # Confirm passwords and hashes are strictly excluded
        for user_data in response.data:
            self.assertNotIn("password", user_data)
            self.assertNotIn("password_hash", user_data)
            self.assertIn("id", user_data)
            self.assertIn("username", user_data)
            self.assertIn("email", user_data)
            self.assertIn("role", user_data)
            self.assertIn("is_active", user_data)
            self.assertIn("date_joined", user_data)

    def test_admin_create_user_success(self):
        """Admin can create new user with hashed password and valid role."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")

        payload = {
            "username": "new_technician",
            "password": "SecurePassword123!",
            "email": "newtech@wms.local",
            "first_name": "Alex",
            "last_name": "Rivers",
            "role": "technician",
        }
        response = self.client.post("/api/accounts/users/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["username"], "new_technician")
        self.assertEqual(response.data["role"], "technician")
        self.assertNotIn("password", response.data)

        # Verify password in database is securely hashed
        created_user = User.objects.get(username="new_technician")
        self.assertTrue(created_user.check_password("SecurePassword123!"))
        self.assertNotEqual(created_user.password, "SecurePassword123!")

    def test_create_user_duplicate_username_rejected(self):
        """Creating a user with an existing username is rejected with 400."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")

        payload = {
            "username": "tech_worker",
            "password": "Password123!",
            "role": "technician",
        }
        response = self.client.post("/api/accounts/users/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_user_invalid_role_rejected(self):
        """Creating a user with an invalid role is rejected with 400."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")

        payload = {
            "username": "super_hacker",
            "password": "Password123!",
            "role": "superman",
        }
        response = self.client.post("/api/accounts/users/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_update_user(self):
        """Admin can update user fields and roles."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")

        payload = {
            "first_name": "Updated",
            "last_name": "Tech",
            "role": "auditor",
        }
        response = self.client.patch(f"/api/accounts/users/{self.technician.id}/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["first_name"], "Updated")
        self.assertEqual(response.data["role"], "auditor")

        self.technician.refresh_from_db()
        self.assertEqual(self.technician.first_name, "Updated")
        self.assertEqual(self.technician.role, User.Role.AUDITOR)

    def test_admin_reset_password(self):
        """Admin can reset a user's password; existing tokens are revoked."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")

        # Set new password
        new_pass = "BrandNewSecret999!"
        response = self.client.post(
            f"/api/accounts/users/{self.technician.id}/reset-password/",
            {"password": new_pass},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("reset", response.data["detail"].lower())

        # Old password fails
        self.technician.refresh_from_db()
        self.assertFalse(self.technician.check_password(self.password))
        self.assertTrue(self.technician.check_password(new_pass))

        # Old token was revoked
        self.assertFalse(Token.objects.filter(key=self.technician_token.key).exists())

        # Technician can authenticate with new password
        login_res = self.client.post(
            "/api/auth/login/",
            {"username": "tech_worker", "password": new_pass},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)

    def test_admin_deactivate_and_reactivate_user(self):
        """Admin can deactivate and reactivate a user account safely."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")

        # Deactivate
        deact_res = self.client.post(f"/api/accounts/users/{self.technician.id}/deactivate/")
        self.assertEqual(deact_res.status_code, status.HTTP_200_OK)
        self.assertFalse(deact_res.data["user"]["is_active"])

        self.technician.refresh_from_db()
        self.assertFalse(self.technician.is_active)

        # Deactivated user cannot log in
        login_res = self.client.post(
            "/api/auth/login/",
            {"username": "tech_worker", "password": self.password},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_403_FORBIDDEN)

        # Reactivate
        react_res = self.client.post(f"/api/accounts/users/{self.technician.id}/reactivate/")
        self.assertEqual(react_res.status_code, status.HTTP_200_OK)
        self.assertTrue(react_res.data["user"]["is_active"])

        self.technician.refresh_from_db()
        self.assertTrue(self.technician.is_active)

    def test_last_active_admin_protection(self):
        """Cannot deactivate or demote the last remaining active administrator."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")

        # Attempt to deactivate the sole active admin
        deact_res = self.client.post(f"/api/accounts/users/{self.admin.id}/deactivate/")
        self.assertEqual(deact_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("last active administrator", deact_res.data["detail"].lower())

        # Attempt to demote role away from admin
        patch_res = self.client.patch(
            f"/api/accounts/users/{self.admin.id}/",
            {"role": "technician"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("last active administrator", str(patch_res.data).lower())

        # Now create a second active admin
        second_admin = User.objects.create_user(
            username="admin_two",
            email="admin2@wms.local",
            password=self.password,
            role=User.Role.ADMIN,
        )

        # Now first admin can be deactivated because second_admin exists
        deact_res2 = self.client.post(f"/api/accounts/users/{self.admin.id}/deactivate/")
        self.assertEqual(deact_res2.status_code, status.HTTP_200_OK)

    def test_operation_records_intact_after_deactivation(self):
        """Historical OperationRecord references remain intact when user is deactivated."""
        from warehouse.models import WarehouseLocation, Pallet, OperationRecord

        loc = WarehouseLocation.objects.create(code="B2", row=2, column="B", is_transfer_point=False)
        pallet = Pallet.objects.create(
            pallet_number="PAL-TEST-99",
            barcode="BC-TEST-99",
            item_name="Audit Parts",
            quantity=10,
            location=loc,
            is_active=True,
        )
        record = OperationRecord.objects.create(
            operation_type=OperationRecord.OperationType.LOAD,
            pallet=pallet,
            destination_location=loc,
            performed_by=self.technician,
        )

        # Deactivate technician
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.post(f"/api/accounts/users/{self.technician.id}/deactivate/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify OperationRecord is completely intact
        record.refresh_from_db()
        self.assertEqual(record.performed_by, self.technician)
        self.assertEqual(record.performed_by.username, "tech_worker")
        self.assertFalse(record.performed_by.is_active)

    def test_alias_endpoints(self):
        """Top-level /api/users/ alias functions identically to /api/accounts/users/."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")

        res = self.client.get("/api/users/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(res.data), 3)

