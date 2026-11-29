from typing import Dict, Any, Tuple, Optional
from django.db import transaction, IntegrityError
from django.core.exceptions import ValidationError
from .models import Pallet, WarehouseLocation, OperationRecord, Shuttle


class WarehouseServiceException(Exception):
    """Base exception for warehouse operation failures."""
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class NotFoundException(WarehouseServiceException):
    def __init__(self, message: str):
        super().__init__(message, status_code=404)


class ConflictException(WarehouseServiceException):
    def __init__(self, message: str):
        super().__init__(message, status_code=400)


class ValidationException(WarehouseServiceException):
    def __init__(self, message: str):
        super().__init__(message, status_code=400)


def get_warehouse_overview_data() -> Dict[str, Any]:
    """
    Dynamically computes warehouse storage occupancy metrics.
    Storage capacity excludes the A1 Transfer Point (24 storage locations total).
    Occupied count is derived strictly from active pallets occupying storage locations.
    """
    total_locations = 25
    transfer_points = 1
    total_storage = 24

    occupied_storage = Pallet.objects.filter(
        is_active=True,
        location__isnull=False,
        location__is_transfer_point=False,
    ).count()

    free_storage = max(0, total_storage - occupied_storage)
    occupancy_percentage = (
        round((occupied_storage / total_storage) * 100, 2)
        if total_storage > 0
        else 0.0
    )

    return {
        "total_locations": total_locations,
        "transfer_points": transfer_points,
        "total_storage_locations": total_storage,
        "occupied_locations": occupied_storage,
        "free_locations": free_storage,
        "occupancy_percentage": occupancy_percentage,
    }


def load_pallet(
    user,
    pallet_number: str,
    barcode: str,
    item_name: str,
    quantity: int,
    destination_location_code: str,
) -> Tuple[Pallet, OperationRecord]:
    """
    Executes an atomic pallet load operation.
    Stores a new pallet into an available storage location (excluding A1),
    creates an audit OperationRecord, and keeps the shuttle record consistent.
    """
    pallet_num = str(pallet_number or "").strip()
    bcode = str(barcode or "").strip()
    item = str(item_name or "").strip()
    dest_code = str(destination_location_code or "").strip().upper()

    if not pallet_num:
        raise ValidationException("Pallet number is required.")
    if not bcode:
        raise ValidationException("Barcode is required.")
    if not item:
        raise ValidationException("Item name is required.")
    if not isinstance(quantity, int) or quantity < 1:
        raise ValidationException("Quantity must be a positive integer greater than or equal to 1.")
    if not dest_code:
        raise ValidationException("Destination location code is required.")

    # Rule 3: Reject A1 as a storage destination
    if dest_code == "A1":
        raise ValidationException("Location A1 is the transfer point and cannot be used as a storage destination.")

    # Preliminary uniqueness checks before transaction
    if Pallet.objects.filter(pallet_number__iexact=pallet_num).exists():
        raise ConflictException(f"Pallet number '{pallet_num}' already exists.")
    if Pallet.objects.filter(barcode__iexact=bcode).exists():
        raise ConflictException(f"Barcode '{bcode}' already exists.")

    try:
        with transaction.atomic():
            # Rule 2: Validate destination exists
            try:
                # Lock row if supported
                location = WarehouseLocation.objects.select_for_update().get(code__iexact=dest_code)
            except WarehouseLocation.DoesNotExist:
                raise NotFoundException(f"Destination location '{dest_code}' does not exist.")

            if location.is_transfer_point:
                raise ValidationException("Location A1 is the transfer point and cannot be used as a storage destination.")

            # Rule 4: Reject an already occupied destination
            if Pallet.objects.filter(location=location, is_active=True).exists():
                raise ConflictException(f"Storage location '{location.code}' is already occupied.")

            # Get transfer point A1 as source
            transfer_point = WarehouseLocation.objects.filter(code="A1").first()

            # Rule 7: Create active pallet assigned to destination
            pallet = Pallet(
                pallet_number=pallet_num,
                barcode=bcode,
                item_name=item,
                quantity=quantity,
                location=location,
                is_active=True,
            )
            pallet.full_clean()
            pallet.save()

            # Rule 8: Create OperationRecord (type LOAD)
            operation = OperationRecord.objects.create(
                operation_type=OperationRecord.OperationType.LOAD,
                pallet=pallet,
                source_location=transfer_point,
                destination_location=location,
                performed_by=user,
                notes=f"Loaded pallet {pallet.pallet_number} into location {location.code}",
            )

            # Shuttle touch: verify shuttle remains in database and idle
            shuttle = Shuttle.objects.first()
            if shuttle and shuttle.status != Shuttle.Status.IDLE:
                shuttle.status = Shuttle.Status.IDLE
                shuttle.save(update_fields=["status", "updated_at"])

            return pallet, operation

    except IntegrityError as e:
        err_msg = str(e).lower()
        if "pallet_number" in err_msg:
            raise ConflictException(f"Pallet number '{pallet_num}' already exists.")
        if "barcode" in err_msg:
            raise ConflictException(f"Barcode '{bcode}' already exists.")
        if "location" in err_msg:
            raise ConflictException(f"Storage location '{dest_code}' is already occupied.")
        raise ConflictException("A database integrity conflict occurred while loading the pallet.")
    except ValidationError as e:
        raise ValidationException(f"Validation error: {e}")


def unload_pallet(
    user,
    pallet_id: Optional[int] = None,
    location_code: Optional[str] = None,
) -> Tuple[Pallet, OperationRecord]:
    """
    Executes an atomic pallet unload operation.
    Removes the pallet from active stock (is_active=False, location=None),
    creates an audit OperationRecord, and preserves the historical pallet record.
    """
    if not pallet_id and not location_code:
        raise ValidationException("Either 'pallet_id' or 'location_code' must be provided.")

    try:
        with transaction.atomic():
            pallet = None

            if pallet_id:
                try:
                    pallet = Pallet.objects.select_for_update().get(id=pallet_id)
                except Pallet.DoesNotExist:
                    raise NotFoundException(f"Pallet with ID '{pallet_id}' was not found.")

                if not pallet.is_active or not pallet.location:
                    raise ConflictException(f"Pallet '{pallet.pallet_number}' is already unloaded.")

            elif location_code:
                loc_code = str(location_code).strip().upper()
                try:
                    location = WarehouseLocation.objects.get(code__iexact=loc_code)
                except WarehouseLocation.DoesNotExist:
                    raise NotFoundException(f"Location '{loc_code}' does not exist.")

                if location.is_transfer_point:
                    raise ValidationException("Location A1 is the transfer point and cannot be unloaded.")

                try:
                    pallet = Pallet.objects.select_for_update().get(location=location, is_active=True)
                except Pallet.DoesNotExist:
                    raise NotFoundException(f"No active pallet found at location '{location.code}'.")

            original_location = pallet.location
            transfer_point = WarehouseLocation.objects.filter(code="A1").first()

            # Rule 4 & 6: Mark inactive and location null (never delete)
            pallet.is_active = False
            pallet.location = None
            pallet.save(update_fields=["is_active", "location", "updated_at"])

            # Rule 5: Create OperationRecord (type UNLOAD, original source, A1 destination)
            operation = OperationRecord.objects.create(
                operation_type=OperationRecord.OperationType.UNLOAD,
                pallet=pallet,
                source_location=original_location,
                destination_location=transfer_point,
                performed_by=user,
                notes=f"Unloaded pallet {pallet.pallet_number} from location {original_location.code} to Transfer Point A1",
            )

            # Ensure shuttle remains idle
            shuttle = Shuttle.objects.first()
            if shuttle and shuttle.status != Shuttle.Status.IDLE:
                shuttle.status = Shuttle.Status.IDLE
                shuttle.save(update_fields=["status", "updated_at"])

            return pallet, operation

    except IntegrityError:
        raise ConflictException("A database integrity conflict occurred while unloading the pallet.")
