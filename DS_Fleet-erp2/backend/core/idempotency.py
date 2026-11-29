from typing import Any, Callable
from django.core.cache import cache
from rest_framework.response import Response


def handle_idempotency(resource_name: str, request: Any, create_fn: Callable[[], Response]) -> Response:
    """
    Checks for an Idempotency-Key header on create endpoints.
    If the key was processed within 24h (86400 seconds), returns the original response data.
    Otherwise executes create_fn(), caches its 2xx response data, and returns it.
    """
    idempotency_key = (
        request.headers.get("Idempotency-Key")
        or request.META.get("HTTP_IDEMPOTENCY_KEY")
    )
    if not idempotency_key or not str(idempotency_key).strip():
        return create_fn()

    key_str = str(idempotency_key).strip()
    user_id = str(getattr(getattr(request, "user", None), "id", None) or "anon")
    endpoint = getattr(request, "path", None) or resource_name
    cache_key = f"idempotency:{endpoint}:{user_id}:{key_str}"

    cached = cache.get(cache_key)
    if cached is not None:
        return Response(cached.get("data"), status=cached.get("status", 200))

    response = create_fn()
    if 200 <= response.status_code < 300:
        cache.set(
            cache_key,
            {"data": response.data, "status": response.status_code},
            timeout=86400,
        )
    return response

