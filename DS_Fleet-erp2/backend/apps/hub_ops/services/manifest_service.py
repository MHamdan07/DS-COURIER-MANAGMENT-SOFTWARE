from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError
from apps.courier.models import Parcel, ParcelStatus, ParcelTrackingEvent
from apps.hub_ops.models import Bag, BagStatus, Manifest, ManifestItem, ManifestStatus
from apps.platform.services.number_sequence_service import get_next_number


def create_vehicle_manifest(
    company,
    origin_branch,
    destination_branch,
    vehicle_number: str,
    driver_name: str,
    driver_phone: str,
    bag_ids: list[str],
    container_seal_number: str = None,
    created_by=None,
    remarks: str = "",
) -> Manifest:
    """Generates an inter-branch transfer manifest linking sealed bags to a transport vehicle."""
    if not bag_ids:
        raise ValidationError("At least one bag is required to create a vehicle manifest.")

    with transaction.atomic():
        manifest_no = get_next_number(company, "MNF", branch=origin_branch)
        if not manifest_no:
            count = Manifest.objects.filter(company=company).count() + 1
            manifest_no = f"MNF-{origin_branch.code}-{count:06d}"

        manifest = Manifest.objects.create(
            company=company,
            manifest_number=manifest_no,
            origin_branch=origin_branch,
            destination_branch=destination_branch,
            vehicle_number=vehicle_number.strip().upper(),
            driver_name=driver_name.strip(),
            driver_phone=driver_phone.strip(),
            container_seal_number=container_seal_number.strip() if container_seal_number else None,
            status=ManifestStatus.DRAFT,
            created_by=created_by,
            remarks=remarks,
        )

        total_weight = Decimal("0.000")
        total_parcels = 0
        total_bags = 0

        bags = Bag.objects.select_for_update().filter(id__in=bag_ids)
        for bag in bags:
            if bag.status != BagStatus.SEALED:
                raise ValidationError(f"Bag {bag.bag_number} must be SEALED before manifesting (current: {bag.status}).")
            if bag.destination_branch_id != destination_branch.id:
                raise ValidationError(f"Bag {bag.bag_number} destination ({bag.destination_branch.code}) does not match manifest destination ({destination_branch.code}).")

            ManifestItem.objects.create(
                manifest=manifest,
                bag=bag,
            )
            total_bags += 1
            total_weight += bag.total_weight_kg
            total_parcels += bag.total_parcels

        manifest.total_bags = total_bags
        manifest.total_parcels = total_parcels
        manifest.total_weight_kg = total_weight
        manifest.save(update_fields=["total_bags", "total_parcels", "total_weight_kg", "updated_at"])

        return manifest


def dispatch_vehicle_manifest(manifest_id: str, dispatched_by=None) -> dict:
    """Dispatches manifest, updating bags and all contained parcels to IN_TRANSIT."""
    with transaction.atomic():
        try:
            manifest = Manifest.objects.select_for_update().get(id=manifest_id)
        except Manifest.DoesNotExist:
            raise ValidationError("Manifest not found.")

        if manifest.status != ManifestStatus.DRAFT:
            raise ValidationError(f"Manifest cannot be dispatched from status '{manifest.status}'.")

        manifest.status = ManifestStatus.DISPATCHED
        manifest.dispatched_at = timezone.now()
        manifest.save(update_fields=["status", "dispatched_at", "updated_at"])

        manifest_items = manifest.items.select_related("bag", "loose_parcel").all()
        for item in manifest_items:
            if item.bag:
                bag = item.bag
                bag.status = BagStatus.IN_TRANSIT
                bag.save(update_fields=["status", "updated_at"])

                # Update all parcels inside bag to IN_TRANSIT
                for bag_item in bag.items.select_related("parcel").all():
                    parcel = bag_item.parcel
                    parcel.status = ParcelStatus.IN_TRANSIT
                    parcel.save(update_fields=["status", "updated_at"])

                    ParcelTrackingEvent.objects.create(
                        parcel=parcel,
                        status=ParcelStatus.IN_TRANSIT,
                        branch=manifest.origin_branch,
                        description=(
                            f"In transit to {manifest.destination_branch.name} via Manifest "
                            f"{manifest.manifest_number} (Vehicle: {manifest.vehicle_number})"
                        ),
                        actor=dispatched_by,
                    )
            elif item.loose_parcel:
                parcel = item.loose_parcel
                parcel.status = ParcelStatus.IN_TRANSIT
                parcel.save(update_fields=["status", "updated_at"])

        return {
            "success": True,
            "manifest_number": manifest.manifest_number,
            "status": manifest.status,
            "total_bags": manifest.total_bags,
            "total_parcels": manifest.total_parcels,
            "dispatched_at": manifest.dispatched_at.isoformat(),
        }


def receive_vehicle_manifest(manifest_id: str, received_by=None) -> dict:
    """Marks manifest and all linked bags as received at the destination hub."""
    with transaction.atomic():
        try:
            manifest = Manifest.objects.select_for_update().get(id=manifest_id)
        except Manifest.DoesNotExist:
            raise ValidationError("Manifest not found.")

        if manifest.status != ManifestStatus.DISPATCHED:
            raise ValidationError(f"Manifest must be 'dispatched' to receive (current: {manifest.status}).")

        manifest.status = ManifestStatus.RECEIVED
        manifest.received_at = timezone.now()
        manifest.received_by = received_by
        manifest.save(update_fields=["status", "received_at", "received_by", "updated_at"])

        for item in manifest.items.select_related("bag").all():
            if item.bag:
                bag = item.bag
                bag.status = BagStatus.RECEIVED
                bag.received_at = timezone.now()
                bag.save(update_fields=["status", "received_at", "updated_at"])

        return {
            "success": True,
            "manifest_number": manifest.manifest_number,
            "status": manifest.status,
            "received_at": manifest.received_at.isoformat(),
        }
