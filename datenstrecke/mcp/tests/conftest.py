from collections.abc import Callable

import httpx
import pytest

from datenstrecke.access.scopes import Scope
from datenstrecke.authentication.services import token_create
from datenstrecke.mcp.api import Api


@pytest.fixture
def api_with(shop, owner) -> Callable[..., Api]:
    """The real API, called in this process, with a token for the project `shop`."""
    from django.test import Client

    def answer(request: httpx.Request) -> httpx.Response:
        address = request.url.raw_path.decode()
        kind = request.headers.get("Content-Type", "")
        authorization = {"Authorization": request.headers["Authorization"]}
        found = Client().generic(request.method, address, request.content, kind, headers=authorization)
        return httpx.Response(found.status_code, headers=dict(found.items()), content=found.content)

    def make(scopes: list[str]) -> Api:
        _, secret = token_create(owner=owner, project=shop, name="agent", scopes=scopes, days=1)
        return Api("http://testserver", secret, transport=httpx.MockTransport(answer))

    return make


@pytest.fixture
def api(api_with: Callable[..., Api]) -> Api:
    return api_with([Scope.PROJECT_READ, "flow:*", "code:*", "run:*", "dataset:*", "model:*", "connection:*"])
