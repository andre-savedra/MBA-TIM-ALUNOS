"""Serializers de usuário e de autenticação."""

from __future__ import annotations

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.accounts.models import BlockedRefreshToken, User


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    capabilities = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "role",
            "is_active",
            "date_joined",
            "last_login",
            "capabilities",
        )
        read_only_fields = ("id", "email", "role", "is_active", "date_joined", "last_login")

    def get_capabilities(self, obj) -> list[str]:
        from apps.accounts.permissions import capabilities_for

        return capabilities_for(obj)


class UserProfileSerializer(serializers.ModelSerializer):
    """Atualização do próprio perfil: nome apenas."""

    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "full_name", "role")
        read_only_fields = ("id", "email", "role")


class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "role", "password")
        extra_kwargs = {"email": {"required": True}}

    def validate_email(self, value: str) -> str:
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("Este e-mail já está em uso.")
        return email

    def create(self, validated_data):
        password = validated_data.pop("password")
        return User.objects.create_user(password=password, **validated_data)


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "role", "is_active")
        read_only_fields = ("id", "email")

    def update(self, instance, validated_data):
        instance = super().update(instance, validated_data)
        if instance.is_active is False:
            from apps.accounts.services import deactivate_user

            # Garante a liberação das ordens abertas também na edição.
            deactivate_user(instance)
        return instance


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)

    def validate(self, attrs):
        email = attrs.get("email", "").strip().lower()
        password = attrs.get("password", "")
        user = authenticate(request=self.context.get("request"), username=email, password=password)
        if user is None:
            raise serializers.ValidationError(
                {"detail": "E-mail ou senha inválidos."}, code="invalid_credentials"
            )
        if not user.is_active:
            raise serializers.ValidationError(
                {"detail": "Usuário desativado. Procure um administrador."}, code="inactive"
            )
        attrs["user"] = user
        attrs["email"] = email
        return attrs


class SetPasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value: str) -> str:
        user = self.context.get("user")
        validate_password(value, user)
        return value


class BlockedTokenSerializer(serializers.ModelSerializer):
    class Meta:
        model = BlockedRefreshToken
        fields = ("id", "jti", "reason", "expires_at", "created_at")
