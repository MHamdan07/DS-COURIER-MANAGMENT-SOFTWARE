import datetime
from decimal import Decimal
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from apps.platform.models import (
    AlertType,
    ApprovalRequest,
    ApprovalRule,
    ApprovalStep,
    AuditLog,
    Branch,
    BusinessUnit,
    Company,
    CostCentre,
    Currency,
    Department,
    FinancialPeriod,
    IntegrationEvent,
    LoginHistory,
    Notification,
    NumberSequence,
    Permission,
    RecordPermission,
    Role,
    RolePermission,
    Setting,
    TaxCode,
    User,
    UserRoleAssignment,
)


class CurrencySerializer(serializers.ModelSerializer):
    class Meta:
        model = Currency
        fields = ["id", "code", "name", "decimal_places", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class CompanySerializer(serializers.ModelSerializer):
    base_currency_code = serializers.CharField(source="base_currency.code", read_only=True)

    class Meta:
        model = Company
        fields = [
            "id",
            "code",
            "name",
            "tax_registration_no",
            "ntn",
            "strn",
            "base_currency",
            "base_currency_code",
            "fiscal_year_start_month",
            "status",
            "bank_name",
            "bank_account_title",
            "bank_account_no",
            "bank_iban",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_ntn(self, value):
        from core.validators import validate_ntn
        return validate_ntn(value)

    def validate_strn(self, value):
        from core.validators import validate_strn
        return validate_strn(value)


class BusinessUnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessUnit
        fields = ["id", "company", "code", "name", "status", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = [
            "id",
            "company",
            "business_unit",
            "parent_branch",
            "code",
            "name",
            "branch_type",
            "province",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "company", "code", "name", "status", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class CostCentreSerializer(serializers.ModelSerializer):
    class Meta:
        model = CostCentre
        fields = [
            "id",
            "company",
            "business_unit",
            "code",
            "name",
            "oracle_ref",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class FinancialPeriodSerializer(serializers.ModelSerializer):
    name = serializers.CharField(read_only=True)
    entries_count = serializers.SerializerMethodField()

    class Meta:
        model = FinancialPeriod
        fields = [
            "id",
            "company",
            "fiscal_year",
            "period_no",
            "start_date",
            "end_date",
            "status",
            "name",
            "entries_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "name", "entries_count", "created_at", "updated_at"]

    def get_entries_count(self, obj):
        return obj.financial_postings.count()

    def validate(self, attrs):
        instance = getattr(self, "instance", None)
        start_date = attrs.get("start_date") or (instance.start_date if instance else None)
        end_date = attrs.get("end_date") or (instance.end_date if instance else None)
        company = attrs.get("company") or (instance.company if instance else None)

        if start_date:
            attrs["period_no"] = start_date.month
            if "fiscal_year" not in attrs and not instance:
                attrs["fiscal_year"] = start_date.year

        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({"end_date": "End date cannot be earlier than start date."})

        # Allow edit of an open period with no entries; reject if has entries
        if instance:
            has_entries = instance.financial_postings.exists()
            dates_changed = (
                ("start_date" in attrs and attrs["start_date"] != instance.start_date)
                or ("end_date" in attrs and attrs["end_date"] != instance.end_date)
                or ("fiscal_year" in attrs and attrs["fiscal_year"] != instance.fiscal_year)
                or ("period_no" in attrs and attrs["period_no"] != instance.period_no)
            )
            if has_entries and dates_changed:
                raise serializers.ValidationError(
                    "Cannot edit dates or period number of a financial period that already contains journal postings."
                )

        # Reject overlapping dates
        if company and start_date and end_date:
            overlap_qs = FinancialPeriod.objects.filter(
                company=company,
                start_date__lte=end_date,
                end_date__gte=start_date,
            )
            if instance:
                overlap_qs = overlap_qs.exclude(id=instance.id)

            overlapping = overlap_qs.first()
            if overlapping:
                raise serializers.ValidationError(
                    f"Dates overlap with existing financial period FY{overlapping.fiscal_year} P{overlapping.period_no} "
                    f"({overlapping.start_date} to {overlapping.end_date})."
                )

        return attrs


class TaxCodeSerializer(serializers.ModelSerializer):
    rate_percent = serializers.DecimalField(max_digits=7, decimal_places=4, coerce_to_string=True)
    is_locked = serializers.SerializerMethodField()

    class Meta:
        model = TaxCode
        fields = [
            "id",
            "company",
            "code",
            "name",
            "rate_percent",
            "tax_authority",
            "valid_from",
            "valid_to",
            "status",
            "is_locked",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "is_locked", "created_at", "updated_at"]

    def get_is_locked(self, obj) -> bool:
        return obj.is_locked

    def validate_rate_percent(self, value):
        if value < Decimal("0.0000") or value > Decimal("100.0000"):
            raise serializers.ValidationError("Tax rate must be between 0 and 100%.")
        return value

    def validate(self, attrs):
        # Locked code check: if used on any posted invoice line, code and rate_percent cannot change
        if self.instance and self.instance.is_locked:
            if "code" in attrs and attrs["code"].strip().upper() != self.instance.code:
                raise serializers.ValidationError(
                    {"code": "Used on posted invoices — create a new code to change the rate."}
                )
            if "rate_percent" in attrs:
                new_rate = Decimal(str(attrs["rate_percent"]))
                if new_rate != Decimal(str(self.instance.rate_percent)):
                    raise serializers.ValidationError(
                        {"rate_percent": "Used on posted invoices — create a new code to change the rate."}
                    )
        return super().validate(attrs)



class UserSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone",
            "department",
            "department_name",
            "status",
            "must_change_password",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "email", "status", "must_change_password", "created_at", "updated_at"]

    def validate_phone(self, value):
        from core.validators import validate_phone_number
        return validate_phone_number(value)



class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = ["id", "code", "name", "is_system", "status", "permissions", "created_at", "updated_at"]
        read_only_fields = ["id", "is_system", "created_at", "updated_at"]

    def get_permissions(self, obj):
        from apps.platform.models import Permission, RolePermission
        if obj.code == "super_admin":
            return list(Permission.objects.values_list("code", flat=True))
        return list(
            RolePermission.objects.filter(role=obj)
            .values_list("permission__code", flat=True)
            .distinct()
        )


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ["id", "code", "module", "action", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class UserRoleAssignmentSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source="user.email", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    valid_from = serializers.DateField(required=False, default=timezone.localdate)
    valid_to = serializers.DateField(required=False, allow_null=True, default=None)

    class Meta:
        model = UserRoleAssignment
        fields = [
            "id",
            "user",
            "user_email",
            "role",
            "role_name",
            "company",
            "company_name",
            "branch",
            "branch_name",
            "department",
            "valid_from",
            "valid_to",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        validators = []

    def validate(self, attrs):
        user = attrs.get("user") or getattr(self.instance, "user", None)
        role = attrs.get("role") or getattr(self.instance, "role", None)
        company = attrs.get("company") or getattr(self.instance, "company", None)
        branch = attrs.get("branch") if "branch" in attrs else getattr(self.instance, "branch", None)
        valid_from = attrs.get("valid_from") or getattr(self.instance, "valid_from", None) or timezone.localdate()
        valid_to = attrs.get("valid_to") if "valid_to" in attrs else getattr(self.instance, "valid_to", None)

        if isinstance(valid_from, datetime.datetime):
            valid_from = valid_from.date()
        if isinstance(valid_to, datetime.datetime):
            valid_to = valid_to.date()

        attrs["valid_from"] = valid_from
        attrs["valid_to"] = valid_to

        if valid_to and valid_from and valid_to < valid_from:
            raise serializers.ValidationError({"detail": "valid_to cannot be earlier than valid_from."})

        # Check if user already actively has this role
        now = timezone.localdate()
        active_qs = UserRoleAssignment.objects.filter(
            user=user,
            role=role,
            company=company,
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        )

        if branch is not None:
            active_qs = active_qs.filter(Q(branch=branch) | Q(branch__isnull=True))
        else:
            active_qs = active_qs.filter(Q(branch__isnull=True) | Q(branch__isnull=False))

        if self.instance:
            active_qs = active_qs.exclude(pk=self.instance.pk)

        if active_qs.exists():
            raise serializers.ValidationError({"detail": "User already has this role."})

        return attrs

    def create(self, validated_data):
        user = validated_data.get("user")
        role = validated_data.get("role")
        company = validated_data.get("company")
        branch = validated_data.get("branch")
        department = validated_data.get("department")
        valid_from = validated_data.get("valid_from") or timezone.localdate()
        valid_to = validated_data.get("valid_to")
        request = self.context.get("request")
        assigned_by = request.user if request and getattr(request, "user", None) and request.user.is_authenticated else None

        # Check if there is an existing revoked / expired assignment to reactivate/update
        inactive_assignment = (
            UserRoleAssignment.objects.filter(
                user=user,
                role=role,
                company=company,
                branch=branch,
                valid_to__lt=timezone.localdate(),
            )
            .order_by("-updated_at")
            .first()
        )

        if inactive_assignment:
            inactive_assignment.valid_from = valid_from
            inactive_assignment.valid_to = valid_to
            if department is not None:
                inactive_assignment.department = department
            if assigned_by is not None:
                inactive_assignment.assigned_by = assigned_by
            inactive_assignment.save()
            return inactive_assignment

        validated_data["valid_from"] = valid_from
        if assigned_by and "assigned_by" not in validated_data:
            validated_data["assigned_by"] = assigned_by
        return super().create(validated_data)


ENTITY_TYPE_READABLE_MAP = {
    "resource_requisitions": "RRR",
    "rrr": "RRR",
    "jobs": "Job",
    "job": "Job",
    "trips": "Trip",
    "trip": "Trip",
    "dispatches": "Dispatch",
    "dispatch": "Dispatch",
    "invoices": "Invoice",
    "invoice": "Invoice",
    "journal_postings": "Journal Posting",
    "postings": "Journal Posting",
    "job_cards": "Job Card",
    "work_orders": "Job Card",
    "maintenance_job_cards": "Job Card",
    "vehicles": "Vehicle",
    "drivers": "Driver",
    "customers": "Customer",
    "vendors": "Vendor",
    "tariffs": "Tariff",
    "rate_cards": "Rate Card",
    "approval_requests": "Approval Request",
    "departments": "Department",
    "branches": "Branch",
    "users": "User",
    "roles": "Role",
    "parts": "Part",
    "tyres": "Tyre",
    "expenses": "Expense",
    "expense": "Expense",
    "fuel_logs": "Fuel Log",
}


class AuditLogSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source="user.email", read_only=True)
    user_name = serializers.SerializerMethodField()
    readable_entity_type = serializers.SerializerMethodField()
    document_number = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "company",
            "branch",
            "user",
            "user_email",
            "user_name",
            "action",
            "entity_type",
            "readable_entity_type",
            "entity_id",
            "document_number",
            "old_values",
            "new_values",
            "ip_address",
            "created_at",
        ]
        read_only_fields = fields

    def get_user_name(self, obj) -> str:
        if obj.user:
            return obj.user.full_name or obj.user.email or "Unknown"
        return "System"

    def get_readable_entity_type(self, obj) -> str:
        raw = (obj.entity_type or "").lower().strip()
        return ENTITY_TYPE_READABLE_MAP.get(raw, raw.replace("_", " ").title())

    def get_document_number(self, obj) -> str:
        vals = obj.new_values if isinstance(obj.new_values, dict) else (obj.old_values if isinstance(obj.old_values, dict) else {})
        raw_entity = (obj.entity_type or "").lower().strip()

        # 1. Operation Exception (#43) -> e.g. "Missing Rate – HQ-JOB-0008"
        if raw_entity in ["operation_exceptions", "operation_exception", "exceptions", "operationexception"]:
            type_label = None
            doc_no = None
            try:
                from apps.operations.models import OperationException, ExceptionType
                exc = OperationException.objects.select_related("job", "trip", "vehicle").filter(id=obj.entity_id).first()
                if exc:
                    type_label = dict(ExceptionType.choices).get(exc.exception_type, exc.exception_type.replace("_", " ").title())
                    if exc.job and exc.job.job_no:
                        doc_no = exc.job.job_no
                    elif exc.trip and exc.trip.trip_no:
                        doc_no = exc.trip.trip_no
                    elif exc.vehicle and exc.vehicle.unit_no:
                        doc_no = exc.vehicle.unit_no
                if not type_label:
                    exc_type = vals.get("exception_type")
                    if exc_type:
                        type_label = dict(ExceptionType.choices).get(exc_type, str(exc_type).replace("_", " ").title())
                if not doc_no:
                    if vals.get("job_no"):
                        doc_no = str(vals["job_no"])
                    elif vals.get("job_id"):
                        from apps.operations.models import Job
                        jb = Job.objects.filter(id=vals["job_id"]).first()
                        if jb:
                            doc_no = jb.job_no
                    elif vals.get("trip_no"):
                        doc_no = str(vals["trip_no"])
                    elif vals.get("trip_id"):
                        from apps.operations.models import Trip
                        tr = Trip.objects.filter(id=vals["trip_id"]).first()
                        if tr:
                            doc_no = tr.trip_no
            except Exception:
                pass

            if type_label and doc_no:
                return f"{type_label} – {doc_no}"
            if type_label:
                return type_label
            if doc_no:
                return doc_no

        # 2. Approval Request / Step (#43) -> e.g. "Approval – HQ-RRR-0009"
        if raw_entity in [
            "approval_requests",
            "approval_request",
            "approval_steps",
            "approval_step",
            "approvalrequest",
            "approvalstep",
        ]:
            doc_type = vals.get("document_type")
            doc_id = vals.get("document_id")
            if not doc_type or not doc_id:
                appr_req_id = vals.get("approval_request_id") or obj.entity_id
                if appr_req_id:
                    try:
                        from apps.platform.models import ApprovalRequest
                        appr_req = ApprovalRequest.objects.filter(id=appr_req_id).first()
                        if appr_req:
                            doc_type = appr_req.document_type
                            doc_id = appr_req.document_id
                    except Exception:
                        pass

            if doc_type and doc_id:
                resolved_no = None
                doc_type_str = str(doc_type).lower().strip()
                try:
                    if doc_type_str == "rrr":
                        from apps.operations.models import RRR
                        doc = RRR.objects.filter(id=doc_id).first()
                        if doc:
                            resolved_no = doc.rrr_no
                    elif doc_type_str == "job":
                        from apps.operations.models import Job
                        doc = Job.objects.filter(id=doc_id).first()
                        if doc:
                            resolved_no = doc.job_no
                    elif doc_type_str in ["trip", "dispatch"]:
                        from apps.operations.models import Trip
                        doc = Trip.objects.filter(id=doc_id).first()
                        if doc:
                            resolved_no = doc.trip_no
                    elif doc_type_str in ["expense", "expenses"]:
                        from apps.costs.models import Expense
                        doc = Expense.objects.filter(id=doc_id).first()
                        if doc:
                            resolved_no = doc.expense_no
                    elif doc_type_str in ["invoice", "invoices"]:
                        from apps.billing.models import Invoice
                        doc = Invoice.objects.filter(id=doc_id).first()
                        if doc:
                            resolved_no = doc.invoice_no
                    elif doc_type_str in ["job_card", "maintenance"]:
                        from apps.maintenance.models import JobCard
                        doc = JobCard.objects.filter(id=doc_id).first()
                        if doc:
                            resolved_no = doc.job_card_no
                    elif doc_type_str in ["fuel", "fuel_log", "fuel_transaction"]:
                        from apps.costs.models import FuelTransaction
                        doc = FuelTransaction.objects.filter(id=doc_id).first()
                        if doc:
                            resolved_no = getattr(doc, "fuel_no", None) or getattr(doc, "log_no", None)
                except Exception:
                    pass
                if resolved_no:
                    return f"Approval – {resolved_no}"

        # 3. Direct document field in vals
        for field in [
            "rrr_no",
            "rrr_number",
            "job_no",
            "job_number",
            "trip_no",
            "trip_number",
            "dispatch_number",
            "invoice_no",
            "invoice_number",
            "posting_no",
            "posting_number",
            "job_card_no",
            "job_card_number",
            "expense_no",
            "fuel_no",
            "advance_no",
            "pr_no",
            "requisition_no",
            "serial_no",
            "plate_number",
            "unit_no",
            "contract_no",
            "customer_code",
            "code",
            "document_number",
            "number",
            "reference",
            "name",
        ]:
            if vals and field in vals and vals[field]:
                return str(vals[field])

        # 4. Check linked parent ID in vals
        try:
            if vals.get("job_id"):
                from apps.operations.models import Job
                jb = Job.objects.filter(id=vals["job_id"]).first()
                if jb:
                    return jb.job_no
            if vals.get("trip_id"):
                from apps.operations.models import Trip
                tr = Trip.objects.filter(id=vals["trip_id"]).first()
                if tr:
                    return tr.trip_no
            if vals.get("rrr_id"):
                from apps.operations.models import RRR
                r = RRR.objects.filter(id=vals["rrr_id"]).first()
                if r:
                    return r.rrr_no
            if vals.get("contract_id"):
                from apps.masterdata.models import Contract
                c = Contract.objects.filter(id=vals["contract_id"]).first()
                if c:
                    return c.contract_no
            if vals.get("invoice_id"):
                from apps.billing.models import Invoice
                inv = Invoice.objects.filter(id=vals["invoice_id"]).first()
                if inv:
                    return inv.invoice_no
            if vals.get("vehicle_id"):
                from apps.masterdata.models import Vehicle
                veh = Vehicle.objects.filter(id=vals["vehicle_id"]).first()
                if veh:
                    return veh.unit_no
            if vals.get("tyre_id"):
                from apps.maintenance.models import Tyre
                ty = Tyre.objects.filter(id=vals["tyre_id"]).first()
                if ty:
                    return ty.serial_no
        except Exception:
            pass

        # 5. Direct database lookup by entity_id (#43)
        if obj.entity_id:
            try:
                if raw_entity in ["rrr", "rrrs"]:
                    from apps.operations.models import RRR
                    r = RRR.objects.filter(id=obj.entity_id).first()
                    if r:
                        return r.rrr_no
                elif raw_entity in ["job", "jobs"]:
                    from apps.operations.models import Job
                    j = Job.objects.filter(id=obj.entity_id).first()
                    if j:
                        return j.job_no
                elif raw_entity in ["trip", "trips"]:
                    from apps.operations.models import Trip
                    t = Trip.objects.filter(id=obj.entity_id).first()
                    if t:
                        return t.trip_no
                elif raw_entity in ["dispatch", "dispatches"]:
                    from apps.operations.models import Dispatch
                    d = Dispatch.objects.select_related("job").filter(id=obj.entity_id).first()
                    if d and d.job:
                        return d.job.job_no
                elif raw_entity in ["invoice", "invoices"]:
                    from apps.billing.models import Invoice
                    inv = Invoice.objects.filter(id=obj.entity_id).first()
                    if inv:
                        return inv.invoice_no
                elif raw_entity in ["expense", "expenses"]:
                    from apps.costs.models import Expense
                    exp = Expense.objects.filter(id=obj.entity_id).first()
                    if exp:
                        return exp.expense_no
                elif raw_entity in ["fuel_transaction", "fuel_transactions", "fuel"]:
                    from apps.costs.models import FuelTransaction
                    ft = FuelTransaction.objects.filter(id=obj.entity_id).first()
                    if ft:
                        return ft.fuel_no
                elif raw_entity in ["job_card", "maintenance_jobs", "job_cards"]:
                    from apps.maintenance.models import JobCard
                    jc = JobCard.objects.filter(id=obj.entity_id).first()
                    if jc:
                        return jc.job_card_no
                elif raw_entity in ["tyre", "tyres"]:
                    from apps.maintenance.models import Tyre
                    ty = Tyre.objects.filter(id=obj.entity_id).first()
                    if ty:
                        return ty.serial_no
                elif raw_entity in ["tyre_fitment", "tyre_fitments"]:
                    from apps.maintenance.models import TyreFitment
                    tf = TyreFitment.objects.select_related("tyre", "vehicle").filter(id=obj.entity_id).first()
                    if tf:
                        t_ser = tf.tyre.serial_no if tf.tyre else ""
                        v_no = tf.vehicle.unit_no if tf.vehicle else ""
                        return f"{t_ser} – {v_no}".strip(" –")
                elif raw_entity in ["contract", "contracts"]:
                    from apps.masterdata.models import Contract
                    ct = Contract.objects.filter(id=obj.entity_id).first()
                    if ct:
                        return ct.contract_no
                elif raw_entity in ["rate_card", "rate_cards"]:
                    from apps.masterdata.models import RateCard
                    rc = RateCard.objects.select_related("contract").filter(id=obj.entity_id).first()
                    if rc and rc.contract:
                        return rc.contract.contract_no
                elif raw_entity in ["vehicle", "vehicles"]:
                    from apps.masterdata.models import Vehicle
                    veh = Vehicle.objects.filter(id=obj.entity_id).first()
                    if veh:
                        return veh.unit_no
                elif raw_entity in ["driver", "drivers"]:
                    from apps.masterdata.models import Driver
                    dr = Driver.objects.filter(id=obj.entity_id).first()
                    if dr:
                        return dr.full_name
                elif raw_entity in ["customer", "customers"]:
                    from apps.masterdata.models import Customer
                    cust = Customer.objects.filter(id=obj.entity_id).first()
                    if cust:
                        return cust.name
                elif raw_entity in ["vendor", "vendors"]:
                    from apps.masterdata.models import Vendor
                    vend = Vendor.objects.filter(id=obj.entity_id).first()
                    if vend:
                        return vend.name
                elif raw_entity in ["user", "users"]:
                    from apps.platform.models import User
                    u = User.objects.filter(id=obj.entity_id).first()
                    if u:
                        return u.full_name or u.email
            except Exception:
                pass

        return ""



class LoginHistorySerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source="user.email", read_only=True)

    class Meta:
        model = LoginHistory
        fields = ["id", "user", "user_email", "success", "ip_address", "user_agent", "created_at"]
        read_only_fields = fields


class IntegrationEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = IntegrationEvent
        fields = [
            "id",
            "company",
            "integration",
            "direction",
            "event_type",
            "entity_type",
            "entity_id",
            "status",
            "error_message",
            "occurred_at",
            "created_at",
        ]
        read_only_fields = fields


class ApprovalRuleSerializer(serializers.ModelSerializer):
    min_amount = serializers.DecimalField(max_digits=18, decimal_places=2, coerce_to_string=True)
    max_amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, coerce_to_string=True, allow_null=True
    )
    approver_role_code = serializers.CharField(source="approver_role.code", read_only=True, default=None, allow_null=True)
    approver_role_name = serializers.CharField(source="approver_role.name", read_only=True, default=None, allow_null=True)
    approver_department_name = serializers.CharField(source="approver_department.name", read_only=True, default=None, allow_null=True)
    approver_user_name = serializers.CharField(source="approver_user.full_name", read_only=True, default=None, allow_null=True)

    class Meta:
        model = ApprovalRule
        fields = [
            "id",
            "company",
            "document_type",
            "min_amount",
            "max_amount",
            "level",
            "approver_type",
            "approver_role",
            "approver_role_code",
            "approver_role_name",
            "approver_department",
            "approver_department_name",
            "approver_user",
            "approver_user_name",
            "approver_scope",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        approver_type = attrs.get("approver_type", getattr(self.instance, "approver_type", "role")) or "role"
        doc_type = (attrs.get("document_type") or getattr(self.instance, "document_type", "") or "").lower().strip()

        if approver_type == "role":
            role = attrs.get("approver_role") or (getattr(self.instance, "approver_role", None) if "approver_type" not in attrs else None)
            if not role:
                raise serializers.ValidationError({"approver_role": "Signatory role is required when Approver Type is Role."})
            if role.code == "auditor":
                raise serializers.ValidationError({"approver_role": "Auditor cannot be assigned as an approver (#16)."})
            
            doc_perm_map = {
                "rrr": ["rrr:write", "approvals:write", "rrr:approve"],
                "job": ["jobs:approve", "operations:approve", "rrr:approve"],
                "dispatch": ["operations:approve", "dispatch:approve"],
                "trip": ["trips:verify", "operations:approve"],
                "invoice": ["invoices:approve", "invoices:post", "billing:approve"],
                "expense": ["expenses:approve", "trip_expenses:approve", "costs:approve"],
                "fuel": ["fuel:approve", "fuel:write", "costs:approve"],
                "job_card": ["maintenance:approve", "job_cards:approve"],
                "requisition": ["inventory:approve", "requisitions:approve"],
                "purchase": ["purchase:approve"],
                "advance": ["costs:approve", "advances:approve"],
            }
            req_perms = doc_perm_map.get(doc_type, [])
            if req_perms and role.code != "super_admin":
                has_perm = role.role_permissions.filter(permission__code__in=req_perms).exists()
                if not has_perm:
                    raise serializers.ValidationError({
                        "approver_role": f"Role '{role.name}' does not hold the required approval permission ({', '.join(req_perms)}) for document type '{doc_type}'."
                    })
        elif approver_type == "department":
            dept = attrs.get("approver_department") or (getattr(self.instance, "approver_department", None) if "approver_type" not in attrs else None)
            if not dept:
                raise serializers.ValidationError({"approver_department": "Department is required when Approver Type is Department (#15)."})
            if getattr(dept, "status", "active") != "active":
                raise serializers.ValidationError({"approver_department": "Cannot assign an inactive department as approver (#50)."})
            dept_code = (getattr(dept, "code", "") or "").upper()
            dept_name = (getattr(dept, "name", "") or "").lower()
            if dept_code == "AUD" or "audit" in dept_name:
                raise serializers.ValidationError({"approver_department": "Audit department cannot be assigned as an approver (#50)."})
        elif approver_type == "user":
            user = attrs.get("approver_user") or (getattr(self.instance, "approver_user", None) if "approver_type" not in attrs else None)
            if not user:
                raise serializers.ValidationError({"approver_user": "Specific user is required when Approver Type is Specific User (#15)."})
        return attrs


class ApprovalStepSerializer(serializers.ModelSerializer):
    acted_by_name = serializers.CharField(source="acted_by.full_name", read_only=True)
    approver_role_name = serializers.CharField(source="approver_role.name", read_only=True)

    class Meta:
        model = ApprovalStep
        fields = [
            "id",
            "level",
            "approver_role",
            "approver_role_name",
            "acted_by",
            "acted_by_name",
            "action",
            "comment",
            "acted_at",
        ]
        read_only_fields = fields


class ApprovalRequestSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=18, decimal_places=2, coerce_to_string=True)
    requested_by_name = serializers.CharField(source="requested_by.full_name", read_only=True)
    steps = ApprovalStepSerializer(many=True, read_only=True)
    can_act = serializers.SerializerMethodField()
    document_number = serializers.SerializerMethodField()
    awaiting_role_name = serializers.SerializerMethodField()
    no_other_approver = serializers.SerializerMethodField()
    last_action_by_name = serializers.SerializerMethodField()
    last_action_at = serializers.SerializerMethodField()
    last_action = serializers.SerializerMethodField()

    class Meta:
        model = ApprovalRequest
        fields = [
            "id",
            "company",
            "branch",
            "document_type",
            "document_id",
            "document_number",
            "amount",
            "requested_by",
            "requested_by_name",
            "current_level",
            "required_levels",
            "status",
            "self_approved",
            "self_override_reason",
            "closed_at",
            "created_at",
            "updated_at",
            "steps",
            "can_act",
            "awaiting_role_name",
            "no_other_approver",
            "last_action_by_name",
            "last_action_at",
            "last_action",
        ]
        read_only_fields = [
            "id",
            "document_number",
            "current_level",
            "required_levels",
            "status",
            "self_approved",
            "self_override_reason",
            "closed_at",
            "created_at",
            "updated_at",
            "steps",
            "can_act",
            "awaiting_role_name",
            "no_other_approver",
            "last_action_by_name",
            "last_action_at",
            "last_action",
        ]

    def get_document_number(self, obj) -> str:
        doc_type = (obj.document_type or "").lower().strip()
        doc_id = obj.document_id
        if not doc_id:
            return ""
        try:
            if doc_type == "rrr":
                from apps.operations.models import RRR
                return RRR.objects.filter(id=doc_id).values_list("rrr_no", flat=True).first() or ""
            elif doc_type == "job":
                from apps.operations.models import Job
                return Job.objects.filter(id=doc_id).values_list("job_no", flat=True).first() or ""
            elif doc_type in ("job_card", "maintenance", "maintenance_job_card", "work_order"):
                from apps.maintenance.models import MaintenanceJob
                return MaintenanceJob.objects.filter(id=doc_id).values_list("job_card_no", flat=True).first() or ""
            elif doc_type in ("expense", "expenses"):
                from apps.costs.models import Expense
                return Expense.objects.filter(id=doc_id).values_list("expense_no", flat=True).first() or ""
            elif doc_type in ("fuel", "fuel_log"):
                from apps.costs.models import FuelTransaction
                return FuelTransaction.objects.filter(id=doc_id).values_list("fuel_no", flat=True).first() or ""
            elif doc_type == "invoice":
                from apps.billing.models import Invoice
                return Invoice.objects.filter(id=doc_id).values_list("invoice_no", flat=True).first() or ""
            elif doc_type == "dispatch":
                from apps.operations.models import Dispatch
                disp = Dispatch.objects.filter(id=doc_id).select_related("job").first()
                if disp and disp.job:
                    return f"DSP-{disp.job.job_no}"
                return ""
            elif doc_type == "trip":
                from apps.operations.models import Trip
                return Trip.objects.filter(id=doc_id).values_list("trip_no", flat=True).first() or ""
            elif doc_type in ("advance", "driver_advance"):
                from apps.costs.models import DriverAdvance
                return DriverAdvance.objects.filter(id=doc_id).values_list("advance_no", flat=True).first() or ""
            elif doc_type in ("requisition", "stock_requisition"):
                from apps.maintenance.models import Requisition
                return Requisition.objects.filter(id=doc_id).values_list("requisition_no", flat=True).first() or ""
            elif doc_type in ("purchase", "purchase_request"):
                from apps.maintenance.models import PurchaseRequest
                return PurchaseRequest.objects.filter(id=doc_id).values_list("pr_no", flat=True).first() or ""
            elif doc_type == "incentive":
                from apps.costs.models import Incentive
                inc = Incentive.objects.filter(id=doc_id).first()
                if inc:
                    return f"INC-{str(inc.id)[:8].upper()}"
        except Exception:
            pass
        return ""

    def get_awaiting_role_name(self, obj) -> str | None:
        if obj.status != "pending":
            return None
        from apps.platform.services.approval_service import get_applicable_rules
        rule = (
            get_applicable_rules(obj.company_id, obj.document_type, obj.amount)
            .filter(level=obj.current_level)
            .select_related("approver_role")
            .first()
        )
        return rule.approver_role.name if rule and rule.approver_role else None

    def get_no_other_approver(self, obj) -> bool:
        if obj.status != "pending":
            return False
        from apps.platform.services.approval_service import get_applicable_rules
        rule = (
            get_applicable_rules(obj.company_id, obj.document_type, obj.amount)
            .filter(level=obj.current_level)
            .first()
        )
        if not rule:
            return True

        now = timezone.now().date()
        ura_qs = UserRoleAssignment.objects.filter(
            role_id=rule.approver_role_id,
            company_id=obj.company_id,
            valid_from__lte=now,
            user__status="active",
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        )
        if rule.approver_scope == "same_branch" and obj.branch_id is not None:
            ura_qs = ura_qs.filter(
                Q(branch_id__isnull=True) | Q(branch_id=obj.branch_id)
            )

        eligible_user_ids = set(ura_qs.values_list("user_id", flat=True))
        other_approvers = eligible_user_ids - {obj.requested_by_id}
        return len(other_approvers) == 0

    def get_last_action_by_name(self, obj) -> str | None:
        last_step = obj.steps.filter(action__in=["approved", "rejected"]).order_by("-acted_at").first()
        if last_step and last_step.acted_by:
            return getattr(last_step.acted_by, "full_name", None) or getattr(last_step.acted_by, "email", None)
        return None

    def get_last_action_at(self, obj) -> str | None:
        last_step = obj.steps.filter(action__in=["approved", "rejected"]).order_by("-acted_at").first()
        if last_step and last_step.acted_at:
            return last_step.acted_at.isoformat()
        return None

    def get_last_action(self, obj) -> str | None:
        last_step = obj.steps.filter(action__in=["approved", "rejected"]).order_by("-acted_at").first()
        if last_step:
            return last_step.action
        return None

    def get_can_act(self, obj) -> bool:
        request = self.context.get("request")
        if not request or not request.user or not request.user.is_authenticated:
            return False

        if obj.status != "pending":
            return False

        user = request.user
        from apps.platform.services.approval_service import (
            get_applicable_rules,
            is_super_admin_user,
        )
        from core.permissions import can

        if str(user.id) == str(obj.requested_by_id):
            if is_super_admin_user(user) and can(user, "approvals:self_override"):
                return True
            return False

        if is_super_admin_user(user):
            return True

        rule = (
            get_applicable_rules(obj.company_id, obj.document_type, obj.amount)
            .filter(level=obj.current_level)
            .first()
        )
        if not rule:
            return False

        approver_type = getattr(rule, "approver_type", "role") or "role"
        if approver_type == "user":
            return str(user.id) == str(rule.approver_user_id)
        elif approver_type == "department":
            return getattr(user, "department_id", None) == rule.approver_department_id

        now = timezone.now().date()
        ura_qs = UserRoleAssignment.objects.filter(
            user_id=user.id,
            role_id=rule.approver_role_id,
            company_id=obj.company_id,
            valid_from__lte=now,
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        )

        if rule.approver_scope == "same_branch" and obj.branch_id is not None:
            ura_qs = ura_qs.filter(
                Q(branch_id__isnull=True) | Q(branch_id=obj.branch_id)
            )

        return ura_qs.exists()


class ApprovalActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approved", "rejected", "returned"])
    comment = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    self_override = serializers.BooleanField(required=False, default=False)


class NumberSequenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NumberSequence
        fields = [
            "id",
            "company",
            "branch",
            "document_type",
            "prefix",
            "next_number",
            "padding",
            "reset_policy",
            "fiscal_year",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class SettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Setting
        fields = ["id", "company", "setting_key", "setting_value", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class NotificationSerializer(serializers.ModelSerializer):
    alert_type_name = serializers.CharField(source="alert_type.name", read_only=True)
    entity_label = serializers.SerializerMethodField()
    entity_number = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            "id",
            "user",
            "alert_type",
            "alert_type_name",
            "title",
            "message",
            "entity_type",
            "entity_label",
            "entity_id",
            "entity_number",
            "channel",
            "read_at",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_entity_label(self, obj):
        if not obj.entity_type:
            return ""
        if "missing_approval_rule" in obj.entity_type or "approval_rule" in obj.entity_type:
            return "Approval Rules"
        from apps.platform.services.approval_service import DOCUMENT_TYPE_LABELS
        return DOCUMENT_TYPE_LABELS.get(obj.entity_type, obj.entity_type.replace("_", " ").title())

    def get_entity_number(self, obj):
        if not obj.entity_type or not obj.entity_id:
            return ""
        from apps.platform.services.approval_service import get_document_display_info
        _, doc_no = get_document_display_info(obj.entity_type, obj.entity_id)
        return doc_no


class UserSettingsSerializer(serializers.Serializer):
    currency_code = serializers.CharField()
    timezone = serializers.CharField()
    date_format = serializers.CharField()
    time_format = serializers.CharField(required=False)
    crm_enabled = serializers.BooleanField(required=False, default=False)


class UserProfileMeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    phone = serializers.CharField(allow_null=True)
    status = serializers.CharField()
    department = serializers.CharField(allow_null=True)
    roles = serializers.ListField(child=serializers.CharField())
    permissions = serializers.ListField(child=serializers.CharField())
    companies = serializers.ListField(child=serializers.DictField())
    branches = serializers.ListField(child=serializers.DictField())
    crm_enabled = serializers.BooleanField(required=False, default=False)
    settings = UserSettingsSerializer()
