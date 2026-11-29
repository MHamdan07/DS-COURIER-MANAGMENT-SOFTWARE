from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models
from core.models import BaseModel, SoftDeleteModel


CUSTOMER_BILLING_CYCLE_CHOICES = [
    ("per_trip", "Per Trip"),
    ("monthly", "Monthly"),
]

CUSTOMER_STATUS_CHOICES = [
    ("active", "Active"),
    ("inactive", "Inactive"),
    ("pending_finance_review", "Pending Finance Review"),
]

CONTACT_ROLE_CHOICES = [
    ("operations", "Operations"),
    ("billing", "Billing"),
    ("management", "Management"),
    ("other", "Other"),
]

CONTRACT_TYPE_CHOICES = [
    ("per_trip", "Per Trip Rate Agreement"),
    ("service_agreement", "General Service Agreement"),
    ("rental", "Dedicated Fleet Rental"),
]

CONTRACT_STATUS_CHOICES = [
    ("draft", "Draft"),
    ("active", "Active"),
    ("expired", "Expired"),
    ("terminated", "Terminated"),
]

RATE_CARD_STATUS_CHOICES = [
    ("draft", "Draft"),
    ("active", "Active"),
    ("expired", "Expired"),
    ("superseded", "Superseded"),
]

CHARGE_TYPE_CHOICES = [
    ("freight", "Freight"),
    ("parking", "Parking"),
    ("rental", "Rental"),
    ("other", "Other"),
]

UNIT_CHOICES = [
    ("per_trip", "Per Trip"),
    ("per_day", "Per Day"),
    ("per_month", "Per Month"),
]


class Customer(SoftDeleteModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="customers",
    )
    owner_branch = models.ForeignKey(
        "platform.Branch",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="owner_branch_id",
        related_name="owned_customers",
        help_text="If NULL, customer belongs company-wide to all branches.",
    )
    customer_code = models.CharField(max_length=50)
    name = models.CharField(max_length=150)
    tax_registration_no = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Tax Registration No (NTN / STRN)",
    )
    ntn = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="National Tax Number (e.g. 1234567-8)",
    )
    strn = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Sales Tax Registration Number (13 digits)",
    )
    cnic = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="CNIC (e.g. 12345-1234567-1)",
    )
    credit_limit = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    payment_terms_days = models.IntegerField(null=True, blank=True)
    currency = models.ForeignKey(
        "platform.Currency",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="currency_id",
        related_name="customers",
    )
    billing_cycle = models.CharField(
        max_length=20,
        choices=CUSTOMER_BILLING_CYCLE_CHOICES,
        default="per_trip",
    )
    default_tax_code = models.ForeignKey(
        "platform.TaxCode",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="default_tax_code_id",
        related_name="customers",
    )
    oracle_customer_ref = models.CharField(max_length=100, null=True, blank=True)
    status = models.CharField(
        max_length=30,
        choices=CUSTOMER_STATUS_CHOICES,
        default="active",
    )

    class Meta:
        db_table = "customers"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "customer_code"],
                name="uq_customers_company_code",
            ),
            models.UniqueConstraint(
                fields=["company", "oracle_customer_ref"],
                condition=models.Q(oracle_customer_ref__isnull=False),
                name="uq_customers_oracle_ref",
            ),
            models.CheckConstraint(
                condition=models.Q(credit_limit__isnull=True)
                | models.Q(credit_limit__gte=Decimal("0.0")),
                name="chk_customers_credit_limit",
            ),
            models.CheckConstraint(
                condition=models.Q(payment_terms_days__isnull=True)
                | models.Q(payment_terms_days__gte=0),
                name="chk_customers_payment_terms",
            ),
        ]
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.customer_code})"


class CustomerContact(BaseModel):
    customer = models.ForeignKey(
        Customer,
        on_delete=models.RESTRICT,
        db_column="customer_id",
        related_name="contacts",
    )
    name = models.CharField(max_length=150)
    contact_role = models.CharField(
        max_length=20,
        choices=CONTACT_ROLE_CHOICES,
    )
    phone = models.CharField(max_length=50, null=True, blank=True)
    email = models.EmailField(max_length=254, null=True, blank=True)

    class Meta:
        db_table = "customer_contacts"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} - {self.customer.name} ({self.contact_role})"


class Contract(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="contracts",
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.RESTRICT,
        db_column="customer_id",
        related_name="contracts",
    )
    contract_no = models.CharField(max_length=50)
    contract_type = models.CharField(
        max_length=30,
        choices=CONTRACT_TYPE_CHOICES,
    )
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=CONTRACT_STATUS_CHOICES,
        default="draft",
    )
    document = models.ForeignKey(
        "masterdata.Document",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="document_id",
        related_name="contracts",
    )

    class Meta:
        db_table = "contracts"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "contract_no"],
                name="uq_contracts_company_no",
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__isnull=True)
                | models.Q(end_date__gte=models.F("start_date")),
                name="chk_contracts_dates",
            ),
        ]
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.contract_no} - {self.customer.name}"


class RateCard(BaseModel):
    contract = models.ForeignKey(
        Contract,
        on_delete=models.RESTRICT,
        db_column="contract_id",
        related_name="rate_cards",
    )
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=RATE_CARD_STATUS_CHOICES,
        default="draft",
    )

    class Meta:
        db_table = "rate_cards"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True)
                | models.Q(valid_to__gte=models.F("valid_from")),
                name="chk_rate_cards_dates",
            ),
        ]
        ordering = ["-valid_from"]

    def clean(self):
        super().clean()
        if self.contract_id and self.valid_from:
            qs = RateCard.objects.filter(contract_id=self.contract_id, valid_from=self.valid_from)
            if self.id:
                qs = qs.exclude(id=self.id)
            if qs.exists():
                raise ValidationError("A rate card version with this effective date already exists for this contract.")

    def __str__(self):
        return f"RateCard {self.id} for {self.contract.contract_no} ({self.valid_from} - {self.valid_to or 'ongoing'})"


class RateCardLine(BaseModel):
    rate_card = models.ForeignKey(
        RateCard,
        on_delete=models.RESTRICT,
        db_column="rate_card_id",
        related_name="lines",
    )
    charge_type = models.CharField(
        max_length=20,
        choices=CHARGE_TYPE_CHOICES,
    )
    route = models.ForeignKey(
        "masterdata.Route",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="route_id",
        related_name="rate_card_lines",
    )
    vehicle_type = models.ForeignKey(
        "masterdata.VehicleType",
        on_delete=models.RESTRICT,
        db_column="vehicle_type_id",
        related_name="rate_card_lines",
    )
    unit = models.CharField(
        max_length=20,
        choices=UNIT_CHOICES,
    )
    rate = models.DecimalField(
        max_digits=18,
        decimal_places=2,
    )

    class Meta:
        db_table = "rate_card_lines"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rate__gte=Decimal("0.0")),
                name="chk_rate_card_lines_rate",
            ),
        ]
        ordering = ["id"]

    def __str__(self):
        return f"{self.charge_type} ({self.vehicle_type.code}): {self.rate} {self.unit}"
