from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError
from apps.courier.models import Parcel, ParcelStatus, ParcelTrackingEvent
from apps.hub_ops.models import Bag, BagItem, BagStatus


def scan_parcel_into_bag(bag_id: str, tracking_number: str, scanned_by=None) -> dict:
    """
    High-speed scanner service with automated misrouting guard and duplicate protection.
    Executes in <100ms.
    """
    clean_tracking_no = tracking_number.strip().upper()
    if not clean_tracking_no:
        raise ValidationError("Tracking number cannot be empty.")

    with transaction.atomic():
        try:
            bag = Bag.objects.select_for_update().get(id=bag_id)
        except Bag.DoesNotExist:
            raise ValidationError("Bag not found.")

        if bag.status != BagStatus.OPEN:
            raise ValidationError(f"Bag {bag.bag_number} is closed for scanning (status: {bag.get_status_display()}).")

        try:
            parcel = Parcel.objects.select_for_update().get(tracking_number=clean_tracking_no)
        except Parcel.DoesNotExist:
            raise ValidationError(f"Parcel with CN '{clean_tracking_no}' not found in system.")

        # Misrouting Guard: Check if parcel's destination corresponds to bag destination branch
        # A branch may have an associated city; compare parcel.destination_city with bag.destination_branch.city
        bag_dest_city = getattr(bag.destination_branch, "city", None)
        if bag_dest_city and parcel.destination_city_id != bag_dest_city.id:
            dest_name = parcel.destination_city.name if parcel.destination_city else "Unknown"
            bag_dest_name = bag_dest_city.name if bag_dest_city else bag.destination_branch.name
            raise ValidationError(
                f"MISROUTING DETECTED! Parcel destination is '{dest_name}', "
                f"but this bag is routing to '{bag_dest_name}' ({bag.destination_branch.code}). Scan rejected!"
            )

        # Duplicate Check: parcel already in an active bag
        already_bagged = BagItem.objects.filter(
            parcel=parcel,
            bag__status__in=[BagStatus.OPEN, BagStatus.SEALED, BagStatus.IN_TRANSIT]
        ).select_related("bag").first()

        if already_bagged:
            if already_bagged.bag_id == bag.id:
                raise ValidationError(f"DUPLICATE SCAN: Parcel {clean_tracking_no} is already inside this bag ({bag.bag_number}).")
            else:
                raise ValidationError(f"CONFLICT: Parcel {clean_tracking_no} is currently assigned to another active bag ({already_bagged.bag.bag_number}).")

        # Create Bag Item
        bag_item = BagItem.objects.create(
            bag=bag,
            parcel=parcel,
        )

        # Update Bag Totals
        bag.total_parcels += 1
        bag.total_weight_kg += parcel.chargeable_weight_kg
        bag.save(update_fields=["total_parcels", "total_weight_kg", "updated_at"])

        # Advance parcel lifecycle status to ARRIVED_HUB if booked or picked up
        if parcel.status in [ParcelStatus.BOOKED, ParcelStatus.PICKED_UP]:
            parcel.status = ParcelStatus.ARRIVED_HUB
            parcel.save(update_fields=["status", "updated_at"])

        # Add tracking history event
        ParcelTrackingEvent.objects.create(
            parcel=parcel,
            status=parcel.status,
            branch=bag.origin_branch,
            description=f"Bagged into {bag.bag_number} for transfer to {bag.destination_branch.name}",
            actor=scanned_by,
        )

        return {
            "success": True,
            "tracking_number": parcel.tracking_number,
            "consignee_name": parcel.consignee_name,
            "destination_city": parcel.destination_city.name if parcel.destination_city else "",
            "chargeable_weight_kg": float(parcel.chargeable_weight_kg),
            "cod_amount": float(parcel.cod_amount),
            "bag_total_parcels": bag.total_parcels,
            "bag_total_weight_kg": float(bag.total_weight_kg),
            "scanned_at": bag_item.scanned_at.isoformat(),
        }


def seal_bag(bag_id: str, seal_number: str, sealed_by=None) -> dict:
    """Locks the bag with a tamper-evident plastic seal barcode."""
    clean_seal = seal_number.strip().upper()
    if not clean_seal:
        raise ValidationError("Seal number is required.")

    with transaction.atomic():
        try:
            bag = Bag.objects.select_for_update().get(id=bag_id)
        except Bag.DoesNotExist:
            raise ValidationError("Bag not found.")

        if bag.status != BagStatus.OPEN:
            raise ValidationError(f"Bag is not open for sealing (current status: {bag.status}).")

        if bag.total_parcels == 0:
            raise ValidationError("Cannot seal an empty bag. Please scan parcels first.")

        # Check seal number uniqueness
        if Bag.objects.filter(seal_number=clean_seal).exclude(id=bag.id).exists():
            raise ValidationError(f"Seal number '{clean_seal}' has already been used.")

        bag.seal_number = clean_seal
        bag.status = BagStatus.SEALED
        bag.sealed_at = timezone.now()
        bag.save(update_fields=["seal_number", "status", "sealed_at", "updated_at"])

        return {
            "success": True,
            "bag_number": bag.bag_number,
            "seal_number": bag.seal_number,
            "status": bag.status,
            "total_parcels": bag.total_parcels,
            "total_weight_kg": float(bag.total_weight_kg),
            "sealed_at": bag.sealed_at.isoformat(),
        }


def debag_and_reconcile(bag_id: str, scanned_tracking_numbers: list[str], destination_branch, received_by=None) -> dict:
    """
    Receives sealed bag at destination hub, compares scanned contents against manifested manifest,
    flags missing or excess parcels, and updates parcel milestones.
    """
    with transaction.atomic():
        try:
            bag = Bag.objects.select_for_update().get(id=bag_id)
        except Bag.DoesNotExist:
            raise ValidationError("Bag not found.")

        bag_items = bag.items.select_related("parcel").all()
        expected_map = {item.parcel.tracking_number.upper(): item for item in bag_items}
        expected_set = set(expected_map.keys())

        normalized_scanned = [cn.strip().upper() for cn in scanned_tracking_numbers if cn.strip()]
        scanned_set = set(normalized_scanned)

        matched = expected_set & scanned_set
        missing = expected_set - scanned_set
        excess = scanned_set - expected_set

        # Mark matched items as received
        for cn in matched:
            item = expected_map[cn]
            item.is_received = True
            item.save(update_fields=["is_received", "updated_at"])

            # Advance parcel status at destination hub
            parcel = item.parcel
            parcel.status = ParcelStatus.ARRIVED_HUB
            parcel.destination_branch = destination_branch
            parcel.save(update_fields=["status", "destination_branch", "updated_at"])

            ParcelTrackingEvent.objects.create(
                parcel=parcel,
                status=ParcelStatus.ARRIVED_HUB,
                branch=destination_branch,
                description=f"Debagged and received at destination hub {destination_branch.name} from Bag {bag.bag_number}",
                actor=received_by,
            )

        bag.status = BagStatus.DEBAGGED
        bag.received_at = timezone.now()
        bag.debagged_at = timezone.now()
        bag.save(update_fields=["status", "received_at", "debagged_at", "updated_at"])

        has_discrepancy = bool(missing or excess)

        return {
            "success": True,
            "bag_number": bag.bag_number,
            "status": bag.status,
            "total_expected": len(expected_set),
            "total_received": len(matched),
            "missing_parcels": list(missing),
            "excess_parcels": list(excess),
            "has_discrepancy": has_discrepancy,
            "reconciliation_summary": (
                "Reconciliation Perfect: All parcels accounted for."
                if not has_discrepancy
                else f"Discrepancy Detected! Missing: {len(missing)}, Excess: {len(excess)}"
            ),
        }
