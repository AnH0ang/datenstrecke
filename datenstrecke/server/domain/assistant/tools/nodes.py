from typing import ClassVar

from pydantic import Field

from datenstrecke.server.domain.assistant.tools.base import BaseTool


class FlowGet(BaseTool):
    """All flows of the project as they are on the screen, with edits that nobody has saved yet.

    Gives the names of all datasets and transforms, how they connect, the problems, and the YAML of one flow. Read a
    flow before you change it.
    """

    flow: str = Field(default="", description="Such as flows/features.yaml. Empty is the flow that is open")


class NodesSet(BaseTool):
    """Add datasets and transforms to a flow, or replace them. All others stay as they are.

    `yaml` is a part of a flow file: `datasets`, `transforms` or both, with whole definitions. To change a node, give
    its whole new definition. A dataset that a transform writes needs an entry only if it has settings, such as checks.
    The edit is on the canvas at once, and the person can undo it. The answer has the problems that are left and the
    columns of what was set. If there is an error, repair it with another call. Python code in `code` waits until the
    person has read it and allowed it.
    """

    changes: ClassVar[bool] = True

    yaml: str = Field(description="datasets: and transforms: with the nodes to set")
    flow: str = Field(default="", description="The file for new nodes. Empty is the flow that is open")


class NodesDelete(BaseTool):
    """Delete datasets and transforms. A transform takes along what it writes, and a dataset the transform before it."""

    changes: ClassVar[bool] = True

    names: list[str] = Field(min_length=1)


class NodeRename(BaseTool):
    """Rename a dataset or a transform, in every place that names it."""

    changes: ClassVar[bool] = True

    name: str
    to: str = Field(description="Lower-case letters, digits and _, starting with a letter")
