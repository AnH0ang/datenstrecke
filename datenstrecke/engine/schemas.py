"""The JSON Schema of the file format. Editors, forms and the API all read this one."""

from functools import cache
from typing import Any

from datenstrecke.engine.checks import Check
from datenstrecke.engine.connections import Connection
from datenstrecke.engine.family import member_adapter
from datenstrecke.engine.flow import Flow, Manifest

DIALECT = "https://json-schema.org/draft/2020-12/schema"


@cache
def flow_schema() -> dict[str, Any]:
    return {"$schema": DIALECT, "title": "datenstrecke flow", **Flow.model_json_schema()}


@cache
def manifest_schema() -> dict[str, Any]:
    return {"$schema": DIALECT, "title": "datenstrecke project", **Manifest.model_json_schema()}


@cache
def connection_schema() -> dict[str, Any]:
    """Every connection type, with its secret fields marked as write-only."""
    schema = member_adapter(Connection).json_schema()
    for member in Connection.registry.values():
        for name in member.secrets:  # type: ignore[attr-defined]
            schema["$defs"][member.__name__]["properties"][name]["writeOnly"] = True
    return {"$schema": DIALECT, "title": "datenstrecke connection", **schema}


@cache
def check_schema() -> dict[str, Any]:
    return {"$schema": DIALECT, "title": "datenstrecke check", **member_adapter(Check).json_schema()}
