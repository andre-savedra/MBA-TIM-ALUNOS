"""Rotas de telemetria."""

from rest_framework.routers import DefaultRouter

from apps.telemetry.views import TelemetrySourceViewSet

router = DefaultRouter()
router.register("sources", TelemetrySourceViewSet, basename="telemetry-sources")

urlpatterns = router.urls
