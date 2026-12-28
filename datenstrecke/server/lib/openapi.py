"""What the OpenAPI document says beyond the types of the handlers."""

from typing import Any

import yaml
from litestar import Controller, Litestar, Request, Response, get
from litestar.handlers import HTTPRouteHandler
from litestar.types.internal_types import PathParameterDefinition

PREFIX = "/api/v1"


def file_answer(*media_types: str, binary: bool = True) -> dict[str, Any]:
    """For the option `answer` of a handler whose answer is a file or a stream, and not JSON."""
    schema = {"type": "string", **({"format": "binary"} if binary else {})}
    return {media_type: {"schema": schema} for media_type in media_types}


OBJECT_ANSWER = {"application/json": {"schema": {"type": "object", "additionalProperties": {}}}}
"""For the option `answer` of a handler that sends JSON which is written already."""


def operation_id(handler: HTTPRouteHandler, method: str, path: list[str | PathParameterDefinition]) -> str:
    """An operation is called like its handler, here, in the client of the Studio and in the audit log."""
    return handler.handler_name


def document_of(app: Litestar) -> dict[str, Any]:
    """The OpenAPI document, with addresses below `/api/v1`, which is what clients of it start with."""
    document = app.openapi_schema.to_schema()
    answers = {
        handler.handler_name: handler.opt["answer"]
        for route in app.routes
        for handler in getattr(route, "route_handlers", [])
        if "answer" in handler.opt
    }
    document["servers"] = [{"url": PREFIX}]
    document["paths"] = {path.removeprefix(PREFIX): document["paths"][path] for path in sorted(document["paths"])}
    for path in document["paths"].values():
        for operation in path.values():
            # Every operation can fail in the same way, so the document does not repeat it a hundred times.
            answer = operation["responses"]["200"]
            content = answers.get(operation["operationId"], answer.get("content"))
            operation["responses"] = {"200": {"description": "", "content": content}}
            # Litestar repeats the name as a summary, and says of everything that it is not deprecated.
            del operation["summary"], operation["deprecated"]
            for parameter in operation.get("parameters", []):
                parameter.pop("deprecated", None)
    schemas = document["components"]["schemas"]
    operations = [operation for path in document["paths"].values() for operation in path.values()]
    asked = schemas_in([operation.get("requestBody") for operation in operations], schemas)
    for name in schemas_in([operation["responses"] for operation in operations], schemas) - asked:
        # An answer has all of its fields, also those that have a default.
        if "properties" in schemas[name]:
            schemas[name]["required"] = list(schemas[name]["properties"])
    return document


def schemas_in(part: Any, schemas: dict[str, Any]) -> set[str]:
    """The names of all schemas that a part of the document refers to, also through others."""
    found, open = set[str](), [part]
    while open:
        item = open.pop()
        if isinstance(item, list):
            open += item
        elif isinstance(item, dict):
            open += item.values()
            name = item.get("$ref", "").removeprefix("#/components/schemas/")
            if name and name not in found:
                found.add(name)
                open.append(schemas[name])
    return found


def document_write(app: Litestar) -> str:
    return yaml.safe_dump(document_of(app), sort_keys=False, allow_unicode=True, width=120)


class DocumentController(Controller):
    @get("/schema/openapi.yaml", include_in_schema=False, sync_to_thread=False)
    def openapi_get(self, request: Request) -> Response[bytes]:
        """The OpenAPI document of the API."""
        return Response(document_write(request.app).encode(), media_type="application/yaml")
