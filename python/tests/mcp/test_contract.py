"""Every tool asks for an operation that the server has, with a query and a body that it takes.

The server here answers from `resources/openapi.yaml`, the contract that its own tests hold it to.
"""

import io
import json
import re
from functools import cache
from typing import Any

import httpx
import jsonschema
import polars as pl
import pytest
import yaml

from datenstrecke.mcp.api import Api
from datenstrecke.mcp.tools import DESTRUCTIVE, READ, WRITE
from datenstrecke.mcp.tools.explorations import Filter
from datenstrecke.mcp.tools.files import FileEdit
from tests.conftest import ROOT

ARGUMENTS: dict[str, dict[str, Any]] = {
    "branch_create": {"name": "work"},
    "branch_publish": {"branch": "work", "build": True},
    "branch_update": {"branch": "work", "resolutions": {"flows/a.yaml": "x"}},
    "change_get": {"branch": "work"},
    "check_run": {"branch": "work", "files": {"flows/a.yaml": "x"}},
    "commit_create": {
        "branch": "work",
        "files": [FileEdit(path="flows/a.yaml", content="x", base_hash=None)],
        "message": "Change it",
    },
    "connection_browse": {"connection": "lake", "branch": "work", "prefix": "crm/"},
    "dataset_get": {"dataset": "totals"},
    "file_get": {"path": "flows/a.yaml"},
    "log_get": {"run": "0199-run", "branch": "work", "node": "sum_up"},
    "merge_request_set": {"branch": "work", "title": "Totals"},
    "model_code_get": {"model": "m", "fingerprint": "abc"},
    "model_get": {"model": "m"},
    "model_notebook_create": {"model": "m", "fingerprint": "abc", "branch": "work", "name": "mine"},
    "model_pointer_move": {"model": "m", "fingerprint": "abc", "branch": "work"},
    "model_training_get": {"model": "m", "fingerprint": "abc"},
    "plan_create": {"branch": "work", "targets": ["totals"], "run_date": "2026-12-26"},
    "preview_create": {"node": "sum_up", "branch": "work", "violations": 0},
    "profile_get": {"dataset": "totals"},
    "profile_run": {"node": "sum_up", "branch": "work", "ops": 1},
    "query_run": {"query": "SELECT 1"},
    "relation_list": {"dataset": "totals"},
    "row_list": {"dataset": "totals", "filters": [Filter(column="n", op="gt", value="1")]},
    "run_cancel": {"run": "0199-run", "branch": "work"},
    "run_create": {"branch": "work", "targets": ["totals"], "params": {"a": "1"}},
    "run_get": {"run": "0199-run", "branch": "work"},
    "run_list": {"status": ["failed"]},
    "test_run": {"branch": "work"},
}


@cache
def contract() -> dict[str, Any]:
    return nullable(yaml.safe_load((ROOT / "resources/openapi.yaml").read_text()))


def nullable(schema: Any) -> Any:
    """OpenAPI 3.0 has a word of its own for what may be null, and JSON Schema does not know it."""
    if isinstance(schema, list):
        return [nullable(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    inner = {name: nullable(value) for name, value in schema.items() if name != "nullable"}
    return {"anyOf": [inner, {"type": "null"}]} if schema.get("nullable") is True else inner


def resolved(schema: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in schema:
        schema = contract()["components"]["schemas"][schema["$ref"].rsplit("/", 1)[1]]
    return schema


def example(schema: dict[str, Any]) -> Any:
    """The smallest value that fits a schema."""
    schema = resolved(schema)
    for union in ("allOf", "oneOf", "anyOf"):
        if union in schema:
            return example(schema[union][0])
    if "enum" in schema:
        return schema["enum"][0]
    match schema.get("type"):
        case "object":
            return {name: example(inner) for name, inner in schema.get("properties", {}).items()}
        case "array":
            return [example(schema["items"])]
        case "integer" | "number":
            return 1
        case "boolean":
            return True
        case "string":
            return "2026-12-26T00:00:00Z" if schema.get("format") == "date-time" else "text"
    return None


def operation(request: httpx.Request) -> dict[str, Any]:
    path = request.url.raw_path.decode().split("?")[0].removeprefix("/api/v1")
    for template, methods in contract()["paths"].items():
        # Only the path of a file goes over several segments.
        pattern = re.sub(r"\\\{path\\\}", ".+", re.sub(r"\\\{(?!path)\w+\\\}", "[^/]+", re.escape(template)))
        if re.fullmatch(pattern, path) and request.method.lower() in methods:
            return methods[request.method.lower()]
    raise AssertionError(f"no operation for {request.method} {path}")


def answer(request: httpx.Request) -> httpx.Response:
    wanted = operation(request)
    known = {parameter["name"]: parameter for parameter in wanted.get("parameters", []) if parameter["in"] == "query"}
    assert set(request.url.params) <= set(known), wanted["operationId"]
    needed = {name for name, parameter in known.items() if parameter.get("required")}
    assert needed <= set(request.url.params), wanted["operationId"]
    if "requestBody" in wanted:
        schema = resolved(next(iter(wanted["requestBody"]["content"].values()))["schema"])
        whole = {**schema, "components": contract()["components"], "additionalProperties": False}
        body = {name: value for name, value in json.loads(request.content).items() if value is not None}
        jsonschema.validate(body, whole)
    status, response = next(iter(wanted["responses"].items()))
    media, content = next(iter(response["content"].items()))
    if media == "application/vnd.apache.arrow.stream":
        rows = io.BytesIO()
        pl.DataFrame({"n": [1]}).write_ipc_stream(rows)
        return httpx.Response(200, content=rows.getvalue(), headers={"X-Preview": '{"total": 1}'})
    found = example(content.get("schema", {}))
    if wanted["operationId"] == "commit_create":
        # The answer names the files that were sent, and no others.
        [file] = found["files"]
        found["files"] = [{**file, "path": sent["path"]} for sent in body["files"]]
    return httpx.Response(int(status), json=found)


@pytest.mark.parametrize("tool", [*READ, *WRITE, *DESTRUCTIVE], ids=lambda tool: tool.__name__)
def test_a_tool_fits_the_contract(tool: Any) -> None:
    api = Api("https://example.com", "dst_x", transport=httpx.MockTransport(answer))
    if tool.__name__ == "schema_get":
        pytest.skip("its answer is the schema itself")
    assert isinstance(tool(api, **ARGUMENTS.get(tool.__name__, {})), dict)
