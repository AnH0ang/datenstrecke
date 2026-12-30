"""The tools, one module per subject. Each has the name of the operation of the API that it calls.

A tool is a function: its docstring and its arguments are all that an agent knows about it.

Left out on purpose: deciding approvals and approving branches, which wait for a person, and everything about members,
tokens, secrets and the deletion of projects. There is no tool for charts either, because query_run gives the same
numbers.
"""

from collections.abc import Callable
from typing import Any

from datenstrecke.mcp.tools import branches, comparisons, datasets, explorations, files, flows, models, projects, runs

type Tool = Callable[..., Any]

READ: list[Tool] = [
    projects.project_get,
    files.file_list,
    files.file_get,
    flows.schema_get,
    flows.graph_get,
    flows.plan_create,
    flows.test_run,
    branches.change_get,
    datasets.dataset_list,
    datasets.dataset_get,
    datasets.connection_list,
    datasets.connection_browse,
    explorations.row_list,
    explorations.query_run,
    explorations.profile_get,
    explorations.relation_list,
    comparisons.data_change_list,
    comparisons.comparison_create,
    models.model_get,
    models.model_training_get,
    models.model_code_get,
    runs.run_list,
    runs.run_get,
    runs.log_get,
]
"""They change nothing. Many clients call them without asking."""

WRITE: list[Tool] = [
    files.commit_create,
    branches.branch_create,
    branches.branch_update,
    branches.merge_request_set,
    models.model_notebook_create,
    # These three change nothing either, but they also run Python code that is only tried out and in no commit yet.
    flows.check_run,
    flows.preview_create,
    flows.profile_run,
]
"""What they do stays on a branch, and git can undo it."""

DESTRUCTIVE: list[Tool] = [
    runs.run_create,
    runs.run_cancel,
    branches.branch_publish,
    models.model_pointer_move,
]
"""They can change production, or what lies in a connection."""
