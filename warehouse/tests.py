from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from warehouse.models import WarehouseLocation, Pallet, Shuttle, OperationRecord, OccupancySnapshot
from datetime import timedelta, date
from django.utils import timezone

User = get_user_model()


class WarehouseReadAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_warehouse")

        cls.password = "WarehouseTestPass123!"
        cls.admin_user = User.objects.create_user(
            username="wh_admin",
            password=cls.password,
            role=User.Role.ADMIN,
        )
        cls.tech_user = User.objects.create_user(
            username="wh_tech",
            password=cls.password,
            role=User.Role.TECHNICIAN,
        )
        cls.auditor_user = User.objects.create_user(
            username="wh_auditor",
            password=cls.password,
            role=User.Role.AUDITOR,
        )

        cls.admin_token, _ = Token.objects.get_or_create(user=cls.admin_user)
        cls.tech_token, _ = Token.objects.get_or_create(user=cls.tech_user)
        cls.auditor_token, _ = Token.objects.get_or_create(user=cls.auditor_user)

    def setUp(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.tech_token.key}")

    def test_overview_empty_warehouse(self):
        """Empty warehouse returns 25 total, 1 transfer point, 24 storage, 0 occupied, 24 free, 0%."""
        response = self.client.get("/api/warehouse/overview/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data["total_locations"], 25)
        self.assertEqual(data["transfer_points"], 1)
        self.assertEqual(data["total_storage_locations"], 24)
        self.assertEqual(data["occupied_locations"], 0)
        self.assertEqual(data["free_locations"], 24)
        self.assertEqual(data["occupancy_percentage"], 0.0)

    def test_overview_with_occupied_locations(self):
        """Occupied locations correctly increment occupied count and utilization percentage."""
        loc_b1 = WarehouseLocation.objects.get(code="B1")
        loc_c2 = WarehouseLocation.objects.get(code="C2")

        Pallet.objects.create(
            pallet_number="PAL-READ-01",
            barcode="BC-READ-0001",
            item_name="Solar Panels",
            quantity=10,
            location=loc_b1,
            is_active=True,
        )
        Pallet.objects.create(
            pallet_number="PAL-READ-02",
            barcode="BC-READ-0002",
            item_name="Inverters",
            quantity=5,
            location=loc_c2,
            is_active=True,
        )

        response = self.client.get("/api/warehouse/overview/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["occupied_locations"], 2)
        self.assertEqual(response.data["free_locations"], 22)
        self.assertEqual(response.data["occupancy_percentage"], 8.33)

    def test_locations_list_returns_25_items(self):
        """Location list endpoint returns exactly 25 grid locations."""
        response = self.client.get("/api/warehouse/locations/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 25)

    def test_a1_transfer_point_identification(self):
        """A1 is uniquely identified as the transfer point and has is_transfer_point=True."""
        response = self.client.get("/api/warehouse/locations/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        a1_items = [loc for loc in response.data if loc["code"] == "A1"]
        self.assertEqual(len(a1_items), 1)
        a1 = a1_items[0]
        self.assertTrue(a1["is_transfer_point"])
        self.assertEqual(a1["row"], 1)
        self.assertEqual(a1["column"], "A")

        other_locs = [loc for loc in response.data if loc["code"] != "A1"]
        self.assertEqual(len(other_locs), 24)
        for loc in other_locs:
            self.assertFalse(loc["is_transfer_point"])

    def test_location_occupancy_and_pallet_details(self):
        """Occupied location returns is_occupied=True and embedded pallet object."""
        loc_d3 = WarehouseLocation.objects.get(code="D3")
        pallet = Pallet.objects.create(
            pallet_number="PAL-READ-03",
            barcode="BC-READ-0003",
            item_name="Steel Rods",
            quantity=25,
            location=loc_d3,
            is_active=True,
        )

        list_response = self.client.get("/api/warehouse/locations/")
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        d3_in_list = next(loc for loc in list_response.data if loc["code"] == "D3")
        self.assertTrue(d3_in_list["is_occupied"])
        self.assertIsNotNone(d3_in_list["pallet"])
        self.assertEqual(d3_in_list["pallet"]["pallet_number"], "PAL-READ-03")

        detail_response = self.client.get(f"/api/warehouse/locations/{loc_d3.id}/")
        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)
        self.assertTrue(detail_response.data["is_occupied"])
        self.assertEqual(detail_response.data["pallet"]["pallet_number"], "PAL-READ-03")

    def test_free_location_returns_no_pallet(self):
        """Free storage location returns is_occupied=False and pallet=None."""
        loc_e5 = WarehouseLocation.objects.get(code="E5")
        response = self.client.get(f"/api/warehouse/locations/{loc_e5.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_occupied"])
        self.assertIsNone(response.data["pallet"])

    def test_pallet_listing_excludes_unloaded(self):
        """Normal pallet listing returns active pallets only; unloaded pallets are excluded."""
        loc_a2 = WarehouseLocation.objects.get(code="A2")
        Pallet.objects.create(
            pallet_number="PAL-ACTIVE",
            barcode="BC-ACTIVE",
            item_name="Copper Cables",
            quantity=15,
            location=loc_a2,
            is_active=True,
        )
        Pallet.objects.create(
            pallet_number="PAL-UNLOADED",
            barcode="BC-UNLOADED",
            item_name="Delivered Goods",
            quantity=30,
            location=None,
            is_active=False,
        )

        response = self.client.get("/api/warehouse/pallets/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        pallet_numbers = [p["pallet_number"] for p in response.data]
        self.assertIn("PAL-ACTIVE", pallet_numbers)
        self.assertNotIn("PAL-UNLOADED", pallet_numbers)

    def test_pallet_detail_endpoint(self):
        """Active pallet details can be retrieved by ID."""
        loc_b4 = WarehouseLocation.objects.get(code="B4")
        pallet = Pallet.objects.create(
            pallet_number="PAL-DETAIL-01",
            barcode="BC-DETAIL-01",
            item_name="Circuit Boards",
            quantity=50,
            location=loc_b4,
            is_active=True,
        )

        response = self.client.get(f"/api/warehouse/pallets/{pallet.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["pallet_number"], "PAL-DETAIL-01")
        self.assertEqual(response.data["location_code"], "B4")

    def test_shuttle_endpoint(self):
        """Shuttle endpoint retrieves current shuttle info without creating duplicates."""
        initial_count = Shuttle.objects.count()
        response = self.client.get("/api/warehouse/shuttle/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["identifier"], "SHUTTLE-01")
        self.assertEqual(response.data["status"], "idle")
        self.assertEqual(response.data["battery_percentage"], 100)
        self.assertEqual(Shuttle.objects.count(), initial_count)

    def test_shuttle_not_found(self):
        """If no shuttle exists, returns 404 rather than silently creating one."""
        Shuttle.objects.all().delete()
        response = self.client.get("/api/warehouse/shuttle/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(Shuttle.objects.count(), 0)

    def test_role_access_admin_technician_auditor(self):
        """All three authenticated roles can read warehouse information."""
        endpoints = [
            "/api/warehouse/overview/",
            "/api/warehouse/locations/",
            "/api/warehouse/pallets/",
        ]

        for token in [self.admin_token, self.tech_token, self.auditor_token]:
            self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
            for endpoint in endpoints:
                resp = self.client.get(endpoint)
                self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_unauthenticated_requests_rejected(self):
        """Unauthenticated requests to read endpoints receive 401 Unauthorized."""
        self.client.credentials()
        endpoints = [
            "/api/warehouse/overview/",
            "/api/warehouse/locations/",
            "/api/warehouse/pallets/",
            "/api/warehouse/shuttle/",
        ]
        for endpoint in endpoints:
            response = self.client.get(endpoint)
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_read_endpoints_do_not_modify_state(self):
        """GET requests do not alter warehouse locations, pallets, or shuttle records."""
        loc_count_before = WarehouseLocation.objects.count()
        pallet_count_before = Pallet.objects.count()

        self.client.get("/api/warehouse/overview/")
        self.client.get("/api/warehouse/locations/")
        self.client.get("/api/warehouse/pallets/")
        self.client.get("/api/warehouse/shuttle/")

        self.assertEqual(WarehouseLocation.objects.count(), loc_count_before)
        self.assertEqual(Pallet.objects.count(), pallet_count_before)


class WarehouseOperationAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_warehouse")

        cls.password = "WarehouseOpPass123!"
        cls.admin_user = User.objects.create_user(
            username="op_admin",
            password=cls.password,
            role=User.Role.ADMIN,
        )
        cls.tech_user = User.objects.create_user(
            username="op_tech",
            password=cls.password,
            role=User.Role.TECHNICIAN,
        )
        cls.auditor_user = User.objects.create_user(
            username="op_auditor",
            password=cls.password,
            role=User.Role.AUDITOR,
        )

        cls.admin_token, _ = Token.objects.get_or_create(user=cls.admin_user)
        cls.tech_token, _ = Token.objects.get_or_create(user=cls.tech_user)
        cls.auditor_token, _ = Token.objects.get_or_create(user=cls.auditor_user)

    def setUp(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.tech_token.key}")

    # ==========================
    # LOADING TESTS
    # ==========================

    def test_load_pallet_success(self):
        """Technician successfully loads a pallet; creates pallet and operation record."""
        payload = {
            "pallet_number": "PAL-LOAD-01",
            "barcode": "BC-LOAD-0001",
            "item_name": "Lithium Batteries",
            "quantity": 12,
            "destination_location": "B2",
        }
        response = self.client.post("/api/warehouse/load/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["pallet"]["pallet_number"], "PAL-LOAD-01")
        self.assertEqual(response.data["pallet"]["location_code"], "B2")
        self.assertEqual(response.data["operation"]["operation_type"], "LOAD")
        self.assertEqual(response.data["operation"]["source_location"], "A1")
        self.assertEqual(response.data["operation"]["destination_location"], "B2")
        self.assertEqual(response.data["operation"]["performed_by"], "op_tech")

        # Database assertions
        pallet = Pallet.objects.get(pallet_number="PAL-LOAD-01")
        self.assertTrue(pallet.is_active)
        self.assertEqual(pallet.location.code, "B2")
        self.assertTrue(OperationRecord.objects.filter(pallet=pallet, operation_type="LOAD").exists())

    def test_load_pallet_admin_success(self):
        """Administrator can also successfully load pallets."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        payload = {
            "pallet_number": "PAL-ADMIN-01",
            "barcode": "BC-ADMIN-0001",
            "item_name": "Microchips",
            "quantity": 100,
            "destination_location": "C3",
        }
        response = self.client.post("/api/warehouse/load/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_load_pallet_auditor_forbidden(self):
        """Auditor role receives 403 Forbidden when attempting to load pallets."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.auditor_token.key}")
        payload = {
            "pallet_number": "PAL-AUDITOR-01",
            "barcode": "BC-AUDITOR-0001",
            "item_name": "Test Items",
            "quantity": 1,
            "destination_location": "D4",
        }
        response = self.client.post("/api/warehouse/load/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Pallet.objects.filter(pallet_number="PAL-AUDITOR-01").exists())

    def test_load_pallet_unauthenticated_rejected(self):
        """Unauthenticated requests to load receive 401 Unauthorized."""
        self.client.credentials()
        payload = {
            "pallet_number": "PAL-NOAUTH-01",
            "barcode": "BC-NOAUTH-0001",
            "item_name": "Test Items",
            "quantity": 1,
            "destination_location": "D4",
        }
        response = self.client.post("/api/warehouse/load/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_load_pallet_destination_a1_rejected(self):
        """Transfer Point A1 cannot be used as a permanent storage destination."""
        payload = {
            "pallet_number": "PAL-A1-FAIL",
            "barcode": "BC-A1-FAIL",
            "item_name": "Test Items",
            "quantity": 10,
            "destination_location": "A1",
        }
        response = self.client.post("/api/warehouse/load/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("A1", str(response.data))

    def test_load_pallet_destination_occupied_rejected(self):
        """Attempting to load into an already occupied storage location is rejected."""
        loc_b3 = WarehouseLocation.objects.get(code="B3")
        Pallet.objects.create(
            pallet_number="PAL-EXISTING",
            barcode="BC-EXISTING",
            item_name="Existing Stock",
            quantity=5,
            location=loc_b3,
            is_active=True,
        )

        payload = {
            "pallet_number": "PAL-NEW-SAME-LOC",
            "barcode": "BC-NEW-SAME-LOC",
            "item_name": "New Stock",
            "quantity": 5,
            "destination_location": "B3",
        }
        response = self.client.post("/api/warehouse/load/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("already occupied", str(response.data).lower())

    def test_load_pallet_duplicate_pallet_number_rejected(self):
        """Duplicate pallet numbers are rejected."""
        loc_b4 = WarehouseLocation.objects.get(code="B4")
        Pallet.objects.create(
            pallet_number="PAL-DUP-NUM",
            barcode="BC-ORIG-01",
            item_name="Stock 1",
            quantity=5,
            location=loc_b4,
            is_active=True,
        )

        payload = {
            "pallet_number": "PAL-DUP-NUM",
            "barcode": "BC-DIFFERENT-02",
            "item_name": "Stock 2",
            "quantity": 5,
            "destination_location": "B5",
        }
        response = self.client.post("/api/warehouse/load/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("already exists", str(response.data).lower())

    def test_load_pallet_duplicate_barcode_rejected(self):
        """Duplicate barcodes are rejected."""
        loc_c4 = WarehouseLocation.objects.get(code="C4")
        Pallet.objects.create(
            pallet_number="PAL-UNIQUE-01",
            barcode="BC-DUP-CODE",
            item_name="Stock 1",
            quantity=5,
            location=loc_c4,
            is_active=True,
        )

        payload = {
            "pallet_number": "PAL-UNIQUE-02",
            "barcode": "BC-DUP-CODE",
            "item_name": "Stock 2",
            "quantity": 5,
            "destination_location": "C5",
        }
        response = self.client.post("/api/warehouse/load/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("already exists", str(response.data).lower())

    def test_load_pallet_invalid_or_zero_quantity_rejected(self):
        """Quantities must be positive integers >= 1."""
        for invalid_qty in [0, -5]:
            payload = {
                "pallet_number": f"PAL-QTY-{invalid_qty}",
                "barcode": f"BC-QTY-{invalid_qty}",
                "item_name": "Stock",
                "quantity": invalid_qty,
                "destination_location": "D1",
            }
            response = self.client.post("/api/warehouse/load/", payload, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_load_pallet_nonexistent_destination_rejected(self):
        """Destination code not matching warehouse grid receives 404 Not Found."""
        payload = {
            "pallet_number": "PAL-NONEXIST",
            "barcode": "BC-NONEXIST",
            "item_name": "Stock",
            "quantity": 10,
            "destination_location": "Z9",
        }
        response = self.client.post("/api/warehouse/load/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # ==========================
    # UNLOADING TESTS
    # ==========================

    def test_unload_pallet_by_id_success(self):
        """Unloading by pallet_id marks pallet inactive, sets location null, and logs operation."""
        loc_d2 = WarehouseLocation.objects.get(code="D2")
        pallet = Pallet.objects.create(
            pallet_number="PAL-UNLOAD-01",
            barcode="BC-UNLOAD-0001",
            item_name="Transformers",
            quantity=8,
            location=loc_d2,
            is_active=True,
        )

        response = self.client.post(
            "/api/warehouse/unload/",
            {"pallet_id": pallet.id},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["pallet"]["is_active"])
        self.assertIsNone(response.data["pallet"]["location"])
        self.assertEqual(response.data["operation"]["operation_type"], "UNLOAD")
        self.assertEqual(response.data["operation"]["source_location"], "D2")
        self.assertEqual(response.data["operation"]["destination_location"], "A1")

        # Database state verification
        pallet.refresh_from_db()
        self.assertFalse(pallet.is_active)
        self.assertIsNone(pallet.location)

        # Storage location D2 is now available
        loc_d2.refresh_from_db()
        self.assertFalse(loc_d2.is_occupied)

    def test_unload_pallet_by_location_code_success(self):
        """Unloading by location_code frees the location and records UNLOAD audit record."""
        loc_e2 = WarehouseLocation.objects.get(code="E2")
        pallet = Pallet.objects.create(
            pallet_number="PAL-UNLOAD-02",
            barcode="BC-UNLOAD-0002",
            item_name="Sensors",
            quantity=14,
            location=loc_e2,
            is_active=True,
        )

        response = self.client.post(
            "/api/warehouse/unload/",
            {"location_code": "E2"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["pallet"]["pallet_number"], "PAL-UNLOAD-02")
        self.assertFalse(response.data["pallet"]["is_active"])

        loc_e2.refresh_from_db()
        self.assertFalse(loc_e2.is_occupied)

    def test_unload_pallet_repeated_rejected(self):
        """Attempting to unload an already unloaded pallet is rejected."""
        loc_e3 = WarehouseLocation.objects.get(code="E3")
        pallet = Pallet.objects.create(
            pallet_number="PAL-UNLOAD-TWICE",
            barcode="BC-UNLOAD-TWICE",
            item_name="Items",
            quantity=5,
            location=loc_e3,
            is_active=True,
        )

        # First unload succeeds
        first_resp = self.client.post("/api/warehouse/unload/", {"pallet_id": pallet.id}, format="json")
        self.assertEqual(first_resp.status_code, status.HTTP_200_OK)

        # Second unload fails
        second_resp = self.client.post("/api/warehouse/unload/", {"pallet_id": pallet.id}, format="json")
        self.assertEqual(second_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("already unloaded", str(second_resp.data).lower())

    def test_unload_pallet_auditor_forbidden(self):
        """Auditor role receives 403 Forbidden when attempting to unload pallets."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.auditor_token.key}")
        loc_e4 = WarehouseLocation.objects.get(code="E4")
        pallet = Pallet.objects.create(
            pallet_number="PAL-AUDITOR-UNLOAD",
            barcode="BC-AUDITOR-UNLOAD",
            item_name="Items",
            quantity=5,
            location=loc_e4,
            is_active=True,
        )

        response = self.client.post("/api/warehouse/unload/", {"pallet_id": pallet.id}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Pallet must remain active
        pallet.refresh_from_db()
        self.assertTrue(pallet.is_active)

    def test_unload_pallet_unauthenticated_rejected(self):
        """Unauthenticated requests to unload receive 401 Unauthorized."""
        self.client.credentials()
        response = self.client.post("/api/warehouse/unload/", {"location_code": "B1"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unload_pallet_invalid_location_and_nonexistent_pallet(self):
        """Nonexistent pallet ID or location code returns 404 Not Found."""
        resp_id = self.client.post("/api/warehouse/unload/", {"pallet_id": 999999}, format="json")
        self.assertEqual(resp_id.status_code, status.HTTP_404_NOT_FOUND)

        resp_loc = self.client.post("/api/warehouse/unload/", {"location_code": "Z9"}, format="json")
        self.assertEqual(resp_loc.status_code, status.HTTP_404_NOT_FOUND)

    def test_unload_transfer_point_a1_rejected(self):
        """Transfer Point A1 cannot be unloaded."""
        response = self.client.post("/api/warehouse/unload/", {"location_code": "A1"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("transfer point", str(response.data).lower())

    def test_unload_empty_location_rejected(self):
        """Attempting to unload an available location returns 404 Not Found."""
        loc_c1 = WarehouseLocation.objects.get(code="C1")
        self.assertFalse(loc_c1.is_occupied)

        response = self.client.post("/api/warehouse/unload/", {"location_code": "C1"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("no active pallet", str(response.data).lower())

    # ==========================
    # INTEGRITY & TRANSACTION TESTS
    # ==========================

    def test_overview_updates_immediately_after_load_and_unload(self):
        """Occupancy statistics update dynamically after load and unload operations."""
        initial_overview = self.client.get("/api/warehouse/overview/").data
        initial_occupied = initial_overview["occupied_locations"]

        # Load a pallet into D5
        load_payload = {
            "pallet_number": "PAL-STAT-01",
            "barcode": "BC-STAT-0001",
            "item_name": "Test Stat Items",
            "quantity": 20,
            "destination_location": "D5",
        }
        load_resp = self.client.post("/api/warehouse/load/", load_payload, format="json")
        self.assertEqual(load_resp.status_code, status.HTTP_201_CREATED)

        overview_after_load = self.client.get("/api/warehouse/overview/").data
        self.assertEqual(overview_after_load["occupied_locations"], initial_occupied + 1)
        self.assertEqual(overview_after_load["free_locations"], 24 - (initial_occupied + 1))

        # Unload the pallet from D5
        unload_resp = self.client.post("/api/warehouse/unload/", {"location_code": "D5"}, format="json")
        self.assertEqual(unload_resp.status_code, status.HTTP_200_OK)

        overview_after_unload = self.client.get("/api/warehouse/overview/").data
        self.assertEqual(overview_after_unload["occupied_locations"], initial_occupied)
        self.assertEqual(overview_after_unload["free_locations"], 24 - initial_occupied)

    def test_failed_load_does_not_leave_partial_records(self):
        """Failed load operations do not leave stray pallets or operation records."""
        initial_pallets = Pallet.objects.count()
        initial_ops = OperationRecord.objects.count()

        # Attempt to load with duplicate pallet number
        loc_d4 = WarehouseLocation.objects.get(code="D4")
        Pallet.objects.create(
            pallet_number="PAL-EXIST-INT",
            barcode="BC-EXIST-INT",
            item_name="Item",
            quantity=5,
            location=loc_d4,
            is_active=True,
        )

        fail_payload = {
            "pallet_number": "PAL-EXIST-INT",
            "barcode": "BC-NEW-INT",
            "item_name": "New Item",
            "quantity": 5,
            "destination_location": "E1",
        }
        resp = self.client.post("/api/warehouse/load/", fail_payload, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

        # No extra records created beyond the single setup pallet
        self.assertEqual(Pallet.objects.count(), initial_pallets + 1)
        self.assertEqual(OperationRecord.objects.count(), initial_ops)
        self.assertFalse(WarehouseLocation.objects.get(code="E1").is_occupied)



class WarehouseAnalyticsAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_warehouse")

        cls.password = "AnalyticsPass123!"
        cls.admin_user = User.objects.create_user(
            username="analytics_admin",
            password=cls.password,
            role=User.Role.ADMIN,
        )
        cls.tech_user = User.objects.create_user(
            username="analytics_tech",
            password=cls.password,
            role=User.Role.TECHNICIAN,
        )
        cls.auditor_user = User.objects.create_user(
            username="analytics_auditor",
            password=cls.password,
            role=User.Role.AUDITOR,
        )

        cls.admin_token, _ = Token.objects.get_or_create(user=cls.admin_user)
        cls.tech_token, _ = Token.objects.get_or_create(user=cls.tech_user)
        cls.auditor_token, _ = Token.objects.get_or_create(user=cls.auditor_user)

    def setUp(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.auditor_token.key}")

    def test_authenticated_access_all_three_roles(self):
        """Admin, Technician, and Auditor can all access occupancy history."""
        for token in [self.admin_token, self.tech_token, self.auditor_token]:
            self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
            response = self.client.get("/api/warehouse/analytics/history/")
            self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_unauthenticated_request_rejected(self):
        """Unauthenticated requests receive 401 Unauthorized."""
        self.client.credentials()
        response = self.client.get("/api/warehouse/analytics/history/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_both_url_paths_return_equivalent_results(self):
        """Primary and top-level alias endpoints return equivalent data."""
        resp1 = self.client.get("/api/warehouse/analytics/history/")
        resp2 = self.client.get("/api/analytics/occupancy-history/")
        self.assertEqual(resp1.status_code, status.HTTP_200_OK)
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        self.assertEqual(resp1.data, resp2.data)

    def test_correct_response_fields_and_types(self):
        """Response items contain all required fields with proper types."""
        response = self.client.get("/api/warehouse/analytics/history/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreater(len(response.data), 0)

        first = response.data[0]
        self.assertIn("id", first)
        self.assertIsInstance(first["id"], int)
        self.assertIn("date", first)
        self.assertIsInstance(first["date"], str)
        self.assertIn("total_capacity", first)
        self.assertEqual(first["total_capacity"], 24)
        self.assertIn("occupied_count", first)
        self.assertIsInstance(first["occupied_count"], int)
        self.assertIn("free_count", first)
        self.assertIsInstance(first["free_count"], int)
        self.assertIn("utilization_percentage", first)
        self.assertIsInstance(first["utilization_percentage"], (int, float))
        self.assertIn("is_sample", first)
        self.assertIsInstance(first["is_sample"], bool)

    def test_seven_snapshots_returned_in_ascending_date_order(self):
        """Returns 7 daily snapshots ordered by date ascending."""
        response = self.client.get("/api/warehouse/analytics/history/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 7)

        dates = [item["date"] for item in response.data]
        self.assertEqual(dates, sorted(dates))

    def test_capacity_and_count_consistency(self):
        """Storage locations sum to 24 for all records."""
        response = self.client.get("/api/warehouse/analytics/history/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        for item in response.data:
            self.assertEqual(item["total_capacity"], 24)
            self.assertEqual(item["occupied_count"] + item["free_count"], 24)
            self.assertGreaterEqual(item["occupied_count"], 0)
            self.assertLessEqual(item["occupied_count"], 24)

    def test_utilization_calculation(self):
        """Utilization percentage matches occupied_count / 24 * 100."""
        response = self.client.get("/api/warehouse/analytics/history/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        for item in response.data:
            expected_util = round((item["occupied_count"] / 24) * 100, 2)
            self.assertEqual(item["utilization_percentage"], expected_util)

    def test_seed_command_idempotency(self):
        """Running seed command repeatedly does not create duplicate snapshots."""
        initial_count = OccupancySnapshot.objects.count()
        self.assertEqual(initial_count, 7)

        call_command("seed_warehouse")
        self.assertEqual(OccupancySnapshot.objects.count(), 7)

    def test_genuine_historical_records_not_overwritten(self):
        """Genuine (is_sample=False) records are preserved and not overwritten by seed."""
        today = timezone.now().date()
        target_date = today - timedelta(days=3)

        # Update or create genuine record
        OccupancySnapshot.objects.filter(date=target_date).delete()
        genuine_snap = OccupancySnapshot.objects.create(
            date=target_date,
            occupied_count=20,
            free_count=4,
            is_sample=False,
        )

        # Run seed command
        call_command("seed_warehouse")

        # Verify genuine record was NOT overwritten
        preserved = OccupancySnapshot.objects.get(date=target_date)
        self.assertEqual(preserved.occupied_count, 20)
        self.assertEqual(preserved.free_count, 4)
        self.assertFalse(preserved.is_sample)
