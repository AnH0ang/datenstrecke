"""The JSON Schemas of the file format. Editors, forms and the API all read these."""

from functools import cache
from typing import Any, Literal

from datenstrecke.engine.checks import BaseCheck
from datenstrecke.engine.connections import BaseConnection
from datenstrecke.engine.flow import Flow, Manifest

type Subject = Literal["flow", "manifest", "connection", "check"]


@cache
def schema_of(subject: Subject) -> dict[str, Any]:
    match subject:
        case "flow":
            schema = Flow.model_json_schema()
        case "manifest":
            schema = Manifest.model_json_schema()
        case "check":
            schema = BaseCheck.adapter().json_schema()
        case "connection":
            schema = BaseConnection.adapter().json_schema()
            for member in BaseConnection.registry.values():
                for name in member.secrets:
                    schema["$defs"][member.__name__]["properties"][name]["writeOnly"] = True
    dialect = "https://json-schema.org/draft/2020-12/schema"
    return {"$schema": dialect, "title": f"datenstrecke {subject}", **schema}
