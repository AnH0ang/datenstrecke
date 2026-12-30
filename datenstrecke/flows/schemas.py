"""The JSON Schemas of the file format. Editors, forms and the API all read these."""

from dataclasses import asdict
from functools import cache
from typing import Any, Literal

from datenstrecke.checks import BaseCheck
from datenstrecke.connections.types import BaseConnection
from datenstrecke.flows.flow import Flow, Manifest
from datenstrecke.reports.report import Report
from datenstrecke.transforms import BaseLazyTransform, BaseTransform, Port
from datenstrecke.transforms.base_single import BaseSingleTransform

type Subject = Literal["flow", "manifest", "connection", "check", "report"]


@cache
def schema_of(subject: Subject) -> dict[str, Any]:
    match subject:
        case "flow":
            schema = Flow.model_json_schema()
            for part in schema["$defs"].values():
                member = BaseTransform.registry.get(part.get("properties", {}).get("type", {}).get("const"))
                if member:
                    part |= {"ports": ports_of(member), "lazy": issubclass(member, BaseLazyTransform)}
        case "manifest":
            schema = Manifest.model_json_schema()
        case "report":
            schema = Report.model_json_schema()
        case "check":
            schema = BaseCheck.adapter().json_schema()
        case "connection":
            schema = BaseConnection.adapter().json_schema()
            for member in BaseConnection.registry.values():
                fields = schema["$defs"][member.__name__]["properties"]
                for name in member.secrets:
                    fields[name]["writeOnly"] = True
                # A form can say at once that the secrets are needed again after a change of these.
                for name in member.leads({}):
                    fields[name]["leads"] = True
    dialect = "https://json-schema.org/draft/2020-12/schema"
    return {"$schema": dialect, "title": f"datenstrecke {subject}", **schema}


def ports_of(member: type[BaseTransform]) -> dict[str, Any]:
    """The ports of a transform type, for an editor that does not know the type.

    A type that works them out from its settings has no fixed outputs, and then any input may be named.
    """
    usual = (BaseTransform.signature, BaseSingleTransform.signature)
    fixed = member.signature in usual and not getattr(member, "spare", ())
    more = member.more if fixed else Port(None, required=False)
    return {
        "inputs": {name: asdict(port) for name, port in member.takes.items()},
        "outputs": dict(member.gives) if fixed else None,
        "more": asdict(more) if more else None,
    }
