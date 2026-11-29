from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class WarehouseLocation(models.Model):
    """
    Represents a single location within the 5x5 warehouse grid.
    Grid coordinates: Columns A through E, Rows 1 through 5 (25 total locations).
    Location A1 is the designated Transfer Point; all remaining 24 locations
    are designated storage locations.
    """
    code = models.CharField(
        max_length=5,
        unique=True,
        help_text="Location code, e.g., 'A1', 'B3'.",
    )
    row = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text="Grid row index (1 to 5).",
    )
    column = models.CharField(
        max_length=1,
        help_text="Grid column letter ('A' to 'E').",
    )
    is_transfer_point = models.BooleanField(
        default=False,
        help_text="True exclusively for location A1 (Transfer Point).",
    )

    class Meta:
        ordering = ["row", "column"]
        constraints = [
            models.UniqueConstraint(
                fields=["row", "column"],
                name="unique_warehouse_grid_coordinate",
            ),
            models.UniqueConstraint(
                fields=["code"],
                name="unique_warehouse_location_code",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        if self.code == "A1" and not self.is_transfer_point:
            raise ValidationError({"is_transfer_point": "Location A1 must be designated as the transfer point."})
        if self.is_transfer_point and self.code != "A1":
            raise ValidationError({"is_transfer_point": "Only location A1 can be designated as the transfer point."})

    @property
    def is_occupied(self) -> bool:
        """
        Determines if this location currently holds an active pallet.
        """
        return hasattr(self, "current_pallet") and self.current_pallet is not None and self.current_pallet.is_active

    def __str__(self) -> str:
        loc_type = "Transfer Point" if self.is_transfer_point else "Storage"
        return f"{self.code} ({loc_type})"


class Pallet(models.Model):
    """
    Represents a physical pallet item stored in the warehouse.
    An active pallet occupies exactly one storage location (never A1).
    When unloaded, the pallet remains in the database with is_active=False
    and location=None to preserve complete historical and audit traceability.
    """
    pallet_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        help_text="Unique pallet tracking identifier (e.g. 'PAL-1001').",
    )
    barcode = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        help_text="Unique scannable barcode string.",
    )
    item_name = models.CharField(
        max_length=150,
        help_text="Descriptive product/item name stored on this pallet.",
    )
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        help_text="Number of units on this pallet (must be positive).",
    )
    location = models.OneToOneField(
        WarehouseLocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="current_pallet",
        help_text="Current warehouse storage location (null if unloaded).",
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        help_text="True if currently stored in the warehouse; False if unloaded.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="pallet_quantity_positive",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        if self.is_active and self.location:
            if self.location.is_transfer_point:
                raise ValidationError({
                    "location": "Location A1 is reserved for transfer operations and cannot store pallets."
                })
        if not self.is_active and self.location is not None:
            raise ValidationError({
                "location": "Unloaded pallets cannot be assigned to an active warehouse storage location."
            })

    def __str__(self) -> str:
        status_label = f"Location {self.location.code}" if (self.is_active and self.location) else "Unloaded"
        return f"{self.pallet_number} - {self.item_name} [{status_label}]"


class Shuttle(models.Model):
    """
    Informational database record for the warehouse transfer shuttle.
    Does not require hardware integration or physical animation.
    """
    class Status(models.TextChoices):
        IDLE = "idle", "Idle"
        MOVING = "moving", "Moving"
        MAINTENANCE = "maintenance", "Maintenance"

    identifier = models.CharField(
        max_length=50,
        unique=True,
        default="SHUTTLE-01",
        help_text="Shuttle identifier name/code.",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.IDLE,
        help_text="Operational status of the shuttle.",
    )
    battery_percentage = models.PositiveSmallIntegerField(
        default=100,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Battery level percentage (0 to 100).",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Shuttle"
        verbose_name_plural = "Shuttles"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(battery_percentage__gte=0) & models.Q(battery_percentage__lte=100),
                name="shuttle_battery_range_0_to_100",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.identifier} ({self.get_status_display()}, {self.battery_percentage}%)"


class OccupancySnapshot(models.Model):
    """
    Daily snapshot of warehouse storage occupancy for historical analysis.
    The warehouse has 24 storage locations (excluding transfer point A1).
    Counts must not be negative and their sum must not exceed 24.
    """
    date = models.DateField(
        unique=True,
        db_index=True,
        help_text="Date of the occupancy snapshot.",
    )
    occupied_count = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(24)],
        help_text="Number of occupied storage locations (0 to 24).",
    )
    free_count = models.PositiveSmallIntegerField(
        default=24,
        validators=[MinValueValidator(0), MaxValueValidator(24)],
        help_text="Number of available storage locations (0 to 24).",
    )
    is_sample = models.BooleanField(
        default=False,
        help_text="True if this is seeded demo data; False for live recorded snapshots.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(occupied_count__gte=0) & models.Q(occupied_count__lte=24),
                name="occupied_count_valid_range",
            ),
            models.CheckConstraint(
                condition=models.Q(free_count__gte=0) & models.Q(free_count__lte=24),
                name="free_count_valid_range",
            ),
            models.CheckConstraint(
                condition=models.Q(occupied_count__lte=24 - models.F("free_count")),
                name="occupancy_sum_max_24",
            ),
        ]

    @property
    def utilization_percentage(self) -> float:
        """
        Calculates occupancy percentage relative to 24 storage locations.
        """
        return round((self.occupied_count / 24) * 100, 2)

    def clean(self) -> None:
        super().clean()
        if self.occupied_count + self.free_count > 24:
            raise ValidationError("The sum of occupied and free locations cannot exceed total storage capacity (24).")

    def __str__(self) -> str:
        return f"Snapshot {self.date}: {self.occupied_count} occupied, {self.free_count} free"


class OperationRecord(models.Model):
    """
    Audit log capturing loading and unloading inventory movements.
    """
    class OperationType(models.TextChoices):
        LOAD = "LOAD", "Load"
        UNLOAD = "UNLOAD", "Unload"

    operation_type = models.CharField(
        max_length=10,
        choices=OperationType.choices,
        help_text="Operation type (LOAD or UNLOAD).",
    )
    pallet = models.ForeignKey(
        Pallet,
        on_delete=models.PROTECT,
        related_name="operations",
        help_text="Pallet associated with this operation.",
    )
    source_location = models.ForeignKey(
        WarehouseLocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="source_operations",
        help_text="Source location (transfer point A1 during LOAD, or storage location during UNLOAD).",
    )
    destination_location = models.ForeignKey(
        WarehouseLocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="destination_operations",
        help_text="Destination location (storage location during LOAD, or transfer point A1 during UNLOAD).",
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="performed_operations",
        help_text="User who initiated this operation.",
    )
    timestamp = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        help_text="Exact timestamp of operation execution.",
    )
    notes = models.TextField(
        blank=True,
        default="",
        help_text="Optional remarks or notes about the operation.",
    )

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self) -> str:
        return f"{self.operation_type} - Pallet {self.pallet.pallet_number} by {self.performed_by.username} at {self.timestamp:%Y-%m-%d %H:%M:%S}"
