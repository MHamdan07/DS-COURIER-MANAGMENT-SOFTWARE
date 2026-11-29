import datetime
import uuid
from django.db import models
from django.utils import timezone
from core.models import BaseModel, SoftDeleteModel
from .organization import Branch, Company, Department


USER_STATUS_CHOICES = [
    ("invited", "Invited"),
    ("active", "Active"),
    ("suspended", "Suspended"),
    ("left", "Left"),
    ("revoked", "Revoked"),
]


class User(SoftDeleteModel):
    # id matches the Supabase Auth user UUID (sub claim)
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    department = models.ForeignKey(
        Department,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="department_id",
        related_name="users",
    )
    full_name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=50, null=True, blank=True)
    status = models.CharField(
        max_length=20,
        default="active",
        choices=USER_STATUS_CHOICES,
    )
    must_change_password = models.BooleanField(default=False)

    class Meta:
        db_table = "users"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["invited", "active", "suspended", "left", "revoked"]),
                name="chk_users_status",
            ),
        ]

    def __str__(self):
        return f"{self.full_name} ({self.email})"

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    @property
    def is_active(self):
        return self.status in ("active", "invited") and self.deleted_at is None


class Role(BaseModel):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)
    is_system = models.BooleanField(default=False)
    status = models.CharField(
        max_length=20,
        default="active",
        choices=[("active", "Active"), ("inactive", "Inactive")],
    )

    class Meta:
        db_table = "roles"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]),
                name="chk_roles_status",
            ),
        ]

    def __str__(self):
        return self.name


class Permission(BaseModel):
    code = models.CharField(max_length=100, unique=True)
    module = models.CharField(max_length=50)
    action = models.CharField(max_length=50)

    class Meta:
        db_table = "permissions"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(action__regex=r"^[a-z_]+$"),
                name="chk_permissions_action_format",
            ),
        ]

    def __str__(self):
        return self.code


class RolePermission(models.Model):
    role = models.ForeignKey(
        Role,
        on_delete=models.CASCADE,
        db_column="role_id",
        related_name="role_permissions",
    )
    permission = models.ForeignKey(
        Permission,
        on_delete=models.CASCADE,
        db_column="permission_id",
        related_name="permission_roles",
    )

    class Meta:
        db_table = "role_permissions"
        constraints = [
            models.UniqueConstraint(
                fields=["role", "permission"],
                name="uq_role_permissions",
            ),
        ]

    def __str__(self):
        return f"{self.role.code} -> {self.permission.code}"


class RolePermissionChangeLog(BaseModel):
    role = models.ForeignKey(
        Role,
        on_delete=models.CASCADE,
        db_column="role_id",
        related_name="permission_change_logs",
    )
    permission = models.ForeignKey(
        Permission,
        on_delete=models.CASCADE,
        db_column="permission_id",
        related_name="change_logs",
    )
    changed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_column="changed_by",
        related_name="+",
    )
    action = models.CharField(
        max_length=10,
        choices=[("grant", "Grant"), ("revoke", "Revoke")],
    )
    note = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "role_permission_change_logs"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.role.code} {self.action} {self.permission.code}"


class UserRoleAssignment(BaseModel):
    user = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        db_column="user_id",
        related_name="role_assignments",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.RESTRICT,
        db_column="role_id",
        related_name="user_assignments",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="user_role_assignments",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="branch_id",
        related_name="user_role_assignments",
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="department_id",
        related_name="user_role_assignments",
    )
    valid_from = models.DateField(default=timezone.localdate)
    valid_to = models.DateField(null=True, blank=True)
    assigned_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="assigned_by",
        related_name="+",
    )

    class Meta:
        db_table = "user_role_assignments"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True)
                | models.Q(valid_to__gte=models.F("valid_from")),
                name="chk_ura_dates",
            ),
            models.UniqueConstraint(
                fields=["user", "role", "company", "branch", "department"],
                name="uniq_user_role_scope",
                nulls_distinct=False,
            ),
        ]

    def clean(self):
        super().clean()
        if isinstance(self.valid_from, datetime.datetime):
            self.valid_from = self.valid_from.date()
        if isinstance(self.valid_to, datetime.datetime):
            self.valid_to = self.valid_to.date()

    def save(self, *args, **kwargs):
        if isinstance(self.valid_from, datetime.datetime):
            self.valid_from = self.valid_from.date()
        if isinstance(self.valid_to, datetime.datetime):
            self.valid_to = self.valid_to.date()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.email} -> {self.role.code} ({self.company.code})"


class RecordPermission(BaseModel):
    entity_type = models.CharField(max_length=50)
    entity_id = models.UUIDField()
    user = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="user_id",
        related_name="record_permissions",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="role_id",
        related_name="record_permissions",
    )
    access_level = models.CharField(
        max_length=20,
        choices=[
            ("read", "Read"),
            ("write", "Write"),
            ("approve", "Approve"),
        ],
    )
    granted_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="granted_by",
        related_name="+",
    )

    class Meta:
        db_table = "record_permissions"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(access_level__in=["read", "write", "approve"]),
                name="chk_record_permissions_access_level",
            ),
            models.CheckConstraint(
                condition=models.Q(user__isnull=False) | models.Q(role__isnull=False),
                name="chk_record_permissions_target",
            ),
        ]

    def __str__(self):
        return f"{self.entity_type}:{self.entity_id} - {self.access_level}"


class LoginHistory(BaseModel):
    user = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="user_id",
        related_name="login_history",
    )
    success = models.BooleanField()
    ip_address = models.CharField(max_length=100, null=True, blank=True)
    user_agent = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "login_history"
        verbose_name_plural = "login histories"

    def __str__(self):
        status_text = "Success" if self.success else "Failed"
        return f"{self.user} - {status_text} at {self.created_at}"
