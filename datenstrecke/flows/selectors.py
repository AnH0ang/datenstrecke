from typing import Any

from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.export import node_export
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.project import Project as Definition
from datenstrecke.engine.project import project_load
from datenstrecke.engine.steps import StepDescription, steps_describe
from datenstrecke.projects.models import Project, branch_of
from datenstrecke.projects.selectors import definition_get


def graph_get(*, project: Project, ref: str) -> dict[str, Any]:
    """Nodes and edges as the files say, with the errors that show without looking at data."""
    definition = definition_get(project=project, ref=ref)
    return {
        "nodes": [
            {
                "node": name,
                "flow": flow,
                "type": node.type if (node := definition.nodes.get(name)) else "",
                "kind": node.kind if node else "dataset",
                "description": node.description if node else "",
                "group": node.group if node else None,
                "needs": definition.edges.get(name, []),
                "columns": node.columns if node else {},
            }
            for name, flow in definition.locations.items()
        ],
        "diagnostics": [item.model_dump() for item in definition.diagnostics],
    }


def step_list(*, project: Project, ref: str) -> list[StepDescription]:
    return steps_describe(definition_get(project=project, ref=ref).files)


def lineage_get(*, definition: Definition, node: str) -> dict[str, list[str]]:
    if node not in definition.nodes:
        return {"upstream": [], "downstream": []}
    return {
        "upstream": [name for name in definition.order if name in definition.ancestors([node]) - {node}],
        "downstream": [name for name in definition.order if name in definition.descendants(node)],
    }


def code_get(*, project: Project, environment: str, node: str, overrides: dict[str, str]) -> str:
    definition = definition_get(project=project, ref=branch_of(environment))
    if overrides:
        definition = project_load({**definition.files, **overrides})
    if node not in definition.nodes:
        raise ApplicationError(f"{node} has errors. Fix them to see its code", code="unknown_node")
    params = definition.manifest.values(environment, {}) if definition.manifest else {}
    context = Context(run_date=timezone.localdate(), environment=environment, params=params)
    try:
        return node_export(node, definition.nodes[node], context)
    except DefinitionError as error:
        raise ApplicationError(str(error), code="no_code") from error
