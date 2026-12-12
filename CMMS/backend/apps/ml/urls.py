from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.ml.views import (
    AnomalyDetectorViewSet,
    DatasetFromSourceView,
    EdgeAnomalyView,
    EdgeHeartbeatView,
    ImportDatasetView,
)

router = DefaultRouter()
router.register("models", AnomalyDetectorViewSet, basename="ml-model")

urlpatterns = [
    path("sources/<uuid:source_id>/dataset/", DatasetFromSourceView.as_view(), name="ml-dataset"),
    path("dataset/import/", ImportDatasetView.as_view(), name="ml-import"),
    path("edge/heartbeat/", EdgeHeartbeatView.as_view(), name="ml-edge-heartbeat"),
    path("edge/anomaly/", EdgeAnomalyView.as_view(), name="ml-edge-anomaly"),
    path("", include(router.urls)),
]
