import re
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel

if TYPE_CHECKING:
    from pydantic_ai import ToolDefinition


class BaseTool(BaseModel):
    """A tool that the Studio runs. Its docstring and its fields are all that a model knows about it."""

    changes: ClassVar[bool] = False
    """It edits the flow, so it is not offered while the person only asks."""
    shows_rows: ClassVar[bool] = False
    """Its answer holds rows, so it is only offered to a model that may see them."""

    @classmethod
    def label(cls) -> str:
        """`nodes_set` for `NodesSet`."""
        return re.sub(r"(?<!^)(?=[A-Z])", "_", cls.__name__).lower()

    @classmethod
    def definition(cls) -> "ToolDefinition":
        from pydantic_ai import ToolDefinition

        schema: dict[str, Any] = cls.model_json_schema()
        return ToolDefinition(name=cls.label(), description=schema.pop("description"), parameters_json_schema=schema)
