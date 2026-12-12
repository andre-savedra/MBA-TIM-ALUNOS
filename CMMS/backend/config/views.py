from __future__ import annotations

import logging

from django.db import connection
from django.http import FileResponse, Http404, JsonResponse
from django.views import View
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from config.settings import FRONTEND_DIST

logger = logging.getLogger(__name__)


class HealthView(APIView):
    """Endpoint público de saúde: não expõe detalhes internos de conexão."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):  # noqa: ANN001, ARG002
        checks = {"api": "ok", "database": "ok"}
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:  # noqa: BLE001
            logger.warning("Health check: banco indisponível", exc_info=True)
            checks["database"] = "unavailable"
            payload = {"status": "unavailable", "checks": checks}
            return Response(payload, status=503)
        return Response({"status": "ok", "checks": checks})


class SpaFallbackView(View):
    """Serve o index.html do build Vue para rotas do Vue Router."""

    def get(self, request, *args, **kwargs):  # noqa: ANN001, ARG002
        index = FRONTEND_DIST / "index.html"
        if not index.exists():
            if request.path in {"", "/"}:
                return JsonResponse(
                    {
                        "detail": "Frontend não compilado. Execute `npm run build` em frontend/.",
                        "api": "/api/v1/health",
                    }
                )
            raise Http404("Frontend não compilado.")
        response = FileResponse(index.open("rb"), content_type="text/html")
        response["Cache-Control"] = "no-cache"
        return response
