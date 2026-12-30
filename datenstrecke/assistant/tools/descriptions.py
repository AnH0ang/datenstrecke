from typing import ClassVar

from pydantic import BaseModel, Field

from datenstrecke.assistant.tools.base import BaseTool


class DescriptionsMissing(BaseTool):
    """The datasets, transforms and columns without a description, with what is known about each.

    A long list comes in parts: call it again after descriptions_propose, until nothing is left.
    """

    nodes: list[str] = Field(default=[], description="Only these. Empty is the flow that is open")


class Description(BaseModel):
    node: str = Field(description="A dataset or a transform")
    description: str = Field(default="", description="Empty if it has one, or if you can't tell")
    columns: dict[str, str] = Field(default={}, description="Of a dataset: column to description")


class DescriptionsPropose(BaseTool):
    """Propose descriptions for what descriptions_missing has listed. All of one part go into one call.

    The person reads each one, changes it or leaves it out, and only then it is in the flow. The answer says what they
    took. Don't propose again what they left out.
    """

    changes: ClassVar[bool] = True

    descriptions: list[Description] = Field(min_length=1)
