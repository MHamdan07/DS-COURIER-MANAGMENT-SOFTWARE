from django.db import models
from django.db.models import F
from django.db.models.functions import Abs, Round
from core.models import BaseModel
from apps.platform.models import Branch, Company, User
from apps.masterdata.models import Vehicle, Vendor
from .workshop import Workshop
from .job import MaintenanceJob


class PartCategoryGroup(models.TextChoices):
    PRIME_MOVER_PARTS = "prime_mover_parts", "Prime Mover Parts"
    TRAILER_PARTS = "trailer_parts", "Trailer Parts"
    TYRES = "tyres", "Tyres"
    CONSUMABLES = "consumables", "Consumables"
    SPARE_PARTS = "spare_parts", "Spare Parts"
    SCRAP = "scrap", "Scrap"


class PartStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class StockLocationStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class RequisitionStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    ISSUED = "issued", "Issued"


class PurchaseRequestStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    RECEIVED = "received", "Received"


class StockMovementType(models.TextChoices):
    RECEIPT = "receipt", "Receipt"
    ISSUE = "issue", "Issue"
    RETURN = "return", "Return"
    ADJUSTMENT = "adjustment", "Adjustment"
    SCRAP = "scrap", "Scrap"


class PartCategory(BaseModel):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)
    category_group = models.CharField(
        max_length=50,
        choices=PartCategoryGroup.choices,
    )

    class Meta:
        db_table = "part_categories"
        verbose_name_plural = "Part categories"

    def __str__(self):
        return f"{self.code} - {self.name}"


class Part(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="parts",
    )
    part_no = models.CharField(max_length=100)
    name = models.CharField(max_length=255)
    part_category = models.ForeignKey(
        PartCategory,
        on_delete=models.RESTRICT,
        db_column="part_category_id",
        related_name="parts",
    )
    unit_of_measure = models.CharField(max_length=50)
    min_stock_level = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=0,
    )
    preferred_vendor = models.ForeignKey(
        Vendor,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="preferred_vendor_id",
        related_name="preferred_parts",
    )
    status = models.CharField(
        max_length=20,
        choices=PartStatus.choices,
        default=PartStatus.ACTIVE,
    )

    class Meta:
        db_table = "parts"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "part_no"],
                name="uq_parts_company_part_no",
            ),
            models.CheckConstraint(
                condition=models.Q(min_stock_level__gte=0),
                name="chk_parts_min_stock",
            ),
        ]

    def __str__(self):
        return f"{self.part_no} - {self.name}"


class StockLocation(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="stock_locations",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="stock_locations",
    )
    workshop = models.ForeignKey(
        Workshop,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="workshop_id",
        related_name="stock_locations",
    )
    name = models.CharField(max_length=255)
    status = models.CharField(
        max_length=20,
        choices=StockLocationStatus.choices,
        default=StockLocationStatus.ACTIVE,
    )

    class Meta:
        db_table = "stock_locations"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "name"],
                name="uq_stock_locations_company_name",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.branch.code})"


class StockBalance(BaseModel):
    part = models.ForeignKey(
        Part,
        on_delete=models.RESTRICT,
        db_column="part_id",
        related_name="stock_balances",
    )
    stock_location = models.ForeignKey(
        StockLocation,
        on_delete=models.RESTRICT,
        db_column="stock_location_id",
        related_name="balances",
    )
    quantity_on_hand = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=0,
    )
    average_unit_cost = models.DecimalField(
        max_digits=18,
        decimal_places=4,
        default=0,
    )
    stock_value = models.GeneratedField(
        expression=Round(F("quantity_on_hand") * F("average_unit_cost"), 2),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )

    class Meta:
        db_table = "stock_balances"
        constraints = [
            models.UniqueConstraint(
                fields=["part", "stock_location"],
                name="uq_stock_balances_part_location",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity_on_hand__gte=0),
                name="chk_stock_balances_qty",
            ),
            models.CheckConstraint(
                condition=models.Q(average_unit_cost__gte=0),
                name="chk_stock_balances_cost",
            ),
        ]

    def __str__(self):
        return f"{self.part.part_no} @ {self.stock_location.name}: {self.quantity_on_hand}"


class Requisition(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="requisitions",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="requisitions",
    )
    requisition_no = models.CharField(max_length=100)
    maintenance_job = models.ForeignKey(
        MaintenanceJob,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="maintenance_job_id",
        related_name="requisitions",
    )
    stock_location = models.ForeignKey(
        StockLocation,
        on_delete=models.RESTRICT,
        db_column="stock_location_id",
        related_name="requisitions",
    )
    requested_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="requested_by",
        related_name="requested_requisitions",
    )
    status = models.CharField(
        max_length=20,
        choices=RequisitionStatus.choices,
        default=RequisitionStatus.DRAFT,
    )

    class Meta:
        db_table = "requisitions"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "requisition_no"],
                name="uq_requisitions_company_no",
            ),
        ]

    def __str__(self):
        return f"{self.requisition_no} ({self.status})"


class RequisitionLine(BaseModel):
    requisition = models.ForeignKey(
        Requisition,
        on_delete=models.RESTRICT,
        db_column="requisition_id",
        related_name="lines",
    )
    part = models.ForeignKey(
        Part,
        on_delete=models.RESTRICT,
        db_column="part_id",
        related_name="requisition_lines",
    )
    quantity_requested = models.DecimalField(max_digits=14, decimal_places=3)
    quantity_issued = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=0,
    )

    class Meta:
        db_table = "requisition_lines"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity_requested__gt=0),
                name="chk_req_lines_qty_req",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(quantity_issued__gte=0)
                    & models.Q(quantity_issued__lte=models.F("quantity_requested"))
                ),
                name="chk_req_lines_qty_issued",
            ),
        ]

    def __str__(self):
        return f"{self.part.part_no}: req {self.quantity_requested}, issued {self.quantity_issued}"


class PurchaseRequest(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="purchase_requests",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="purchase_requests",
    )
    pr_no = models.CharField(max_length=100)
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vendor_id",
        related_name="purchase_requests",
    )
    requested_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="requested_by",
        related_name="requested_purchase_requests",
    )
    total_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=0,
    )
    status = models.CharField(
        max_length=20,
        choices=PurchaseRequestStatus.choices,
        default=PurchaseRequestStatus.DRAFT,
    )

    class Meta:
        db_table = "purchase_requests"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "pr_no"],
                name="uq_purchase_requests_company_no",
            ),
            models.CheckConstraint(
                condition=models.Q(total_amount__gte=0),
                name="chk_purchase_requests_total",
            ),
        ]

    def __str__(self):
        return f"{self.pr_no} - {self.total_amount} ({self.status})"


class PurchaseRequestLine(BaseModel):
    purchase_request = models.ForeignKey(
        PurchaseRequest,
        on_delete=models.RESTRICT,
        db_column="purchase_request_id",
        related_name="lines",
    )
    part = models.ForeignKey(
        Part,
        on_delete=models.RESTRICT,
        db_column="part_id",
        related_name="purchase_request_lines",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=18, decimal_places=4)
    amount = models.GeneratedField(
        expression=Round(F("quantity") * F("unit_cost"), 2),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )

    class Meta:
        db_table = "purchase_request_lines"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="chk_pr_lines_quantity",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_cost__gte=0),
                name="chk_pr_lines_unit_cost",
            ),
        ]

    def __str__(self):
        return f"{self.part.part_no}: {self.quantity} @ {self.unit_cost}"


class StockMovement(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="stock_movements",
    )
    movement_no = models.CharField(max_length=100)
    part = models.ForeignKey(
        Part,
        on_delete=models.RESTRICT,
        db_column="part_id",
        related_name="stock_movements",
    )
    stock_location = models.ForeignKey(
        StockLocation,
        on_delete=models.RESTRICT,
        db_column="stock_location_id",
        related_name="stock_movements",
    )
    movement_type = models.CharField(
        max_length=20,
        choices=StockMovementType.choices,
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=18, decimal_places=4)
    total_cost = models.GeneratedField(
        expression=Round(Abs(F("quantity")) * F("unit_cost"), 2),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )
    maintenance_job = models.ForeignKey(
        MaintenanceJob,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="maintenance_job_id",
        related_name="stock_movements",
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vehicle_id",
        related_name="stock_movements",
    )
    requisition = models.ForeignKey(
        Requisition,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="requisition_id",
        related_name="stock_movements",
    )
    purchase_request = models.ForeignKey(
        PurchaseRequest,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="purchase_request_id",
        related_name="stock_movements",
    )
    reason = models.TextField(null=True, blank=True)
    moved_at = models.DateTimeField(auto_now_add=True)
    moved_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="moved_by",
        related_name="stock_movements",
    )

    class Meta:
        db_table = "stock_movements"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "movement_no"],
                name="uq_stock_movements_company_no",
            ),
            models.CheckConstraint(
                condition=~models.Q(quantity=0),
                name="chk_stock_movements_nonzero",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_cost__gte=0),
                name="chk_stock_movements_unit_cost",
            ),
            models.CheckConstraint(
                condition=models.Q(movement_type="adjustment") | models.Q(quantity__gt=0),
                name="chk_stock_movements_qty",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(movement_type__in=["adjustment", "scrap"])
                    | models.Q(reason__isnull=False)
                ),
                name="chk_stock_movements_reason",
            ),
        ]

    def __str__(self):
        return f"{self.movement_no} - {self.movement_type} {self.quantity} of {self.part.part_no}"
