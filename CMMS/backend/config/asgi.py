"""ASGI do CMMS-SENAI.

O endpoint ``/mcp`` é servido pela aplicação Django (JSON-RPC sobre HTTP),
autenticado por chave de API. O mesmo entrypoint atende browser e clientes MCP.
"""

from __future__ import annotations

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_asgi_application()
