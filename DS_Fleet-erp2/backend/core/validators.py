import re
from rest_framework.exceptions import ValidationError


def validate_phone_number(value: str | None) -> str | None:
    """
    Validates that a phone number adheres to E.164 format.
    Special rule for Pakistan (+92): requires 9 to 10 digits after country code
    (mobile +92 3XX XXXXXXX; landlines).
    """
    if not value:
        return value

    cleaned = str(value).strip().replace(" ", "").replace("-", "")
    if not cleaned:
        return value

    if not cleaned.startswith("+"):
        raise ValidationError(
            "Phone number must be in E.164 format starting with '+' (e.g., +923001234567)."
        )

    if cleaned.startswith("+92"):
        pk_digits = cleaned[3:]
        if not (pk_digits.isdigit() and 9 <= len(pk_digits) <= 10):
            raise ValidationError(
                "Pakistan phone numbers (+92) must have 9 to 10 digits after country code (e.g., +923001234567)."
            )
        return cleaned

    # General E.164: + followed by 7 to 15 digits
    digits_part = cleaned[1:]
    if not (digits_part.isdigit() and 7 <= len(digits_part) <= 15):
        raise ValidationError(
            "Phone number must be in valid E.164 format starting with '+' (e.g., +923001234567)."
        )

    return cleaned


def validate_ntn(value: str | None) -> str | None:
    """
    Validates 7+1 digit National Tax Number (e.g. 1234567-8 or 12345678).
    Returns formatted '1234567-8'.
    """
    if not value:
        return value

    cleaned = str(value).strip().replace("-", "").replace(" ", "")
    if not cleaned:
        return None

    if not (cleaned.isdigit() and len(cleaned) == 8):
        raise ValidationError("NTN must be 8 digits (7 digits plus 1 check digit, e.g. 1234567-8).")

    return f"{cleaned[:7]}-{cleaned[7]}"


def validate_strn(value: str | None) -> str | None:
    """
    Validates 13-digit Sales Tax Registration Number (e.g. 1234567890123).
    Returns cleaned 13-digit string.
    """
    if not value:
        return value

    cleaned = str(value).strip().replace("-", "").replace(" ", "")
    if not cleaned:
        return None

    if not (cleaned.isdigit() and len(cleaned) == 13):
        raise ValidationError("STRN must be exactly 13 digits (e.g. 1234567890123).")

    return cleaned


def validate_cnic(value: str | None) -> str | None:
    """
    Validates 13-digit Computerized National Identity Card number (e.g. 12345-1234567-1).
    Returns formatted '12345-1234567-1'.
    """
    if not value:
        return value

    cleaned = str(value).strip().replace("-", "").replace(" ", "")
    if not cleaned:
        return None

    if not (cleaned.isdigit() and len(cleaned) == 13):
        raise ValidationError("CNIC must be 13 digits (e.g. 12345-1234567-1).")

    return f"{cleaned[:5]}-{cleaned[5:12]}-{cleaned[12]}"
