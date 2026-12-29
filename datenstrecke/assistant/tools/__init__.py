"""What the assistant can do, one module per subject.

Only `schema_get` runs on the server. The Studio runs the others in `widgets/assistant`, because the flow that somebody
edits is in their browser until they save it. So a tool can do what that person can do, and nothing else.

Left out on purpose, as in the MCP server: approvals, members, tokens and secrets. Building, saving and publishing are
for the person as well. The button "Try it on this branch" is no tool either: it saves and builds once, for one click.
A tool that proposes something waits until the person has read it, and does only what they took.
"""

from datenstrecke.assistant.tools import checks, datasets, descriptions, flow_tests, nodes, queries, runs
from datenstrecke.assistant.tools.base import BaseTool

TOOLS: list[type[BaseTool]] = [
    nodes.FlowGet,
    nodes.NodesSet,
    nodes.NodesDelete,
    nodes.NodeRename,
    datasets.DatasetGet,
    datasets.PreviewCreate,
    queries.QueryRun,
    datasets.ConnectionList,
    datasets.ConnectionBrowse,
    runs.RunList,
    runs.RunGet,
    runs.LogGet,
    runs.PlanCreate,
    runs.CheckList,
    descriptions.DescriptionsMissing,
    descriptions.DescriptionsPropose,
    checks.ChecksSuggested,
    checks.ChecksPropose,
    flow_tests.FlowTestsGet,
    flow_tests.FlowTestsPropose,
]
