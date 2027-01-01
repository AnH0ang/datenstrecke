"""What the texts of a column say about how its values are written."""

import re
from dataclasses import dataclass

from datenstrecke.connections.types.amounts import amount_pattern

PLAIN = re.compile(r"[+-]?\d+(\.\d+)?")
GROUPED = re.compile(r"[+-]?[1-9]\d{0,2}\.\d{3}")
CODE = re.compile(r"\d+")
DATE = re.compile(
    r"\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?)?|\d{1,2}\.\d{1,2}\.\d{4}( \d{2}:\d{2}(:\d{2})?)?"
)
"""The dates that can be read in one way only, and that Polars reads in this way."""
VAGUE = re.compile(r"\d{1,2}[./-]\d{1,2}[./-]\d{2}( .*)?|\d{1,2}[/-]\d{1,2}[/-]\d{4}( .*)?")
"""3 April or 4 March, and years with two digits, which Polars takes for the ones of the first century."""


@dataclass(frozen=True)
class Signs:
    thousands: str
    decimal: str


GERMAN = [Signs(".", ","), Signs(" ", ",")]
ENGLISH = [Signs(",", "."), Signs("'", ".")]


def signs_find(columns: list[list[str]], separator: str) -> Signs | None:
    """How the numbers of a file are written. None if they are plain ones such as 1234.5."""
    # Commas between the values leave few for the numbers.
    ordered = [*ENGLISH, *GERMAN] if separator == "," else [*GERMAN, *ENGLISH]

    def fit(signs: Signs) -> int:
        fitting = [values for values in columns if values and fits(values, signs)]
        sure = sum(1 for values in fitting if shows(values, signs))
        # Beside 980, the number 1.234 is likely a thousand, in a file that Excel has written in German.
        likely = sum(1 for values in fitting if separator == ";" and signs.thousands == "." and grouped(values))
        against = sum(1 for values in columns if decimals(values) and values not in fitting)
        return 2 * sure + likely - against

    best = max(ordered, key=fit)
    return best if fit(best) > 0 else None


def fits(values: list[str], signs: Signs) -> bool:
    pattern = re.compile(amount_pattern(signs.thousands, signs.decimal))
    return all(pattern.match(value) for value in values)


def shows(values: list[str], signs: Signs) -> bool:
    """Whether a number of a column can only be read with these signs."""
    return any(not PLAIN.fullmatch(value) for value in values) or (
        signs.decimal == "," and any("," in value for value in values)
    )


def grouped(values: list[str]) -> bool:
    """Whether some numbers look like 1.234, and the smaller ones have no point."""
    return any("." in value for value in values) and any("." not in value for value in values)


def decimals(values: list[str]) -> bool:
    """Whether these are plain numbers, and some have decimals."""
    return any("." in value for value in values) and all(PLAIN.fullmatch(value) for value in values)


def signs_unsure(columns: dict[str, list[str]], separator: str) -> list[str]:
    """The columns in which every number looks like 1.234, when nothing else in the file says what that is."""
    found = [name for name, values in columns.items() if values and all(GROUPED.fullmatch(value) for value in values)]
    others = [values for name, values in columns.items() if name not in found]
    return found if separator == ";" and not any(decimals(values) for values in others) else []


def dates_plain(columns: list[list[str]]) -> bool:
    """Whether Polars may look for dates. It does so in all columns, so none may hold one that it would misread."""
    dates = [values for values in columns if values and all(DATE.fullmatch(value) for value in values)]
    vague = [values for values in columns if values and all(VAGUE.fullmatch(value) for value in values)]
    return bool(dates) and not vague


def codes_find(columns: dict[str, list[str]]) -> list[str]:
    """The columns of digits that are no numbers, such as the postcode 01067. As a number, it loses its zero."""
    return [
        name
        for name, values in columns.items()
        if values
        and all(CODE.fullmatch(value) for value in values)
        and any(len(value) > 1 and value.startswith("0") for value in values)
    ]
