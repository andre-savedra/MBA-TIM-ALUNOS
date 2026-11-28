"""Ponto de entrada ASGI, incluindo o servidor MCP opcional."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

django_application = get_asgi_application()

from apps.integrations.mcp_app import build_asgi_app  # noqa: E402

application = build_asgi_app(django_application)
