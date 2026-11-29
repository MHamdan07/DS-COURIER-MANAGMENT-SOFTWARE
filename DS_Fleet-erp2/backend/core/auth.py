import time
import uuid
import jwt
from jwt import PyJWKClient
import requests
from django.apps import apps
from django.conf import settings
from rest_framework import authentication, exceptions

_JWKS_CLIENT = None
_JWKS_LAST_INIT = 0


def get_jwks_client():
    global _JWKS_CLIENT, _JWKS_LAST_INIT
    now = time.time()
    supabase_url = getattr(settings, "SUPABASE_URL", "")
    if not supabase_url:
        raise exceptions.AuthenticationFailed("SUPABASE_URL is not configured on backend.")
    # Refresh client every hour or on first use
    if _JWKS_CLIENT is None or (now - _JWKS_LAST_INIT > 3600):
        jwks_url = f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        _JWKS_CLIENT = PyJWKClient(jwks_url)
        _JWKS_LAST_INIT = now
    return _JWKS_CLIENT


class SupabaseUser:
    """
    Lightweight user object representing an authenticated Supabase Auth user
    when business models are not queried directly or during skeleton tests.
    """

    def __init__(self, user_id: uuid.UUID, email: str = "", payload: dict = None):
        self.id = user_id
        self.pk = user_id
        self.email = email
        self.payload = payload or {}
        self.is_authenticated = True
        self.is_anonymous = False
        self.is_active = True
        self.is_staff = False
        self.is_superuser = False

    def __str__(self):
        return f"SupabaseUser({self.id}, email={self.email})"


class SupabaseJWTAuthentication(authentication.BaseAuthentication):
    """
    Verifies Supabase Auth JWT access tokens via JWKS (RS256/ES256)
    with optional fallback to HS256 secret.
    """

    keyword = "Bearer"

    def authenticate_header(self, request):
        return self.keyword

    def authenticate(self, request):
        auth_header = authentication.get_authorization_header(request).split()

        if not auth_header:
            return None

        if auth_header[0].decode().lower() != self.keyword.lower():
            return None

        if len(auth_header) == 1:
            raise exceptions.AuthenticationFailed("Invalid Bearer header: token missing.")
        elif len(auth_header) > 2:
            raise exceptions.AuthenticationFailed("Invalid Bearer header: extra spaces or tokens.")

        token = auth_header[1].decode()
        payload = self.verify_token(token)

        sub = payload.get("sub")
        if not sub:
            raise exceptions.AuthenticationFailed("Token payload missing 'sub' claim.")

        try:
            user_uuid = uuid.UUID(sub)
        except ValueError:
            raise exceptions.AuthenticationFailed("Token 'sub' claim is not a valid UUID.")

        # Attempt to resolve user from platform.User model if available
        user = self.resolve_user(user_uuid, payload)
        self.record_login_history(request, user, payload)
        if user and getattr(user, "id", None):
            from core.middleware import set_db_app_user_id
            set_db_app_user_id(str(user.id))
        return (user, token)


    def record_login_history(self, request, user, payload: dict) -> None:
        session_id = payload.get("session_id")
        if not session_id:
            return

        cache_key = f"seen_session:{session_id}"
        should_record = False

        # Attempt atomic cache add; fall back to LocMemCache if default cache fails
        try:
            from django.core.cache import cache
            should_record = cache.add(cache_key, True, timeout=86400 * 30)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(
                "Default cache failed in record_login_history (%s); falling back to LocMemCache.", e
            )
            try:
                from django.core.cache.backends.locmem import LocMemCache
                if not hasattr(self, "_locmem_cache"):
                    self._locmem_cache = LocMemCache("auth_locmem", {})
                should_record = self._locmem_cache.add(cache_key, True, timeout=86400 * 30)
            except Exception as locmem_err:
                logging.getLogger(__name__).warning("LocMemCache fallback failed: %s", locmem_err)
                should_record = False

        if should_record:
            try:
                from apps.platform.models import LoginHistory

                x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
                if x_forwarded_for:
                    ip = x_forwarded_for.split(",")[0].strip()
                else:
                    ip = request.META.get("REMOTE_ADDR")

                ua = request.META.get("HTTP_USER_AGENT", "")
                LoginHistory.objects.create(
                    user=user if hasattr(user, "_meta") else None,
                    success=True,
                    ip_address=ip,
                    user_agent=ua,
                )
            except Exception:
                import logging
                logging.getLogger(__name__).exception("Failed to record login history for session %s", session_id)

    def verify_token(self, token: str) -> dict:
        try:
            unverified_header = jwt.get_unverified_header(token)
            alg = unverified_header.get("alg", "HS256")
        except Exception as e:
            raise exceptions.AuthenticationFailed(f"Malformed JWT header: {e}")

        # If RS256/ES256, verify with JWKS
        if alg.startswith("RS") or alg.startswith("ES"):
            kid = unverified_header.get("kid")
            if not kid:
                if getattr(settings, "SUPABASE_JWT_SECRET", None):
                    try:
                        return self._verify_hs256(token)
                    except Exception:
                        pass
                raise exceptions.AuthenticationFailed(
                    "JWT header is missing 'kid' claim required for asymmetric verification."
                )

            try:
                jwks_client = get_jwks_client()
                signing_key = jwks_client.get_signing_key_from_jwt(token)
                payload = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=[alg],
                    audience="authenticated",
                    options={"verify_aud": True},
                )
                return payload
            except jwt.ExpiredSignatureError:
                raise exceptions.AuthenticationFailed("Token has expired.")
            except jwt.InvalidAudienceError:
                raise exceptions.AuthenticationFailed("Invalid token audience: expected 'authenticated'.")
            except Exception as e:
                # If JWKS fails and legacy secret is available, attempt fallback
                if getattr(settings, "SUPABASE_JWT_SECRET", None):
                    try:
                        return self._verify_hs256(token)
                    except Exception:
                        pass
                raise exceptions.AuthenticationFailed(f"JWT verification via JWKS failed: {e}")

        if alg == "HS256":
            return self._verify_hs256(token)

        raise exceptions.AuthenticationFailed(f"Unsupported JWT algorithm: {alg}")

    def _verify_hs256(self, token: str) -> dict:
        secret = getattr(settings, "SUPABASE_JWT_SECRET", None) or ""
        if not secret.strip():
            raise exceptions.AuthenticationFailed(
                "Cannot verify HS256 token: SUPABASE_JWT_SECRET is not configured on backend."
            )
        try:
            payload = jwt.decode(
                token,
                secret,
                algorithms=["HS256"],
                audience="authenticated",
                options={"verify_aud": True},
            )
            return payload
        except jwt.ExpiredSignatureError:
            raise exceptions.AuthenticationFailed("Token has expired.")
        except jwt.InvalidAudienceError:
            raise exceptions.AuthenticationFailed("Invalid token audience: expected 'authenticated'.")
        except jwt.InvalidTokenError as e:
            raise exceptions.AuthenticationFailed(f"Invalid token: {e}")

    def resolve_user(self, user_uuid: uuid.UUID, payload: dict):
        """
        Looks up user in the business User model if migrated; otherwise returns SupabaseUser.
        """
        try:
            UserModel = apps.get_model("platform", "User")
        except LookupError:
            # Model not yet defined/migrated (e.g. Stage 0 skeleton tests)
            email = payload.get("email", "")
            return SupabaseUser(user_id=user_uuid, email=email, payload=payload)

        try:
            user = UserModel.objects.filter(id=user_uuid).first()
        except Exception as e:
            import logging
            logging.getLogger(__name__).exception("Database error looking up user %s: %s", user_uuid, e)
            raise exceptions.AuthenticationFailed("Database error resolving user profile.")

        if not user:
            raise exceptions.PermissionDenied("User account is not registered in the system.")

        is_active = True
        if hasattr(user, "is_active"):
            is_active = bool(user.is_active)
        elif hasattr(user, "status"):
            is_active = (user.status in ("active", "invited"))

        if not is_active:
            raise exceptions.PermissionDenied("User account is inactive.")

        return user



try:
    from drf_spectacular.extensions import OpenApiAuthenticationExtension

    class SupabaseJWTScheme(OpenApiAuthenticationExtension):
        target_class = "core.auth.SupabaseJWTAuthentication"
        name = "SupabaseJWT"

        def get_security_definition(self, auto_schema):
            return {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
            }
except ImportError:
    pass
