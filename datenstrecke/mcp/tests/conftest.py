import asyncio
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from datenstrecke.mcp.api import Api
from datenstrecke.server.domain.access.scopes import Scope


@pytest.fixture
async def at_once(anyio_backend, db_session) -> Callable[..., Any]:
    """Waits for something of the server in a test without `async`, as the tools are.

    The loop that holds the connections to Postgres stands still during such a test, so it is free for this.
    """
    return asyncio.get_running_loop().run_until_complete


@pytest.fixture
def api_with(app, shop, owner, db_session, at_once) -> Callable[..., Api]:
    """The real API, called in this process, with a token for the project `shop`."""
    from datenstrecke.server.domain.accounts.services.tokens import TokenService

    async def send(request: httpx.Request) -> httpx.Response:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
            found = await client.send(
                httpx.Request(request.method, request.url, headers=request.headers, content=request.content)
            )
        return httpx.Response(found.status_code, headers=found.headers, content=found.content)

    async def token(scopes: list[str]) -> str:
        _, secret = await TokenService(db_session).issue(owner=owner, project=shop, name="agent", scopes=scopes, days=1)
        await db_session.commit()
        return secret

    def make(scopes: list[str]) -> Api:
        transport = httpx.MockTransport(lambda request: at_once(send(request)))
        return Api("http://testserver", at_once(token(scopes)), transport=transport)

    return make


@pytest.fixture
def api(api_with) -> Api:
    return api_with([Scope.PROJECT_READ, "flow:*", "code:*", "run:*", "dataset:*", "model:*", "connection:*"])
