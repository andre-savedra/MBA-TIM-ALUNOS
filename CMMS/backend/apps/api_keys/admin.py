"""Administração de chaves de API."""

from django.contrib import admin

from apps.api_keys.models import ApiKey, ApiKeyEvent


@admin.register(ApiKey)
class ApiKeyAdmin(admin.ModelAdmin):
    list_display = ["name", "prefix", "service_user", "is_active", "expires_at", "last_used_at"]
    list_filter = ["revoked_at"]
    search_fields = ["name", "prefix", "service_user__email"]
    readonly_fields = ["prefix", "key_hash", "created_at", "last_used_at", "revoked_at"]


@admin.register(ApiKeyEvent)
class ApiKeyEventAdmin(admin.ModelAdmin):
    list_display = ["api_key", "action", "actor", "created_at"]
    readonly_fields = ["api_key", "action", "actor", "detail", "created_at"]
