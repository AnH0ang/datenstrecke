import re
from typing import Any

TERM = re.compile(r'^\s*"?(.+?)"?(?:\s+(ASC|DESC))?(?:\s+NULLS\s+(FIRST|LAST))?\s*$', re.IGNORECASE)


def order_read(terms: list[str]) -> tuple[list[str], dict[str, Any]]:
    """The columns of terms such as `spend DESC NULLS LAST`, and the options with which Polars sorts by them."""
    found = [TERM.findall(term)[0] for term in terms]
    return [column for column, _, _ in found], {
        "descending": [order.upper() == "DESC" for _, order, _ in found],
        "nulls_last": [nulls.upper() == "LAST" for _, _, nulls in found],
        "maintain_order": True,
    }
