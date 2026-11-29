import threading
from django.db import connection

_thread_locals = threading.local()


def get_current_request():
    return getattr(_thread_locals, "request", None)


def set_current_request(request):
    _thread_locals.request = request


def get_client_ip(request=None):
    req = request or get_current_request()
    if not req:
        return None
    meta = getattr(req, "META", {})
    x_forwarded_for = meta.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return meta.get("REMOTE_ADDR") or None


def get_user_agent(request=None):
    req = request or get_current_request()
    if not req:
        return None
    meta = getattr(req, "META", {})
    return meta.get("HTTP_USER_AGENT") or None


def set_db_app_user_id(user_id: str | None) -> None:
    """
    Sets the session variable `app.user_id` in PostgreSQL for the current session/transaction.
    This is read by the PostgreSQL audit log trigger via `current_setting('app.user_id', true)`.
    """
    if user_id and connection.vendor == "postgresql":
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET app.user_id = %s;", [str(user_id)])
        except Exception:
            # Silently pass if connection is closed or not available
            pass


def reset_db_app_user_id() -> None:
    """
    Resets the session variable `app.user_id` in PostgreSQL.
    """
    if connection.vendor == "postgresql":
        try:
            with connection.cursor() as cursor:
                cursor.execute("RESET app.user_id;")
        except Exception:
            pass


class SetAppUserIdMiddleware:
    """
    Middleware that reads the authenticated user's ID and sets `app.user_id`
    in the database session for PostgreSQL audit triggers. Also tracks request context
    for audit logging IP and user agent.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _thread_locals.request = request
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            user_id = getattr(user, "id", None) or getattr(user, "pk", None)
            if user_id:
                set_db_app_user_id(str(user_id))
        try:
            response = self.get_response(request)
        finally:
            reset_db_app_user_id()
            _thread_locals.request = None
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        _thread_locals.request = request
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            user_id = getattr(user, "id", None) or getattr(user, "pk", None)
            if user_id:
                set_db_app_user_id(str(user_id))
        return None

