from __future__ import annotations

import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("O e-mail é obrigatório.")
        email = self.normalize_email(email).lower()
        extra_fields.setdefault("is_active", True)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", User.Role.ADMIN)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superusuário precisa de is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superusuário precisa de is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Usuário identificado por e-mail, com exatamente um perfil operacional."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrador"
        MANUTENCAO = "manutencao", "Manutenção"
        OPERADOR = "operador", "Operador"
        ANALISTA_MANUTENCAO = "analista_manutencao", "Analista de manutenção"

    username = None
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField("e-mail", unique=True)
    first_name = models.CharField("nome", max_length=150, blank=True)
    last_name = models.CharField("sobrenome", max_length=150, blank=True)
    role = models.CharField(
        "perfil",
        max_length=32,
        choices=Role.choices,
        blank=True,
        default="",
        help_text="Perfil vazio representa usuário sem autorização.",
    )
    tokens_invalidated_at = models.DateTimeField(null=True, blank=True)
    is_service_account = models.BooleanField(
        "usuário de serviço",
        default=False,
        help_text="Usuário dedicado a integrações (API/MCP), não uma pessoa.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta:
        verbose_name = "usuário"
        verbose_name_plural = "usuários"
        ordering = ["first_name", "email"]

    def __str__(self) -> str:
        return self.email

    @property
    def display_name(self) -> str:
        full = f"{self.first_name} {self.last_name}".strip()
        return full or self.email

    def has_capability(self, capability: str) -> bool:
        from apps.accounts.permissions import has_capability

        return has_capability(self, capability)


class BlockedRefreshToken(models.Model):
    """Lista de bloqueio de refresh tokens (logout efetivo)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    jti = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="blocked_tokens")
    reason = models.CharField(max_length=64, default="logout")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "refresh token bloqueado"
        verbose_name_plural = "refresh tokens bloqueados"

    def __str__(self) -> str:
        return f"{self.user_id}:{self.jti}"
