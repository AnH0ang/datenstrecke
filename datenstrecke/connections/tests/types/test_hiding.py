"""A service repeats what it was sent, in its answers and in the addresses that it leads to."""

import json
import logging
from base64 import b64encode
from html import escape
from urllib.parse import quote, quote_plus

import pytest

from datenstrecke.connections.tests.types.web_service import serving
from datenstrecke.connections.types import Place
from datenstrecke.connections.types.hiding import blanked
from datenstrecke.connections.types.request import Request
from datenstrecke.connections.types.rest import Rest
from datenstrecke.connections.types.tokens import token_source
from datenstrecke.core.exceptions import DefinitionError

SECRET = "hu/sh+1'x &\"ü"
SPELLED = [
    SECRET,
    quote(SECRET, safe=""),
    quote(SECRET),
    quote_plus(SECRET),
    quote(SECRET, safe="").lower(),
    quote_plus(SECRET).lower(),
    quote(quote(SECRET, safe=""), safe=""),
    json.dumps(SECRET)[1:-1],
    json.dumps(SECRET, ensure_ascii=False)[1:-1].replace("/", "\\/"),
    escape(SECRET),
    escape(SECRET).replace("&#x27;", "&#39;").replace("&quot;", "&#34;"),
]


@pytest.mark.parametrize("spelled", SPELLED)
def test_a_secret_is_blanked_out_in_every_spelling(spelled):
    assert blanked(f"a={spelled}&b", [SECRET, ""]) == "a=•••&b"


def test_what_only_looks_like_it_stays():
    assert blanked("Hush hus h", ["hush"]) == "Hush hus h"
    # The longer one goes first, or its rest would stay.
    assert blanked("hush-hush and hush", ["hush", "hush-hush"]) == "••• and •••"


@pytest.mark.parametrize("spelled", SPELLED)
def test_a_server_for_tokens_repeats_nothing(spelled):
    with serving() as service:
        service.answer = lambda path, params, headers: (400, {"error": "invalid", "error_description": spelled}, {})
        found = Rest(
            url=service.url,
            sign_in="oauth",
            token_url=f"{service.url}/token",
            client_id="etl",
            client_secret=SECRET,
        )
        with pytest.raises(DefinitionError, match=r"invalid: •••\. It gave no token"):
            found.scan(Place(request=Request(path="orders")))


@pytest.fixture(autouse=True)
def tokens():
    """Every test asks for its own token."""
    token_source.cache_clear()


@pytest.mark.parametrize("lost", [(400, "no", {}), (503, "", {}), "no JSON", {"errors": ["wrong"]}])
def test_no_address_that_the_service_gives_shows_the_token(lost, caplog):
    """Some put it into the address of the next page, or of the page that they lead to."""
    # The process of the engine writes this much into the log of a run.
    caplog.set_level(logging.INFO, logger="httpx")

    def answer(path, params, headers):
        if path == "/v1/token":
            return {"access_token": "tok/hush"}
        if path == "/v1/orders":
            return {"data": [{"id": 1}], "next": f"{service.url}/more?after=1&access_token=tok%2fhush"}
        if path == "/v1/more":
            return 302, "", {"Location": f"/v1/tok%2Fhush/last?key={params['access_token']}"}
        return lost

    with serving() as service:
        service.answer = answer
        connection = Rest(
            url=service.url,
            sign_in="oauth",
            token_url=f"{service.url}/token",
            client_id="etl",
            client_secret=SECRET,
        )
        request = Request(path="orders", rows="data", pages={"type": "cursor", "cursor": "next"})
        with pytest.raises((DefinitionError, ConnectionError)) as found:
            connection.head(Place(request=request), 5)
        # The service itself still gets what it has asked for.
        assert [(path, params) for _, path, params, _ in service.asked][-2:] == [
            ("/v1/more", {"after": "1", "access_token": "tok/hush"}),
            ("/v1/tok%2Fhush/last", {"key": "tok/hush"}),
        ]
        assert "/v1/***/last?key=***" in str(found.value)
        assert "more?after=1&access_token=***" in caplog.text
        pair = b64encode(f"etl:{quote_plus(SECRET)}".encode()).decode()
        for text in (str(found.value), caplog.text):
            assert [part for part in ("hush", "hu/", "hu%2", pair) if part in text] == []


def test_a_secret_can_be_a_word_of_the_address():
    with serving() as service:
        service.answer = lambda path, params, headers: [{"id": 1}]
        for word in ("v1", "127", "orders"):
            connection = Rest(url=service.url, sign_in="basic", user="etl", password=word)
            assert connection.scan(Place(request=Request(path="orders"))).collect().height == 1
        assert {path for _, path, *_ in service.asked} == {"/v1/orders"}
