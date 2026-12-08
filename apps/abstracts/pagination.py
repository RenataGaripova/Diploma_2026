# Django + DRF modules
from rest_framework.pagination import PageNumberPagination


class ProductPagination(PageNumberPagination):
    """?page=2&page_size=50"""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class DefaultPagination(PageNumberPagination):
    """?page=2&page_size=50 for lists other than products."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
