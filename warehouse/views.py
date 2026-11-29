from django.db.models import Q
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminOrTechnicianRole
from .models import WarehouseLocation, Pallet, Shuttle, OccupancySnapshot
from .serializers import (
    WarehouseLocationSerializer,
    PalletDetailSerializer,
    ShuttleSerializer,
    WarehouseOverviewSerializer,
    LoadPalletInputSerializer,
    UnloadPalletInputSerializer,
    OperationRecordSerializer,
    OccupancySnapshotSerializer,
)
from .services import (
    get_warehouse_overview_data,
    load_pallet,
    unload_pallet,
    WarehouseServiceException,
)


class WarehouseOverviewView(APIView):
    """
    GET /api/warehouse/overview/
    Returns warehouse capacity, occupancy counts, and utilization percentage.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        overview_data = get_warehouse_overview_data()
        serializer = WarehouseOverviewSerializer(overview_data)
        return Response(serializer.data, status=status.HTTP_200_OK)


class WarehouseLocationListView(generics.ListAPIView):
    """
    GET /api/warehouse/locations/
    Lists all 25 warehouse grid locations (A1-E5) with occupancy status and pallet details.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = WarehouseLocationSerializer
    pagination_class = None

    def get_queryset(self):
        return WarehouseLocation.objects.select_related("current_pallet").all().order_by("row", "column")


class WarehouseLocationDetailView(generics.RetrieveAPIView):
    """
    GET /api/warehouse/locations/<id>/
    Retrieves a single location by ID with current pallet details if occupied.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = WarehouseLocationSerializer
    queryset = WarehouseLocation.objects.select_related("current_pallet").all()


class PalletListView(generics.ListAPIView):
    """
    GET /api/warehouse/pallets/
    Lists active pallets in warehouse storage. Unloaded pallets are excluded.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = PalletDetailSerializer
    pagination_class = None

    def get_queryset(self):
        queryset = Pallet.objects.filter(is_active=True).select_related("location").order_by("-created_at")

        location_param = self.request.query_params.get("location")
        if location_param:
            queryset = queryset.filter(location__code__iexact=location_param.strip())

        search_query = self.request.query_params.get("search") or self.request.query_params.get("q")
        if search_query:
            query = search_query.strip()
            queryset = queryset.filter(
                Q(pallet_number__icontains=query)
                | Q(barcode__icontains=query)
                | Q(item_name__icontains=query)
            )

        return queryset


class PalletDetailView(generics.RetrieveAPIView):
    """
    GET /api/warehouse/pallets/<id>/
    Retrieves details for a specific active pallet.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = PalletDetailSerializer
    queryset = Pallet.objects.filter(is_active=True).select_related("location")


class ShuttleDetailView(APIView):
    """
    GET /api/warehouse/shuttle/
    Retrieves current shuttle status and battery percentage.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        shuttle = Shuttle.objects.first()
        if not shuttle:
            return Response(
                {"detail": "No shuttle record found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = ShuttleSerializer(shuttle)
        return Response(serializer.data, status=status.HTTP_200_OK)


class LoadPalletView(APIView):
    """
    POST /api/warehouse/load/
    Stores a new pallet into an available storage location.
    Authorized roles: Administrator and Technician only (Auditors receive 403).
    """
    permission_classes = [IsAdminOrTechnicianRole]

    def post(self, request, *args, **kwargs):
        serializer = LoadPalletInputSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            pallet, operation = load_pallet(
                user=request.user,
                pallet_number=data["pallet_number"],
                barcode=data["barcode"],
                item_name=data["item_name"],
                quantity=data["quantity"],
                destination_location_code=data["destination_location"],
            )
        except WarehouseServiceException as e:
            return Response({"detail": e.message}, status=e.status_code)

        return Response(
            {
                "message": "Pallet loaded successfully.",
                "pallet": PalletDetailSerializer(pallet).data,
                "operation": OperationRecordSerializer(operation).data,
            },
            status=status.HTTP_201_CREATED,
        )


class UnloadPalletView(APIView):
    """
    POST /api/warehouse/unload/
    Removes a pallet from active storage, making the location available again.
    Authorized roles: Administrator and Technician only (Auditors receive 403).
    """
    permission_classes = [IsAdminOrTechnicianRole]

    def post(self, request, *args, **kwargs):
        serializer = UnloadPalletInputSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            pallet, operation = unload_pallet(
                user=request.user,
                pallet_id=data.get("pallet_id"),
                location_code=data.get("location_code"),
            )
        except WarehouseServiceException as e:
            return Response({"detail": e.message}, status=e.status_code)

        return Response(
            {
                "message": "Pallet unloaded successfully.",
                "pallet": PalletDetailSerializer(pallet).data,
                "operation": OperationRecordSerializer(operation).data,
            },
            status=status.HTTP_200_OK,
        )


class OccupancyHistoryView(generics.ListAPIView):
    """
    GET /api/warehouse/analytics/history/ or /api/analytics/occupancy-history/
    Returns the latest seven daily snapshots ordered chronologically (date ascending).
    Accessible by Admin, Technician, and Auditor roles.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = OccupancySnapshotSerializer
    pagination_class = None

    def get_queryset(self):
        latest_ids = OccupancySnapshot.objects.order_by("-date").values_list("id", flat=True)[:7]
        return OccupancySnapshot.objects.filter(id__in=latest_ids).order_by("date")
