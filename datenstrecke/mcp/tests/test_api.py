import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from datenstrecke.mcp.api import Api


def api_answering(answer):
    return Api("https://example.com/", "dst_x", transport=httpx.MockTransport(answer))


def test_the_project_is_that_of_the_token():
    seen = []

    def answer(request):
        seen.append((str(request.url), request.headers["Authorization"]))
        return httpx.Response(200, json={"projects": [{"slug": "churn"}]})

    api = api_answering(answer)
    api.get("runs", "a/../b", env="prod")
    api.get("runs")
    assert seen == [
        ("https://example.com/api/v1/projects", "Bearer dst_x"),
        ("https://example.com/api/v1/projects/churn/runs/a%2F..%2Fb?env=prod", "Bearer dst_x"),
        ("https://example.com/api/v1/projects/churn/runs", "Bearer dst_x"),
    ]


def test_a_token_that_sees_no_project_says_what_it_needs():
    with pytest.raises(ToolError, match="project:read"):
        api_answering(lambda request: httpx.Response(200, json={"projects": []})).get("runs")


@pytest.mark.parametrize("path", ["..", ".", ""])
def test_an_address_stays_below_its_operation(path):
    with pytest.raises(ToolError, match="not a valid name"):
        api_answering(lambda request: httpx.Response(200, json={})).ask("GET", "files", path)


def test_what_goes_wrong_is_told_to_the_agent():
    def unreachable(request):
        raise httpx.ConnectError("refused")

    errors = [
        {"code": "syntax", "detail": "line 3", "attr": None},
        {"code": "syntax", "detail": "line 9", "attr": None},
    ]
    for answer, message in (
        (unreachable, "Cannot reach https://example.com/api/v1/: refused"),
        (lambda request: httpx.Response(502, text="<html>"), "The server answered 502 Bad Gateway"),
        (lambda request: httpx.Response(400, json={"errors": errors}), "syntax: line 3\nsyntax: line 9"),
    ):
        with pytest.raises(ToolError) as raised:
            api_answering(answer).ask("GET", "projects")
        assert str(raised.value) == message
