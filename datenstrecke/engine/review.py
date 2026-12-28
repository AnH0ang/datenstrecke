from pydantic import Field

from datenstrecke.engine.family import BaseSpec


class Review(BaseSpec):
    """What takes a second person. The one on `main` counts, so no branch can switch it off for itself."""

    publish: bool = Field(
        default=False, description="A branch is published only after somebody without a commit on it has approved it"
    )
    approval: bool = Field(
        default=False, description="Whoever started a run cannot decide its approvals. Somebody else has to"
    )
