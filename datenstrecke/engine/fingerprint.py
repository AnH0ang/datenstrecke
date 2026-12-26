import hashlib
import json
from datetime import datetime
from typing import Any

from datenstrecke.engine.expressions import Context, variables_in
from datenstrecke.engine.nodes.python import Python
from datenstrecke.engine.nodes.source import Source
from datenstrecke.engine.project import Project
from datenstrecke.engine.steps import code_hash
from datenstrecke.engine.store import Parts

# Raise it when the engine starts to compute different data from the same definition.
FORMAT = 1


def digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, default=str)
    return hashlib.blake2b(text.encode(), digest_size=6).hexdigest()


def parts_of(project: Project, name: str, context: Context, inputs: dict[str, str], now: datetime) -> Parts:
    """Everything that decides the output of a node, kept apart so that a change can be named."""
    node = project.nodes[name]
    definition = node.definition()
    coded = isinstance(node, Python)
    return Parts(
        definition=digest(definition),
        variables={variable: str(context.value(variable)) for variable in sorted(variables_in(definition))},
        inputs=inputs,
        source=digest(node.state(context, now)) if isinstance(node, Source) else "",
        code=code_hash(project.files, node.function) if coded else "",
        lock=project.lock_hash if coded else "",
    )


def fingerprint_of(parts: Parts) -> str:
    return digest([FORMAT, parts.model_dump()])
