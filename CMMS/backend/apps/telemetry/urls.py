from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.telemetry.views import TelemetrySourceViewSet

router = DefaultRouter()
router.register("sources", TelemetrySourceViewSet, basename="telemetry-source")

urlpatterns = [path("", include(router.urls))]
