"""Modelos de usuário, perfis e controle de tokens revogados."""

from __future__ import annotations

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class Role(models.TextChoices):
    ADMIN = "admin", "Administrador"
    MANUTENCAO = "manutencao", "Manutenção"
    OPERADOR = "operador", "Operador"
    ANALISTA = "analista_manutencao", "Analista de Manutenção"


class UserManager(BaseUserManager):
    """Gerenciador que usa e-mail como identificador de login."""

    use_in_migrations = True

    def _normalize(self, email: str) -> str:
        if not email:
            raise ValueError("O e-mail é obrigatório.")
        return self.normalize_email(email).strip().lower()

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        email = self._normalize(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("role", Role.ADMIN)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superusuário precisa de is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superusuário precisa de is_superuser=True.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Usuário do CMMS com um dos quatro perfis funcionais."""

    username = None
    email = models.EmailField("e-mail", unique=True)
    role = models.CharField(
        "perfil", max_length=32, choices=Role.choices, default=Role.OPERADOR
    )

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
    def full_name(self) -> str:
        name = f"{self.first_name} {self.last_name}".strip()
        return name or self.email

    @property
    def is_admin_role(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_analyst_role(self) -> bool:
        return self.role in {Role.ADMIN, Role.ANALISTA}


class BlockedRefreshToken(models.Model):
    """Token de renovação revogado (logout) — impede novas renovações."""

    jti = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="blocked_refresh_tokens"
    )
    reason = models.CharField(max_length=64, default="logout")
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "token de renovação revogado"
        verbose_name_plural = "tokens de renovação revogados"
        indexes = [models.Index(fields=["jti"])]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.jti}"
