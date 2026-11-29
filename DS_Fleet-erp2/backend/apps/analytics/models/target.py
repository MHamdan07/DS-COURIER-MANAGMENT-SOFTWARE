from django.core.exceptions import ValidationError
from django.db import models
from core.models import BaseModel


class TargetScopeType(models.TextChoices):
    COMPANY = "company", "Company"
    BRANCH = "branch", "Branch"
    VEHICLE = "vehicle", "Vehicle"
    ROUTE = "route", "Route"
    DRIVER = "driver", "Driver"
    CUSTOMER = "customer", "Customer"


class Target(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="analytics_targets",
    )
    kpi_definition = models.ForeignKey(
        "analytics.KPIDefinition",
        on_delete=models.RESTRICT,
        db_column="kpi_definition_id",
        related_name="targets",
    )
    scope_type = models.CharField(max_length=20, choices=TargetScopeType.choices)
    scope_id = models.UUIDField()
    financial_period = models.ForeignKey(
        "platform.FinancialPeriod",
        on_delete=models.RESTRICT,
        db_column="financial_period_id",
        related_name="analytics_targets",
    )
    target_value = models.DecimalField(max_digits=18, decimal_places=4)

    class Meta:
        db_table = "targets"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "kpi_definition", "scope_type", "scope_id", "financial_period"],
                name="uq_targets",
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="idx_targets_company_id"),
            models.Index(fields=["kpi_definition"], name="idx_targets_kpi_id"),
            models.Index(fields=["financial_period"], name="idx_targets_period_id"),
            models.Index(fields=["scope_type", "scope_id"], name="idx_targets_scope"),
        ]

    def clean(self):
        super().clean()
        if self.financial_period_id and self.company_id:
            if self.financial_period.company_id != self.company_id:
                raise ValidationError(
                    f"Financial period {self.financial_period_id} does not belong to company {self.company_id}."
                )

        if self.scope_type and self.scope_id and self.company_id:
            self._validate_scope()

    def _validate_scope(self):
        from apps.masterdata.models import Customer, Driver, Route, Vehicle
        from apps.platform.models import Branch, Company

        if self.scope_type == TargetScopeType.COMPANY:
            if self.scope_id != self.company_id:
                raise ValidationError(f"For scope_type company, scope_id ({self.scope_id}) must equal company_id ({self.company_id}).")
            if not Company.objects.filter(id=self.scope_id).exists():
                raise ValidationError(f"Company {self.scope_id} does not exist.")

        elif self.scope_type == TargetScopeType.BRANCH:
            if not Branch.objects.filter(id=self.scope_id, company_id=self.company_id).exists():
                raise ValidationError(f"Branch {self.scope_id} does not exist or does not belong to company {self.company_id}.")

        elif self.scope_type == TargetScopeType.VEHICLE:
            if not Vehicle.objects.filter(id=self.scope_id, company_id=self.company_id).exists():
                raise ValidationError(f"Vehicle {self.scope_id} does not exist or does not belong to company {self.company_id}.")

        elif self.scope_type == TargetScopeType.ROUTE:
            if not Route.objects.filter(id=self.scope_id, company_id=self.company_id).exists():
                raise ValidationError(f"Route {self.scope_id} does not exist or does not belong to company {self.company_id}.")

        elif self.scope_type == TargetScopeType.DRIVER:
            if not Driver.objects.filter(id=self.scope_id, company_id=self.company_id).exists():
                raise ValidationError(f"Driver {self.scope_id} does not exist or does not belong to company {self.company_id}.")

        elif self.scope_type == TargetScopeType.CUSTOMER:
            if not Customer.objects.filter(id=self.scope_id, company_id=self.company_id).exists():
                raise ValidationError(f"Customer {self.scope_id} does not exist or does not belong to company {self.company_id}.")

    def __str__(self):
        return f"{self.kpi_definition.code} [{self.scope_type}:{self.scope_id}] -> {self.target_value}"
