"""Rotas das integrações."""

from rest_framework.routers import DefaultRouter

from apps.integrations.views import PowerBiReportViewSet

router = DefaultRouter()
router.register("reports", PowerBiReportViewSet, basename="powerbi-reports")

urlpatterns = router.urls
