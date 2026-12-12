from __future__ import annotations

from django.contrib import admin

from apps.api_keys.models import ApiKey, ApiKeyAuditLog


@admin.register(ApiKey)
class ApiKeyAdmin(admin.ModelAdmin):
    list_display = ("name", "prefix", "service_user", "expires_at", "revoked_at", "last_used_at")
    search_fields = ("name", "prefix", "service_user__email")
    readonly_fields = ("prefix", "suffix", "key_hash", "created_at", "last_used_at")


@admin.register(ApiKeyAuditLog)
class ApiKeyAuditLogAdmin(admin.ModelAdmin):
    list_display = ("api_key", "action", "actor", "created_at")
    list_filter = ("action",)
    readonly_fields = ("api_key", "action", "actor", "detail", "created_at")
