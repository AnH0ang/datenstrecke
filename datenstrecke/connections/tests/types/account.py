"""A stand-in for the CRM of HubSpot, with the addresses and the answers that its documentation shows."""

import json
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote

import pytest

from datenstrecke.connections.tests.types.web_service import Service, serving
from datenstrecke.connections.types import hubspot

VERSION = "2026-09"
IDS = {"contacts": "0-1", "deals": "0-3"}
KINDS = {
    "email": "string",
    "amount": "number",
    "newsletter": "bool",
    "birthday": "date",
    "createdate": "datetime",
    "stage": "enumeration",
}


@dataclass
class Account:
    service: Service
    token: str = "pat-eu1-hush"
    kinds: dict[str, str] = field(default_factory=lambda: dict(KINDS))
    """The properties of every object, with their types."""
    records: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    """The properties of the records by the ID of their object. A record is called by its place, from 1."""
    custom: list[str] | None = None
    """The objects of the account itself. None says that it cannot have any."""
    deleted: set[str] = field(default_factory=set)
    """Records that disappear between two answers."""
    refusal: Any = None

    def asked(self, method: str) -> int:
        return sum(verb == method for verb, _, _, _ in self.service.asked)

    def answer(self, path: str, params: dict[str, Any], headers: dict[str, str]) -> Any:
        granted = headers.get("authorization", "")
        if granted != f"Bearer {self.token}":
            return self.error(401, f"Authentication credentials not found: {granted}", "INVALID_AUTHENTICATION")
        if self.refusal:
            return self.refusal
        match unquote(path).removeprefix("/v1/").split("/"):
            case ["crm-object-schemas", "2026-09", "schemas"]:
                if self.custom is None:
                    return self.error(403, "This app hasn't been granted all required scopes", "MISSING_SCOPES")
                return {"results": [{"name": name, "fullyQualifiedName": f"p1234_{name}"} for name in self.custom]}
            case ["crm", "properties", "2026-09", name]:
                if name not in self.records:
                    return self.error(400, f"Unable to infer object type from: {name}", "VALIDATION_ERROR")
                return {"results": [{"name": item, "type": kind, "label": ""} for item, kind in self.kinds.items()]}
            case ["crm", "objects", "2026-09", name]:
                return self.page(name, params)
            case ["crm", "objects", "2026-09", name, "batch", "read"]:
                return self.batch(name)
        raise AssertionError(path)

    def error(self, status: int, message: str, category: str) -> Any:
        return status, {"status": "error", "message": message, "category": category}, {}

    def record(self, name: str, key: str, properties: list[str]) -> dict[str, Any]:
        """HubSpot always adds a few properties that nobody has asked for."""
        known = self.records[name][int(key) - 1]
        return {
            "id": key,
            "properties": {**{item: known.get(item) for item in properties}, "hs_object_id": key},
            "archived": False,
        }

    def page(self, name: str, params: dict[str, Any]) -> Any:
        first, limit = int(params.get("after", 1)), int(params["limit"])
        assert limit <= 100
        keys = [str(index) for index in range(first, len(self.records[name]) + 1)]
        results = [self.record(name, key, params["properties"].split(",")) for key in keys[:limit]]
        more = {"paging": {"next": {"after": keys[limit], "link": "…"}}} if len(keys) > limit else {}
        return {"results": results, **more}

    def batch(self, name: str) -> Any:
        asked = json.loads(self.service.bodies[-1])
        assert len(asked["inputs"]) <= 100
        keys = [item["id"] for item in asked["inputs"] if item["id"] not in self.deleted]
        # In another order, because nothing says that it is the one that was asked for.
        results = [self.record(name, key, asked["properties"]) for key in reversed(keys)]
        return (207 if self.deleted else 200), {"status": "COMPLETE", "results": results}, {}


@contextmanager
def opened(patch: pytest.MonkeyPatch) -> Generator[Account]:
    with serving() as service:
        found = Account(service)
        service.answer = found.answer
        patch.setattr(hubspot, "SERVICE", service.url)
        yield found
