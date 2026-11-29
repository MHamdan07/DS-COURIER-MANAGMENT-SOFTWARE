from django.db import models
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler


class ApplicationError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "APPLICATION_ERROR"
    default_detail = "An application error occurred."

    def __init__(self, detail=None, code=None, status_code=None):
        if status_code:
            self.status_code = status_code
        self.code = code or self.default_code
        self.message = detail or self.default_detail
        super().__init__(detail=self.message, code=self.code)


class BusinessRuleViolation(ApplicationError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_code = "BUSINESS_RULE_VIOLATION"


class AuthenticationFailedError(ApplicationError):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_code = "AUTHENTICATION_FAILED"


class PermissionDeniedError(ApplicationError):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "PERMISSION_DENIED"


class NotFoundError(ApplicationError):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "NOT_FOUND"


class StateTransitionError(BusinessRuleViolation):
    default_code = "INVALID_STATE_TRANSITION"


def custom_exception_handler(exc, context):
    """
    Standardize all exception responses to:
    {
        "error": {
            "code": "...",
            "message": "...",
            "details": ...
        }
    }
    """
    response = exception_handler(exc, context)

    if response is not None:
        code = getattr(exc, "default_code", "ERROR")
        if hasattr(exc, "get_codes"):
            codes = exc.get_codes()
            if isinstance(codes, str):
                code = codes.upper()
            elif isinstance(codes, dict):
                code = "VALIDATION_ERROR"

        message = str(exc.detail) if hasattr(exc, "detail") else str(exc)
        details = response.data

        def _unwrap(val):
            while isinstance(val, (list, tuple)) and val:
                val = val[0]
            return str(val)

        # If details contains human-readable message, simplify message
        if isinstance(details, dict):
            if "detail" in details:
                message = _unwrap(details["detail"])
                details = None
            elif "non_field_errors" in details and details["non_field_errors"]:
                message = _unwrap(details["non_field_errors"])
            elif details:
                first_val = next(iter(details.values()))
                message = _unwrap(first_val)
        elif isinstance(details, list) and details:
            message = _unwrap(details)

        # Sanitize any raw database strings that might have leaked into message or details
        raw_text = str(message) + " " + str(details or "")
        db_keywords = ["violates check constraint", "violates foreign key", "violates unique constraint", "relation \"", "chk_"]
        if any(kw in raw_text.lower() for kw in db_keywords):
            import logging
            logging.getLogger("django.request").error("Raw database error intercepted: %s", raw_text)
            message = "A data integrity rule or database constraint prevented this operation."
            details = None

        response.data = {
            "error": {
                "code": code,
                "message": message,
                "details": details,
            }
        }
        return response

    import logging
    logger = logging.getLogger("django.request")

    if isinstance(exc, (models.ProtectedError, models.RestrictedError)):
        logger.warning("Restricted deletion prevented: %s", exc)
        return Response(
            {
                "error": {
                    "code": "RESTRICTED_DELETE",
                    "message": "Cannot delete this record because it is referenced by other records (such as jobs or invoices).",
                    "details": None,
                }
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    from django.db import IntegrityError, DatabaseError
    if isinstance(exc, (IntegrityError, DatabaseError)):
        logger.error("Database constraint or integrity error: %s", exc, exc_info=True)
        return Response(
            {
                "error": {
                    "code": "DATABASE_INTEGRITY_ERROR",
                    "message": "A data integrity rule or database constraint prevented this operation.",
                    "details": None,
                }
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Unhandled exceptions
    logger.error("Internal Server Error: %s", exc, exc_info=True)

    return Response(
        {
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected error occurred.",
                "details": None,
            }
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
