from decimal import Decimal
from apps.courier.models import CourierTariff
from apps.masterdata.models import City


def calculate_parcel_quote(
    company_id,
    origin_city_id,
    destination_city_id,
    actual_weight_kg: Decimal,
    length_cm: Decimal,
    width_cm: Decimal,
    height_cm: Decimal,
    cod_amount: Decimal = Decimal("0.00"),
) -> dict:
    """
    Calculates dimensional weight and rates based on the best matching tariff.
    """
    # 1. Volumetric weight = (L x W x H) / 5000
    vol_wt = (Decimal(str(length_cm)) * Decimal(str(width_cm)) * Decimal(str(height_cm))) / Decimal("5000.0")
    vol_wt = round(vol_wt, 3)
    chargeable_wt = max(Decimal(str(actual_weight_kg)), vol_wt)

    # 2. Check if same city
    is_same_city = str(origin_city_id) == str(destination_city_id)

    # 3. Find tariff rule
    tariff = (
        CourierTariff.objects.filter(
            company_id=company_id,
            origin_city_id=origin_city_id,
            destination_city_id=destination_city_id,
            is_active=True,
        ).first()
    )

    if not tariff and is_same_city:
        tariff = CourierTariff.objects.filter(
            company_id=company_id,
            is_same_city=True,
            is_active=True,
        ).first()

    if not tariff:
        # Default domestic tariff
        tariff = CourierTariff.objects.filter(
            company_id=company_id,
            is_active=True,
        ).order_by("is_same_city").first()

    if tariff:
        pricing = tariff.calculate_charges(chargeable_wt, cod_amount)
    else:
        # Standard fallback rates if no tariff row exists yet
        base_rate = Decimal("150.00") if is_same_city else Decimal("220.00")
        extra_rate = Decimal("80.00")
        fee = base_rate
        if chargeable_wt > Decimal("0.500"):
            import math
            extra_units = Decimal(str(math.ceil(float(chargeable_wt - Decimal("0.500")))))
            fee += extra_units * extra_rate

        cod_fee = Decimal("0.00")
        if cod_amount > Decimal("0.00"):
            cod_fee = max(Decimal("50.00"), (cod_amount * Decimal("2.0")) / Decimal("100.0"))

        pricing = {
            "delivery_fee": round(fee, 2),
            "cod_fee": round(cod_fee, 2),
            "total_charges": round(fee + cod_fee, 2),
        }

    return {
        "actual_weight_kg": float(actual_weight_kg),
        "volumetric_weight_kg": float(vol_wt),
        "chargeable_weight_kg": float(chargeable_wt),
        "delivery_fee": float(pricing["delivery_fee"]),
        "cod_fee": float(pricing["cod_fee"]),
        "total_charges": float(pricing["total_charges"]),
        "tariff_name": tariff.name if tariff else "Standard Base Matrix",
    }
