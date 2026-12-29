from typing import Any

from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError, DefinitionError
from datenstrecke.core.expressions import Context
from datenstrecke.flows.flow import MANIFEST, flow_files
from datenstrecke.flows.loading import project_load
from datenstrecke.flows.project import Project as Definition
from datenstrecke.projects.models import Project, branch_of
from datenstrecke.projects.selectors.changes import node_role
from datenstrecke.projects.selectors.projects import definition_get


def graph_get(*, project: Project, ref: str) -> dict[str, Any]:
    """Datasets and transforms as the files say, with the errors that show without looking at data."""
    definition = definition_get(project=project, ref=ref)
    declared = [name for name, entry in definition.entries.items() if entry.section == "transforms"]
    nodes = []
    for name in dict.fromkeys([*definition.datasets, *declared]):
        dataset = definition.datasets.get(name)
        spec = dataset or definition.transforms.get(name)
        role, kind = node_role(definition=definition, name=name)
        nodes.append(
            {
                "node": name,
                "role": role,
                "flow": definition.file_of(name),
                "type": definition.type_of(definition.step_of(name)) if role == "dataset" else kind,
                "kind": kind if role == "dataset" else "",
                "description": spec.description if spec else "",
                "owner": dataset.owner if dataset else "",
                "tags": dataset.tags if dataset else [],
                "trust": (dataset and dataset.trust) or "",
                "instead": (dataset and dataset.instead) or "",
                "group": spec.group if spec else None,
                "needs": definition.needs.get(name, []),
                "columns": dataset.columns if dataset else {},
            }
        )
    return {"nodes": nodes, "diagnostics": [item.model_dump() for item in definition.diagnostics]}


def lineage_get(*, definition: Definition, node: str) -> dict[str, list[str]]:
    """The datasets that a dataset comes from, and the ones that come from it."""
    upstream, downstream = definition.ancestors(node), definition.descendants(node)
    ordered = [dataset for step in definition.order for dataset in definition.outputs(step)]
    return {
        "upstream": [name for name in ordered if name in upstream],
        "downstream": [name for name in ordered if name in downstream],
    }


def overrides_check(overrides: dict[str, str], *, tests: bool = False) -> dict[str, str]:
    """Unsaved text may replace flows and the manifest, and flow tests where those run. Never a file of code."""
    allowed = {path for path in overrides if path == MANIFEST or path in flow_files(overrides)}
    if tests:
        allowed |= {path for path in overrides if path.startswith("tests/")}
    if set(overrides) - allowed:
        named = "Only flows, flow tests and the manifest" if tests else "Only flows and the manifest"
        raise ApplicationError(f"{named} can be tried before they are saved", code="invalid_path")
    return overrides


def code_get(*, project: Project, environment: str, node: str, overrides: dict[str, str]) -> str:
    definition = definition_get(project=project, ref=branch_of(environment))
    if overrides_check(overrides):
        definition = project_load({**definition.files, **overrides})
    if node not in definition.transforms:
        raise ApplicationError(f"{node} has errors. Fix them to see its code", code="unknown_node")
    params = definition.manifest.values(environment, {}) if definition.manifest else {}
    context = Context(run_date=timezone.localdate(), environment=environment, params=params)
    try:
        return definition.transforms[node].export(node, context)
    except DefinitionError as error:
        raise ApplicationError(str(error), code="no_code") from error
