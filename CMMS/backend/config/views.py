"""Views de infraestrutura do projeto."""

from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    """Verificação pública de disponibilidade da API e do banco."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:  # noqa: BLE001 - qualquer falha de banco vira indisponibilidade
            return Response(
                {"status": "unavailable", "database": "unavailable"}, status=503
            )
        return Response({"status": "ok", "database": "ok"})
