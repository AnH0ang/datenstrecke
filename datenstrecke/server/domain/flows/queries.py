"""What the files of a project say about its flows."""

from datetime import UTC, datetime
from typing import Any

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.flow import MANIFEST, flow_files
from datenstrecke.engine.loading import project_load
from datenstrecke.engine.project import Project as Definition
from datenstrecke.server.db.models import branch_of
from datenstrecke.server.domain.projects.changes import node_role
from datenstrecke.server.domain.projects.definitions import definition_at
from datenstrecke.server.lib.exceptions import ApplicationError


def graph_get(slug: str, ref: str) -> dict[str, Any]:
    """Datasets and transforms as the files say, with the errors that show without looking at data."""
    definition = definition_at(slug, ref)
    declared = [name for name, entry in definition.entries.items() if entry.section == "transforms"]
    nodes = []
    for name in dict.fromkeys([*definition.datasets, *declared]):
        spec = definition.datasets.get(name) or definition.transforms.get(name)
        role, kind = node_role(definition, name)
        nodes.append(
            {
                "node": name,
                "role": role,
                "flow": definition.file_of(name),
                "type": definition.type_of(definition.step_of(name)) if role == "dataset" else kind,
                "kind": kind if role == "dataset" else "",
                "description": spec.description if spec else "",
                "group": spec.group if spec else None,
                "needs": definition.needs.get(name, []),
                "columns": getattr(spec, "columns", {}),
            }
        )
    return {"nodes": nodes, "diagnostics": [item.model_dump() for item in definition.diagnostics]}


def lineage_get(definition: Definition, node: str) -> tuple[list[str], list[str]]:
    """The datasets that a dataset comes from, and the ones that come from it."""
    upstream, downstream = definition.ancestors(node), definition.descendants(node)
    ordered = [dataset for step in definition.order for dataset in definition.outputs(step)]
    return [name for name in ordered if name in upstream], [name for name in ordered if name in downstream]


def overrides_check(overrides: dict[str, str]) -> dict[str, str]:
    """Unsaved text may replace flows and the manifest, never a file of code."""
    allowed = {path for path in overrides if path == MANIFEST or path in flow_files(overrides)}
    if set(overrides) - allowed:
        raise ApplicationError("Only flows and the manifest can be tried before they are saved", code="invalid_path")
    return overrides


def code_get(slug: str, environment: str, node: str, overrides: dict[str, str]) -> str:
    """A transform as Polars code."""
    definition = definition_at(slug, branch_of(environment))
    if overrides_check(overrides):
        definition = project_load({**definition.files, **overrides})
    if node not in definition.transforms:
        raise ApplicationError(f"{node} has errors. Fix them to see its code", code="unknown_node")
    params = definition.manifest.values(environment, {}) if definition.manifest else {}
    context = Context(run_date=datetime.now(UTC).date(), environment=environment, params=params)
    try:
        return definition.transforms[node].export(node, context)
    except DefinitionError as error:
        raise ApplicationError(str(error), code="no_code") from error
