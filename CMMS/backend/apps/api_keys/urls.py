"""Rotas de chaves de API."""

from rest_framework.routers import DefaultRouter

from apps.api_keys.views import ApiKeyViewSet

router = DefaultRouter()
router.register("", ApiKeyViewSet, basename="api-keys")

urlpatterns = router.urls
