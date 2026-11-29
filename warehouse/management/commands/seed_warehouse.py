from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from warehouse.models import WarehouseLocation, Shuttle, OccupancySnapshot


class Command(BaseCommand):
    help = (
        "Initializes the warehouse layout (25 grid locations A1 to E5, with A1 as Transfer Point), "
        "creates the default shuttle record, and seeds 7-day deterministic historical snapshots. Idempotent."
    )

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Initializing warehouse structure..."))

        columns = ["A", "B", "C", "D", "E"]
        rows = [1, 2, 3, 4, 5]

        created_locations = 0
        existing_locations = 0

        # Grid layout per PRD Section 3.2:
        # A1 is the transfer point; the remaining 24 locations are storage.
        for row in rows:
            for col in columns:
                code = f"{col}{row}"
                is_transfer_point = (code == "A1")

                location, created = WarehouseLocation.objects.get_or_create(
                    code=code,
                    defaults={
                        "row": row,
                        "column": col,
                        "is_transfer_point": is_transfer_point,
                    },
                )

                if created:
                    created_locations += 1
                else:
                    existing_locations += 1
                    if location.is_transfer_point != is_transfer_point:
                        location.is_transfer_point = is_transfer_point
                        location.save(update_fields=["is_transfer_point"])

        self.stdout.write(
            self.style.SUCCESS(
                f"Warehouse locations: {created_locations} created, {existing_locations} already present. Total: {WarehouseLocation.objects.count()}"
            )
        )

        # Ensure default shuttle exists
        shuttle, shuttle_created = Shuttle.objects.get_or_create(
            identifier="SHUTTLE-01",
            defaults={
                "status": Shuttle.Status.IDLE,
                "battery_percentage": 100,
            },
        )

        if shuttle_created:
            self.stdout.write(self.style.SUCCESS(f"Created default shuttle: {shuttle.identifier}"))
        else:
            self.stdout.write(self.style.NOTICE(f"Default shuttle already exists: {shuttle.identifier}"))

        # Seed 7-day deterministic historical occupancy snapshots
        self.stdout.write(self.style.NOTICE("Seeding 7-day historical occupancy snapshots..."))
        today = timezone.now().date()
        # Realistic sample occupancy distribution over 7 days (sum = 24 total storage)
        sample_counts = [10, 12, 15, 14, 16, 17, 15]

        created_snapshots = 0
        updated_snapshots = 0
        skipped_genuine = 0

        for i, occupied in enumerate(sample_counts):
            day_offset = 7 - i
            snap_date = today - timedelta(days=day_offset)
            free = 24 - occupied

            existing = OccupancySnapshot.objects.filter(date=snap_date).first()
            if existing:
                if not existing.is_sample:
                    skipped_genuine += 1
                    continue
                # Update existing sample record
                existing.occupied_count = occupied
                existing.free_count = free
                existing.save(update_fields=["occupied_count", "free_count"])
                updated_snapshots += 1
            else:
                OccupancySnapshot.objects.create(
                    date=snap_date,
                    occupied_count=occupied,
                    free_count=free,
                    is_sample=True,
                )
                created_snapshots += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Historical snapshots: {created_snapshots} created, {updated_snapshots} updated, {skipped_genuine} genuine skipped."
            )
        )

        self.stdout.write(self.style.SUCCESS("Warehouse seeding completed successfully."))
