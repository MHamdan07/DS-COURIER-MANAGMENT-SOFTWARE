import uuid
from django.db import models
from core.models import BaseModel


class LeadIndustry(models.TextChoices):
    FMCG = "FMCG", "FMCG"
    CONSTRUCTION = "Construction", "Construction"
    RETAIL = "Retail", "Retail"
    OIL_AND_GAS = "Oil & Gas", "Oil & Gas"
    OTHER = "Other", "Other"


class LeadSource(models.TextChoices):
    REFERRAL = "Referral", "Referral"
    WEBSITE = "Website", "Website"
    COLD_CALL = "Cold Call", "Cold Call"
    EXISTING_CUSTOMER = "Existing Customer", "Existing Customer"
    TENDER = "Tender", "Tender"
    OTHER = "Other", "Other"


class LeadTemperature(models.TextChoices):
    HOT = "Hot", "Hot"
    WARM = "Warm", "Warm"
    COLD = "Cold", "Cold"


class LeadStage(models.TextChoices):
    NEW = "New", "New"
    CONTACTED = "Contacted", "Contacted"
    REQUIREMENT_GATHERED = "Requirement Gathered", "Requirement Gathered"
    QUOTATION_SENT = "Quotation Sent", "Quotation Sent"
    NEGOTIATION = "Negotiation", "Negotiation"
    WON = "Won", "Won"
    LOST = "Lost", "Lost"


class LostReason(models.TextChoices):
    PRICE_TOO_HIGH = "Price too high", "Price too high"
    COMPETITOR = "Competitor", "Competitor"
    SERVICE_AREA_NOT_COVERED = "Service area not covered", "Service area not covered"
    NO_RESPONSE = "No response", "No response"
    REQUIREMENT_CANCELLED = "Requirement cancelled", "Requirement cancelled"
    OTHER = "Other", "Other"


class Lead(BaseModel):
    """
    Core CRM Lead entity for logistics/transport commercial pipelines.
    """

    lead_no = models.CharField(max_length=50, unique=True, db_index=True)
    company_name = models.CharField(max_length=255)
    contact_person = models.CharField(max_length=255)
    phone = models.CharField(max_length=50, null=True, blank=True)
    email = models.EmailField(max_length=255, null=True, blank=True)

    industry = models.CharField(
        max_length=100,
        choices=LeadIndustry.choices,
        default=LeadIndustry.OTHER,
    )
    service_interest = models.JSONField(default=list, blank=True)
    expected_lanes = models.CharField(max_length=500, blank=True, default="")
    vehicle_type = models.ForeignKey(
        "masterdata.VehicleType",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="crm_leads",
    )
    est_monthly_trips = models.IntegerField(null=True, blank=True)
    est_monthly_value = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
    )
    source = models.CharField(
        max_length=100,
        choices=LeadSource.choices,
        default=LeadSource.OTHER,
    )
    temperature = models.CharField(
        max_length=20,
        choices=LeadTemperature.choices,
        default=LeadTemperature.WARM,
    )
    stage = models.CharField(
        max_length=50,
        choices=LeadStage.choices,
        default=LeadStage.NEW,
        db_index=True,
    )
    lost_reason = models.CharField(
        max_length=100,
        choices=LostReason.choices,
        null=True,
        blank=True,
    )
    lost_reason_details = models.TextField(blank=True, default="")

    owner = models.ForeignKey(
        "platform.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="crm_owned_leads",
    )
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        related_name="crm_leads",
    )
    branch = models.ForeignKey(
        "platform.Branch",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="crm_leads",
    )
    notes = models.TextField(blank=True, default="")

    # One-way link to ERP customer (set only upon Convert or Link)
    customer = models.ForeignKey(
        "masterdata.Customer",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="crm_leads",
    )
    converted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "crm_leads"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.lead_no} - {self.company_name}"


class LeadStageHistory(BaseModel):
    """
    Audit and timeline log of stage transitions for a lead.
    """

    lead = models.ForeignKey(
        Lead,
        on_delete=models.CASCADE,
        related_name="stage_history",
    )
    from_stage = models.CharField(max_length=50)
    to_stage = models.CharField(max_length=50)
    changed_by = models.ForeignKey(
        "platform.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    notes = models.TextField(blank=True, default="")
    lost_reason = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        db_table = "crm_lead_stage_history"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.lead.lead_no}: {self.from_stage} -> {self.to_stage}"
