from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.ml.views import (
    AnomalyModelViewSet,
    EdgeAnomalyView,
    EdgeHeartbeatView,
    ImportDatasetView,
    SourceDatasetView,
)

router = DefaultRouter()
router.register("models", AnomalyModelViewSet, basename="ml-model")

urlpatterns = [
    path("sources/<uuid:pk>/dataset/", SourceDatasetView.as_view(), name="ml-source-dataset"),
    path("dataset/import/", ImportDatasetView.as_view(), name="ml-dataset-import"),
    path("edge/heartbeat/", EdgeHeartbeatView.as_view(), name="ml-edge-heartbeat"),
    path("edge/anomaly/", EdgeAnomalyView.as_view(), name="ml-edge-anomaly"),
    path("", include(router.urls)),
]
