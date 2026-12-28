import difflib
import re
from collections.abc import Iterable


class DefinitionError(Exception):
    """A project definition is wrong. The message is written for the person who edits it."""

    def __init__(self, message: str, field: str = "", code: str = "invalid") -> None:
        super().__init__(message)
        self.message = message
        self.field = field
        self.code = code


class StepError(Exception):
    """A step failed while it ran."""


def suggest(name: str, names: Iterable[str], otherwise: str = "") -> str:
    """How a message about an unknown name ends: with the closest known one, or else with `otherwise`."""
    close = difflib.get_close_matches(name, list(names), n=1)
    return f". Did you mean {close[0]}?" if close else otherwise


def column_missing(name: str, columns: Iterable[str]) -> str:
    known = list(columns)
    return f"Column {name} not found" + suggest(name, known, f". Valid columns: {', '.join(known)}")


def column_lacking(error: Exception) -> str:
    """The column that Polars did not find. Empty for any other error."""
    # A function that needs the type of a column says the second one.
    found = re.search(r'(?:unable to find column |cannot determine the type of col\()"([^"]+)"', str(error))
    return found[1] if found else ""


def message_of(error: Exception) -> str:
    """The first line of an error. Polars lists every column when one is missing, so the closest is named instead."""
    text = str(error).split("\n")[0]
    found = re.search(r'unable to find column "([^"]+)"; valid columns: \[(.*?)\]', text)
    return column_missing(found[1], re.findall(r'"([^"]+)"', found[2])) if found else text
