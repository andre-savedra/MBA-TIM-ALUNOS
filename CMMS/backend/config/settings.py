"""Configuração do CMMS-SENAI.

Toda configuração sensível vem de variáveis de ambiente (ou arquivo ``.env``
não versionado). Em produção as variáveis obrigatórias precisam existir; em
desenvolvimento usamos padrões seguros para SQLite.
"""

from __future__ import annotations

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent

# .env da raiz e do backend (o da raiz tem precedência zero, apenas completa).
load_dotenv(REPO_DIR / ".env")
load_dotenv(BASE_DIR / ".env", override=True)


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name)
    if value is None or value == "":
        if default is None:
            raise ImproperlyConfigured(f"Variável de ambiente obrigatória ausente: {name}")
        return default
    return value


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


DEBUG = env_bool("DEBUG", True)
SECRET_KEY = env(
    "SECRET_KEY",
    "django-insecure-dev-only-nao-use-em-producao" if DEBUG else "",  # noqa: S106
)
if not SECRET_KEY:
    raise ImproperlyConfigured("Variável de ambiente obrigatória ausente: SECRET_KEY")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1,[::1],testserver" if DEBUG else "")
if not DEBUG and not ALLOWED_HOSTS:
    raise ImproperlyConfigured("Variável de ambiente obrigatória ausente: ALLOWED_HOSTS")

CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "http://localhost:5173")

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if DATABASE_URL:
    if not DEBUG and not DATABASE_URL.startswith(("postgres://", "postgresql://", "sqlite://")):
        raise ImproperlyConfigured(
            "Em produção DATABASE_URL deve ser PostgreSQL (postgresql://) ou SQLite (sqlite:///)."
        )
    if DATABASE_URL.startswith("sqlite://"):
        # SQLite no disco persistente do App Service (/home): uso educacional, uma instância.
        # O timeout evita "database is locked" entre o worker MQTT e as requisições.
        DATABASES = {"default": dj_database_url.parse(DATABASE_URL)}
        DATABASES["default"]["OPTIONS"] = {"timeout": 30}
    else:
        DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=600)}
else:
    if not DEBUG:
        raise ImproperlyConfigured("Variável de ambiente obrigatória ausente: DATABASE_URL")
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "djoser",
    "apps.accounts",
    "apps.api_keys",
    "apps.inventory",
    "apps.maintenance",
    "apps.telemetry",
    "apps.ml",
    "apps.integrations",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [REPO_DIR / "frontend" / "dist"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
FRONTEND_DIST = REPO_DIR / "frontend" / "dist"
STATICFILES_DIRS = [FRONTEND_DIST] if FRONTEND_DIST.exists() else []
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"}
    if not DEBUG
    else {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.api_keys.authentication.ApiKeyAuthentication",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "config.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "config.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {"login": "20/min", "refresh": "60/min"},
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": __import__("datetime").timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": __import__("datetime").timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": False,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

DJOSER = {
    "USER_ID_FIELD": "id",
    "LOGIN_FIELD": "email",
    "SEND_ACTIVATION_EMAIL": False,
    "SEND_CONFIRMATION_EMAIL": False,
    "PASSWORD_RESET_CONFIRM_URL": "#/password/reset/confirm/{uid}/{token}",
    "ACTIVATION_URL": "#/activate/{uid}/{token}",
    "PERMISSIONS": {
        "user_create": ["apps.accounts.permissions.IsAdmin"],
        "user_list": ["apps.accounts.permissions.IsAdmin"],
        "user": ["apps.accounts.permissions.IsAdmin"],
        "user_delete": ["apps.accounts.permissions.IsAdmin"],
        "token_create": ["rest_framework.permissions.AllowAny"],
        "token_destroy": ["rest_framework.permissions.IsAuthenticated"],
        "set_password": ["djoser.permissions.CurrentUserOrAdmin"],
        "set_username": ["djoser.permissions.CurrentUserOrAdmin"],
    },
    "SERIALIZERS": {
        "user": "apps.accounts.serializers.UserSerializer",
        "user_create": "apps.accounts.serializers.UserCreateSerializer",
        "current_user": "apps.accounts.serializers.UserSerializer",
    },
}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
# Ambiente educacional: CORS_ALLOW_ALL_ORIGINS=true libera qualquer origem.
CORS_ALLOW_ALL_ORIGINS = env_bool("CORS_ALLOW_ALL_ORIGINS", False)
CORS_ALLOW_CREDENTIALS = True

DECIMAL_SEPARATOR = "."

# Regras de negócio configuráveis
DASHBOARD_DUE_SOON_DAYS = int(env("DASHBOARD_DUE_SOON_DAYS", "5"))
CSV_EXPORT_MAX_ROWS = int(env("CSV_EXPORT_MAX_ROWS", "50000"))
API_KEY_PREFIX_LENGTH = int(env("API_KEY_PREFIX_LENGTH", "8"))
TELEMETRY_DEFAULT_INACTIVITY_MINUTES = int(env("TELEMETRY_INACTIVITY_MINUTES", "30"))
MQTT_BROKER_HOST = env("MQTT_BROKER_HOST", "localhost")
MQTT_BROKER_PORT = int(env("MQTT_BROKER_PORT", "1883"))
MQTT_USERNAME = env("MQTT_USERNAME", "")
MQTT_PASSWORD = env("MQTT_PASSWORD", "")
MQTT_USE_TLS = env_bool("MQTT_USE_TLS", False)
MQTT_TOPICS = env_list("MQTT_TOPICS", "cmms/+/+")
MQTT_CLIENT_ID = env("MQTT_CLIENT_ID", "cmms-senai-ingest")
MQTT_BATCH_SIZE = int(env("MQTT_BATCH_SIZE", "50"))
# Worker MQTT no processo web (uma instância) e chave estável para criptografar
# a senha do broker no banco. Sem MQTT_CREDENTIALS_KEY, deriva de SECRET_KEY.
MQTT_WORKER_ENABLED = env_bool("MQTT_WORKER_ENABLED", True)
MQTT_CREDENTIALS_KEY = env("MQTT_CREDENTIALS_KEY", "")

POWERBI_TENANT_ID = env("POWERBI_TENANT_ID", "")
POWERBI_CLIENT_ID = env("POWERBI_CLIENT_ID", "")
POWERBI_CLIENT_SECRET = env("POWERBI_CLIENT_SECRET", "")
POWERBI_WORKSPACE_ID = env("POWERBI_WORKSPACE_ID", "")
POWERBI_API_BASE = env("POWERBI_API_BASE", "https://api.powerbi.com/v1.0/myorg")
POWERBI_AUTHORITY = env("POWERBI_AUTHORITY", "https://login.microsoftonline.com")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "default": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "default"},
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "apps": {"level": env("LOG_LEVEL", "INFO"), "propagate": True},
    },
}
