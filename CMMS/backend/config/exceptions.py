from __future__ import annotations

from rest_framework.views import exception_handler


def api_exception_handler(exc, context):  # noqa: ANN001
    """Mantém o formato de erro do DRF e garante mensagens em português."""
    response = exception_handler(exc, context)
    if response is None:
        return None
    detail = response.data
    if isinstance(detail, dict) and set(detail.keys()) == {"detail"}:
        response.data = {"detail": str(detail["detail"])}
    return response
