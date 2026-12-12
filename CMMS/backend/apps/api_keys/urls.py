from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.api_keys.views import ApiKeyViewSet

router = DefaultRouter()
router.register("", ApiKeyViewSet, basename="api-key")

urlpatterns = [path("", include(router.urls))]
