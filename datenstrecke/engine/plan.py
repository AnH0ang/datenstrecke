"""A build is planned as data first. The plan depends only on definitions, parameters, sources and snapshots."""

from datetime import UTC, date, datetime
from typing import Any, Literal

from pydantic import BaseModel

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.fingerprint import fingerprint_of, parts_of
from datenstrecke.engine.project import Project
from datenstrecke.engine.store import Parts, Store
from datenstrecke.engine.verify import checks_pending

type Action = Literal["build", "reuse", "inline", "keep"]


class Step(BaseModel):
    """One unit of work: a transform with the data nodes it writes, or a data node that is read from its connection."""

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
        """Data node to the fingerprint that this plan gives it."""
        return {output: step.fingerprint for step in self.steps for output in step.outputs}

    def step(self, node: str) -> Step:
        return next(step for step in self.steps if step.node == node)


def reason_build(project: Project, parts: Parts, before: Parts | None, steps: dict[str, Step]) -> str:
    if before is None:
        return "never built"
    own = []
    if parts.definition != before.definition:
        own.append("definition changed")
    for variable, value in parts.variables.items():
        if before.variables.get(variable, value) != value:
            own.append(f"{variable.removeprefix('params.')} changed to {value}")
    if parts.source != before.source:
        own.append("source changed")
    if parts.code != before.code:
        own.append("code changed")
    if parts.lock != before.lock:
        own.append("dependencies changed")
    changed = [need for need, value in parts.inputs.items() if before.inputs.get(need) != value]
    # A data node without a snapshot has none to rebuild, so the reason is that it changed.
    rebuilt = [need for need in changed if steps[project.step_of(need)].action != "inline"]
    read = [need for need in changed if steps[project.step_of(need)].action == "inline"]
    if rebuilt:
        own.append(f"upstream rebuilt: {', '.join(rebuilt)}")
    if read:
        own.append(f"upstream changed: {', '.join(read)}")
    return "; ".join(own) or "snapshot missing"


def targets_resolve(project: Project, targets: list[str]) -> list[str]:
    """The steps behind data nodes, transforms and flow files, as `flows/model.yaml` or `model`. Empty is everything."""
    if not targets:
        return [name for name in project.order if not project.explicit(name)]
    found: list[str] = []
    for target in targets:
        file = target if target.endswith(".yaml") else f"flows/{target}.yaml"
        if target in project.data:
            found.append(project.step_of(target))
        elif target in project.transforms:
            found.append(target)
        elif file in project.documents:
            found += [name for name in project.order if project.file_of(name) == file]
        else:
            raise DefinitionError(f"No data node, transform or flow {target}", code="unknown_node")
    return list(dict.fromkeys(found))


def plan_create(
    *,
    project: Project,
    context: Context,
    store: Store,
    current: dict[str, str],
    targets: list[str],
    force: bool = False,
    now: datetime | None = None,
) -> Plan:
    now = now or datetime.now(UTC)
    wanted = targets_resolve(project, targets)
    asked = set(wanted)

    def kept(name: str) -> list[str]:
        """The data nodes of a step that keep a snapshot."""
        return [output for output in project.outputs(name) if project.stored(output)]

    needed: set[str] = set()
    held: set[str] = set()
    pending = list(wanted)
    while pending:
        name = pending.pop()
        if name in needed:
            continue
        needed.add(name)
        outputs = kept(name)
        there = all(output in current and store.manifest_get(output, current[output]) for output in outputs)
        if project.explicit(name) and name not in asked and outputs and there:
            held.add(name)
        else:
            pending += project.edges[name]

    steps: dict[str, Step] = {}

    def needs(name: str) -> list[str]:
        """The nearest steps upstream that are steps of their own."""
        found: list[str] = []
        for upstream in project.edges[name]:
            found += needs(upstream) if steps[upstream].action == "inline" else [upstream]
        return list(dict.fromkeys(found))

    for name in project.order:
        if name not in needed:
            continue
        transform, outputs = project.transforms.get(name), kept(name)
        values: dict[str, Any] = {
            "node": name,
            "type": project.type_of(name),
            "outputs": project.outputs(name),
            "stored": outputs,
            "pool": transform.pool if transform else "default",
            "timeout": transform.timeout if transform else None,
            "retries": transform.retries if transform else 2,
        }
        if name in held:
            steps[name] = Step(
                **values,
                action="keep",
                reason="rebuilt only on request",
                fingerprint=current[outputs[0]],
                needs=[],
                settled=True,
            )
            continue
        read = transform.inputs.values() if transform else []
        inputs = {data: steps[project.step_of(data)].fingerprint for data in dict.fromkeys(read)}
        parts = parts_of(project, name, context, inputs, now)
        fingerprint = fingerprint_of(parts)
        values |= {"fingerprint": fingerprint, "parts": parts, "needs": needs(name)}
        if not outputs:
            reason = "read in place" if transform is None else "keeps no snapshot"
            steps[name] = Step(**values, action="inline", reason=reason, settled=True)
            continue
        manifests = [store.manifest_get(output, fingerprint) for output in outputs]
        if all(manifests) and not (force and name in asked):
            here = all(current.get(output) == fingerprint for output in outputs)
            waiting = sum(
                checks_pending(project, manifest, context, store, current) for manifest in manifests if manifest
            )
            reason = "current" if here else "already built with this definition"
            if waiting:
                reason = f"{'1 check' if waiting == 1 else f'{waiting} checks'} to run"
            steps[name] = Step(**values, action="reuse", reason=reason, settled=here and not waiting)
            continue
        before = store.manifest_get(outputs[0], current[outputs[0]]) if outputs[0] in current else None
        reason = "forced" if all(manifests) else reason_build(project, parts, before.parts if before else None, steps)
        steps[name] = Step(**values, action="build", reason=reason)
    return Plan(
        environment=context.environment,
        run_date=context.run_date,
        params=context.params,
        targets=wanted,
        force=force,
        steps=list(steps.values()),
    )
