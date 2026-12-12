from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.integrations.views import PowerBiReportViewSet

router = DefaultRouter()
router.register("reports", PowerBiReportViewSet, basename="powerbi-report")

urlpatterns = [path("", include(router.urls))]
