import re
from datetime import timedelta
from typing import Annotated

from pydantic import StringConstraints

UNITS = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days", "w": "weeks"}

Duration = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]*[smhdw]$")]


def duration_parse(text: str) -> timedelta:
    amount, unit = re.fullmatch(r"(\d+)([smhdw])", text).groups()  # type: ignore[union-attr]
    return timedelta(**{UNITS[unit]: int(amount)})
