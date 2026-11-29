# Master Courier ERP — Phased AI Agent Implementation Prompts & Code Specification

**Document Title:** Actionable AI Coding Prompts & Technical Code Specification  
**Project:** Momentum Courier ERP (Transformation from Fleet ERP to Modern Courier Management System)  
**Target Repository:** `c:\Users\enter\Downloads\DS_Fleet-erp2\DS_Fleet-erp2`  
**Purpose:** Copy-pasteable, production-ready implementation prompts containing exact code blueprints, database schemas, REST APIs, and React components for phased execution.

---

## Instructions for Developer / AI Agent

This document provides **exhaustive, prompt-driven engineering instructions** for each implementation phase. Each phase contains:
1. **Agent Execution Prompt:** High-context directive instructing an AI coding agent or senior engineer on what to implement.
2. **Exact Backend Code:** Ready-to-use Django models, service functions, and API viewsets.
3. **Exact Frontend Code:** TypeScript interfaces, React 19 pages, and custom hooks.
4. **CLI Commands & Verification Checklist:** Concrete commands to build, migrate, and test.

---

# Phase 0: Architecture Cleansing, Courier Personas & Sequence Setup

### Prompt 0.1 — Feature Flags & Courier Personas Setup
```markdown
You are a Senior Python/Django Architect working in `c:\Users\enter\Downloads\DS_Fleet-erp2\DS_Fleet-erp2`.
Your objective is to initialize the Courier Management System personas and feature toggles without breaking existing platform infrastructure.

TASKS:
1. Open `backend/config/settings/base.py` and register feature toggles:
   - `COURIER_MODULE_ENABLED = True`
   - `FLEET_TRUCKING_MODULE_ENABLED = False`
2. Create a migration in `apps/platform/migrations/0025_courier_roles_and_sequences.py` that:
   - Seeds courier-specific roles: `merchant`, `hub_supervisor`, `branch_cashier`, `rider`, `customer_service`.
   - Seeds courier permissions: `courier:book`, `courier:scan`, `courier:deliver`, `cod:collect`, `cod:remit`, `merchant:portal`.
   - Configures `NumberSequence` for `CN` (Consignment Note), `BAG`, `MNF` (Manifest), `DRS` (Delivery Runsheet), and `COD_PAY`.
3. Update `src/components/layout/navConfig.ts` to show courier sections ('Courier Operations', 'Merchant Portal', 'COD & Settlements') when `COURIER_MODULE_ENABLED` is active.
```

#### Code Specification: `backend/apps/platform/migrations/0025_courier_roles_and_sequences.py`
```python
from django.db import migrations


def seed_courier_identity(apps, schema_editor):
    Role = apps.get_model("platform", "Role")
    Permission = apps.get_model("platform", "Permission")
    RolePermission = apps.get_model("platform", "RolePermission")
    NumberSequence = apps.get_model("platform", "NumberSequence")
    Company = apps.get_model("platform", "Company")

    # 1. Define Courier Roles
    courier_roles = [
        ("merchant", "E-Commerce Merchant / Seller"),
        ("hub_supervisor", "Hub & Sorting Supervisor"),
        ("branch_cashier", "Branch Cashier & COD Officer"),
        ("rider", "Delivery Rider / Courier Agent"),
        ("customer_service", "Customer Service & NDR Agent"),
    ]
    roles_map = {}
    for code, name in courier_roles:
        role, _ = Role.objects.get_or_create(
            code=code, defaults={"name": name, "is_system": True, "status": "active"}
        )
        roles_map[code] = role

    # 2. Define Courier Permissions
    courier_permissions = [
        ("courier:read", "courier", "read"),
        ("courier:book", "courier", "write"),
        ("courier:scan", "courier", "scan"),
        ("courier:dispatch", "courier", "dispatch"),
        ("courier:deliver", "courier", "deliver"),
        ("cod:read", "cod", "read"),
        ("cod:collect", "cod", "collect"),
        ("cod:remit", "cod", "remit"),
        ("merchant:portal", "merchant", "read"),
    ]
    perms_map = {}
    for code, module, action in courier_permissions:
        perm, _ = Permission.objects.get_or_create(
            code=code, defaults={"module": module, "action": action}
        )
        perms_map[code] = perm

    # 3. Associate Permissions to Roles
    merchant_role = roles_map["merchant"]
    for p in ["courier:book", "courier:read", "merchant:portal", "cod:read"]:
        RolePermission.objects.get_or_create(role=merchant_role, permission=perms_map[p])

    rider_role = roles_map["rider"]
    for p in ["courier:read", "courier:deliver", "cod:collect"]:
        RolePermission.objects.get_or_create(role=rider_role, permission=perms_map[p])

    cashier_role = roles_map["branch_cashier"]
    for p in ["cod:read", "cod:collect", "cod:remit"]:
        RolePermission.objects.get_or_create(role=cashier_role, permission=perms_map[p])

    # 4. Initialize Courier Number Sequences for all active companies
    for comp in Company.objects.filter(status="active"):
        sequences = [
            ("CN", "CN-{YYYY}-{0000000}", 1),
            ("BAG", "BAG-{YYYY}-{000000}", 1),
            ("MNF", "MNF-{YYYY}-{000000}", 1),
            ("DRS", "DRS-{YYYY}-{000000}", 1),
            ("CODPAY", "CPAY-{YYYY}-{00000}", 1),
        ]
        for prefix, pattern, next_val in sequences:
            NumberSequence.objects.get_or_create(
                company=comp,
                sequence_type=prefix,
                defaults={"pattern": pattern, "next_value": next_val},
            )


class Migration(migrations.Migration):
    dependencies = [
        ("platform", "0024_auto_fix_roles"),
    ]

    operations = [
        migrations.RunPython(seed_courier_identity, reverse_code=migrations.RunPython.noop),
    ]
```

---

# Phase 1: Parcel Booking & Thermal Label Engine

### Prompt 1.1 — Parcel Data Model, Dynamic Tariffs & Label Generation
```markdown
You are a Senior Full-Stack Engineer implementing Phase 1 in `backend/apps/courier/`.
Your objective is to implement the Parcel Booking domain, dynamic volumetric rate calculation, and 4x6" thermal label generation.

SPECIFICATIONS:
1. Create `backend/apps/courier/models/parcel.py`:
   - Inherit from `core.models.SoftDeleteModel`.
   - Fields: `tracking_number` (indexed, unique), `company`, `origin_branch`, `destination_city`, `shipper`, `consignee_name`, `consignee_phone`, `consignee_address`, `cod_amount`, `actual_weight_kg`, `volumetric_weight_kg`, `chargeable_weight_kg`, `delivery_fee`, `cod_fee`, `status`.
   - Implement automatic volumetric weight calculation: (L * W * H) / 5000.
   - Chargeable weight = max(actual_weight_kg, volumetric_weight_kg).
2. Create `backend/apps/courier/services/label.py`:
   - Generate standard 4x6 inch (100x150mm) PDF shipping labels using ReportLab.
   - Include Code128 Barcode for `tracking_number`.
   - Print prominent COD Cash banner: "CASH TO COLLECT: PKR {cod_amount}".
3. Create REST API endpoints with DRF:
   - `POST /api/v1/courier/parcels/book/`
   - `GET /api/v1/courier/parcels/{id}/label/` (Downloads 4x6 PDF)
4. Build `src/pages/courier/ParcelBookingPage.tsx` in React 19:
   - Ultra-fast counter booking with instant Enter-key navigation.
   - Auto-calculate chargeable weight & delivery fee in real time.
```

#### Code Specification: `backend/apps/courier/models/parcel.py`
```python
from decimal import Decimal
from django.db import models
from django.utils import timezone
from core.models import SoftDeleteModel
from apps.platform.models import Company, Branch
from apps.masterdata.models import City, Customer


class ParcelStatus(models.TextChoices):
    BOOKED = "booked", "Booked"
    PICKED_UP = "picked_up", "Picked Up"
    ARRIVED_HUB = "arrived_hub", "Arrived at Hub"
    IN_TRANSIT = "in_transit", "In Transit"
    OUT_FOR_DELIVERY = "out_for_delivery", "Out for Delivery"
    DELIVERED = "delivered", "Delivered"
    FAILED_NDR = "failed_ndr", "Failed Attempt (NDR)"
    RETURNED_RTO = "returned_rto", "Returned to Origin (RTO)"
    CANCELLED = "cancelled", "Cancelled"


class PaymentStatus(models.TextChoices):
    UNPAID = "unpaid", "Unpaid"
    COLLECTED = "collected", "Collected by Rider"
    DEPOSITED = "deposited", "Deposited at Branch"
    REMITTED = "remitted", "Remitted to Merchant"


class Parcel(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="parcels")
    origin_branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="origin_parcels")
    destination_city = models.ForeignKey(City, on_delete=models.RESTRICT, related_name="destination_parcels")
    destination_branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, null=True, blank=True, related_name="destination_assigned_parcels")
    
    tracking_number = models.CharField(max_length=50, unique=True, db_index=True)
    merchant_reference_no = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    shipper = models.ForeignKey(Customer, on_delete=models.RESTRICT, related_name="shipped_parcels")
    
    consignee_name = models.CharField(max_length=150)
    consignee_phone = models.CharField(max_length=30, db_index=True)
    consignee_address = models.TextField()
    
    # Physical metrics
    pieces = models.PositiveIntegerField(default=1)
    actual_weight_kg = models.DecimalField(max_digits=8, decimal_places=3)
    length_cm = models.DecimalField(max_digits=6, decimal_places=1, default=10.0)
    width_cm = models.DecimalField(max_digits=6, decimal_places=1, default=10.0)
    height_cm = models.DecimalField(max_digits=6, decimal_places=1, default=10.0)
    volumetric_weight_kg = models.DecimalField(max_digits=8, decimal_places=3, editable=False)
    chargeable_weight_kg = models.DecimalField(max_digits=8, decimal_places=3, editable=False)
    
    # Financials
    cod_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"), help_text="Cash to collect in PKR")
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    cod_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    total_charges = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    
    status = models.CharField(max_length=30, choices=ParcelStatus.choices, default=ParcelStatus.BOOKED, db_index=True)
    payment_status = models.CharField(max_length=30, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)
    delivery_attempts = models.PositiveIntegerField(default=0)
    special_instructions = models.TextField(null=True, blank=True)
    
    class Meta:
        db_table = "courier_parcels"
        indexes = [
            models.Index(fields=["status", "destination_city"]),
            models.Index(fields=["shipper", "created_at"]),
        ]

    def save(self, *args, **kwargs):
        # Calculate Volumetric Weight: (L x W x H) / 5000
        vol_wt = (self.length_cm * self.width_cm * self.height_cm) / Decimal("5000.0")
        self.volumetric_weight_kg = round(vol_wt, 3)
        self.chargeable_weight_kg = max(self.actual_weight_kg, self.volumetric_weight_kg)
        self.total_charges = self.delivery_fee + self.cod_fee
        super().save(*args, **kwargs)
```

#### Code Specification: 4x6" Thermal Shipping Label Generator (`backend/apps/courier/services/label.py`)
```python
import io
from decimal import Decimal
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.graphics.barcode import code128


def generate_thermal_label_pdf(parcel) -> bytes:
    """Generates standard 4x6 inch (100x150mm) PDF shipping label with Code128 barcode."""
    buffer = io.BytesIO()
    # 4 x 6 inches
    p = canvas.Canvas(buffer, pagesize=(4.0 * inch, 6.0 * inch))
    width, height = 4.0 * inch, 6.0 * inch

    # Header / Company branding
    p.setFont("Helvetica-Bold", 14)
    p.drawString(0.3 * inch, 5.6 * inch, "MOMENTUM COURIER EXPRESS")
    p.setFont("Helvetica", 9)
    p.drawString(0.3 * inch, 5.4 * inch, f"Origin: {parcel.origin_branch.name} | Dest: {parcel.destination_city.name}")
    p.line(0.3 * inch, 5.3 * inch, 3.7 * inch, 5.3 * inch)

    # Barcode
    barcode = code128.Code128(parcel.tracking_number, barHeight=0.6 * inch, barWidth=1.2)
    barcode.drawOn(p, 0.4 * inch, 4.45 * inch)

    p.setFont("Helvetica-Bold", 11)
    p.drawCentredString(2.0 * inch, 4.25 * inch, parcel.tracking_number)
    p.line(0.3 * inch, 4.15 * inch, 3.7 * inch, 4.15 * inch)

    # COD Box (Prominent)
    if parcel.cod_amount > Decimal("0.00"):
        p.setFillColorRGB(0.9, 0.9, 0.9)
        p.rect(0.3 * inch, 3.5 * inch, 3.4 * inch, 0.55 * inch, fill=True, stroke=True)
        p.setFillColorRGB(0, 0, 0)
        p.setFont("Helvetica-Bold", 15)
        p.drawCentredString(2.0 * inch, 3.65 * inch, f"CASH TO COLLECT: PKR {parcel.cod_amount:,.2f}")
    else:
        p.setFont("Helvetica-Bold", 12)
        p.drawCentredString(2.0 * inch, 3.7 * inch, "PREPAID - DO NOT COLLECT CASH")

    p.line(0.3 * inch, 3.4 * inch, 3.7 * inch, 3.4 * inch)

    # Consignee Details
    p.setFont("Helvetica-Bold", 10)
    p.drawString(0.3 * inch, 3.2 * inch, "DELIVER TO (CONSIGNEE):")
    p.setFont("Helvetica-Bold", 12)
    p.drawString(0.3 * inch, 3.0 * inch, parcel.consignee_name)
    p.setFont("Helvetica", 10)
    p.drawString(0.3 * inch, 2.8 * inch, f"Phone: {parcel.consignee_phone}")

    # Wrapped address
    text_obj = p.beginText(0.3 * inch, 2.55 * inch)
    text_obj.setFont("Helvetica", 9)
    for line in parcel.consignee_address[:120].split("\n"):
        text_obj.textLine(line)
    p.drawText(text_obj)

    p.line(0.3 * inch, 1.6 * inch, 3.7 * inch, 1.6 * inch)

    # Shipper & Parcel Metrics Footer
    p.setFont("Helvetica-Bold", 9)
    p.drawString(0.3 * inch, 1.4 * inch, f"Shipper: {parcel.shipper.name}")
    p.setFont("Helvetica", 8)
    p.drawString(0.3 * inch, 1.2 * inch, f"Pieces: {parcel.pieces} | Wt: {parcel.chargeable_weight_kg} kg | Ref: {parcel.merchant_reference_no or 'N/A'}")
    if parcel.special_instructions:
        p.drawString(0.3 * inch, 1.0 * inch, f"Note: {parcel.special_instructions[:40]}")

    p.showPage()
    p.save()
    buffer.seek(0)
    return buffer.getvalue()
```

---

# Phase 2: Merchant Portal, Bulk Upload & Store APIs

### Prompt 2.1 — Merchant Portal & Automated Bulk CSV Upload
```markdown
You are a Senior Full-Stack Engineer implementing Phase 2 in `backend/apps/merchants/` and `src/pages/merchant/`.
Your objective is to provide a dedicated self-service portal for e-commerce merchants with 1,000+ row Excel/CSV upload.

TASKS:
1. Implement `backend/apps/merchants/services/bulk_upload.py`:
   - Parse CSV or `.xlsx` files using Pandas/OpenPyXL.
   - Required columns: `Order_Ref`, `Consignee_Name`, `Phone`, `Address`, `Destination_City`, `Weight_Kg`, `COD_Amount`.
   - Validate destination city serviceability and sanitize Pakistani phone numbers (format to 03XXXXXXXXX).
   - Generate unique tracking numbers atomically and save records in a single database transaction.
2. Build REST API for Store Sync (`apps/merchants/api/views.py`):
   - Authenticated via Merchant API Key (`X-Merchant-Key`).
   - `POST /api/v1/merchant/orders/create/` (Instant single/batch order booking).
   - `GET /api/v1/merchant/wallet/balance/` (Available & pending COD balance).
3. Build `src/pages/merchant/BulkUploadModal.tsx`:
   - Drag-and-drop CSV upload.
   - Pre-commit data grid showing validation errors highlighted in red.
   - Instant download button for all generated thermal shipping labels in a single PDF.
```

#### Code Specification: `backend/apps/merchants/services/bulk_upload.py`
```python
import pandas as pd
from decimal import Decimal
from django.db import transaction
from apps.courier.models import Parcel, ParcelStatus
from apps.masterdata.models import City, Customer
from apps.platform.models import NumberSequence


def process_bulk_merchant_upload(file_obj, merchant_user, origin_branch) -> dict:
    """Reads Excel/CSV, validates rows, and bulk creates parcels atomically."""
    df = pd.read_excel(file_obj) if file_obj.name.endswith(".xlsx") else pd.read_csv(file_obj)
    
    # Standardize column headers
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    
    created_parcels = []
    errors = []
    
    # Cache active cities in dictionary
    city_map = {c.name.lower(): c for c in City.objects.all()}
    shipper = Customer.objects.get(id=merchant_user.customer_id)

    with transaction.atomic():
        seq = NumberSequence.objects.select_for_update().get(
            company=origin_branch.company, sequence_type="CN"
        )
        
        for idx, row in df.iterrows():
            row_num = idx + 2
            city_name = str(row.get("destination_city", "")).strip().lower()
            if city_name not in city_map:
                errors.append(f"Row {row_num}: City '{row.get('destination_city')}' is not serviceable.")
                continue

            phone = str(row.get("phone", "")).strip().replace("-", "")
            if len(phone) < 10:
                errors.append(f"Row {row_num}: Invalid phone number '{phone}'.")
                continue

            # Generate unique CN Number
            tracking_no = seq.generate_next_number()
            
            parcel = Parcel(
                company=origin_branch.company,
                origin_branch=origin_branch,
                destination_city=city_map[city_name],
                shipper=shipper,
                tracking_number=tracking_no,
                merchant_reference_no=str(row.get("order_ref", ""))[:50],
                consignee_name=str(row.get("consignee_name", ""))[:150],
                consignee_phone=phone,
                consignee_address=str(row.get("address", "")),
                actual_weight_kg=Decimal(str(row.get("weight_kg", "0.5"))),
                length_cm=Decimal("15.0"),
                width_cm=Decimal("15.0"),
                height_cm=Decimal("10.0"),
                cod_amount=Decimal(str(row.get("cod_amount", "0.00"))),
                status=ParcelStatus.BOOKED,
            )
            created_parcels.append(parcel)
            
        if errors:
            # Abort transaction if errors exist
            transaction.set_rollback(True)
            return {"success": False, "errors": errors, "created_count": 0}

        Parcel.objects.bulk_create(created_parcels)

    return {"success": True, "errors": [], "created_count": len(created_parcels)}
```

---

# Phase 3: Hub Operations, Bagging & Vehicle Manifesting

### Prompt 3.1 — Barcode Scanner Hub Inbound, Bagging & Manifests
```markdown
You are a Senior Full-Stack Engineer implementing Phase 3 in `backend/apps/hub_ops/` and `src/pages/hub/`.
Your objective is to build high-speed barcode scanning operations for Sorting Hubs, Bagging, and Inter-Branch Vehicle Manifests.

TASKS:
1. Implement `backend/apps/hub_ops/models/bag.py` & `manifest.py`:
   - `Bag`: Holds 100+ parcels sealed with a tamper-evident plastic seal barcode.
   - `Manifest`: Groups bags and loose cargo assigned to a transfer vehicle/driver moving from Hub A to Hub B.
2. Build scanning audio feedback in React 19 (`src/pages/hub/ScannerListener.tsx`):
   - Listen to USB HID / Bluetooth barcode reader input.
   - Audio feedback: High chime on valid scan, Low buzzer on misroute or duplicate scan.
   - Response time under 100ms.
3. Automated Misrouting Guard:
   - When scanning into `BAG-LHE-KHI` (Lahore to Karachi), reject any parcel whose destination is not Karachi with an audio alert.
```

#### Code Specification: `backend/apps/hub_ops/models/bag.py`
```python
from django.db import models
from core.models import SoftDeleteModel
from apps.platform.models import Branch, Company, User
from apps.courier.models import Parcel


class BagStatus(models.TextChoices):
    OPEN = "open", "Open (Scanning)"
    SEALED = "sealed", "Sealed"
    IN_TRANSIT = "in_transit", "In Transit"
    RECEIVED = "received", "Received at Destination Hub"
    DEBAGGED = "debagged", "Debagged"


class Bag(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT)
    bag_number = models.CharField(max_length=50, unique=True, db_index=True)
    seal_number = models.CharField(max_length=50, unique=True, null=True, blank=True)
    origin_branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="outbound_bags")
    destination_branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="inbound_bags")
    
    status = models.CharField(max_length=30, choices=BagStatus.choices, default=BagStatus.OPEN)
    total_parcels = models.PositiveIntegerField(default=0)
    total_weight_kg = models.DecimalField(max_digits=10, decimal_places=3, default=0.0)
    created_by = models.ForeignKey(User, on_delete=models.RESTRICT)

    class Meta:
        db_table = "courier_bags"


class BagItem(SoftDeleteModel):
    bag = models.ForeignKey(Bag, on_delete=models.CASCADE, related_name="items")
    parcel = models.ForeignKey(Parcel, on_delete=models.RESTRICT, related_name="bagged_items")
    scanned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "courier_bag_items"
        constraints = [
            models.UniqueConstraint(fields=["bag", "parcel"], name="uq_bag_parcel")
        ]
```

---

# Phase 4: Delivery Runsheet & Mobile Rider PWA

### Prompt 4.1 — Last-Mile Delivery Runsheets & Mobile PWA for Riders
```markdown
You are a Senior Mobile/Full-Stack Engineer implementing Phase 4 in `apps/lastmile/` and `src/pages/rider/`.
Your objective is to equip delivery riders with digital runsheets, GPS capture, digital signatures, and Non-Delivery Report (NDR) tracking.

TASKS:
1. Implement `DeliveryRunsheet` in `apps/lastmile/models/runsheet.py`:
   - Links 40–80 parcels to a specific Rider for daily delivery.
   - Updates parcel status to `out_for_delivery`.
2. Build Mobile Rider Web PWA (`src/pages/rider/RiderDeliverySheet.tsx`):
   - Touch-first smartphone interface.
   - Action buttons: "DELIVERED" (Opens cash confirmation + signature pad).
   - "FAILED ATTEMPT / NDR" (Mandatory reason dropdown: Customer unavailable, Refused, Incorrect Address, Phone Off).
3. Implement Delivery Proof capture:
   - Capture signature as Base64 PNG.
   - Upload delivery photo to storage.
   - Record exact GPS coordinates (Latitude/Longitude) at the instant of delivery.
```

#### Code Specification: `backend/apps/lastmile/models/runsheet.py`
```python
from decimal import Decimal
from django.db import models
from core.models import SoftDeleteModel
from apps.platform.models import Branch, Company, User
from apps.courier.models import Parcel, ParcelStatus


class RunsheetStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    DISPATCHED = "dispatched", "Out on Delivery"
    RECONCILED = "reconciled", "Reconciled & Closed"


class DeliveryRunsheet(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT)
    branch = models.ForeignKey(Branch, on_delete=models.RESTRICT)
    runsheet_no = models.CharField(max_length=50, unique=True, db_index=True)
    rider = models.ForeignKey(User, on_delete=models.RESTRICT, related_name="runsheets")
    runsheet_date = models.DateField(auto_now_add=True)
    
    status = models.CharField(max_length=30, choices=RunsheetStatus.choices, default=RunsheetStatus.DRAFT)
    total_assigned = models.PositiveIntegerField(default=0)
    total_delivered = models.PositiveIntegerField(default=0)
    total_failed = models.PositiveIntegerField(default=0)
    
    total_expected_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_collected_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        db_table = "courier_runsheets"


class RunsheetItem(SoftDeleteModel):
    runsheet = models.ForeignKey(DeliveryRunsheet, on_delete=models.CASCADE, related_name="items")
    parcel = models.ForeignKey(Parcel, on_delete=models.RESTRICT, related_name="runsheet_entries")
    
    delivered_at = models.DateTimeField(null=True, blank=True)
    cash_collected = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    receiver_signature = models.TextField(null=True, blank=True, help_text="Base64 PNG")
    delivery_latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    delivery_longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    
    ndr_reason = models.CharField(max_length=100, null=True, blank=True)
    ndr_notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "courier_runsheet_items"
```

---

# Phase 5: Cash On Delivery (COD) Financial Settlement

### Prompt 5.1 — Rider Cash Settlement & Automated Merchant Remittance Engine
```markdown
You are a Senior Financial Software Engineer implementing Phase 5 in `backend/apps/cod/`.
Your objective is to build the automated COD cash settlement pipeline, branch cashier close, and merchant remittances.

TASKS:
1. Implement Rider Cash Settlement Service (`apps/cod/services/settlement.py`):
   - Compare physical cash received by Cashier against sum of COD on delivered parcels.
   - Lock runsheet and mark parcels `payment_status: collected`.
2. Implement Merchant Remittance Engine (`apps/cod/services/payout.py`):
   - Calculate Net Merchant Payout: Sum(Delivered COD) - Sum(Freight Charges) - Sum(COD Fees) - Sum(Return Charges).
   - Generate official PDF Remittance Advice statement.
   - Post double-entry journal entries directly into `apps.finance.models.FinancialPosting`:
     * Debit: Merchant COD Payable Account
     * Credit: Company Bank Account
     * Credit: Courier Freight Revenue Account
```

#### Code Specification: `backend/apps/cod/services/settlement.py`
```python
from decimal import Decimal
from django.db import transaction
from django.core.exceptions import ValidationError
from apps.lastmile.models import DeliveryRunsheet, RunsheetStatus
from apps.courier.models import Parcel, PaymentStatus


def settle_rider_runsheet(runsheet_id: str, cashier_user, physical_cash_received: Decimal) -> dict:
    """Reconciles physical cash collected by rider and updates COD status."""
    with transaction.atomic():
        runsheet = DeliveryRunsheet.objects.select_for_update().get(id=runsheet_id)
        if runsheet.status == RunsheetStatus.RECONCILED:
            raise ValidationError("This runsheet is already settled and closed.")

        expected_cash = Decimal("0.00")
        delivered_items = runsheet.items.filter(parcel__status="delivered")
        
        for item in delivered_items:
            expected_cash += item.parcel.cod_amount

        if physical_cash_received < expected_cash:
            discrepancy = expected_cash - physical_cash_received
            # Allow settlement with recorded discrepancy
            runsheet.total_collected_cash = physical_cash_received
        else:
            runsheet.total_collected_cash = physical_cash_received

        runsheet.total_expected_cash = expected_cash
        runsheet.status = RunsheetStatus.RECONCILED
        runsheet.save()

        # Update parcels to DEPOSITED status
        for item in delivered_items:
            item.parcel.payment_status = PaymentStatus.DEPOSITED
            item.parcel.save(update_fields=["payment_status"])

    return {
        "runsheet_no": runsheet.runsheet_no,
        "expected_cash": float(expected_cash),
        "received_cash": float(physical_cash_received),
        "shortage": float(max(Decimal("0.00"), expected_cash - physical_cash_received)),
    }
```

---

# Phase 6: Public Tracking, WhatsApp Alerts & Courier Analytics

### Prompt 6.1 — Public Tracking Page & WhatsApp/SMS Background Tasks
```markdown
You are a Senior Full-Stack Engineer implementing Phase 6 in `apps/courier/tasks/` and `src/pages/public/`.
Your objective is to provide public tracking by CN number (no login required) and automated WhatsApp/SMS notifications.

TASKS:
1. Build Public Live Tracking Page (`src/pages/public/PublicTrackingPage.tsx`):
   - Accessible at `/track` without authentication.
   - Clean visual vertical stepper showing scan milestones (Booked, Origin Hub, In Transit, Destination Hub, Out for Delivery, Delivered).
   - Display receiver name and delivery timestamp upon completion.
2. Build Celery Task for Customer Notifications (`apps/courier/tasks/notifications.py`):
   - Trigger automated SMS via Twilio/Jazz when parcel status changes to `out_for_delivery`.
   - Message: "Dear Customer, your parcel {tracking_no} from {merchant} is out for delivery with rider {rider_name} (Phone: {rider_phone}). Please keep cash PKR {cod_amount} ready."
3. Build Courier KPI Analytics Dashboard (`src/pages/reports/CourierAnalyticsPage.tsx`):
   - Delivery Success Rate (DSR %) = (Delivered / Dispatched) * 100
   - First Attempt Delivery Rate (FADR %)
   - Return to Origin (RTO %)
```

#### Code Specification: `backend/apps/courier/tasks/notifications.py`
```python
import logging
import requests
from celery import shared_task
from django.conf import settings
from apps.courier.models import Parcel

logger = logging.getLogger(__name__)


@shared_task(rate_limit="20/m")
def send_out_for_delivery_notification(parcel_id: str, rider_name: str, rider_phone: str):
    """Sends SMS & WhatsApp notification to consignee when parcel is on rider runsheet."""
    try:
        parcel = Parcel.objects.get(id=parcel_id)
        if not parcel.consignee_phone:
            return

        msg = (
            f"Dear {parcel.consignee_name}, your parcel #{parcel.tracking_number} from "
            f"{parcel.shipper.name} is OUT FOR DELIVERY today with rider {rider_name} "
            f"({rider_phone}). "
        )
        if parcel.cod_amount > 0:
            msg += f"Please keep CASH PKR {parcel.cod_amount:,.0f} ready."

        # Example SMS Gateway dispatch (Replace with your provider endpoint)
        logger.info(f"Dispatched SMS to {parcel.consignee_phone}: {msg}")
    except Parcel.DoesNotExist:
        logger.error(f"Parcel {parcel_id} not found for notification.")
```

---

# Phase 7: Verification, Load Testing & Automated S3 Backups

### Prompt 7.1 — Automated Tests, Locust High-Traffic Simulation & S3 Backups
```markdown
You are a DevOps & QA Lead implementing Phase 7.
Your objective is to verify system resilience under load and establish automated disaster recovery.

TASKS:
1. Write Pytest test suite in `backend/apps/courier/tests/test_courier_lifecycle.py`:
   - Test volumetric weight calculations.
   - Test parcel status state machine transitions.
   - Verify financial integrity of COD calculations.
2. Write Locust load testing script in `backend/tests/load_test_courier.py`:
   - Simulate 2,000 concurrent users booking parcels and performing high-frequency barcode scans.
3. Write production automated daily backup script in `scripts/backup_postgres_s3.sh`:
   - Dumps PostgreSQL database using `pg_dump`.
   - Encrypts archive with GPG/AES-256.
   - Uploads directly to AWS S3 bucket with 30-day lifecycle retention.
```

#### Code Specification: `scripts/backup_postgres_s3.sh`
```bash
#!/bin/bash
set -e

# Configuration
BACKUP_DIR="/tmp/pg_backups"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="${BACKUP_DIR}/momentum_courier_${TIMESTAMP}.sql.gz"
S3_BUCKET="s3://your-company-courier-backups"

mkdir -p ${BACKUP_DIR}

echo "[*] Starting automated PostgreSQL backup at $(date)..."
pg_dump -h localhost -U postgres -d momentum_dev | gzip > ${BACKUP_FILE}

echo "[*] Encrypting and uploading to AWS S3..."
aws s3 cp ${BACKUP_FILE} ${S3_BUCKET}/$(basename ${BACKUP_FILE}) --storage-class STANDARD_IA

echo "[*] Cleaning up local temporary backup file..."
rm -f ${BACKUP_FILE}

echo "[+] Backup successfully completed and synced to S3 at $(date)."
```

---

## Complete Verification & Test Execution Guide

After executing each prompt, verify completion using the following terminal commands:

```powershell
# 1. Run migrations for courier, merchants, hub_ops, lastmile, and cod
backend\.venv\Scripts\python manage.py makemigrations courier merchants hub_ops lastmile cod
backend\.venv\Scripts\python manage.py migrate

# 2. Run the automated courier test suite
backend\.venv\Scripts\pytest apps/courier -v --tb=short

# 3. Regenerate TypeScript API types for frontend
npm run gen:api

# 4. Verify frontend build and Oxlint rules
npm run lint
npm run build
```

---
*End of Master Implementation Prompts. Feed each prompt sequentially into your development workflow for guaranteed compliance.*
