from typing import Any


def picked(item: dict[str, Any], *fields: str) -> dict[str, Any]:
    """Some fields of an answer, without the empty ones. All that a tool returns is text that an agent has to read."""
    return {field: item[field] for field in fields if item.get(field) not in (None, "", [], {})}
