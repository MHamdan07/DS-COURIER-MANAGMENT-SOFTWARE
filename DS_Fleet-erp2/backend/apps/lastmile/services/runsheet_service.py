from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.courier.models import Parcel, ParcelStatus, ParcelTrackingEvent, PaymentStatus
from apps.lastmile.models import DeliveryRunsheet, NDRReason, RunsheetItem, RunsheetStatus
from apps.platform.services.number_sequence_service import get_next_number


def create_delivery_runsheet(company, branch, rider, tracking_numbers: list[str], created_by=None) -> DeliveryRunsheet:
    """
    Creates a daily delivery runsheet linking 1..80+ parcels to a specific delivery rider.
    """
    clean_cns = [cn.strip().upper() for cn in tracking_numbers if cn and cn.strip()]
    if not clean_cns:
        raise ValidationError("At least one tracking number is required to create a runsheet.")

    with transaction.atomic():
        parcels = list(Parcel.objects.select_for_update().filter(tracking_number__in=clean_cns))
        found_map = {p.tracking_number.upper(): p for p in parcels}
        missing = [cn for cn in clean_cns if cn not in found_map]
        if missing:
            raise ValidationError(f"Parcels not found: {', '.join(missing)}")

        blocked_statuses = {ParcelStatus.DELIVERED, ParcelStatus.RETURNED_RTO, ParcelStatus.CANCELLED}
        for p in parcels:
            if p.status in blocked_statuses:
                raise ValidationError(
                    f"Parcel {p.tracking_number} cannot be assigned to a runsheet (current status: {p.status})."
                )

        runsheet_no = get_next_number(company, "DRS", branch=branch)
        if not runsheet_no:
            count = DeliveryRunsheet.objects.filter(company=company).count() + 1
            runsheet_no = f"DRS-{branch.code}-{count:06d}"

        runsheet = DeliveryRunsheet.objects.create(
            company=company,
            branch=branch,
            runsheet_no=runsheet_no,
            rider=rider,
            status=RunsheetStatus.DRAFT,
            created_by=created_by,
        )

        total_expected_cash = Decimal("0.00")
        items_to_create = []
        for p in parcels:
            items_to_create.append(RunsheetItem(runsheet=runsheet, parcel=p))
            total_expected_cash += p.cod_amount

        RunsheetItem.objects.bulk_create(items_to_create)

        runsheet.total_assigned = len(parcels)
        runsheet.total_expected_cash = total_expected_cash
        runsheet.save(update_fields=["total_assigned", "total_expected_cash", "updated_at"])

        return runsheet


def dispatch_delivery_runsheet(runsheet_id: str, dispatched_by=None) -> dict:
    """
    Dispatches a runsheet, updating all assigned parcels to OUT_FOR_DELIVERY.
    """
    with transaction.atomic():
        try:
            runsheet = DeliveryRunsheet.objects.select_for_update().select_related("rider", "branch").get(id=runsheet_id)
        except DeliveryRunsheet.DoesNotExist:
            raise ValidationError("Runsheet not found.")

        if runsheet.status != RunsheetStatus.DRAFT:
            raise ValidationError(f"Runsheet cannot be dispatched from status '{runsheet.status}'.")

        now = timezone.now()
        runsheet.status = RunsheetStatus.DISPATCHED
        runsheet.dispatched_at = now
        runsheet.save(update_fields=["status", "dispatched_at", "updated_at"])

        rider_name = getattr(runsheet.rider, "full_name", None) or runsheet.rider.username
        rider_phone = getattr(runsheet.rider, "phone", "") or ""

        for item in runsheet.items.select_related("parcel").all():
            parcel = item.parcel
            parcel.status = ParcelStatus.OUT_FOR_DELIVERY
            parcel.save(update_fields=["status", "updated_at"])

            ParcelTrackingEvent.objects.create(
                parcel=parcel,
                status=ParcelStatus.OUT_FOR_DELIVERY,
                branch=runsheet.branch,
                description=f"Out for delivery with Rider {rider_name} ({rider_phone}) on {runsheet.runsheet_no}",
                actor=dispatched_by,
            )

            # Queue automated SMS/WhatsApp notification
            try:
                from apps.courier.tasks.notifications import send_out_for_delivery_notification
                if hasattr(send_out_for_delivery_notification, "delay"):
                    send_out_for_delivery_notification.delay(str(parcel.id), rider_name, rider_phone)
            except Exception:
                pass

        return {
            "success": True,
            "runsheet_no": runsheet.runsheet_no,
            "status": runsheet.status,
            "total_assigned": runsheet.total_assigned,
            "dispatched_at": now.isoformat(),
        }


def record_item_delivery(
    item_id: str,
    rider_user=None,
    cash_collected: Decimal = Decimal("0.00"),
    receiver_name: str = "",
    receiver_signature: str = "",
    delivery_photo=None,
    latitude: Decimal = None,
    longitude: Decimal = None,
) -> dict:
    """
    Marks a runsheet parcel as DELIVERED, captures Base64 PNG signature, delivery photo,
    GPS coordinates, and COD cash collected.
    """
    with transaction.atomic():
        try:
            item = RunsheetItem.objects.select_for_update().select_related(
                "runsheet", "runsheet__branch", "parcel"
            ).get(id=item_id)
        except RunsheetItem.DoesNotExist:
            raise ValidationError("Runsheet item not found.")

        runsheet = DeliveryRunsheet.objects.select_for_update().get(id=item.runsheet_id)
        if runsheet.status != RunsheetStatus.DISPATCHED:
            raise ValidationError(f"Runsheet {runsheet.runsheet_no} is not dispatched (status: {runsheet.status}).")

        if item.delivered_at is not None:
            raise ValidationError(f"Parcel {item.parcel.tracking_number} is already marked delivered.")

        parcel = Parcel.objects.select_for_update().get(id=item.parcel_id)
        collected_dec = Decimal(str(cash_collected or "0.00"))

        if parcel.cod_amount > Decimal("0.00") and collected_dec < parcel.cod_amount:
            raise ValidationError(
                f"Cash collected (PKR {collected_dec}) is less than required COD amount (PKR {parcel.cod_amount})."
            )

        now = timezone.now()
        item.delivered_at = now
        item.attempt_at = now
        item.cash_collected = collected_dec
        item.receiver_name = (receiver_name or parcel.consignee_name).strip()
        item.receiver_signature = receiver_signature
        if delivery_photo is not None:
            item.delivery_photo = delivery_photo
        if latitude is not None:
            item.delivery_latitude = Decimal(str(latitude))
        if longitude is not None:
            item.delivery_longitude = Decimal(str(longitude))
        item.ndr_reason = None
        item.ndr_notes = None
        item.save()

        parcel.status = ParcelStatus.DELIVERED
        parcel.delivery_attempts += 1
        if parcel.cod_amount > Decimal("0.00"):
            parcel.payment_status = PaymentStatus.COLLECTED
        parcel.save(update_fields=["status", "delivery_attempts", "payment_status", "updated_at"])

        runsheet.total_delivered += 1
        runsheet.total_collected_cash += collected_dec
        runsheet.save(update_fields=["total_delivered", "total_collected_cash", "updated_at"])

        ParcelTrackingEvent.objects.create(
            parcel=parcel,
            status=ParcelStatus.DELIVERED,
            branch=runsheet.branch,
            description=f"Delivered to {item.receiver_name}. Cash collected: PKR {collected_dec:,.2f}",
            actor=rider_user,
        )

        return {
            "success": True,
            "tracking_number": parcel.tracking_number,
            "status": parcel.status,
            "cash_collected": float(collected_dec),
            "delivered_at": now.isoformat(),
        }


def record_item_ndr(
    item_id: str,
    rider_user=None,
    ndr_reason: str = "",
    ndr_notes: str = "",
    latitude: Decimal = None,
    longitude: Decimal = None,
) -> dict:
    """
    Records a failed delivery attempt (Non-Delivery Report) with mandatory reason and GPS coordinates.
    Automatically triggers Return to Origin (RTO) if attempts >= 3 or parcel is refused.
    """
    clean_reason = (ndr_reason or "").strip().lower()
    if clean_reason not in NDRReason.values:
        raise ValidationError(
            f"Invalid or missing NDR reason '{ndr_reason}'. Allowed: {', '.join(NDRReason.values)}"
        )

    with transaction.atomic():
        try:
            item = RunsheetItem.objects.select_for_update().select_related(
                "runsheet", "runsheet__branch", "parcel"
            ).get(id=item_id)
        except RunsheetItem.DoesNotExist:
            raise ValidationError("Runsheet item not found.")

        runsheet = DeliveryRunsheet.objects.select_for_update().get(id=item.runsheet_id)
        if runsheet.status != RunsheetStatus.DISPATCHED:
            raise ValidationError(f"Runsheet {runsheet.runsheet_no} is not dispatched.")

        if item.delivered_at is not None:
            raise ValidationError(f"Parcel {item.parcel.tracking_number} is already marked delivered.")

        parcel = Parcel.objects.select_for_update().get(id=item.parcel_id)
        now = timezone.now()

        item.attempt_at = now
        item.ndr_reason = clean_reason
        item.ndr_notes = (ndr_notes or "").strip()
        if latitude is not None:
            item.delivery_latitude = Decimal(str(latitude))
        if longitude is not None:
            item.delivery_longitude = Decimal(str(longitude))
        item.save()

        parcel.delivery_attempts += 1
        # Automatic RTO rule: 3 failed attempts or explicit consignee refusal
        if parcel.delivery_attempts >= 3 or clean_reason == NDRReason.REFUSED:
            parcel.status = ParcelStatus.RETURNED_RTO
            event_desc = f"RTO Initiated ({clean_reason}): Attempt #{parcel.delivery_attempts}. Returning to origin."
        else:
            parcel.status = ParcelStatus.FAILED_NDR
            event_desc = f"Failed Delivery Attempt #{parcel.delivery_attempts} ({clean_reason}). {item.ndr_notes}".strip()

        parcel.save(update_fields=["status", "delivery_attempts", "updated_at"])

        runsheet.total_failed += 1
        runsheet.save(update_fields=["total_failed", "updated_at"])

        ParcelTrackingEvent.objects.create(
            parcel=parcel,
            status=parcel.status,
            branch=runsheet.branch,
            description=event_desc,
            actor=rider_user,
        )

        return {
            "success": True,
            "tracking_number": parcel.tracking_number,
            "status": parcel.status,
            "ndr_reason": clean_reason,
            "delivery_attempts": parcel.delivery_attempts,
            "rto_triggered": parcel.status == ParcelStatus.RETURNED_RTO,
        }
