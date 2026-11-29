import datetime
import html
import logging
import os
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.db.models import Q
from django.utils import timezone
from apps.platform.models import Role, User, UserRoleAssignment
from .models import DailyDigest, DigestSettings
from .services import render_digest_text

logger = logging.getLogger(__name__)


def get_from_email() -> str:
    """Returns the default from-email address from env or settings."""
    return (
        os.environ.get("DEFAULT_FROM_EMAIL", "").strip()
        or os.environ.get("EMAIL_HOST_USER", "").strip()
        or getattr(settings, "DEFAULT_FROM_EMAIL", "")
        or ""
    )


def email_configured() -> bool:
    """
    Returns True only if host and from-address are explicitly set.
    Django's global_settings defaults ('localhost' and 'webmaster@localhost')
    do not count as configured.
    """
    host = os.environ.get("EMAIL_HOST", "").strip()
    from_email = (
        os.environ.get("DEFAULT_FROM_EMAIL", "").strip()
        or os.environ.get("EMAIL_HOST_USER", "").strip()
    )
    return bool(host and from_email)


def get_email_connection():
    """
    Returns a Django email connection configured from environment variables,
    with a 10s timeout.
    """
    backend = getattr(settings, "EMAIL_BACKEND", None)
    host = os.environ.get("EMAIL_HOST", "").strip() or "localhost"
    port_str = os.environ.get("EMAIL_PORT", "").strip() or "587"
    try:
        port = int(port_str)
    except (ValueError, TypeError):
        port = 587

    user = os.environ.get("EMAIL_HOST_USER", "").strip()
    password = os.environ.get("EMAIL_HOST_PASSWORD", "").strip()

    use_tls_env = os.environ.get("EMAIL_USE_TLS", "").lower()
    if use_tls_env in ("true", "1", "yes", "t"):
        use_tls = True
    elif use_tls_env in ("false", "0", "no", "f"):
        use_tls = False
    else:
        use_tls = True

    use_ssl_env = os.environ.get("EMAIL_USE_SSL", "").lower()
    if use_ssl_env in ("true", "1", "yes", "t"):
        use_ssl = True
    elif use_ssl_env in ("false", "0", "no", "f"):
        use_ssl = False
    else:
        use_ssl = False

    return get_connection(
        backend=backend,
        host=host,
        port=port,
        username=user,
        password=password,
        use_tls=use_tls,
        use_ssl=use_ssl,
        timeout=10,
    )


def get_recipients(digest: DailyDigest) -> list[str]:
    """
    Returns list of distinct email addresses of active users with non-empty emails,
    belonging to the same company, having a role in recipient_roles, and whose scope
    covers the digest branch (assignment branch is digest.branch OR None for all branches).
    Company-wide digests (branch is None) are never emailed and return [].
    """
    if digest.branch is None:
        return []

    company = digest.company
    settings_obj = DigestSettings.objects.filter(company=company).first()
    if not settings_obj or not settings_obj.recipient_roles:
        return []

    recipient_roles = settings_obj.recipient_roles
    today = timezone.localdate()

    # Active assignments for that branch or company-wide (branch is null)
    ura_qs = UserRoleAssignment.objects.filter(
        company=company,
        role__code__in=recipient_roles,
        valid_from__lte=today,
    ).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=today)
    ).filter(
        Q(branch=digest.branch) | Q(branch__isnull=True)
    ).select_related("user")

    recipients = []
    seen = set()

    for assignment in ura_qs:
        user = assignment.user
        if not user:
            continue
        if getattr(user, "deleted_at", None) is not None:
            continue
        if getattr(user, "status", "") != "active":
            continue

        email = (getattr(user, "email", "") or "").strip()
        if email and email.lower() not in seen:
            seen.add(email.lower())
            recipients.append(email)

    return recipients


def _build_html_email(digest: DailyDigest, plain_text: str, frontend_url: str | None) -> str:
    """Builds a clean, inline-styled responsive HTML email."""
    facts = digest.facts or {}
    summary = facts.get("summary", {})
    scope_str = (digest.branch.name or digest.branch.code) if digest.branch else "All branches"
    company_name = digest.company.name if digest.company else "Company"

    link_html = ""
    if frontend_url:
        link_html = f"""
        <div style="margin-top: 24px; padding-top: 16px; border-top: 1px solid #e5e7eb;">
            <a href="{html.escape(frontend_url)}" style="display: inline-block; background-color: #2563eb; color: #ffffff; padding: 10px 18px; text-decoration: none; border-radius: 6px; font-weight: 600; font-size: 14px;">
                Open Daily Digest in Web ERP &rarr;
            </a>
        </div>
        """

    formatted_body = html.escape(plain_text).replace("\n", "<br>")

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Daily Digest — {html.escape(company_name)} — {html.escape(scope_str)}</title>
</head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f3f4f6; margin: 0; padding: 20px; color: #1f2937;">
    <div style="max-width: 640px; margin: 0 auto; background-color: #ffffff; border-radius: 8px; border: 1px solid #e5e7eb; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.1);">
        <div style="background-color: #1e3a8a; color: #ffffff; padding: 20px 24px;">
            <h1 style="margin: 0; font-size: 20px; font-weight: 700;">Daily Operations Digest</h1>
            <p style="margin: 4px 0 0 0; font-size: 14px; opacity: 0.9;">{html.escape(company_name)} &bull; {html.escape(scope_str)} &bull; {digest.digest_date}</p>
        </div>
        <div style="padding: 24px;">
            <div style="display: flex; gap: 12px; margin-bottom: 20px;">
                <div style="flex: 1; background-color: #f9fafb; border: 1px solid #e5e7eb; border-radius: 6px; padding: 12px; text-align: center;">
                    <div style="font-size: 11px; text-transform: uppercase; color: #6b7280; font-weight: 600;">Raised</div>
                    <div style="font-size: 20px; font-weight: 700; color: #111827;">{summary.get('raised', 0)}</div>
                </div>
                <div style="flex: 1; background-color: #f9fafb; border: 1px solid #e5e7eb; border-radius: 6px; padding: 12px; text-align: center;">
                    <div style="font-size: 11px; text-transform: uppercase; color: #6b7280; font-weight: 600;">Resolved</div>
                    <div style="font-size: 20px; font-weight: 700; color: #059669;">{summary.get('resolved', 0)}</div>
                </div>
                <div style="flex: 1; background-color: #f9fafb; border: 1px solid #e5e7eb; border-radius: 6px; padding: 12px; text-align: center;">
                    <div style="font-size: 11px; text-transform: uppercase; color: #6b7280; font-weight: 600;">Open</div>
                    <div style="font-size: 20px; font-weight: 700; color: #dc2626;">{summary.get('open', 0)}</div>
                </div>
                <div style="flex: 1; background-color: #f9fafb; border: 1px solid #e5e7eb; border-radius: 6px; padding: 12px; text-align: center;">
                    <div style="font-size: 11px; text-transform: uppercase; color: #6b7280; font-weight: 600;">Old Pending</div>
                    <div style="font-size: 20px; font-weight: 700; color: #d97706;">{summary.get('old_pending', 0)}</div>
                </div>
            </div>
            <div style="background-color: #f9fafb; border-left: 4px solid #3b82f6; padding: 16px; border-radius: 4px; font-size: 14px; line-height: 1.6; font-family: monospace;">
                {formatted_body}
            </div>
            {link_html}
        </div>
        <div style="background-color: #f9fafb; padding: 12px 24px; border-top: 1px solid #e5e7eb; text-align: center; font-size: 12px; color: #9ca3af;">
            Automated email notification generated by Momentum Logistics ERP.
        </div>
    </div>
</body>
</html>
"""


def send_digest_email(digest: DailyDigest, recipients: list[str] | None = None) -> int:
    """
    Sends the digest email as plain text and HTML.
    Never exposes recipients to each other by sending individually.
    Returns the count of successfully delivered emails.
    """
    if recipients is None:
        recipients = get_recipients(digest)

    if not recipients:
        return 0

    from_email = get_from_email()
    scope_str = (digest.branch.name or digest.branch.code) if digest.branch else "All branches"
    company_name = digest.company.name if digest.company else "Company"
    subject = f"Daily Digest — {company_name} — {scope_str} — {digest.digest_date}"

    plain_text = digest.text or render_digest_text(digest.facts or {})

    # Frontend URL
    frontend_base = os.environ.get("APP_BASE_URL", "").strip() or getattr(settings, "APP_BASE_URL", "")
    frontend_url = None
    if frontend_base:
        if digest.branch:
            frontend_url = f"{frontend_base.rstrip('/')}/digest?date={digest.digest_date}&branch={digest.branch.code}"
        else:
            frontend_url = f"{frontend_base.rstrip('/')}/digest?date={digest.digest_date}"

    html_content = _build_html_email(digest, plain_text, frontend_url)

    connection = get_email_connection()
    connection.open()
    sent_count = 0
    try:
        for recipient in recipients:
            msg = EmailMultiAlternatives(
                subject=subject,
                body=plain_text,
                from_email=from_email,
                to=[recipient],
                connection=connection,
            )
            msg.attach_alternative(html_content, "text/html")
            msg.send(fail_silently=False)
            sent_count += 1
    finally:
        try:
            connection.close()
        except Exception:
            pass

    return sent_count
