import msgspec
import pytest
from litestar import Controller, Litestar, get
from litestar.exceptions import HTTPException
from litestar.testing import TestClient

from datenstrecke.server.lib.exceptions import (
    ApplicationError,
    NotFoundError,
    application_error_answer,
    http_error_answer,
    unexpected_error_answer,
)
from datenstrecke.server.lib.routes import post

EXTRA = {"code": "stale_file", "detail": "b.yaml", "attr": "files"}


class Part(msgspec.Struct):
    days: int


class Body(msgspec.Struct):
    name: str
    parts: list[Part] = []


def client_with(*handlers):
    answers = {
        ApplicationError: application_error_answer,
        HTTPException: http_error_answer,
        Exception: unexpected_error_answer,
    }
    return TestClient(Litestar([*handlers], exception_handlers=answers, logging_config=None, openapi_config=None))


@pytest.mark.parametrize(
    ("error", "status", "expected"),
    [
        (ApplicationError("No", code="nope"), 400, [{"code": "nope", "detail": "No", "attr": None}]),
        (
            ApplicationError("No", code="nope", extra=[EXTRA]),
            400,
            [{"code": "nope", "detail": "No", "attr": None}, EXTRA],
        ),
        (NotFoundError(), 404, [{"code": "not_found", "detail": "Not found.", "attr": None}]),
        (ApplicationError("Too long", attr="name"), 400, [{"code": "invalid", "detail": "Too long", "attr": "name"}]),
        (OSError("disk"), 500, [{"code": "error", "detail": "A server error occurred.", "attr": None}]),
    ],
)
def test_errors_of_services_get_a_status(error, status, expected):
    @get("/")
    async def broken() -> None:
        raise error

    with client_with(broken) as client:
        response = client.get("/")
    assert (response.status_code, response.json()["errors"]) == (status, expected)
    assert response.json()["type"] == {400: "validation_error", 404: "client_error", 500: "server_error"}[status]


@pytest.mark.parametrize(
    ("address", "body", "code", "attr"),
    [
        ("/?count=1", {}, "required", "name"),
        ("/?count=1", {"name": 1}, "invalid", "name"),
        ("/?count=1", {"name": "a", "parts": [{"days": "x"}]}, "invalid", "parts[0].days"),
        ("/", {"name": "a"}, "required", "count"),
        ("/?count=x", {"name": "a"}, "invalid", "count"),
        ("/?count=1", None, "required", None),
    ],
)
def test_a_bad_request_names_the_field(address, body, code, attr):
    class Things(Controller):
        @post("/")
        async def thing_create(self, data: Body, count: int) -> str:
            return data.name

    with client_with(Things) as client:
        response = client.post(address, json=body) if body is not None else client.post(address)
    [error] = response.json()["errors"]
    assert (response.status_code, error["code"], error["attr"]) == (400, code, attr)
    assert "`" not in error["detail"]


async def test_an_address_that_does_not_exist(browser):
    missing = await browser().get("/nope")
    assert (missing.status_code, missing.json()["errors"][0]["code"]) == (404, "not_found")
