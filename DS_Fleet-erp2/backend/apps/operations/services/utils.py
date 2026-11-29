import uuid
from typing import Any


def get_user_uuid(user: Any) -> uuid.UUID | None:
    """
    Safely extract a UUID from a User instance, a UUID, or a string UUID.
    Returns None if cannot be resolved to a valid UUID.
    """
    if user is None:
        return None
    if hasattr(user, "id"):
        uid = user.id
    else:
        uid = user

    if isinstance(uid, uuid.UUID):
        return uid
    try:
        return uuid.UUID(str(uid))
    except (ValueError, TypeError, AttributeError):
        return None
