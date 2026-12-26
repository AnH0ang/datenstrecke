import difflib
from collections.abc import Iterable


class DefinitionError(Exception):
    """A project definition is wrong. The message is written for the person who edits it."""

    def __init__(self, message: str, field: str = "", code: str = "invalid") -> None:
        super().__init__(message)
        self.message = message
        self.field = field
        self.code = code


def column_missing(name: str, columns: Iterable[str]) -> str:
    known = list(columns)
    close = difflib.get_close_matches(name, known, n=1)
    return f"Column {name} not found. " + (
        f"Did you mean {close[0]}?" if close else f"Valid columns: {', '.join(known)}"
    )


class StepError(Exception):
    """A node failed while it ran."""
