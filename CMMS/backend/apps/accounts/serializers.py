from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from djoser.serializers import UserCreateSerializer as DjoserUserCreateSerializer
from rest_framework import serializers

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(read_only=True)
    role_display = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "display_name",
            "role",
            "role_display",
            "is_active",
            "is_service_account",
            "date_joined",
            "last_login",
        )
        read_only_fields = fields


class UserCreateSerializer(DjoserUserCreateSerializer):
    """Cadastro via djoser; nunca devolve senha ou hash."""

    role = serializers.ChoiceField(choices=User.Role.choices, required=False, allow_blank=True)

    class Meta(DjoserUserCreateSerializer.Meta):
        model = User
        fields = ("id", "email", "first_name", "last_name", "role", "password")
        extra_kwargs = {"password": {"write_only": True}}


class UserAdminWriteSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=False)
    role = serializers.ChoiceField(choices=User.Role.choices, required=False)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "is_service_account",
            "password",
        )
        read_only_fields = ("id",)

    def validate_email(self, value: str) -> str:
        value = value.lower().strip()
        qs = User.objects.filter(email=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Este e-mail já está em uso.")
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get("role"):
            raise serializers.ValidationError({"role": "O perfil é obrigatório."})
        return attrs

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        if not password:
            raise serializers.ValidationError({"password": "A senha inicial é obrigatória."})
        from django.utils import timezone

        return User.objects.create_user(
            password=password, tokens_invalidated_at=timezone.now(), **validated_data
        )

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            validate_password(password, instance)
            instance.set_password(password)
            instance.tokens_invalidated_at = __import__(
                "django.utils.timezone", fromlist=["now"]
            ).now()
        instance.save()
        return instance


class ResetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value: str) -> str:
        validate_password(value)
        return value
