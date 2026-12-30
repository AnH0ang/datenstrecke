from typing import Any

from datenstrecke.core.exceptions import DefinitionError


class MissingConnection:
    """Stands in for a connection of a type that nothing here provides, so that only what uses it fails."""

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def close(self) -> None:
        return

    def __getattr__(self, name: str) -> Any:
        raise DefinitionError(self.reason, field="connection")
