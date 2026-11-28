"""Registro do usuário customizado no admin do Django."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import BlockedRefreshToken, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "role", "is_active", "is_staff"]
    list_filter = ["role", "is_active", "is_staff"]
    search_fields = ["email", "first_name", "last_name"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Dados pessoais", {"fields": ("first_name", "last_name")}),
        ("Perfil e permissões", {"fields": ("role", "is_active", "is_staff", "is_superuser")}),
        ("Datas", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "first_name", "last_name", "role", "password1", "password2"),
            },
        ),
    )


@admin.register(BlockedRefreshToken)
class BlockedRefreshTokenAdmin(admin.ModelAdmin):
    list_display = ["jti", "user", "reason", "created_at", "expires_at"]
    search_fields = ["jti", "user__email"]
    readonly_fields = ["jti", "user", "reason", "created_at", "expires_at"]
