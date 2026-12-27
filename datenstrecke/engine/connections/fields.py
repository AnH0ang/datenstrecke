from typing import Annotated

from pydantic import Field

Multiline = Annotated[str, Field(json_schema_extra={"format": "multiline"})]
"""A text of several lines, such as a key. The Studio asks for it in a larger field."""
