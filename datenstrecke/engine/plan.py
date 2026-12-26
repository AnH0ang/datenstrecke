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
    node: str
    type: str
    action: Action
    reason: str
    fingerprint: str
    needs: list[str]
    pool: str = "default"
    timeout: str | None = None
    retries: int = 2
    parts: Parts = Parts()
    settled: bool = False
    """Nothing is left to do: the pointer is there and every check has passed."""


class Plan(BaseModel):
    environment: str
    run_date: date
    params: dict[str, Any]
    targets: list[str]
    force: bool = False
    steps: list[Step]

    @property
    def work(self) -> list[Step]:
        return [step for step in self.steps if not step.settled]

    def fingerprints(self) -> dict[str, str]:
        return {step.node: step.fingerprint for step in self.steps}

    def step(self, node: str) -> Step:
        return next(step for step in self.steps if step.node == node)


def reason_build(name: str, parts: Parts, before: Parts | None, steps: dict[str, Step]) -> str:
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
    # An inlined input has no snapshot of its own, so the reason is what changed in it.
    rebuilt = [need for need in changed if steps[need].action != "inline"]
    inlined = [need for need in changed if steps[need].action == "inline"]
    if rebuilt:
        own.append(f"upstream rebuilt: {', '.join(rebuilt)}")
    if inlined:
        own.append(f"upstream changed: {', '.join(inlined)}")
    return "; ".join(own) or "snapshot missing"


def targets_resolve(project: Project, targets: list[str]) -> list[str]:
    """Node names, and flow files as `flows/model.yaml` or `model`. Empty means everything."""
    if not targets:
        return [name for name in project.order if not project.nodes[name].explicit]
    found: list[str] = []
    for target in targets:
        file = target if target.endswith(".yaml") else f"flows/{target}.yaml"
        if target in project.nodes:
            found.append(target)
        elif file in project.documents:
            found += [name for name in project.order if project.locations[name] == file]
        else:
            raise DefinitionError(f"No node or flow {target}", code="unknown_node")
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

    needed: set[str] = set()
    kept: set[str] = set()
    pending = list(wanted)
    while pending:
        name = pending.pop()
        if name in needed:
            continue
        needed.add(name)
        explicit = project.nodes[name].explicit and name not in asked
        if explicit and name in current and store.manifest_get(name, current[name]):
            kept.add(name)
        else:
            pending += project.edges[name]

    steps: dict[str, Step] = {}

    def needs(name: str) -> list[str]:
        """The nearest inputs that are steps of their own."""
        found: list[str] = []
        for upstream in project.edges[name]:
            found += needs(upstream) if steps[upstream].action == "inline" else [upstream]
        return list(dict.fromkeys(found))

    for name in project.order:
        if name not in needed:
            continue
        node = project.nodes[name]
        values: dict[str, Any] = {
            "node": name,
            "type": node.type,
            "pool": node.pool,
            "timeout": node.timeout,
            "retries": node.retries,
        }
        if name in kept:
            steps[name] = Step(
                **values,
                action="keep",
                reason="rebuilt only on request",
                fingerprint=current[name],
                needs=[],
                settled=True,
            )
            continue
        inputs = {upstream: steps[upstream].fingerprint for upstream in project.edges[name]}
        parts = parts_of(project, name, context, inputs, now)
        fingerprint = fingerprint_of(parts)
        values |= {"fingerprint": fingerprint, "parts": parts, "needs": needs(name)}
        if not node.stored:
            steps[name] = Step(**values, action="inline", reason="not materialized", settled=True)
            continue
        manifest = store.manifest_get(name, fingerprint)
        if manifest and not (force and name in asked):
            here = current.get(name) == fingerprint
            waiting = checks_pending(project, manifest, context, store, current)
            reason = "current" if here else "already built with this definition"
            if waiting:
                reason = f"{'1 check' if waiting == 1 else f'{waiting} checks'} to run"
            steps[name] = Step(**values, action="reuse", reason=reason, settled=here and not waiting)
            continue
        before = store.manifest_get(name, current[name]) if name in current else None
        reason = "forced" if manifest else reason_build(name, parts, before.parts if before else None, steps)
        steps[name] = Step(**values, action="build", reason=reason)
    return Plan(
        environment=context.environment,
        run_date=context.run_date,
        params=context.params,
        targets=wanted,
        force=force,
        steps=list(steps.values()),
    )
