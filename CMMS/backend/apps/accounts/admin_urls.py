"""Rotas administrativas de usuários."""

from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.accounts.views import AdminUserViewSet, AssignableUsersView

router = DefaultRouter()
router.register("", AdminUserViewSet, basename="users")

urlpatterns = [
    path("assignable/", AssignableUsersView.as_view(), name="users-assignable"),
    *router.urls,
]
