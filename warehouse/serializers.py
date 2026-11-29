from rest_framework import serializers
from .models import WarehouseLocation, Pallet, Shuttle, OperationRecord, OccupancySnapshot


class PalletSimpleSerializer(serializers.ModelSerializer):
    """
    Lightweight pallet serialization embedded inside location responses.
    """
    class Meta:
        model = Pallet
        fields = [
            "id",
            "pallet_number",
            "barcode",
            "item_name",
            "quantity",
            "is_active",
            "created_at",
        ]


class WarehouseLocationSerializer(serializers.ModelSerializer):
    """
    Serializes a 5x5 warehouse grid location, including dynamic occupancy status
    and embedded pallet details when occupied.
    """
    is_occupied = serializers.SerializerMethodField()
    pallet = serializers.SerializerMethodField()

    class Meta:
        model = WarehouseLocation
        fields = [
            "id",
            "code",
            "row",
            "column",
            "is_transfer_point",
            "is_occupied",
            "pallet",
        ]

    def get_is_occupied(self, obj: WarehouseLocation) -> bool:
        pallet = getattr(obj, "current_pallet", None)
        return bool(pallet and pallet.is_active)

    def get_pallet(self, obj: WarehouseLocation):
        pallet = getattr(obj, "current_pallet", None)
        if pallet and pallet.is_active:
            return PalletSimpleSerializer(pallet).data
        return None


class LocationSimpleSerializer(serializers.ModelSerializer):
    """
    Minimal location details embedded in pallet responses.
    """
    class Meta:
        model = WarehouseLocation
        fields = [
            "id",
            "code",
            "row",
            "column",
            "is_transfer_point",
        ]


class PalletDetailSerializer(serializers.ModelSerializer):
    """
    Full serialization of an active pallet record with its assigned location.
    """
    location = LocationSimpleSerializer(read_only=True)
    location_code = serializers.CharField(
        source="location.code",
        read_only=True,
        default=None,
    )

    class Meta:
        model = Pallet
        fields = [
            "id",
            "pallet_number",
            "barcode",
            "item_name",
            "quantity",
            "location",
            "location_code",
            "is_active",
            "created_at",
            "updated_at",
        ]


class ShuttleSerializer(serializers.ModelSerializer):
    """
    Serializes the informational warehouse shuttle record.
    """
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta:
        model = Shuttle
        fields = [
            "id",
            "identifier",
            "status",
            "status_display",
            "battery_percentage",
            "updated_at",
        ]


class WarehouseOverviewSerializer(serializers.Serializer):
    """
    Serializes aggregate warehouse storage metrics.
    """
    total_locations = serializers.IntegerField()
    transfer_points = serializers.IntegerField()
    total_storage_locations = serializers.IntegerField()
    occupied_locations = serializers.IntegerField()
    free_locations = serializers.IntegerField()
    occupancy_percentage = serializers.FloatField()


class OperationRecordSerializer(serializers.ModelSerializer):
    """
    Serializes audit movement logs for LOAD and UNLOAD operations.
    """
    pallet_number = serializers.CharField(source="pallet.pallet_number", read_only=True)
    barcode = serializers.CharField(source="pallet.barcode", read_only=True)
    source_location = serializers.CharField(source="source_location.code", read_only=True, default=None)
    destination_location = serializers.CharField(source="destination_location.code", read_only=True, default=None)
    performed_by = serializers.CharField(source="performed_by.username", read_only=True)

    class Meta:
        model = OperationRecord
        fields = [
            "id",
            "operation_type",
            "pallet_number",
            "barcode",
            "source_location",
            "destination_location",
            "performed_by",
            "timestamp",
            "notes",
        ]


class LoadPalletInputSerializer(serializers.Serializer):
    """
    Validates input parameters for loading a new pallet.
    """
    pallet_number = serializers.CharField(
        required=True,
        max_length=50,
        trim_whitespace=True,
    )
    barcode = serializers.CharField(
        required=True,
        max_length=100,
        trim_whitespace=True,
    )
    item_name = serializers.CharField(
        required=True,
        max_length=150,
        trim_whitespace=True,
    )
    quantity = serializers.IntegerField(
        required=True,
        min_value=1,
    )
    destination_location = serializers.CharField(
        required=True,
        max_length=5,
        trim_whitespace=True,
    )


class UnloadPalletInputSerializer(serializers.Serializer):
    """
    Validates input parameters for unloading an active pallet.
    Accepts either pallet_id or location_code.
    """
    pallet_id = serializers.IntegerField(
        required=False,
        min_value=1,
    )
    location_code = serializers.CharField(
        required=False,
        max_length=5,
        trim_whitespace=True,
    )

    def validate(self, attrs):
        if not attrs.get("pallet_id") and not attrs.get("location_code"):
            raise serializers.ValidationError(
                {"detail": "Either 'pallet_id' or 'location_code' must be provided to unload a pallet."}
            )
        return attrs


class OccupancySnapshotSerializer(serializers.ModelSerializer):
    """
    Serializes historical daily warehouse storage occupancy snapshots.
    """
    total_capacity = serializers.SerializerMethodField()
    utilization_percentage = serializers.SerializerMethodField()

    class Meta:
        model = OccupancySnapshot
        fields = [
            "id",
            "date",
            "total_capacity",
            "occupied_count",
            "free_count",
            "utilization_percentage",
            "is_sample",
        ]

    def get_total_capacity(self, obj: OccupancySnapshot) -> int:
        return 24

    def get_utilization_percentage(self, obj: OccupancySnapshot) -> float:
        total = 24
        if total <= 0:
            return 0.0
        return round((obj.occupied_count / total) * 100, 2)
