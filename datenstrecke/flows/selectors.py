from typing import Any

from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.export import transform_export
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.project import Project as Definition
from datenstrecke.engine.project import project_load
from datenstrecke.engine.steps import StepDescription, steps_describe
from datenstrecke.projects.models import Project, branch_of
from datenstrecke.projects.selectors import definition_get


def graph_get(*, project: Project, ref: str) -> dict[str, Any]:
    """Data nodes and transforms as the files say, with the errors that show without looking at data."""
    definition = definition_get(project=project, ref=ref)
    declared = [name for name, section in definition.sections.items() if section == "transforms"]
    nodes = []
    for name in dict.fromkeys([*definition.data, *declared]):
        data, transform = definition.data.get(name), definition.transforms.get(name)
        described = data or transform
        nodes.append(
            {
                "node": name,
                "role": "data" if data else "transform",
                "flow": definition.file_of(name),
                "type": definition.type_of(definition.step_of(name)) if data else transform.type if transform else "",
                "kind": definition.kinds[name] if data else "",
                "description": described.description if described else "",
                "group": described.group if described else None,
                "needs": definition.reads.get(name, []),
                "columns": data.columns if data else {},
            }
        )
    return {"nodes": nodes, "diagnostics": [item.model_dump() for item in definition.diagnostics]}


def step_list(*, project: Project, ref: str) -> list[StepDescription]:
    return steps_describe(definition_get(project=project, ref=ref).files)


def lineage_get(*, definition: Definition, node: str) -> dict[str, list[str]]:
    """The data nodes that a node comes from, and the ones that come from it."""
    if node not in definition.reads:
        return {"upstream": [], "downstream": []}
    upstream, downstream = definition.ancestors([node]) - {node}, definition.descendants(node)
    ordered = [data for step in definition.order for data in definition.outputs(step)]
    return {
        "upstream": [name for name in ordered if name in upstream],
        "downstream": [name for name in ordered if name in downstream],
    }


def code_get(*, project: Project, environment: str, node: str, overrides: dict[str, str]) -> str:
    definition = definition_get(project=project, ref=branch_of(environment))
    if overrides:
        definition = project_load({**definition.files, **overrides})
    if node not in definition.transforms:
        raise ApplicationError(f"{node} has errors. Fix them to see its code", code="unknown_node")
    params = definition.manifest.values(environment, {}) if definition.manifest else {}
    context = Context(run_date=timezone.localdate(), environment=environment, params=params)
    try:
        return transform_export(node, definition.transforms[node], context)
    except DefinitionError as error:
        raise ApplicationError(str(error), code="no_code") from error
