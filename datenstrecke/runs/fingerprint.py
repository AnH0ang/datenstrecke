"""Everything that decides what a step writes, as one short hash."""

from datetime import datetime
from typing import Any

from datenstrecke.core.expressions import variables_in
from datenstrecke.core.hashing import short
from datenstrecke.flows.project import Project
from datenstrecke.runs.workspace import Workspace
from datenstrecke.snapshots.manifest import Parts


def parts_of(workspace: Workspace, name: str, inputs: dict[str, str], now: datetime) -> Parts:
    """The parts, kept so that a change can be named. `inputs` are the fingerprints of the datasets that are read."""
    project, context = workspace.project, workspace.context
    definition, code = definition_of(project, name)
    if name in project.transforms:
        parts = Parts(inputs=inputs, code=code, lock=project.lock_hash if code else "")
    else:
        parts = Parts(source=short(project.datasets[name].state(context, now)))
    variables = {variable: str(context.value(variable)) for variable in sorted(variables_in(definition))}
    return parts.model_copy(update={"definition": short(definition), "variables": variables})


def definition_of(project: Project, name: str) -> tuple[dict[str, Any], str]:
    """What the files say about a step, and the hash of the Python code that it runs."""
    transform = project.transforms.get(name)
    if transform is None:
        dataset = project.datasets[name]
        return dataset.values.model_dump(mode="json") if dataset.values else dataset.place, ""
    # A place outside the store is written once per snapshot, so a new place needs a new snapshot.
    written = {output: project.datasets[output] for output in transform.outputs.values()}
    places = {output: dataset.place for output, dataset in written.items() if dataset.external}
    return {**transform.definition(), "places": places}, transform.code_hash(project.files)


def parts_chosen(workspace: Workspace, stored: list[str], parts: Parts) -> Parts:
    """Which build of the same definition counts: the current one, or else the newest one that was good."""
    first = fingerprint_of(parts)
    if all(workspace.current.get(output) == first for output in stored):
        return parts
    for manifest in filter(None, map(workspace.snapshot, stored)):
        again = parts.model_copy(update={"rebuilt": manifest.parts.rebuilt})
        if fingerprint_of(again) == manifest.fingerprint:
            return again
    return parts.model_copy(update={"rebuilt": workspace.store.rebuilt_get(stored[0], first)})


def fingerprint_of(parts: Parts) -> str:
    # Raise the number when the engine starts to compute different data from the same definition.
    return short([2, parts.model_dump()])
