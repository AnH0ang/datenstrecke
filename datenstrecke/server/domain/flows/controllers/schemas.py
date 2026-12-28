import msgspec
from litestar import Controller, Response, get

from datenstrecke.engine.schemas import Subject, schema_of
from datenstrecke.server.lib.openapi import OBJECT_ANSWER

WRITTEN: dict[str, bytes] = {}
"""The schemas as text. They are large, everybody asks for them, and they never change."""


def schema_answer(subject: Subject) -> Response[bytes]:
    if subject not in WRITTEN:
        WRITTEN[subject] = msgspec.json.encode(schema_of(subject))
    # Bytes that are JSON already are sent as they are.
    return Response(WRITTEN[subject], media_type="application/json", headers={"Cache-Control": "public, max-age=300"})


class SchemaController(Controller):
    """The JSON Schema of each part of the file format. It is the same for everybody."""

    path = "/schema"
    tags = ["flows"]
    opt = {"public": True, "exclude_from_auth": True, "answer": OBJECT_ANSWER}

    @get("/flow.json")
    async def flow_schema_get(self) -> Response[bytes]:
        """The JSON Schema of a flow file. It is the same for everybody."""
        return schema_answer("flow")

    @get("/manifest.json")
    async def manifest_schema_get(self) -> Response[bytes]:
        """The JSON Schema of the manifest of a project. It is the same for everybody."""
        return schema_answer("manifest")

    @get("/connection.json")
    async def connection_schema_get(self) -> Response[bytes]:
        """The JSON Schema of the connections, by their type. It is the same for everybody."""
        return schema_answer("connection")

    @get("/check.json")
    async def check_schema_get(self) -> Response[bytes]:
        """The JSON Schema of the checks. It is the same for everybody."""
        return schema_answer("check")
