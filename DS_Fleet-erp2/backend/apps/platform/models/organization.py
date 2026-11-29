from decimal import Decimal
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from core.models import BaseModel


STANDARD_STATUS_CHOICES = [
    ("active", "Active"),
    ("inactive", "Inactive"),
]

BRANCH_TYPE_CHOICES = [
    ("region", "Region"),
    ("head_office", "Head Office"),
    ("branch", "Branch"),
]

FINANCIAL_PERIOD_STATUS_CHOICES = [
    ("open", "Open"),
    ("closed", "Closed"),
]


class Currency(BaseModel):
    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=100)
    decimal_places = models.IntegerField(default=2)

    class Meta:
        db_table = "currencies"
        verbose_name_plural = "currencies"

    def __str__(self):
        return f"{self.code} - {self.name}"


class PakistanProvince(models.TextChoices):
    PUNJAB = "punjab", "Punjab"
    SINDH = "sindh", "Sindh"
    KP = "kp", "Khyber Pakhtunkhwa"
    BALOCHISTAN = "balochistan", "Balochistan"
    ICT = "ict", "Islamabad Capital Territory"
    GB = "gb", "Gilgit-Baltistan"
    AJK = "ajk", "Azad Jammu & Kashmir"


class Company(BaseModel):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)
    tax_registration_no = models.CharField(max_length=100, null=True, blank=True)
    ntn = models.CharField(max_length=50, null=True, blank=True, help_text="National Tax Number (e.g. 1234567-8)")
    strn = models.CharField(max_length=50, null=True, blank=True, help_text="Sales Tax Registration Number (13 digits)")
    base_currency = models.ForeignKey(
        Currency,
        on_delete=models.RESTRICT,
        db_column="base_currency_id",
        related_name="companies",
    )
    fiscal_year_start_month = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    status = models.CharField(
        max_length=20,
        default="active",
        choices=STANDARD_STATUS_CHOICES,
    )
    bank_name = models.CharField(
        max_length=255, null=True, blank=True, help_text="Bank name for remittance"
    )
    bank_account_title = models.CharField(
        max_length=255, null=True, blank=True, help_text="Account title for remittance"
    )
    bank_account_no = models.CharField(
        max_length=100, null=True, blank=True, help_text="Bank account number"
    )
    bank_iban = models.CharField(
        max_length=100, null=True, blank=True, help_text="International Bank Account Number (IBAN)"
    )

    class Meta:
        db_table = "companies"
        verbose_name_plural = "companies"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fiscal_year_start_month__gte=1)
                & models.Q(fiscal_year_start_month__lte=12),
                name="chk_companies_fiscal_year_month",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]),
                name="chk_companies_status",
            ),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class BusinessUnit(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="business_units",
    )
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=255)
    status = models.CharField(
        max_length=20,
        default="active",
        choices=[("active", "Active"), ("inactive", "Inactive")],
    )

    class Meta:
        db_table = "business_units"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "code"],
                name="uq_business_units_company_code",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]),
                name="chk_business_units_status",
            ),
        ]

    def __str__(self):
        return f"{self.company.code}:{self.code} - {self.name}"


class Branch(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="branches",
    )
    business_unit = models.ForeignKey(
        BusinessUnit,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="business_unit_id",
        related_name="branches",
    )
    parent_branch = models.ForeignKey(
        "self",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="parent_branch_id",
        related_name="sub_branches",
    )
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=255)
    branch_type = models.CharField(
        max_length=30,
        choices=[
            ("region", "Region"),
            ("head_office", "Head Office"),
            ("branch", "Branch"),
        ],
    )
    status = models.CharField(
        max_length=20,
        default="active",
        choices=[("active", "Active"), ("inactive", "Inactive")],
    )
    province = models.CharField(
        max_length=30,
        choices=PakistanProvince.choices,
        null=True,
        blank=True,
        help_text="Province (Punjab, Sindh, KP, Balochistan, ICT, GB, AJK)",
    )

    class Meta:
        db_table = "branches"
        verbose_name_plural = "branches"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "code"],
                name="uq_branches_company_code",
            ),
            models.CheckConstraint(
                condition=models.Q(branch_type__in=["region", "head_office", "branch"]),
                name="chk_branches_type",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]),
                name="chk_branches_status",
            ),
        ]

    def __str__(self):
        return f"{self.company.code}:{self.code} - {self.name}"


class Department(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="departments",
    )
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=255)
    status = models.CharField(
        max_length=20,
        default="active",
        choices=[("active", "Active"), ("inactive", "Inactive")],
    )

    class Meta:
        db_table = "departments"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "code"],
                name="uq_departments_company_code",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]),
                name="chk_departments_status",
            ),
        ]

    def __str__(self):
        return f"{self.company.code}:{self.code} - {self.name}"


class CostCentre(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="cost_centres",
    )
    business_unit = models.ForeignKey(
        BusinessUnit,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="business_unit_id",
        related_name="cost_centres",
    )
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=255)
    oracle_ref = models.CharField(max_length=100, null=True, blank=True)
    status = models.CharField(
        max_length=20,
        default="active",
        choices=[("active", "Active"), ("inactive", "Inactive")],
    )

    class Meta:
        db_table = "cost_centres"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "code"],
                name="uq_cost_centres_company_code",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]),
                name="chk_cost_centres_status",
            ),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class FinancialPeriod(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="financial_periods",
    )
    fiscal_year = models.IntegerField()
    period_no = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(
        max_length=20,
        default="open",
        choices=[("open", "Open"), ("closed", "Closed")],
    )

    class Meta:
        db_table = "financial_periods"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "fiscal_year", "period_no"],
                name="uq_financial_periods",
            ),
            models.CheckConstraint(
                condition=models.Q(period_no__gte=1) & models.Q(period_no__lte=12),
                name="chk_financial_periods_period_no",
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="chk_financial_periods_dates",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["open", "closed"]),
                name="chk_financial_periods_status",
            ),
        ]

    def clean(self):
        super().clean()
        if self.start_date:
            self.period_no = self.start_date.month

    def save(self, *args, **kwargs):
        if self.start_date:
            self.period_no = self.start_date.month
        super().save(*args, **kwargs)

    @property
    def name(self) -> str:
        month_str = self.start_date.strftime("%b %Y") if self.start_date else f"P{self.period_no}"
        return f"{month_str} – FY{self.fiscal_year} P{self.period_no}"

    def __str__(self):
        return f"{self.company.code} FY{self.fiscal_year} P{self.period_no}"


class TaxCode(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="tax_codes",
    )
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=255)
    tax_authority = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Tax authority (e.g. PRA, SRB, FBR, KPRA, BRA)",
    )
    rate_percent = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        validators=[
            MinValueValidator(Decimal("0.0000")),
            MaxValueValidator(Decimal("100.0000")),
        ],
    )
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        default="active",
        choices=[("active", "Active"), ("inactive", "Inactive")],
    )

    class Meta:
        db_table = "tax_codes"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "code", "valid_from"],
                name="uq_tax_codes",
            ),
            models.CheckConstraint(
                condition=models.Q(rate_percent__gte=0) & models.Q(rate_percent__lte=100),
                name="chk_tax_codes_rate",
            ),
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True)
                | models.Q(valid_to__gte=models.F("valid_from")),
                name="chk_tax_codes_dates",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]),
                name="chk_tax_codes_status",
            ),
        ]

    @property
    def is_locked(self) -> bool:
        """
        A code already used on any POSTED invoice line has its rate % and code locked.
        """
        return self.invoice_lines.filter(invoice__status="posted").exists()

    def __str__(self):
        return f"{self.code} ({self.rate_percent}%)"

