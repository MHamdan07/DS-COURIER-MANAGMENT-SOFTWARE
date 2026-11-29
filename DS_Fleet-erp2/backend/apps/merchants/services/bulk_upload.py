import csv
import io
import re
from decimal import Decimal
from django.db import transaction
from django.utils import timezone

from apps.courier.models import Parcel, ParcelStatus, PaymentStatus, ParcelTrackingEvent
from apps.courier.services.tariff import calculate_parcel_quote
from apps.masterdata.models import City, Customer
from apps.platform.services.number_sequence_service import get_next_number


def sanitize_pakistan_phone(phone_str: str) -> str:
    """Standardizes phone numbers to 03XXXXXXXXX format."""
    digits = re.sub(r"\D", "", phone_str)
    if digits.startswith("92"):
        digits = "0" + digits[2:]
    elif not digits.startswith("0") and len(digits) == 10:
        digits = "0" + digits
    return digits


def parse_upload_file(file_obj) -> list[dict]:
    """Parses Excel or CSV file into list of normalized dictionary rows."""
    filename = getattr(file_obj, "name", "").lower()
    rows = []

    if filename.endswith(".xlsx") or filename.endswith(".xls"):
        try:
            import pandas as pd
            df = pd.read_excel(file_obj)
            df.columns = [str(c).strip().lower().replace(" ", "_").replace("-", "_") for c in df.columns]
            rows = df.to_dict(orient="records")
        except ImportError:
            raise RuntimeError("pandas and openpyxl are required to read Excel files. Use CSV format or install openpyxl.")
    else:
        # Native CSV reading
        content = file_obj.read()
        if isinstance(content, bytes):
            content = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(content))
        for r in reader:
            normalized_row = {
                str(k).strip().lower().replace(" ", "_").replace("-", "_"): (v.strip() if v else "")
                for k, v in r.items()
                if k
            }
            rows.append(normalized_row)

    return rows


def process_bulk_merchant_upload(
    file_obj,
    shipper: Customer,
    origin_branch,
    booked_by_user=None,
) -> dict:
    """
    Validates CSV/Excel rows, computes tariffs, and atomically inserts parcels and tracking events.
    """
    try:
        raw_rows = parse_upload_file(file_obj)
    except Exception as e:
        return {"success": False, "errors": [f"File read error: {str(e)}"], "created_count": 0}

    if not raw_rows:
        return {"success": False, "errors": ["Uploaded file contains no data rows."], "created_count": 0}

    # Pre-fetch cities map: name (lower) -> City
    city_map = {c.name.strip().lower(): c for c in City.objects.all()}
    company = origin_branch.company
    origin_city = getattr(origin_branch, "city", None)
    origin_city_id = origin_city.id if origin_city else None

    parcels_to_create = []
    errors = []
    total_cod = Decimal("0.00")

    for idx, row in enumerate(raw_rows):
        row_num = idx + 2  # 1-based index + header

        # Required field: Destination City
        city_raw = str(row.get("destination_city", row.get("city", ""))).strip().lower()
        if not city_raw:
            errors.append(f"Row {row_num}: 'destination_city' is required.")
            continue
        dest_city = city_map.get(city_raw)
        if not dest_city:
            errors.append(f"Row {row_num}: Destination city '{city_raw}' is not recognized in system master data.")
            continue

        # Required field: Consignee Name
        consignee_name = str(row.get("consignee_name", row.get("name", row.get("customer_name", "")))).strip()
        if not consignee_name:
            errors.append(f"Row {row_num}: 'consignee_name' is missing.")
            continue

        # Required field: Phone
        phone_raw = str(row.get("phone", row.get("mobile", row.get("contact", "")))).strip()
        phone = sanitize_pakistan_phone(phone_raw)
        if len(phone) < 10 or len(phone) > 13:
            errors.append(f"Row {row_num}: Phone number '{phone_raw}' is invalid. Must be valid mobile digits.")
            continue

        # Required field: Address
        address = str(row.get("address", row.get("delivery_address", ""))).strip()
        if not address:
            errors.append(f"Row {row_num}: 'address' is required.")
            continue

        # Physical metrics
        try:
            weight_val = Decimal(str(row.get("weight_kg", row.get("weight", "0.5"))))
            if weight_val <= Decimal("0"):
                weight_val = Decimal("0.500")
        except Exception:
            weight_val = Decimal("0.500")

        try:
            cod_val = Decimal(str(row.get("cod_amount", row.get("cod", "0.00"))))
            if cod_val < Decimal("0"):
                cod_val = Decimal("0.00")
        except Exception:
            cod_val = Decimal("0.00")

        order_ref = str(row.get("order_ref", row.get("order_id", row.get("reference", "")))).strip()
        instructions = str(row.get("special_instructions", row.get("instructions", row.get("notes", "")))).strip()

        # Dynamic tariff quote for this item
        quote = calculate_parcel_quote(
            company_id=company.id,
            origin_city_id=origin_city_id,
            destination_city_id=dest_city.id,
            actual_weight_kg=weight_val,
            length_cm=Decimal("15.0"),
            width_cm=Decimal("15.0"),
            height_cm=Decimal("10.0"),
            cod_amount=cod_val,
        )

        parcels_to_create.append({
            "dest_city": dest_city,
            "consignee_name": consignee_name[:150],
            "phone": phone[:30],
            "address": address,
            "order_ref": order_ref[:100] if order_ref else None,
            "weight": weight_val,
            "cod": cod_val,
            "delivery_fee": Decimal(str(quote["delivery_fee"])),
            "cod_fee": Decimal(str(quote["cod_fee"])),
            "instructions": instructions or None,
        })
        total_cod += cod_val

    # If validation errors were found, abort before making DB writes
    if errors:
        return {
            "success": False,
            "errors": errors,
            "created_count": 0,
            "total_cod_amount": 0.0,
            "tracking_numbers": [],
        }

    # Execute atomic insertion
    created_tracking_numbers = []
    with transaction.atomic():
        parcel_instances = []
        for item in parcels_to_create:
            # Generate atomic CN Number
            try:
                tracking_no = get_next_number(
                    company_id=company.id,
                    branch_id=None,
                    document_type="parcel",
                )
            except Exception:
                import random
                tracking_no = f"CN-{timezone.now().year}-{random.randint(1000000, 9999999)}"

            created_tracking_numbers.append(tracking_no)

            parcel = Parcel(
                company=company,
                origin_branch=origin_branch,
                destination_city=item["dest_city"],
                shipper=shipper,
                tracking_number=tracking_no,
                merchant_reference_no=item["order_ref"],
                consignee_name=item["consignee_name"],
                consignee_phone=item["phone"],
                consignee_address=item["address"],
                actual_weight_kg=item["weight"],
                length_cm=Decimal("15.0"),
                width_cm=Decimal("15.0"),
                height_cm=Decimal("10.0"),
                cod_amount=item["cod"],
                delivery_fee=item["delivery_fee"],
                cod_fee=item["cod_fee"],
                status=ParcelStatus.BOOKED,
                payment_status=PaymentStatus.UNPAID,
                special_instructions=item["instructions"],
                booked_by=booked_by_user,
            )
            # save() calculates volumetric and sets initial tracking event
            parcel.save()
            parcel_instances.append(parcel)

    return {
        "success": True,
        "errors": [],
        "created_count": len(created_tracking_numbers),
        "total_cod_amount": float(total_cod),
        "tracking_numbers": created_tracking_numbers,
    }
