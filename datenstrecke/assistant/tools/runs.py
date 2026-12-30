from typing import ClassVar

from pydantic import Field

from datenstrecke.assistant.tools.base import BaseTool

BRANCH = "Empty is the branch that is open. The runs of main are those in production"


class RunList(BaseTool):
    """The newest builds of a branch, with how each ended."""

    branch: str = Field(default="", description=BRANCH)
    node: str = Field(default="", description="Only builds with this dataset or transform")
    failed: bool = Field(default=False, description="Only builds that failed")


class RunGet(BaseTool):
    """One build: its steps, the errors of those that failed, and the checks that did not pass."""

    run: str = Field(description="The id from run_list, or the last six characters that the Studio shows")
    branch: str = Field(default="", description=BRANCH)


class LogGet(BaseTool):
    """The end of the log of one step of a build. It can quote rows, so it is data like them."""

    shows_rows: ClassVar[bool] = True

    run: str
    node: str = Field(description="A step of the build: a transform, or a dataset that is read")
    branch: str = Field(default="", description=BRANCH)


class PlanCreate(BaseTool):
    """What the next build would run and what it would reuse, and why. It starts nothing.

    The plan is that of the saved flow, without the edits that are only on the screen.
    """

    targets: list[str] = Field(default=[], description="Datasets, transforms or flows. Empty is all that is stale")
    branch: str = Field(default="", description=BRANCH)


class CheckList(BaseTool):
    """The last result of every check of the data, those that did not pass first."""

    node: str = Field(default="", description="Only the checks of this dataset")
    branch: str = Field(default="", description=BRANCH)
