import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

log = logging.getLogger("creditwise.api")


def api_exception_handler(exc, context):
    """Consistent error envelope: {"error": {"code", "message", "details"}}. Internal errors never leak stack traces."""
    if isinstance(exc, DjangoValidationError):
        return Response({"error": {"code": "invalid", "message": "Validation failed.", "details": exc.message_dict if hasattr(exc, "message_dict") else exc.messages}}, status=400)
    if isinstance(exc, IntegrityError):
        log.warning("integrity error: %s", exc)
        return Response({"error": {"code": "conflict", "message": "The request conflicts with existing data.", "details": {}}}, status=409)
    response = exception_handler(exc, context)
    if response is None:
        log.exception("unhandled API error", exc_info=exc)
        return Response({"error": {"code": "server_error", "message": "An internal error occurred.", "details": {}}}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    data = response.data
    detail = data.get("detail") if isinstance(data, dict) else None
    code = getattr(detail, "code", None) or getattr(exc, "default_code", None) or ("not_found" if response.status_code == 404 else "error")
    if isinstance(data, dict) and "detail" in data and len(data) == 1:
        message, details = str(data["detail"]), {}
    else:
        message, details = "Validation failed." if response.status_code == 400 else str(exc), data
    response.data = {"error": {"code": code, "message": message, "details": details}}
    return response
