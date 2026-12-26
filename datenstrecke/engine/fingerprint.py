import hashlib
import json
from datetime import datetime
from typing import Any

from datenstrecke.engine.expressions import Context, variables_in
from datenstrecke.engine.project import Project
from datenstrecke.engine.steps import code_hash
from datenstrecke.engine.store import Parts
from datenstrecke.engine.transforms.python import Python

# Raise it when the engine starts to compute different data from the same definition.
FORMAT = 2


def digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, default=str)
    return hashlib.blake2b(text.encode(), digest_size=6).hexdigest()


def parts_of(project: Project, step: str, context: Context, inputs: dict[str, str], now: datetime) -> Parts:
    """Everything that decides the outputs of a step, kept apart so that a change can be named."""
    transform = project.transforms.get(step)
    if transform is None:
        spec = project.data[step]
        definition = spec.place()
        return Parts(
            definition=digest(definition),
            variables={variable: str(context.value(variable)) for variable in sorted(variables_in(definition))},
            source=digest(spec.state(context, now)),
        )
    # A place outside the store is written once per snapshot, so a new place needs a new snapshot.
    places = {name: project.data[name].place() for name in transform.outputs.values() if project.data[name].external}
    definition = {**transform.definition(), "places": places}
    coded = isinstance(transform, Python)
    return Parts(
        definition=digest(definition),
        variables={variable: str(context.value(variable)) for variable in sorted(variables_in(definition))},
        inputs=inputs,
        code=code_hash(project.files, transform.function) if coded else "",
        lock=project.lock_hash if coded else "",
    )


def fingerprint_of(parts: Parts) -> str:
    return digest([FORMAT, parts.model_dump()])
