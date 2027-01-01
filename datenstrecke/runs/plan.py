"""A build is planned as data first. The plan depends only on definitions, parameters, sources and snapshots."""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any, Literal

from pydantic import BaseModel

from datenstrecke.checks import BaseCheck
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.flows.project import Project
from datenstrecke.runs.fingerprint import fingerprint_of, parts_chosen, parts_of
from datenstrecke.runs.verify import checks_open
from datenstrecke.runs.workspace import Workspace
from datenstrecke.snapshots.manifest import Parts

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
    forced: bool = False
    """Somebody asked for it, so nothing of the last snapshot is used again."""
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
    shared: dict[str, str] = {}
    """The datasets of other projects that it reads, each with the snapshot that all steps then use."""

    @property
    def work(self) -> list[Step]:
        return [step for step in self.steps if not step.settled]

    def fingerprints(self) -> dict[str, str]:
        """Dataset to the fingerprint that this plan gives it. One that stays without a snapshot has none."""
        return {output: step.fingerprint for step in self.steps for output in step.outputs if step.fingerprint}

    def step(self, node: str) -> Step:
        return next(step for step in self.steps if step.node == node)


def targets_resolve(project: Project, targets: list[str]) -> list[str]:
    """The steps behind datasets, transforms and flow files, as `flows/model.yaml` or `model`. Empty is everything.

    With a plus at its end, as in `orders+`, a target also stands for everything that comes from it.
    """
    if not targets:
        return [name for name in project.order if not project.explicit(name)]
    found: list[str] = []
    for target in targets:
        name = target.removesuffix("+")
        file = name if name.endswith(".yaml") else f"flows/{name}.yaml"
        if name in project.needs:
            nodes = [name]
        elif file in project.documents:
            nodes = [step for step in project.order if project.file_of(step) == file]
        else:
            raise DefinitionError(f"No dataset, transform or flow {name}", code="unknown_node")
        found += map(project.step_of, nodes)
        if target.endswith("+"):
            after = {project.step_of(node) for start in nodes for node in project.descendants(start)}
            # What runs only on request is not asked for by asking for what it reads.
            found += [step for step in project.order if step in after and not project.explicit(step)]
    return list(dict.fromkeys(found))


def plan_create(workspace: Workspace, targets: list[str], *, force: bool = False, now: datetime | None = None) -> Plan:
    project, now = workspace.project, now or datetime.now(UTC)
    asked = targets_resolve(project, targets)
    held = steps_held(workspace, asked)
    # What is needed stops at the steps that are held: nothing above them has to be current.
    needed, pending = set(), list(asked)
    while pending:
        name = pending.pop()
        if name not in needed:
            needed.add(name)
            # What the checks compare with has to be current too, although no transform reads it.
            pending += [] if name in held else [*project.edges[name], *project.awaited.get(name, [])]
    steps: dict[str, Step] = {}
    for name in project.order:
        if name in held and name in needed:
            steps[name] = step_keep(workspace, name, held[name])
        elif name in needed:
            steps[name] = step_plan(workspace, name, steps, forced=force and name in asked, now=now)
    return Plan(
        environment=workspace.context.environment,
        run_date=workspace.context.run_date,
        params=workspace.context.params,
        targets=asked,
        force=force,
        steps=list(steps.values()),
        shared=shared_read(workspace, [*steps]),
    )


def shared_read(workspace: Workspace, steps: list[str]) -> dict[str, str]:
    read = [workspace.project.datasets[name] for name in steps if name not in workspace.project.transforms]
    return {spec.dataset: spec.connected(workspace.context).state(spec) for spec in read if spec.dataset}


def stored_outputs(project: Project, name: str) -> list[str]:
    return [output for output in project.outputs(name) if project.stored(output)]


def steps_held(workspace: Workspace, asked: list[str]) -> dict[str, str]:
    """The steps that do not run, whatever is stale, each with the reason. Their readers get the current snapshots."""
    project, held = workspace.project, {}
    # Steps that leave nothing to read, each with the disabled step that is to blame.
    missing: dict[str, str] = {}
    for name in project.order:
        blamed = next((missing[need] for need in project.edges[name] if need in missing), "")
        stored = stored_outputs(project, name)
        readable = bool(stored) and all(map(workspace.snapshot, stored))
        if not project.enabled(name):
            held[name], blamed = "disabled", name
        elif blamed:
            held[name] = f"needs {blamed}, which is disabled and was never built"
        elif project.explicit(name) and name not in asked and readable:
            held[name] = "rebuilt only on request"
        if blamed and not readable:
            missing[name] = blamed
    return held


def step_new(project: Project, name: str, **values: Any) -> Step:
    transform = project.transforms.get(name)
    settings: dict[str, Any] = {}
    if transform:
        settings = transform.model_dump(include={"pool", "timeout", "retries"})
    elif (request := project.datasets[name].request) and not request.repeatable:
        # A worker that dies may have sent it already.
        settings = {"retries": 0}
    return Step(
        node=name,
        type=project.type_of(name),
        outputs=project.outputs(name),
        stored=stored_outputs(project, name),
        **settings,
        **values,
    )


def step_keep(workspace: Workspace, name: str, reason: str) -> Step:
    current = [workspace.current.get(output, "") for output in stored_outputs(workspace.project, name)]
    fingerprint = next(iter(current), "")
    return step_new(
        workspace.project, name, fingerprint=fingerprint, action="keep", reason=reason, needs=[], settled=True
    )


def step_plan(workspace: Workspace, name: str, steps: dict[str, Step], *, forced: bool, now: datetime) -> Step:
    """What has to happen to a step, after `steps`, which are the ones it reads from."""
    project, store, current = workspace.project, workspace.store, workspace.current
    above = {dataset: steps[project.step_of(dataset)].fingerprint for dataset in project.needs[name]}
    stored = stored_outputs(project, name)
    parts = parts_chosen(workspace, stored, parts_of(workspace, name, above, now))
    fingerprint = fingerprint_of(parts)
    awaited = [steps[step] for step in project.awaited.get(name, []) if step in steps]
    manifests = [store.manifest_get(output, fingerprint) for output in stored]
    settled = False
    action: Action
    if not stored:
        action, settled = "inline", True
        reason = "keeps no snapshot" if name in project.transforms else "read in place"
    elif forced or not all(manifests):
        action = "build"
        reason = "forced" if all(manifests) else reason_build(workspace, stored[0], parts, steps)
        if any(manifests):
            # What is there stays as it is, so the new rows get a fingerprint of their own.
            parts = parts.model_copy(update={"rebuilt": now.isoformat()})
            fingerprint = fingerprint_of(parts)
    else:
        action = "reuse"
        here = all(current.get(output) == fingerprint for output in stored)
        # A check that waits for another step compares with what that step is about to give.
        coming = {output: step.fingerprint for step in awaited for output in step.stored}
        ahead = replace(workspace, current={**current, **coming})
        left = [check for manifest in manifests if manifest for check in checks_open(ahead, manifest)]
        settled = here and not left
        reason = reason_open(workspace, left) or ("current" if here else "already built with this definition")
    # The nearest steps upstream that are steps of their own. One that is inlined runs inside its readers.
    needs: dict[str, None] = {}
    for upstream in project.edges[name]:
        needs |= dict.fromkeys(steps[upstream].needs if steps[upstream].action == "inline" else [upstream])
    needs |= {step.node: None for step in awaited if not step.settled}
    return step_new(
        project,
        name,
        action=action,
        reason=reason,
        forced=forced,
        settled=settled,
        fingerprint=fingerprint,
        parts=parts,
        needs=list(needs),
    )


def reason_open(workspace: Workspace, checks: list[BaseCheck]) -> str:
    """What a snapshot that is there still needs before it is the current one."""
    asked = [check for check in checks if check.asks(workspace.context)]
    count = len(checks) - len(asked)
    reasons = [f"{count} {'check' if count == 1 else 'checks'} to run"] if count else []
    return "; ".join([*reasons, *(["waits for an approval"] if asked else [])])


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
