"""Rotas das ordens de manutenção."""

from rest_framework.routers import DefaultRouter

from apps.maintenance.views import OrderViewSet

router = DefaultRouter()
router.register("", OrderViewSet, basename="orders")

urlpatterns = router.urls
