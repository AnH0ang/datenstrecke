from urllib.parse import urljoin

from django.conf import settings
from django_vite.core.asset_loader import DjangoViteAppClient


class SameOriginClient(DjangoViteAppClient):
    """The proxy serves Vite on the origin of the page, because a browser starts no worker from another one."""

    def get_dev_server_url(self, path: str) -> str:
        return urljoin(f"{settings.STATIC_URL}{self.static_url_prefix}/", path)
