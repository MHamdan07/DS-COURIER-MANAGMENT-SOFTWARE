import base64
import hashlib
import hmac
import ipaddress
import logging
import os
import time
from typing import Any
import requests

from core.integrations.config import InboundAuthConfig, OutboundAuthConfig

logger = logging.getLogger(__name__)

# In-memory token cache for OAuth2 Client Credentials: {cache_key: (access_token, expires_at)}
_OAUTH_TOKEN_CACHE: dict[str, tuple[str, float]] = {}


def get_env_secret(var_name: str | None, default: str = "") -> str:
    """
    Safely retrieves a secret from the environment variable named by var_name.
    """
    if not var_name:
        return default
    val = os.environ.get(var_name)
    if val is not None:
        return val
    # Fallback to checking django settings if defined
    from django.conf import settings
    return getattr(settings, var_name, default)


def get_client_ip(request) -> str:
    """
    Extracts the client IP from request headers or remote address.
    """
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def is_ip_allowed(client_ip: str, allowlist: list[str]) -> bool:
    """
    Checks if client_ip matches any IP or CIDR network in allowlist.
    """
    if not allowlist:
        return True
    try:
        ip_obj = ipaddress.ip_address(client_ip)
    except ValueError:
        return False

    for entry in allowlist:
        entry = entry.strip()
        try:
            if "/" in entry:
                net = ipaddress.ip_network(entry, strict=False)
                if ip_obj in net:
                    return True
            else:
                if ip_obj == ipaddress.ip_address(entry):
                    return True
        except ValueError:
            continue
    return False


def verify_inbound_auth(request, config: InboundAuthConfig | None) -> tuple[bool, str | None]:
    """
    Verifies an incoming HTTP request against the inbound authentication configuration.
    Returns (True, None) if authorized, or (False, error_reason) if rejected.
    """
    if not config or config.type == "none":
        return True, None

    # 1. IP Allowlist verification
    if config.ip_allowlist:
        client_ip = get_client_ip(request)
        if not is_ip_allowed(client_ip, config.ip_allowlist):
            logger.warning("Inbound request blocked: IP %s not in allowlist", client_ip)
            return False, f"IP address '{client_ip}' is not permitted."

    # 2. API Key Header verification
    if config.type == "api_key_header":
        # Look up header in request.headers or META
        hdr_name = config.header_name
        provided_key = request.headers.get(hdr_name)
        if not provided_key:
            # Fallback to standard META format HTTP_<HEADER_NAME>
            meta_key = "HTTP_" + hdr_name.upper().replace("-", "_")
            provided_key = request.META.get(meta_key)

        expected_key = get_env_secret(config.secret_env)
        if not expected_key:
            logger.error("Inbound auth misconfiguration: secret env '%s' is not set", config.secret_env)
            return False, "Server configuration error: authentication secret is not configured."

        if not provided_key:
            return False, f"Missing required authentication header '{hdr_name}'."

        if not hmac.compare_digest(provided_key, expected_key):
            return False, "Invalid authentication credentials."

    # 3. Optional HMAC-SHA256 Signature verification
    if config.signature_header and config.signature_secret_env:
        sig_hdr = config.signature_header
        provided_sig = request.headers.get(sig_hdr) or request.META.get("HTTP_" + sig_hdr.upper().replace("-", "_"))
        if not provided_sig:
            return False, f"Missing required signature header '{sig_hdr}'."

        sig_secret = get_env_secret(config.signature_secret_env)
        if not sig_secret:
            logger.error("Inbound signature misconfiguration: env '%s' is not set", config.signature_secret_env)
            return False, "Server configuration error: signature secret is not configured."

        raw_body = getattr(request, "body", b"")
        computed_sig = hmac.new(sig_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

        # Handle optional sha256= prefix
        clean_provided = provided_sig.lower()
        if clean_provided.startswith("sha256="):
            clean_provided = clean_provided[7:]

        if not hmac.compare_digest(clean_provided, computed_sig.lower()):
            return False, "Invalid request signature."

    return True, None


def apply_outbound_auth(headers: dict[str, str], config: OutboundAuthConfig | None) -> None:
    """
    Mutates headers dict with required outbound authentication credentials.
    """
    if not config or config.type == "none":
        return

    if config.type == "api_key_header":
        header_name = config.header_name or "X-API-Key"
        key_val = get_env_secret(config.key_env)
        if key_val:
            headers[header_name] = key_val

    elif config.type == "bearer":
        token = get_env_secret(config.token_env)
        if token:
            headers["Authorization"] = f"Bearer {token}"

    elif config.type == "basic":
        user = get_env_secret(config.username_env)
        pwd = get_env_secret(config.password_env)
        raw = f"{user}:{pwd}".encode("utf-8")
        b64 = base64.b64encode(raw).decode("ascii")
        headers["Authorization"] = f"Basic {b64}"

    elif config.type == "oauth2_client_credentials":
        token = get_oauth2_token(config)
        if token:
            headers["Authorization"] = f"Bearer {token}"


def get_oauth2_token(config: OutboundAuthConfig) -> str | None:
    """
    Fetches or retrieves cached OAuth2 client credentials bearer token.
    Caches token in memory until expiry (with a 30-second buffer).
    """
    token_url = config.token_url
    client_id = get_env_secret(config.client_id_env)
    client_secret = get_env_secret(config.client_secret_env)

    if not token_url or not client_id or not client_secret:
        logger.error("OAuth2 credentials incomplete: url, client_id, or client_secret missing")
        return None

    cache_key = f"{token_url}:{client_id}"
    now = time.time()
    if cache_key in _OAUTH_TOKEN_CACHE:
        token, expires_at = _OAUTH_TOKEN_CACHE[cache_key]
        if now < expires_at - 30:  # 30-second leeway
            return token

    # Request new token
    payload = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }
    if config.scope:
        payload["scope"] = config.scope

    try:
        resp = requests.post(token_url, data=payload, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        access_token = data.get("access_token")
        expires_in = int(data.get("expires_in", 3600))
        if access_token:
            _OAUTH_TOKEN_CACHE[cache_key] = (access_token, now + expires_in)
            return access_token
    except Exception as exc:
        logger.exception("Failed to obtain OAuth2 client credentials token from %s: %s", token_url, exc)

    return None
