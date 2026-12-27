"""The transform types. A new one is one class, in a module of this package or in a plugin.

It says which ports it has, how its outputs come about, what can be told before it runs, and how it reads as code.
"""

from datenstrecke.engine.transforms import evaluate, predict, python, query, split, sql, sync, train
from datenstrecke.engine.transforms.base import (
    DATA,
    Execution,
    LazyTransform,
    Outcome,
    Port,
    Signature,
    Transform,
    Trial,
)

__all__ = [
    "DATA",
    "Execution",
    "LazyTransform",
    "Outcome",
    "Port",
    "Signature",
    "Transform",
    "Trial",
    "evaluate",
    "predict",
    "python",
    "query",
    "split",
    "sql",
    "sync",
    "train",
]
