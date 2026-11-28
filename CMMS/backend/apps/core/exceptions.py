"""Tratamento uniforme de erros da API."""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """Converte erros de validação do Django e garante respostas em JSON."""
    if isinstance(exc, DjangoValidationError):
        if hasattr(exc, "message_dict"):
            return Response({"detail": exc.message_dict}, status=400)
        return Response({"detail": exc.messages}, status=400)

    response = exception_handler(exc, context)
    if response is not None and response.status_code == 403:
        response.data.setdefault(
            "detail", "Você não tem permissão para executar esta operação."
        )
    return response
