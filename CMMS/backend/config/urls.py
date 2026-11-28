"""Rotas da API e serviço da SPA."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import FileResponse, Http404
from django.urls import include, path, re_path

from config.views import HealthView

api_v1 = [
    path("health", HealthView.as_view(), name="health"),
    path("auth/", include("apps.accounts.urls")),
    path("users/", include("apps.accounts.admin_urls")),
    path("api-keys/", include("apps.api_keys.urls")),
    path("inventory/", include("apps.inventory.urls")),
    path("orders/", include("apps.maintenance.urls")),
    path("telemetry/", include("apps.telemetry.urls")),
    path("powerbi/", include("apps.integrations.urls")),
    path("mcp/", include("apps.integrations.mcp_urls")),
    path("mqtt/", include("apps.integrations.mqtt_urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include((api_v1, "api"), namespace="v1")),
    path("auth/", include("djoser.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


def spa_index(request, path=""):
    """Entrega o build do frontend para as rotas do Vue Router."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        raise Http404("Build do frontend não encontrado. Execute o build do frontend.")
    return FileResponse(open(index, "rb"), content_type="text/html")


urlpatterns += [
    re_path(r"^(?!(?:api|admin|static|auth|mcp|media)/).*$", spa_index),
]
