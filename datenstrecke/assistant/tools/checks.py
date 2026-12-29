from typing import Any, ClassVar

from pydantic import BaseModel, Field

from datenstrecke.assistant.tools.base import BaseTool


class ChecksSuggested(BaseTool):
    """Checks that the rows of a dataset pass today, each with a number and what speaks for it.

    They come from the statistics of its last build. Checks that the dataset has already are left out.
    """

    dataset: str


class CheckDraft(BaseModel):
    suggestion: int = Field(description="Its number in checks_suggested")
    reason: str = Field(min_length=1, description="What is wrong with the data if it fails, in one short sentence")
    check: dict[str, Any] = Field(
        default={},
        description="Only for another bound, tolerance or severity: the whole check as it stands in a flow, about the "
        "same columns. Empty takes the suggestion as it is",
    )


class ChecksPropose(BaseTool):
    """Propose checks for a dataset, out of those that checks_suggested has listed. All go into one call.

    The person reads each one and takes it or leaves it out, and only then it is in the flow. The answer says what they
    took. Don't propose again what they left out.
    """

    changes: ClassVar[bool] = True

    dataset: str
    checks: list[CheckDraft] = Field(min_length=1)
