from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts.views import (
    ChangePasswordView,
    MeView,
    PermissionsMatrixView,
    UserDirectoryView,
    UserViewSet,
)

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("directory/", UserDirectoryView.as_view(), name="user-directory"),
    path("permissions/", PermissionsMatrixView.as_view(), name="permissions"),
    path("change-password/", ChangePasswordView.as_view(), name="change-password"),
    path("", include(router.urls)),
]
