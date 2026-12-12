from __future__ import annotations

from django.contrib import admin

from apps.accounts.models import BlockedRefreshToken, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "first_name", "last_name", "role", "is_active", "is_service_account")
    list_filter = ("role", "is_active", "is_service_account")
    search_fields = ("email", "first_name", "last_name")
    ordering = ("email",)


@admin.register(BlockedRefreshToken)
class BlockedRefreshTokenAdmin(admin.ModelAdmin):
    list_display = ("jti", "user", "reason", "created_at")
    search_fields = ("jti", "user__email")
    readonly_fields = ("jti", "user", "reason", "created_at", "expires_at")
