from django.contrib import admin
from .models import (
    WarehouseLocation,
    Pallet,
    Shuttle,
    OccupancySnapshot,
    OperationRecord,
)


@admin.register(WarehouseLocation)
class WarehouseLocationAdmin(admin.ModelAdmin):
    list_display = ("code", "row", "column", "is_transfer_point", "is_occupied")
    list_filter = ("is_transfer_point", "column", "row")
    search_fields = ("code",)
    ordering = ("row", "column")

    @admin.display(boolean=True, description="Occupied")
    def is_occupied(self, obj: WarehouseLocation) -> bool:
        return obj.is_occupied


@admin.register(Pallet)
class PalletAdmin(admin.ModelAdmin):
    list_display = (
        "pallet_number",
        "barcode",
        "item_name",
        "quantity",
        "location",
        "is_active",
        "created_at",
    )
    list_filter = ("is_active", "created_at")
    search_fields = ("pallet_number", "barcode", "item_name")
    ordering = ("-created_at",)


@admin.register(Shuttle)
class ShuttleAdmin(admin.ModelAdmin):
    list_display = ("identifier", "status", "battery_percentage", "updated_at")
    list_filter = ("status",)
    search_fields = ("identifier",)


@admin.register(OccupancySnapshot)
class OccupancySnapshotAdmin(admin.ModelAdmin):
    list_display = (
        "date",
        "occupied_count",
        "free_count",
        "utilization_percentage",
        "is_sample",
        "created_at",
    )
    list_filter = ("is_sample", "date")
    ordering = ("-date",)

    @admin.display(description="Utilization %")
    def utilization_percentage(self, obj: OccupancySnapshot) -> str:
        return f"{obj.utilization_percentage}%"


@admin.register(OperationRecord)
class OperationRecordAdmin(admin.ModelAdmin):
    list_display = (
        "timestamp",
        "operation_type",
        "pallet",
        "source_location",
        "destination_location",
        "performed_by",
    )
    list_filter = ("operation_type", "timestamp")
    search_fields = (
        "pallet__pallet_number",
        "pallet__barcode",
        "performed_by__username",
    )
    ordering = ("-timestamp",)
