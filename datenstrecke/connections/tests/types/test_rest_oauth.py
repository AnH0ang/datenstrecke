"""The sign-in with OAuth and client credentials, against a small server inside the test."""

import logging
import time
from base64 import b64decode
from collections.abc import Callable, Generator
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs

import pytest

from datenstrecke.connections.tests.types.web_service import Service, serving
from datenstrecke.connections.types import Place, tokens, web
from datenstrecke.connections.types.request import Request
from datenstrecke.connections.types.rest import Rest
from datenstrecke.core.exceptions import DefinitionError

ROWS = [{"id": index} for index in range(1, 8)]
SECRET = "hu/sh +1"


class Shop:
    """A service that wants a token, and hands them out itself."""

    def __init__(self, service: Service) -> None:
        self.service, self.given, self.now = service, 0, 0.0
        self.lasts: Any = 3600
        self.header = True
        """Whether it takes the sign-in of the client in a header."""
        self.valid: Callable[[str], bool] = lambda token: token == f"Bearer tok-{self.given}"
        service.answer = self.answer

    def answer(self, path: str, params: dict[str, Any], headers: dict[str, str]) -> Any:
        if path != "/v1/token":
            if not self.valid(headers.get("authorization", "")):
                return 401, f"{headers.get('authorization')} is not valid", {}
            return ROWS[: int(params.get("limit", 7))]
        form = {name: values[0] for name, values in parse_qs(self.service.bodies[-1].decode()).items()}
        pair = b64decode(headers.get("authorization", "").removeprefix("Basic ")).decode()
        known = pair == "etl:hu%2Fsh+%2B1" if self.header else form.get("client_secret") == SECRET
        if not known or form["grant_type"] != "client_credentials":
            return 401, {"error": "invalid_client", "error_description": f"{form.get('client_secret')} is wrong"}, {}
        self.given += 1
        return {"access_token": f"tok-{self.given}", "expires_in": self.lasts, "scope": form.get("scope", "")}

    def asked(self, path: str) -> int:
        return sum(asked == f"/v1/{path}" for _, asked, _, _ in self.service.asked)

    def connection(self, **given: Any) -> Rest:
        own = {"token_url": f"{self.service.url}/token", "client_id": "etl", "client_secret": SECRET}
        return Rest(**{"url": self.service.url, "sign_in": "oauth", "allow_post": True, **own, **given})


@pytest.fixture
def shop(monkeypatch: pytest.MonkeyPatch) -> Generator[Shop]:
    with serving() as service:
        found = Shop(service)
        monkeypatch.setattr(tokens, "time", SimpleNamespace(monotonic=lambda: found.now))
        yield found


def orders(**values: Any) -> Place:
    return Place(connection="api", request=Request.model_validate({"path": "orders", **values}))


@pytest.mark.parametrize("header", [True, False])
def test_one_token_is_enough_until_it_runs_out(shop, header):
    """Some services want the sign-in of the client in the form, and not in the header."""
    shop.header = header
    connection = shop.connection(scope="read:orders")
    assert connection.scan(orders()).collect().height == 7
    assert shop.connection(scope="read:orders").scan(orders(path="other")).collect().height == 7
    assert shop.given == 1
    assert b"scope=read%3Aorders" in shop.service.bodies[0]
    shop.now = 3569
    connection.scan(orders())
    assert shop.given == 1
    # Half a minute before its end, a new one is asked for.
    shop.now = 3571
    connection.scan(orders())
    assert (shop.given, shop.asked("orders")) == (2, 3)


@pytest.mark.parametrize("lasts", [None, "3600", 3600.0])
def test_every_way_to_write_how_long_it_lasts(shop, lasts):
    shop.lasts = lasts
    for _ in range(2):
        shop.connection().scan(orders())
    assert shop.given == 1


def test_a_token_that_was_taken_back_is_replaced(shop):
    connection = shop.connection()
    connection.scan(orders())
    shop.valid = lambda token: token == "Bearer tok-2"
    assert connection.scan(orders()).collect().height == 7
    assert (shop.given, shop.asked("orders")) == (2, 3)
    # What can change something is not sent a second time, and a service that takes no token is asked twice at most.
    shop.valid = lambda token: False
    for request, times in ((orders(method="POST"), 1), (orders(), 2)):
        before = shop.asked("orders")
        with pytest.raises(DefinitionError, match="Check the sign-in"):
            connection.scan(request)
        assert shop.asked("orders") == before + times


def test_neither_the_secret_nor_the_token_is_shown(shop, caplog):
    caplog.set_level(logging.DEBUG)
    connection = shop.connection()
    shop.valid = lambda token: False
    with pytest.raises(DefinitionError, match=r"Bearer ••• is not valid") as refused:
        connection.scan(orders())
    shop.header, shown = False, [str(refused.value)]
    with pytest.raises(DefinitionError, match=r"answered 401 .*invalid_client: ••• is wrong") as wrong:
        shop.connection(client_secret="hu/sh +2").browse()
    shown += [str(wrong.value), caplog.text, connection.identity(), repr(connection.tokens())]
    assert wrong.value.field == "connection"
    for secret in (SECRET, "hu%2Fsh", "hu/sh", "tok-1", "tok-2", connection.tokens().pair):
        assert secret not in "\n".join(shown)


def test_another_host_gets_neither_the_token_nor_the_secret(shop):
    other = shop.service.url.replace("127.0.0.1", "localhost")
    answer = shop.answer
    shop.service.answer = lambda path, params, headers: (
        (307, "", {"Location": f"{other}{path.removeprefix('/v1')}2"})
        if not path.endswith("2")
        else answer(path, params, headers)
    )
    with pytest.raises(DefinitionError, match=r"answered 307 .*Enter the address that it leads to"):
        shop.connection().scan(orders())
    assert [path for _, path, _, _ in shop.service.asked] == ["/v1/token"]
    shop.service.answer = lambda path, params, headers: (
        (307, "", {"Location": f"{other}/orders2"}) if path == "/v1/orders" else answer(path, params, headers)
    )
    with pytest.raises(DefinitionError, match="signs in only there"):
        shop.connection().scan(orders(method="POST"))
    assert "authorization" not in shop.service.asked[-1][3]


def test_a_service_for_tokens_that_is_busy_is_asked_again(shop, monkeypatch):
    """Nothing has reached the service itself yet, so that is safe for a POST too."""
    waits: list[float] = []
    monkeypatch.setattr(web, "time", SimpleNamespace(sleep=waits.append, monotonic=time.monotonic))
    answer, busy = shop.answer, iter([True, True, False])
    shop.service.answer = lambda path, params, headers: (
        (503, "", {}) if path == "/v1/token" and next(busy) else answer(path, params, headers)
    )
    assert shop.connection().scan(orders(method="POST")).collect().height == 7
    assert (waits, shop.asked("orders")) == ([2, 4], 1)
    shop.service.answer = lambda path, params, headers: (503, "", {})
    with pytest.raises(ConnectionError, match=r"/token answered 503"):
        shop.connection(scope="new").scan(orders(method="POST"))


@pytest.mark.parametrize("body", ["<html>Sign in</html>", {"access_token": ""}, {"token": "tok-hush"}, ["tok-hush"]])
def test_an_answer_without_a_token_is_an_error(shop, body):
    shop.service.answer = lambda path, params, headers: body
    with pytest.raises(DefinitionError, match="It gave no token") as failed:
        shop.connection().browse()
    assert "hush" not in str(failed.value)


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({"client_id": ""}, "oauth needs client_id"),
        ({"client_secret": ""}, "oauth needs client_secret"),
        ({"token_url": ""}, "oauth needs token_url"),
        ({"token_url": "ftp://example.com"}, "starts with https"),
        ({"token_url": "https://etl:hush@example.com"}, "belong in the sign-in"),
        ({"token_url": "https://example.com?client_secret=hush"}, "belong in the sign-in"),
    ],
)
def test_an_incomplete_sign_in_is_refused(shop, given, message):
    with pytest.raises(ValueError, match=message):
        shop.connection(**given)
