from decimal import Decimal
from django.db import models
from django.utils import timezone
from core.models import BaseModel
from .identity import Role, User
from .organization import Branch, Company, Department

DOCUMENT_TYPES = [
    ("rrr", "RRR"),
    ("job", "Job"),
    ("dispatch", "Dispatch"),
    ("expense", "Expense"),
    ("maintenance", "Maintenance"),
    ("requisition", "Requisition"),
    ("purchase", "Purchase"),
    ("invoice", "Invoice"),
    ("adjustment", "Adjustment"),
    ("fuel", "Fuel"),
    ("incentive", "Incentive"),
]

APPROVAL_REQUEST_STATUS_CHOICES = [
    ("pending", "Pending"),
    ("approved", "Approved"),
    ("rejected", "Rejected"),
]


class AuditLog(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="company_id",
        related_name="audit_logs",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="branch_id",
        related_name="audit_logs",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="user_id",
        related_name="audit_logs",
    )
    action = models.CharField(
        max_length=20,
        choices=[
            ("create", "Create"),
            ("update", "Update"),
            ("delete", "Delete"),
            ("approve", "Approve"),
            ("reject", "Reject"),
            ("login", "Login"),
            ("self_override", "Self Override"),
            ("resolve_exception", "Resolve Exception"),
            ("stage_change", "Stage Change"),
            ("convert", "Convert"),
            ("link", "Link"),
        ],
    )
    entity_type = models.CharField(max_length=100)
    entity_id = models.UUIDField(null=True, blank=True)
    old_values = models.JSONField(null=True, blank=True)
    new_values = models.JSONField(null=True, blank=True)
    ip_address = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    action__in=[
                        "create",
                        "update",
                        "delete",
                        "approve",
                        "reject",
                        "login",
                        "self_override",
                        "resolve_exception",
                        "stage_change",
                        "convert",
                        "link",
                    ]
                ),
                name="chk_audit_logs_action",
            ),
        ]

    def __str__(self):
        return f"{self.action} on {self.entity_type}:{self.entity_id} by {self.user}"

    def save(self, *args, **kwargs):
        if not self.ip_address:
            try:
                from core.middleware import get_client_ip
                client_ip = get_client_ip()
                if client_ip:
                    self.ip_address = client_ip
            except Exception:
                pass

        if self.new_values is not None and isinstance(self.new_values, dict):
            try:
                from core.middleware import get_user_agent
                ua = get_user_agent()
                if ua and "user_agent" not in self.new_values:
                    self.new_values["user_agent"] = ua
            except Exception:
                pass

        super().save(*args, **kwargs)


class ApprovalRule(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="approval_rules",
    )
    document_type = models.CharField(max_length=30, choices=DOCUMENT_TYPES)
    min_amount = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    max_amount = models.DecimalField(
        max_digits=18, decimal_places=2, null=True, blank=True
    )
    level = models.IntegerField()
    approver_type = models.CharField(
        max_length=20,
        default="role",
        choices=[("role", "Role"), ("department", "Department"), ("user", "Specific User")],
    )
    approver_role = models.ForeignKey(
        Role,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="approver_role_id",
        related_name="approval_rules",
    )
    approver_department = models.ForeignKey(
        Department,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="approver_department_id",
        related_name="approval_rules",
    )
    approver_user = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="approver_user_id",
        related_name="approval_rules",
    )
    approver_scope = models.CharField(
        max_length=30,
        default="same_branch",
        choices=[("same_branch", "Same Branch"), ("company", "Company")],
    )
    status = models.CharField(
        max_length=20,
        default="active",
        choices=[("active", "Active"), ("inactive", "Inactive")],
    )

    class Meta:
        db_table = "approval_rules"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "document_type", "level"],
                name="uq_approval_rules",
            ),
            models.CheckConstraint(
                condition=models.Q(max_amount__isnull=True)
                | models.Q(max_amount__gte=models.F("min_amount")),
                name="chk_approval_rules_amounts",
            ),
            models.CheckConstraint(
                condition=models.Q(level__gte=1),
                name="chk_approval_rules_level",
            ),
            models.CheckConstraint(
                condition=models.Q(approver_scope__in=["same_branch", "company"]),
                name="chk_approval_rules_scope",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]),
                name="chk_approval_rules_status",
            ),
        ]

    def __str__(self):
        return f"{self.company.code} - {self.document_type} L{self.level} ({self.approver_role.code})"


class ApprovalRequest(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="approval_requests",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="branch_id",
        related_name="approval_requests",
    )
    document_type = models.CharField(max_length=30, choices=DOCUMENT_TYPES)
    document_id = models.UUIDField()
    amount = models.DecimalField(
        max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    requested_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        db_column="requested_by",
        related_name="requested_approvals",
    )
    current_level = models.IntegerField(default=1)
    required_levels = models.IntegerField()
    status = models.CharField(
        max_length=20,
        default="pending",
        choices=[
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    # P6: self-override fields
    self_approved = models.BooleanField(
        default=False,
        help_text="True when super_admin self-approves via approvals:self_override.",
    )
    self_override_reason = models.TextField(
        null=True,
        blank=True,
        help_text="Mandatory reason when super_admin self-approves.",
    )

    class Meta:
        db_table = "approval_requests"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "approved", "rejected"]),
                name="chk_approval_requests_status",
            ),
        ]

    def __str__(self):
        return f"Approval {self.document_type}:{self.document_id} [{self.status}]"


class ApprovalStep(BaseModel):
    approval_request = models.ForeignKey(
        ApprovalRequest,
        on_delete=models.RESTRICT,
        db_column="approval_request_id",
        related_name="steps",
    )
    level = models.IntegerField()
    approver_role = models.ForeignKey(
        Role,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="approver_role_id",
        related_name="+",
    )
    acted_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        db_column="acted_by",
        related_name="+",
    )
    action = models.CharField(
        max_length=20,
        choices=[
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("returned", "Returned"),
        ],
    )
    comment = models.TextField(null=True, blank=True)
    acted_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "approval_steps"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(action__in=["approved", "rejected", "returned"]),
                name="chk_approval_steps_action",
            ),
        ]

    def __str__(self):
        return f"{self.approval_request_id} L{self.level} {self.action} by {self.acted_by}"


class NumberSequence(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="number_sequences",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="branch_id",
        related_name="number_sequences",
    )
    document_type = models.CharField(max_length=50)
    prefix = models.CharField(max_length=20)
    next_number = models.BigIntegerField(default=1)
    padding = models.IntegerField(default=4)
    reset_policy = models.CharField(
        max_length=20,
        default="yearly",
        choices=[("never", "Never"), ("yearly", "Yearly")],
    )
    fiscal_year = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "number_sequences"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "branch", "document_type", "fiscal_year"],
                name="uq_number_sequences",
                nulls_distinct=False,
            ),
            models.CheckConstraint(
                condition=models.Q(reset_policy__in=["never", "yearly"]),
                name="chk_number_sequences_reset_policy",
            ),
        ]

    def __str__(self):
        return f"{self.company.code} - {self.document_type} ({self.prefix})"


class Setting(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="company_id",
        related_name="settings",
    )
    setting_key = models.CharField(max_length=100)
    setting_value = models.JSONField()

    class Meta:
        db_table = "settings"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "setting_key"],
                name="uq_settings",
                nulls_distinct=False,
            ),
        ]

    def __str__(self):
        return f"{self.company_id or 'GLOBAL'}:{self.setting_key}"


class AlertType(BaseModel):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)
    module = models.CharField(max_length=50)
    recipient_role = models.ForeignKey(
        Role,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="recipient_role_id",
        related_name="alert_types",
    )
    channels = models.JSONField(default=list)
    is_enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "alert_types"

    def __str__(self):
        return f"{self.code} - {self.name}"


class Notification(BaseModel):
    user = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        db_column="user_id",
        related_name="notifications",
    )
    alert_type = models.ForeignKey(
        AlertType,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="alert_type_id",
        related_name="notifications",
    )
    title = models.CharField(max_length=255)
    message = models.TextField(null=True, blank=True)
    entity_type = models.CharField(max_length=50, null=True, blank=True)
    entity_id = models.UUIDField(null=True, blank=True)
    channel = models.CharField(
        max_length=20,
        default="web",
        choices=[
            ("web", "Web"),
            ("email", "Email"),
            ("sms", "SMS"),
            ("whatsapp", "WhatsApp"),
            ("push", "Push"),
        ],
    )
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    channel__in=["web", "email", "sms", "whatsapp", "push"]
                ),
                name="chk_notifications_channel",
            ),
        ]

    def __str__(self):
        return f"Notification for {self.user}: {self.title}"


class IntegrationEvent(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="company_id",
        related_name="integration_events",
    )
    integration = models.CharField(
        max_length=20,
        choices=[
            ("tracker", "Tracker"),
            ("oracle", "Oracle"),
            ("fuel", "Fuel"),
        ],
    )
    direction = models.CharField(
        max_length=10,
        choices=[("in", "In"), ("out", "Out")],
    )
    event_type = models.CharField(max_length=100)
    entity_type = models.CharField(max_length=50, null=True, blank=True)
    entity_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[("success", "Success"), ("failed", "Failed")],
    )
    error_message = models.TextField(null=True, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "integration_events"
        ordering = ["-occurred_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(integration__in=["tracker", "oracle", "fuel"]),
                name="chk_integration_events_integration",
            ),
            models.CheckConstraint(
                condition=models.Q(direction__in=["in", "out"]),
                name="chk_integration_events_direction",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["success", "failed"]),
                name="chk_integration_events_status",
            ),
        ]

    def __str__(self):
        return f"{self.integration} {self.direction} ({self.event_type}) - {self.status}"
