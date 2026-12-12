from __future__ import annotations

from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """Paginação padrão do projeto: ``page`` e ``page_size`` com teto seguro."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 200
