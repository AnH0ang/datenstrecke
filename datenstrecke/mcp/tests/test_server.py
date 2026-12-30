import json

import httpx
import pytest
from mcp import Client

from datenstrecke.mcp.api import Api
from datenstrecke.mcp.server import server_create
from datenstrecke.mcp.tools import DESTRUCTIVE, READ, WRITE

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    def answer(request):
        if request.url.path.endswith("/runs"):
            errors = [{"code": "permission_denied", "detail": "Missing scope run:read", "attr": None}]
            return httpx.Response(403, json={"errors": errors})
        if request.url.path.endswith("/agents-file"):
            return httpx.Response(200, json={"text": "", "size": 0, "cut": False})
        return httpx.Response(
            200, json={"projects": [{"slug": "churn", "description": "", "health": {}}], "branches": []}
        )

    server = server_create(Api("https://example.com", "dst_x", transport=httpx.MockTransport(answer)))
    async with Client(server, raise_exceptions=True) as client:
        yield client


async def test_every_tool_is_described(client):
    tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert set(tools) == {tool.__name__ for tool in (*READ, *WRITE, *DESTRUCTIVE)}
    for tool in tools.values():
        assert tool.description
        assert "api" not in tool.input_schema.get("properties", {})
    assert tools["file_get"].annotations.read_only_hint
    assert not tools["check_run"].annotations.read_only_hint
    assert not tools["commit_create"].annotations.destructive_hint
    assert tools["branch_publish"].annotations.destructive_hint


async def test_the_instructions_name_only_tools_that_exist(client):
    names = {tool.name for tool in (await client.list_tools()).tools}
    words = {word.strip("`.,:") for word in client.instructions.split()}
    ends = ("_get", "_create", "_set", "_run", "_publish", "_list")
    assert {word for word in words if word.endswith(ends)} <= names


async def test_a_tool_answers_in_json(client):
    result = await client.call_tool("project_get", {})
    assert json.loads(result.content[0].text) == {"slug": "churn", "branches": []}


async def test_a_refusal_reaches_the_agent(client):
    result = await client.call_tool("run_list", {})
    assert result.is_error
    assert result.content[0].text.endswith("permission_denied: Missing scope run:read")
