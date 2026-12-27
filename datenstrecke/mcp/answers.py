import io
import json
from typing import Any

import httpx
import polars as pl

STATISTICS = (
    *("name", "type", "nulls", "distinct", "min", "max", "mean", "std", "zeros"),
    *("q05", "q25", "median", "q75", "q95", "outliers"),
)
"""What a tool says about a column. The histogram is left out, because the quantiles say the same in fewer words."""


def picked(item: dict[str, Any], *fields: str) -> dict[str, Any]:
    """Some fields of an answer, without the empty ones. All that a tool returns is text that an agent has to read."""
    return {field: item[field] for field in fields if item.get(field) not in (None, "", [], {})}


def rows_read(response: httpx.Response, *fields: str) -> dict[str, Any]:
    """Rows that came as an Arrow stream, with some fields of what the header says about them."""
    frame = pl.read_ipc_stream(io.BytesIO(response.content))
    return {
        **picked(json.loads(response.headers["X-Preview"]), *fields),
        "columns": {name: str(dtype) for name, dtype in frame.schema.items()},
        "rows": [list(row.values()) for row in json.loads(frame.write_json())],
    }
