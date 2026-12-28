"""What the assistant can do, one module per subject.

Only `schema_get` runs on the server. The Studio runs the others in `widgets/assistant`, because the flow that somebody
edits is in their browser until they save it. So a tool can do what that person can do, and nothing else.

Left out on purpose, as in the MCP server: approvals, members, tokens and secrets. Building, saving and publishing are
for the person as well.
"""

from datenstrecke.server.domain.assistant.tools import datasets, nodes
from datenstrecke.server.domain.assistant.tools.base import BaseTool

TOOLS: list[type[BaseTool]] = [
    nodes.FlowGet,
    nodes.NodesSet,
    nodes.NodesDelete,
    nodes.NodeRename,
    datasets.DatasetGet,
    datasets.PreviewCreate,
    datasets.ConnectionList,
    datasets.ConnectionBrowse,
]
