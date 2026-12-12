from __future__ import annotations

from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import TemplateView

from apps.accounts.views import CookieTokenObtainPairView, CookieTokenRefreshView, LogoutView
from apps.integrations.mcp_server.views import McpEndpointView
from config.views import HealthView, SpaFallbackView

api_v1_patterns = [
    path("health", HealthView.as_view(), name="health"),
    path("auth/jwt/create/", CookieTokenObtainPairView.as_view(), name="jwt-create"),
    path("auth/jwt/refresh/", CookieTokenRefreshView.as_view(), name="jwt-refresh"),
    path("auth/jwt/logout/", LogoutView.as_view(), name="jwt-logout"),
    path("auth/", include("djoser.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("api-keys/", include("apps.api_keys.urls")),
    path("inventory/", include("apps.inventory.urls")),
    path("orders/", include("apps.maintenance.urls")),
    path("telemetry/", include("apps.telemetry.urls")),
    path("ml/", include("apps.ml.urls")),
    path("powerbi/", include("apps.integrations.urls")),
    path("integrations/", include("apps.integrations.admin_urls")),
]

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/v1/", include(api_v1_patterns)),
    path("mcp", McpEndpointView.as_view(), name="mcp-endpoint"),
    path("mcp/", McpEndpointView.as_view(), name="mcp-endpoint-slash"),
    # Fallback do Vue Router: qualquer rota não-API devolve o index do build.
    re_path(r"^(?!api/|django-admin/|mcp|static/).*$", SpaFallbackView.as_view(), name="spa"),
]

# Mantém a rota nomeada para testes de fumaça da SPA.
spa_index = TemplateView.as_view(template_name="index.html")
