from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.cod.models import RiderCashSettlement
from apps.courier.models import ParcelStatus, PaymentStatus
from apps.lastmile.models import DeliveryRunsheet, RunsheetStatus


def settle_rider_runsheet(
    runsheet_id: str,
    cashier_user,
    physical_cash_received: Decimal,
    notes: str = "",
) -> dict:
    """
    Reconciles physical cash handed over by the rider against the sum of COD
    on delivered parcels, locks the runsheet, and marks parcels DEPOSITED.
    """
    cash_dec = Decimal(str(physical_cash_received))
    if cash_dec < Decimal("0.00"):
        raise ValidationError("Physical cash received cannot be negative.")

    with transaction.atomic():
        try:
            runsheet = DeliveryRunsheet.objects.select_for_update().select_related("branch", "company").get(id=runsheet_id)
        except DeliveryRunsheet.DoesNotExist:
            raise ValidationError("Runsheet not found.")

        if runsheet.status == RunsheetStatus.RECONCILED:
            raise ValidationError("This runsheet is already settled and closed.")

        if runsheet.status == RunsheetStatus.DRAFT:
            raise ValidationError("Cannot settle a runsheet that has not been dispatched yet.")

        expected_cash = Decimal("0.00")
        delivered_items = list(
            runsheet.items.select_related("parcel").filter(parcel__status=ParcelStatus.DELIVERED)
        )

        for item in delivered_items:
            expected_cash += item.parcel.cod_amount

        shortage = max(Decimal("0.00"), expected_cash - cash_dec)

        runsheet.total_expected_cash = expected_cash
        runsheet.total_collected_cash = cash_dec
        runsheet.status = RunsheetStatus.RECONCILED
        runsheet.reconciled_at = timezone.now()
        runsheet.save(update_fields=["total_expected_cash", "total_collected_cash", "status", "reconciled_at", "updated_at"])

        # Mark delivered parcels as DEPOSITED at branch
        for item in delivered_items:
            if item.parcel.cod_amount > Decimal("0.00"):
                item.parcel.payment_status = PaymentStatus.DEPOSITED
                item.parcel.save(update_fields=["payment_status", "updated_at"])

        RiderCashSettlement.objects.create(
            company=runsheet.company,
            branch=runsheet.branch,
            runsheet=runsheet,
            cashier=cashier_user,
            expected_cash=expected_cash,
            received_cash=cash_dec,
            shortage_amount=shortage,
            notes=notes,
        )

    return {
        "success": True,
        "runsheet_no": runsheet.runsheet_no,
        "delivered_count": len(delivered_items),
        "expected_cash": float(expected_cash),
        "received_cash": float(cash_dec),
        "shortage": float(shortage),
        "status": runsheet.status,
    }
