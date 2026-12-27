"""A build is planned as data first. The plan depends only on definitions, parameters, sources and snapshots."""

import json
from datetime import UTC, date, datetime
from typing import Any, Literal

from pydantic import BaseModel

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import variables_in
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.project import Project
from datenstrecke.engine.store import Parts
from datenstrecke.engine.verify import checks_open
from datenstrecke.engine.workspace import Workspace

type Action = Literal["build", "reuse", "inline", "keep"]


class Step(BaseModel):
    """One unit of work: a transform with the datasets it writes, or a dataset that is read from its connection."""

    node: str
    type: str
    outputs: list[str]
    stored: list[str] = []
    """The outputs that keep a snapshot."""
    action: Action
    reason: str
    fingerprint: str
    needs: list[str]
    pool: str = "default"
    timeout: str | None = None
    retries: int = 2
    parts: Parts = Parts()
    settled: bool = False
    """Nothing is left to do: the pointers are there and every check has passed."""


class Plan(BaseModel):
    environment: str
    run_date: date
    params: dict[str, Any]
    targets: list[str]
    """The steps that were asked for."""
    force: bool = False
    steps: list[Step]

    @property
    def work(self) -> list[Step]:
        return [step for step in self.steps if not step.settled]

    def fingerprints(self) -> dict[str, str]:
        """Dataset to the fingerprint that this plan gives it."""
        return {output: step.fingerprint for step in self.steps for output in step.outputs}

    def step(self, node: str) -> Step:
        return next(step for step in self.steps if step.node == node)

    def forced(self, node: str) -> bool:
        return self.force and node in self.targets


def targets_resolve(project: Project, targets: list[str]) -> list[str]:
    """The steps behind datasets, transforms and flow files, as `flows/model.yaml` or `model`. Empty is everything."""
    if not targets:
        return [name for name in project.order if not project.explicit(name)]
    found: list[str] = []
    for target in targets:
        file = target if target.endswith(".yaml") else f"flows/{target}.yaml"
        if target in project.needs:
            found.append(project.step_of(target))
        elif file in project.documents:
            found += [name for name in project.order if project.file_of(name) == file]
        else:
            raise DefinitionError(f"No dataset, transform or flow {target}", code="unknown_node")
    return list(dict.fromkeys(found))


def plan_create(workspace: Workspace, targets: list[str], *, force: bool = False, now: datetime | None = None) -> Plan:
    project, now = workspace.project, now or datetime.now(UTC)
    asked = targets_resolve(project, targets)
    held = {name for name in project.order if name not in asked and is_held(workspace, name)}
    # What is needed stops at the steps that are held: nothing above them has to be current.
    needed, pending = set(), list(asked)
    while pending:
        name = pending.pop()
        if name not in needed:
            needed.add(name)
            pending += [] if name in held else project.edges[name]
    steps: dict[str, Step] = {}
    for name in project.order:
        if name in held & needed:
            steps[name] = step_keep(workspace, name)
        elif name in needed:
            steps[name] = step_plan(workspace, name, steps, forced=force and name in asked, now=now)
    return Plan(
        environment=workspace.context.environment,
        run_date=workspace.context.run_date,
        params=workspace.context.params,
        targets=asked,
        force=force,
        steps=list(steps.values()),
    )


def stored_outputs(project: Project, name: str) -> list[str]:
    return [output for output in project.outputs(name) if project.stored(output)]


def is_held(workspace: Workspace, name: str) -> bool:
    """Whether a step runs only on request and has the snapshots that its readers need until then."""
    stored = stored_outputs(workspace.project, name)
    return workspace.project.explicit(name) and bool(stored) and all(map(workspace.snapshot, stored))


def step_new(project: Project, name: str, **values: Any) -> Step:
    transform = project.transforms.get(name)
    settings = transform.model_dump(include={"pool", "timeout", "retries"}) if transform else {}
    return Step(
        node=name,
        type=project.type_of(name),
        outputs=project.outputs(name),
        stored=stored_outputs(project, name),
        **settings,
        **values,
    )


def step_keep(workspace: Workspace, name: str) -> Step:
    fingerprint = workspace.current[stored_outputs(workspace.project, name)[0]]
    values = {"action": "keep", "reason": "rebuilt only on request", "needs": [], "settled": True}
    return step_new(workspace.project, name, fingerprint=fingerprint, **values)


def step_plan(workspace: Workspace, name: str, steps: dict[str, Step], *, forced: bool, now: datetime) -> Step:
    """What has to happen to a step, after `steps`, which are the ones it reads from."""
    project, store, current = workspace.project, workspace.store, workspace.current
    parts = parts_of(workspace, name, steps, now)
    # Raise the number when the engine starts to compute different data from the same definition.
    fingerprint = digest(json.dumps([2, parts.model_dump()], sort_keys=True), size=6)
    stored = stored_outputs(project, name)
    manifests = [store.manifest_get(output, fingerprint) for output in stored]
    settled = False
    action: Action
    if not stored:
        action, settled = "inline", True
        reason = "keeps no snapshot" if name in project.transforms else "read in place"
    elif forced or not all(manifests):
        action = "build"
        reason = "forced" if all(manifests) else reason_build(workspace, stored[0], parts, steps)
    else:
        action = "reuse"
        here = all(current.get(output) == fingerprint for output in stored)
        waiting = sum(checks_open(workspace, manifest) for manifest in manifests if manifest)
        settled = here and not waiting
        reason = "current" if here else "already built with this definition"
        if waiting:
            reason = f"{waiting} {'check' if waiting == 1 else 'checks'} to run"
    # The nearest steps upstream that are steps of their own. One that is inlined runs inside its readers.
    needs: dict[str, None] = {}
    for upstream in project.edges[name]:
        needs |= dict.fromkeys(steps[upstream].needs if steps[upstream].action == "inline" else [upstream])
    return step_new(
        project,
        name,
        action=action,
        reason=reason,
        settled=settled,
        fingerprint=fingerprint,
        parts=parts,
        needs=list(needs),
    )


def parts_of(workspace: Workspace, name: str, steps: dict[str, Step], now: datetime) -> Parts:
    """Everything that decides the outputs of a step, kept apart so that a change can be named."""
    project, context = workspace.project, workspace.context
    transform = project.transforms.get(name)
    if transform is None:
        dataset = project.datasets[name]
        definition = dataset.place
        parts = Parts(source=short(dataset.state(context, now)))
    else:
        # A place outside the store is written once per snapshot, so a new place needs a new snapshot.
        written = {output: project.datasets[output] for output in transform.outputs.values()}
        places = {output: dataset.place for output, dataset in written.items() if dataset.external}
        definition = {**transform.definition(), "places": places}
        inputs = {dataset: steps[project.step_of(dataset)].fingerprint for dataset in transform.inputs.values()}
        code = transform.code(project.files)
        parts = Parts(inputs=inputs, code=code, lock=project.lock_hash if code else "")
    variables = {variable: str(context.value(variable)) for variable in sorted(variables_in(definition))}
    return parts.model_copy(update={"definition": short(definition), "variables": variables})


def short(value: Any) -> str:
    return digest(json.dumps(value, sort_keys=True, default=str), size=6)


def reason_build(workspace: Workspace, output: str, parts: Parts, steps: dict[str, Step]) -> str:
    """What is different from the current snapshot, in the words of the person who changed it."""
    manifest = workspace.snapshot(output)
    if manifest is None:
        return "never built"
    before = manifest.parts
    names = {
        "definition": "definition changed",
        "source": "source changed",
        "code": "code changed",
        "lock": "dependencies changed",
    }
    reasons = [text for part, text in names.items() if getattr(parts, part) != getattr(before, part)]
    reasons += [
        f"{variable.removeprefix('params.')} changed to {value}"
        for variable, value in parts.variables.items()
        if before.variables.get(variable, value) != value
    ]
    changed = [need for need, fingerprint in parts.inputs.items() if before.inputs.get(need) != fingerprint]
    # A dataset without a snapshot has none to rebuild, so the reason is that it changed.
    read = [need for need in changed if steps[workspace.project.step_of(need)].action == "inline"]
    rebuilt = [need for need in changed if need not in read]
    reasons += [f"upstream rebuilt: {', '.join(rebuilt)}"] if rebuilt else []
    reasons += [f"upstream changed: {', '.join(read)}"] if read else []
    return "; ".join(reasons) or "snapshot missing"
