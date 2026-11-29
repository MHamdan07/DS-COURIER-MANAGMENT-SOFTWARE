import logging
from typing import Any
import uuid
from django.conf import settings
from django.db import transaction
import requests

from apps.platform.models import AuditLog, Company, Department, Role, User, UserRoleAssignment
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can

logger = logging.getLogger(__name__)


def _get_supabase_admin_headers() -> dict[str, str]:
    key = getattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "")
    return {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Content-Type": "application/json",
    }


def create_or_invite_supabase_user(
    email: str,
    full_name: str = "",
    phone: str = "",
    temp_password: str | None = None,
) -> dict[str, Any]:
    """
    Creates/invites a user via Supabase Admin REST API.
    Sends real invite email with redirect to APP_BASE_URL/set-password,
    or creates user with temporary password and force_password_change metadata.
    Returns the created user data containing the user UUID string.
    """
    base_url = settings.SUPABASE_URL.rstrip("/")
    app_base_url = getattr(settings, "APP_BASE_URL", "http://localhost:5173").rstrip("/")
    redirect_to = f"{app_base_url}/set-password"
    headers = _get_supabase_admin_headers()

    if temp_password:
        admin_url = f"{base_url}/auth/v1/admin/users"
        payload = {
            "email": email,
            "password": temp_password,
            "email_confirm": True,
            "user_metadata": {
                "full_name": full_name,
                "phone": phone,
                "force_password_change": True,
            },
        }
        resp = requests.post(admin_url, json=payload, headers=headers, timeout=10)
        if resp.status_code in (200, 201):
            return resp.json()
        if resp.status_code == 429:
            raise BusinessRuleViolation("Authentication rate limit reached (429). Please wait a moment and try again.")
        if resp.status_code in (400, 422) and "already registered" in resp.text.lower():
            # Link existing Supabase auth user
            users_resp = requests.get(f"{base_url}/auth/v1/admin/users", headers=headers, timeout=10)
            if users_resp.status_code == 200:
                for u in users_resp.json().get("users", []):
                    if u.get("email", "").lower() == email.lower():
                        return u
        raise BusinessRuleViolation(
            f"Failed to create Supabase user: {resp.status_code} - {resp.text}"
        )

    url = f"{base_url}/auth/v1/invite?redirect_to={redirect_to}"
    payload = {
        "email": email,
        "data": {
            "full_name": full_name,
            "phone": phone,
        },
    }

    resp = requests.post(url, json=payload, headers=headers, timeout=10)
    if resp.status_code in (200, 201):
        return resp.json()

    if resp.status_code == 429:
        raise BusinessRuleViolation("Authentication rate limit reached (429). Please wait a moment and try again.")

    if resp.status_code in (400, 422) and "already registered" in resp.text.lower():
        # Link existing Supabase auth user
        users_resp = requests.get(f"{base_url}/auth/v1/admin/users", headers=headers, timeout=10)
        if users_resp.status_code == 200:
            for u in users_resp.json().get("users", []):
                if u.get("email", "").lower() == email.lower():
                    return u

    # Fallback to /auth/v1/admin/users if /invite is not supported in environment
    if resp.status_code in (404, 405):
        fallback_url = f"{base_url}/auth/v1/admin/users"
        fallback_payload = {
            "email": email,
            "email_confirm": False,
            "user_metadata": {
                "full_name": full_name,
                "phone": phone,
            },
        }
        fallback_resp = requests.post(fallback_url, json=fallback_payload, headers=headers, timeout=10)
        if fallback_resp.status_code in (200, 201):
            return fallback_resp.json()

    raise BusinessRuleViolation(
        f"Failed to invite Supabase auth user: {resp.status_code} - {resp.text}"
    )



def delete_supabase_auth_user(auth_user_id: str) -> None:
    """
    Deletes an auth user from Supabase Admin on rollback.
    """
    base_url = settings.SUPABASE_URL.rstrip("/")
    url = f"{base_url}/auth/v1/admin/users/{auth_user_id}"
    headers = _get_supabase_admin_headers()
    try:
        resp = requests.delete(url, headers=headers, timeout=10)
        if resp.status_code not in (200, 204):
            logger.error("Failed to delete auth user %s on rollback: %s", auth_user_id, resp.text)
    except Exception as exc:
        logger.exception("Exception deleting auth user %s on rollback: %s", auth_user_id, exc)


def ban_supabase_user(auth_user_id: str, ban_duration: str = "876000h") -> None:
    """
    Bans a user in Supabase Admin API. Gracefully ignores missing users (e.g. test fixtures).
    """
    base_url = settings.SUPABASE_URL.rstrip("/")
    url = f"{base_url}/auth/v1/admin/users/{auth_user_id}"
    headers = _get_supabase_admin_headers()
    payload = {"ban_duration": ban_duration}
    try:
        resp = requests.put(url, json=payload, headers=headers, timeout=10)
        if resp.status_code not in (200, 204):
            if resp.status_code == 404:
                logger.warning("Auth user %s not found in Supabase (local/test-only user)", auth_user_id)
            else:
                logger.error("Failed to ban Supabase user %s: %s", auth_user_id, resp.text)
    except Exception as exc:
        logger.exception("Exception banning auth user %s: %s", auth_user_id, exc)


def unban_supabase_user(auth_user_id: str) -> None:
    """
    Unbans a user in Supabase Admin API. Gracefully ignores missing users.
    """
    base_url = settings.SUPABASE_URL.rstrip("/")
    url = f"{base_url}/auth/v1/admin/users/{auth_user_id}"
    headers = _get_supabase_admin_headers()
    payload = {"ban_duration": "none"}
    try:
        resp = requests.put(url, json=payload, headers=headers, timeout=10)
        if resp.status_code not in (200, 204):
            if resp.status_code == 404:
                logger.warning("Auth user %s not found in Supabase (local/test-only user)", auth_user_id)
            else:
                logger.error("Failed to unban Supabase user %s: %s", auth_user_id, resp.text)
    except Exception as exc:
        logger.exception("Exception unbanning auth user %s: %s", auth_user_id, exc)


def invite_user(
    caller: Any,
    company: Company | uuid.UUID | str,
    email: str,
    full_name: str,
    phone: str = "",
    department: Department | uuid.UUID | str | None = None,
    role_assignments: list[dict[str, Any] | Role | str | uuid.UUID] | None = None,
    temp_password: str | None = None,
) -> User:
    """
    Invites/provisions an admin user:
    - Verifies caller has 'users:write' in that company.
    - If super_admin role is being assigned, ensures caller is active super_admin.
    - Calls Supabase Admin API to create auth user.
    - In local DB transaction, creates User and UserRoleAssignments.
    - If any local DB step fails, deletes the created auth user from Supabase.
    """
    from core.scoping import get_user_scoped_companies

    company_obj = company if isinstance(company, Company) else (
        Company.objects.filter(id=company).first()
        if isinstance(company, uuid.UUID) or (isinstance(company, str) and "-" in company)
        else Company.objects.filter(code=company).first()
    )
    if not company_obj:
        raise BusinessRuleViolation(f"Company '{company}' not found.")

    # 1. Permission check: caller needs users:write in that company
    if not can(caller, "users:write"):
        raise PermissionDeniedError("Permission 'users:write' is required to invite users.")
    scoped_comps = get_user_scoped_companies(caller)
    if scoped_comps is not None and company_obj.id not in scoped_comps:
        raise PermissionDeniedError("Caller is not authorized for this company.")

    dept_obj = None
    if department:
        dept_obj = department if isinstance(department, Department) else Department.objects.filter(id=department).first()

    # 2. Check roles to be assigned
    resolved_roles: list[Role] = []
    assigning_super_admin = False
    if role_assignments:
        for r in role_assignments:
            role_obj = None
            if isinstance(r, Role):
                role_obj = r
            elif isinstance(r, dict):
                r_val = r.get("role_id") or r.get("id") or r.get("role")
                if isinstance(r_val, Role):
                    role_obj = r_val
                elif r_val:
                    role_obj = Role.objects.filter(id=r_val).first() if (isinstance(r_val, uuid.UUID) or "-" in str(r_val)) else Role.objects.filter(code=str(r_val)).first()
            elif isinstance(r, uuid.UUID):
                role_obj = Role.objects.filter(id=r).first()
            elif isinstance(r, str):
                role_obj = Role.objects.filter(id=r).first() if "-" in r else Role.objects.filter(code=r).first()

            if role_obj:
                resolved_roles.append(role_obj)
                if role_obj.code == "super_admin":
                    assigning_super_admin = True

    # 3. Super admin delegation check
    if assigning_super_admin:
        is_caller_super = getattr(caller, "is_superuser", False) or UserRoleAssignment.objects.filter(
            user=caller,
            role__code="super_admin",
            user__status="active",
        ).exists()
        if not is_caller_super:
            raise PermissionDeniedError("Only an active super_admin may assign the super_admin role.")

    if phone:
        from core.validators import validate_phone_number
        phone = validate_phone_number(phone) or ""

    # 4. Check if user already exists
    if User.objects.filter(email__iexact=email).exists():
        raise BusinessRuleViolation(f"A user with email '{email}' already exists.")

    # 5. Create in Supabase Admin API
    auth_data = create_or_invite_supabase_user(
        email=email,
        full_name=full_name,
        phone=phone,
        temp_password=temp_password,
    )
    auth_user_id = str(auth_data.get("id"))

    # 6. Local DB creation with rollback safety
    try:
        with transaction.atomic():
            must_change = False
            if temp_password:
                from apps.platform.services.settings_service import is_first_login_password_change_required
                must_change = is_first_login_password_change_required()

            user = User.objects.create(
                id=uuid.UUID(auth_user_id),
                email=email,
                full_name=full_name,
                phone=phone,
                department=dept_obj,
                status="invited",
                must_change_password=must_change,
            )
            if temp_password:
                import hashlib
                from django.core.cache import cache
                cache.set(
                    f"temp_pwd_hash:{user.id}",
                    hashlib.sha256(temp_password.encode("utf-8")).hexdigest(),
                    timeout=86400 * 7,
                )
            for role in resolved_roles:
                UserRoleAssignment.objects.create(
                    user=user,
                    role=role,
                    company=company_obj,
                    department=dept_obj,
                )
            return user
    except Exception as exc:
        # Rollback: delete created auth user from Supabase
        delete_supabase_auth_user(auth_user_id)
        raise exc



def suspend_user(caller: Any, user_id: uuid.UUID | str) -> User:
    """
    Suspends a user:
    - Requires 'users:write' in that company.
    - Refuses suspending yourself.
    - Refuses suspending the company's last active super_admin.
    - Updates local status to 'suspended' and bans user in Supabase.
    """
    from core.scoping import get_user_scoped_companies

    uid = uuid.UUID(str(user_id))
    user = User.objects.select_related("department").filter(id=uid).first()
    if not user:
        raise BusinessRuleViolation(f"User '{user_id}' not found.")

    caller_id = getattr(caller, "id", caller)
    if str(caller_id) == str(user.id):
        raise BusinessRuleViolation("Cannot suspend your own user account.")

    if not can(caller, "users:write"):
        raise PermissionDeniedError("Permission 'users:write' is required to suspend users.")

    # Check caller has access to user's company
    user_assignment = UserRoleAssignment.objects.filter(user=user).select_related("company").first()
    target_company = user_assignment.company if user_assignment else (user.department.company if user.department else None)
    if target_company:
        scoped_comps = get_user_scoped_companies(caller)
        if scoped_comps is not None and target_company.id not in scoped_comps:
            raise PermissionDeniedError("Caller is not authorized for this company.")

        # Check if target is company's last active super_admin
        has_super = UserRoleAssignment.objects.filter(user=user, role__code="super_admin").exists()
        if has_super:
            active_supers = (
                UserRoleAssignment.objects.filter(
                    company=target_company,
                    role__code="super_admin",
                    user__status="active",
                )
                .values("user_id")
                .distinct()
                .count()
            )
            if active_supers <= 1:
                raise BusinessRuleViolation("Cannot suspend the company's last active super_admin.")

    with transaction.atomic():
        user.status = "suspended"
        user.save(update_fields=["status", "updated_at"])

    # Ban in Supabase
    ban_supabase_user(str(user.id))
    return user


def reactivate_user(caller: Any, user_id: uuid.UUID | str) -> User:
    """
    Reactivates a suspended user:
    - Requires 'users:write' in that company.
    - Updates local status to 'active' and unbans user in Supabase.
    """
    from core.scoping import get_user_scoped_companies

    uid = uuid.UUID(str(user_id))
    user = User.objects.select_related("department").filter(id=uid).first()
    if not user:
        raise BusinessRuleViolation(f"User '{user_id}' not found.")

    if not can(caller, "users:write"):
        raise PermissionDeniedError("Permission 'users:write' is required to reactivate users.")

    user_assignment = UserRoleAssignment.objects.filter(user=user).select_related("company").first()
    target_company = user_assignment.company if user_assignment else (user.department.company if user.department else None)
    if target_company:
        scoped_comps = get_user_scoped_companies(caller)
        if scoped_comps is not None and target_company.id not in scoped_comps:
            raise PermissionDeniedError("Caller is not authorized for this company.")

    with transaction.atomic():
        user.status = "active"
        user.save(update_fields=["status", "updated_at"])

    # Unban in Supabase
    unban_supabase_user(str(user.id))
    return user


def resend_invite(caller: Any, user_id: uuid.UUID | str) -> dict[str, Any]:
    """
    Resends an invite to an existing user whose status is 'invited'.
    Requires 'users:write' permission.
    """
    if not can(caller, "users:write"):
        raise PermissionDeniedError("Permission 'users:write' is required to resend invites.")

    uid = uuid.UUID(str(user_id))
    user = User.objects.filter(id=uid).first()
    if not user:
        raise BusinessRuleViolation(f"User '{user_id}' not found.")

    if user.status != "invited":
        raise BusinessRuleViolation(f"Cannot resend invite: User status is '{user.status}' (must be 'invited').")

    base_url = settings.SUPABASE_URL.rstrip("/")
    app_base_url = getattr(settings, "APP_BASE_URL", "http://localhost:5173").rstrip("/")
    redirect_to = f"{app_base_url}/set-password"
    url = f"{base_url}/auth/v1/invite?redirect_to={redirect_to}"
    headers = _get_supabase_admin_headers()
    payload = {
        "email": user.email,
        "data": {
            "full_name": user.full_name,
            "phone": user.phone or "",
        },
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=10)
    if resp.status_code not in (200, 201):
        # Fallback to recovery / password set link if invite was already used
        recovery_url = f"{base_url}/auth/v1/recover?redirect_to={redirect_to}"
        rec_resp = requests.post(recovery_url, json={"email": user.email}, headers=headers, timeout=10)
        if rec_resp.status_code in (200, 201):
            return {"status": "ok", "message": f"Password setup/recovery link sent to {user.email}"}
        logger.warning("Supabase invite returned %s: %s", resp.status_code, resp.text)
    return {"status": "ok", "message": f"Invite resent to {user.email}"}


def revoke_invite(caller: Any, user_id: uuid.UUID | str) -> dict[str, Any]:
    """
    Revokes an invite for an invited user:
    - Requires 'users:write' in caller's scope.
    - Updates local User record to status 'revoked' (retains record and audit trail).
    - Deletes Supabase auth user so invite link can no longer be used.
    """
    if not can(caller, "users:write"):
        raise PermissionDeniedError("Permission 'users:write' is required to revoke invites.")

    uid = uuid.UUID(str(user_id))
    user = User.objects.filter(id=uid).first()
    if not user:
        raise BusinessRuleViolation(f"User '{user_id}' not found.")

    if user.status != "invited":
        raise BusinessRuleViolation(f"Cannot revoke invite: User status is '{user.status}' (must be 'invited').")

    with transaction.atomic():
        user.status = "revoked"
        user.save(update_fields=["status"])
        caller_user = caller if hasattr(caller, "_meta") and isinstance(caller, User) else None
        AuditLog.objects.create(
            user=caller_user,
            action="update",
            entity_type="User",
            entity_id=user.id,
            old_values={"status": "invited"},
            new_values={
                "status": "revoked",
                "action": "revoke_invite",
                "email": user.email,
                "revoked_by": getattr(caller, "email", str(caller)),
            },
        )

    delete_supabase_auth_user(str(uid))
    return {"status": "ok", "message": f"Invite for {user.email} has been revoked."}


def generate_temp_password(length: int = 12) -> str:
    import secrets
    import string
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    pwd = [
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.digits),
        secrets.choice("!@#$%^&*"),
    ]
    pwd += [secrets.choice(alphabet) for _ in range(length - 4)]
    secrets.SystemRandom().shuffle(pwd)
    return "".join(pwd)


def reset_user_password(caller: Any, user_id: uuid.UUID | str, ip_address: str | None = None) -> dict[str, Any]:
    """
    Resets temporary password for a user:
    - Requires 'users:write' in caller's scope.
    - Rejects suspended or revoked users.
    - Disallows callers resetting their own password via the users list.
    - Generates 12-char secure temporary password.
    - Updates password in Supabase Admin API with force_password_change=True.
    - Sets local User.must_change_password = is_first_login_password_change_required().
    - Creates AuditLog entry (who, for whom, when, IP; never logs password).
    - Returns new temporary password.
    """
    from core.scoping import get_user_scoped_companies
    from apps.platform.services.settings_service import is_first_login_password_change_required

    if not can(caller, "users:write"):
        raise PermissionDeniedError("Permission 'users:write' is required to reset passwords.")

    uid = uuid.UUID(str(user_id))
    user = User.objects.filter(id=uid).first()
    if not user:
        raise BusinessRuleViolation(f"User '{user_id}' not found.")

    if user.status in ("suspended", "revoked"):
        raise BusinessRuleViolation(f"Cannot reset password: User status is '{user.status}'.")

    if getattr(caller, "id", None) and user.id == caller.id:
        raise BusinessRuleViolation("Super admin cannot reset their own password via user list. Use profile settings.")

    user_assignment = UserRoleAssignment.objects.filter(user=user).select_related("company").first()
    target_company = user_assignment.company if user_assignment else (user.department.company if user.department else None)
    if target_company:
        scoped_comps = get_user_scoped_companies(caller)
        if scoped_comps is not None and target_company.id not in scoped_comps:
            raise PermissionDeniedError("Caller is not authorized for this company.")

    temp_pwd = generate_temp_password(12)
    import hashlib
    from django.core.cache import cache

    cache.set(
        f"temp_pwd_hash:{user.id}",
        hashlib.sha256(temp_pwd.encode("utf-8")).hexdigest(),
        timeout=86400 * 7,
    )

    base_url = settings.SUPABASE_URL.rstrip("/")
    admin_url = f"{base_url}/auth/v1/admin/users/{str(user.id)}"
    headers = _get_supabase_admin_headers()
    payload = {
        "password": temp_pwd,
        "user_metadata": {
            "force_password_change": True,
        },
    }
    try:
        resp = requests.put(admin_url, json=payload, headers=headers, timeout=10)
        if resp.status_code not in (200, 204):
            if resp.status_code == 404:
                logger.warning("Auth user %s not found in Supabase (local/test-only user)", user.id)
            else:
                logger.error("Failed to reset password for user %s in Supabase: %s", user.id, resp.text)
                raise BusinessRuleViolation(f"Failed to reset Supabase password: {resp.status_code} - {resp.text}")
    except requests.RequestException as exc:
        logger.warning("Network exception resetting Supabase user password %s: %s", user.id, exc)

    must_change = is_first_login_password_change_required()
    with transaction.atomic():
        old_must_change = user.must_change_password
        user.must_change_password = must_change
        user.save(update_fields=["must_change_password", "updated_at"])
        caller_user = caller if hasattr(caller, "_meta") and isinstance(caller, User) else None
        AuditLog.objects.create(
            company=target_company,
            user=caller_user,
            action="update",
            entity_type="User",
            entity_id=user.id,
            ip_address=ip_address,
            old_values={
                "action": "password_reset_initiated",
                "must_change_password": old_must_change,
            },
            new_values={
                "action": "password_reset",
                "email": user.email,
                "user_id": str(user.id),
                "must_change_password": must_change,
                "reset_by": getattr(caller, "email", str(caller)),
                "reset_by_id": str(getattr(caller, "id", "")),
                "ip_address": ip_address,
            },
        )

    return {
        "status": "ok",
        "message": f"Temporary password has been reset for {user.email}.",
        "temporary_password": temp_pwd,
    }


def complete_password_change(
    user: Any,
    new_password: str | None = None,
    temp_password: str | None = None,
) -> dict[str, Any]:
    """
    Called after authenticated user updates their password.
    Clears must_change_password flag, activates invited status, and logs audit.
    Validates that the new password is not the same as the temporary password.
    """
    import hashlib
    from django.core.cache import cache

    user_obj = user if hasattr(user, "_meta") and isinstance(user, User) else User.objects.filter(id=user.id).first()
    if not user_obj:
        raise BusinessRuleViolation("User not found.")

    if new_password:
        if temp_password and new_password == temp_password:
            raise BusinessRuleViolation("New password must be different from the temporary password.")
        cached_hash = cache.get(f"temp_pwd_hash:{user_obj.id}")
        if cached_hash and hashlib.sha256(new_password.encode("utf-8")).hexdigest() == cached_hash:
            raise BusinessRuleViolation("New password must be different from the temporary password.")

    with transaction.atomic():
        was_must = getattr(user_obj, "must_change_password", False)
        old_status = getattr(user_obj, "status", "active")
        user_obj.must_change_password = False
        if user_obj.status == "invited":
            user_obj.status = "active"
        user_obj.save(update_fields=["must_change_password", "status", "updated_at"])

        AuditLog.objects.create(
            user=user_obj,
            action="update",
            entity_type="User",
            entity_id=user_obj.id,
            old_values={"must_change_password": was_must, "status": old_status},
            new_values={
                "action": "password_change_completed",
                "must_change_password": False,
                "status": user_obj.status,
            },
        )

    cache.delete(f"temp_pwd_hash:{user_obj.id}")
    return {"status": "ok", "must_change_password": False, "user_status": user_obj.status}




