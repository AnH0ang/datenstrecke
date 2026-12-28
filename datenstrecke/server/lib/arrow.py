import json
from typing import Any

from litestar import Response

ARROW = "application/vnd.apache.arrow.stream"


def rows_answer(known: dict[str, Any], rows: bytes) -> Response[bytes]:
    """Rows as an Arrow stream, with what is known about them in a header."""
    # `json` writes everything but ASCII as an escape, and a header can hold nothing else.
    return Response(rows, media_type=ARROW, headers={"X-Preview": json.dumps(known)})
