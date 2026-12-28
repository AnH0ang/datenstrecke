from typing import Any

import httpx
from litestar import Litestar
from litestar.middleware.csrf import generate_csrf_token

from datenstrecke.server.settings import settings_get


def client_make(app: Litestar, **headers: str) -> httpx.AsyncClient:
    """A browser that has loaded the Studio, or a program that sends a token."""
    token = generate_csrf_token(settings_get().server.secret_key)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver/api/v1",
        headers={"X-CSRFToken": token, **headers},
        cookies={"csrftoken": token},
    )


def problem(response: httpx.Response) -> tuple[int, str]:
    """The status of a refusal, and the code of its first error."""
    return response.status_code, response.json()["errors"][0]["code"]


def reason(response: httpx.Response) -> tuple[int, str]:
    """The status of a refusal, and what it says to a person."""
    return response.status_code, response.json()["errors"][0]["detail"]


async def posted(client: httpx.AsyncClient, address: str, **body: Any) -> Any:
    """What a request answers that has to work."""
    response = await client.post(address, json=body)
    assert response.status_code == 200, response.text
    return response.json()


async def got(client: httpx.AsyncClient, address: str, **query: Any) -> Any:
    response = await client.get(address, params=query or None)
    assert response.status_code == 200, response.text
    return response.json()
