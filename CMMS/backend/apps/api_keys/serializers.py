"""Serializers de chaves de API."""

from __future__ import annotations

from rest_framework import serializers

from apps.api_keys.models import SCOPES, ApiKey, ApiKeyEvent, generate_key


class ApiKeySerializer(serializers.ModelSerializer):
    service_user_email = serializers.CharField(source="service_user.email", read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = ApiKey
        fields = (
            "id",
            "name",
            "prefix",
            "scopes",
            "service_user",
            "service_user_email",
            "expires_at",
            "revoked_at",
            "last_used_at",
            "created_at",
            "status",
        )
        read_only_fields = ("prefix", "revoked_at", "last_used_at", "created_at", "status")

    def get_status(self, obj) -> str:
        if obj.is_revoked:
            return "revoked"
        if obj.is_expired:
            return "expired"
        return "active"


class ApiKeyCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    service_user = serializers.PrimaryKeyRelatedField(
        queryset=ApiKey._meta.get_field("service_user").related_model.objects.all()
    )
    scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate_scopes(self, value):
        unknown = [scope for scope in value if scope not in SCOPES]
        if unknown:
            raise serializers.ValidationError(
                f"Escopos inválidos: {', '.join(unknown)}. "
                f"Válidos: {', '.join(sorted(SCOPES))}."
            )
        return list(dict.fromkeys(value))

    def create(self, validated_data):
        prefix, raw_key, key_hash = generate_key()
        actor = self.context["request"].user
        api_key = ApiKey.objects.create(
            name=validated_data["name"],
            prefix=prefix,
            key_hash=key_hash,
            scopes=validated_data["scopes"],
            service_user=validated_data["service_user"],
            expires_at=validated_data.get("expires_at"),
            created_by=actor,
        )
        ApiKeyEvent.objects.create(
            api_key=api_key,
            action="created",
            actor=actor,
            detail={"scopes": api_key.scopes},
        )
        api_key.plain_key = raw_key  # exibido uma única vez na resposta
        return api_key


class ApiKeyEventSerializer(serializers.ModelSerializer):
    actor_email = serializers.CharField(source="actor.email", read_only=True, default=None)

    class Meta:
        model = ApiKeyEvent
        fields = ("id", "action", "actor_email", "detail", "created_at")
