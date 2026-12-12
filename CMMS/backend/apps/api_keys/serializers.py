from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.api_keys.models import VALID_SCOPES, ApiKey, ApiKeyAuditLog

User = get_user_model()


def validate_scopes(value: list[str]) -> list[str]:
    if not isinstance(value, list) or not value:
        raise serializers.ValidationError("Informe ao menos um escopo.")
    invalid = [scope for scope in value if scope not in VALID_SCOPES]
    if invalid:
        raise serializers.ValidationError(
            f"Escopos inválidos: {', '.join(invalid)}. Válidos: {', '.join(VALID_SCOPES)}"
        )
    return sorted(set(value))


class ApiKeySerializer(serializers.ModelSerializer):
    service_user_email = serializers.EmailField(source="service_user.email", read_only=True)
    revoked = serializers.BooleanField(source="is_revoked", read_only=True)
    expired = serializers.BooleanField(source="is_expired", read_only=True)
    masked_key = serializers.CharField(source="mask", read_only=True)
    scopes = serializers.JSONField()

    class Meta:
        model = ApiKey
        fields = (
            "id",
            "name",
            "prefix",
            "suffix",
            "masked_key",
            "scopes",
            "service_user",
            "service_user_email",
            "expires_at",
            "revoked",
            "expired",
            "last_used_at",
            "created_at",
        )
        read_only_fields = (
            "id",
            "prefix",
            "suffix",
            "masked_key",
            "service_user_email",
            "revoked",
            "expired",
            "last_used_at",
            "created_at",
        )

    def validate_scopes(self, value):
        return validate_scopes(value)


class ApiKeyCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    service_user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), required=True
    )
    scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate_scopes(self, value):
        return validate_scopes(value)

    def validate_service_user(self, user):  # noqa: ANN001
        if not user.is_active:
            raise serializers.ValidationError("O usuário de serviço está inativo.")
        return user


class ApiKeyScopeUpdateSerializer(serializers.Serializer):
    scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate_scopes(self, value):
        return validate_scopes(value)


class ApiKeyAuditLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source="actor.email", read_only=True)

    class Meta:
        model = ApiKeyAuditLog
        fields = ("id", "api_key", "action", "actor", "actor_email", "detail", "created_at")
