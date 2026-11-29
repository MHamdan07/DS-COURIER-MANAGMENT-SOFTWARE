from decimal import Decimal
from django.db.models import Sum, Count, Q
from apps.courier.models import Parcel, ParcelStatus, PaymentStatus
from apps.masterdata.models import Customer


def get_merchant_wallet_summary(customer: Customer) -> dict:
    """
    Computes real-time COD wallet balances and delivery counts for a merchant.
    """
    parcels = Parcel.objects.filter(shipper=customer)

    # 1. Total Delivered & Ready for Remittance
    delivered_deposited = parcels.filter(
        status=ParcelStatus.DELIVERED,
        payment_status__in=[PaymentStatus.COLLECTED, PaymentStatus.DEPOSITED],
    )
    delivered_agg = delivered_deposited.aggregate(
        total_cod=Sum("cod_amount"),
        total_delivery_fees=Sum("delivery_fee"),
        total_cod_fees=Sum("cod_fee"),
        count=Count("id"),
    )
    gross_cod = delivered_agg["total_cod"] or Decimal("0.00")
    total_deductions = (delivered_agg["total_delivery_fees"] or Decimal("0.00")) + (
        delivered_agg["total_cod_fees"] or Decimal("0.00")
    )
    net_available_balance = max(Decimal("0.00"), gross_cod - total_deductions)

    # 2. In-Transit / Expected COD
    in_transit = parcels.filter(
        status__in=[ParcelStatus.BOOKED, ParcelStatus.PICKED_UP, ParcelStatus.ARRIVED_HUB, ParcelStatus.IN_TRANSIT, ParcelStatus.OUT_FOR_DELIVERY]
    )
    in_transit_agg = in_transit.aggregate(
        total_cod=Sum("cod_amount"),
        count=Count("id"),
    )
    pending_delivery_cod = in_transit_agg["total_cod"] or Decimal("0.00")

    # 3. Already Remitted
    remitted = parcels.filter(payment_status=PaymentStatus.REMITTED)
    remitted_agg = remitted.aggregate(
        total_cod=Sum("cod_amount"),
        count=Count("id"),
    )
    total_remitted = remitted_agg["total_cod"] or Decimal("0.00")

    # 4. NDR / Returns count
    failed_ndr_count = parcels.filter(status=ParcelStatus.FAILED_NDR).count()
    returned_rto_count = parcels.filter(status=ParcelStatus.RETURNED_RTO).count()

    return {
        "customer_id": str(customer.id),
        "customer_name": customer.name,
        "available_payout_balance": float(net_available_balance),
        "gross_collected_cod": float(gross_cod),
        "total_fees_deducted": float(total_deductions),
        "pending_delivery_cod": float(pending_delivery_cod),
        "total_remitted_cod": float(total_remitted),
        "counts": {
            "delivered": delivered_agg["count"] or 0,
            "in_transit": in_transit_agg["count"] or 0,
            "failed_ndr": failed_ndr_count,
            "returned_rto": returned_rto_count,
            "total_all_time": parcels.count(),
        },
    }
