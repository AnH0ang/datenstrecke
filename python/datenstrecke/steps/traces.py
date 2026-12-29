"""What the code of a step finds in its process, and what it leaves there. Several steps share one, because the imports
of a project can take seconds. None of them may notice another."""

import os
import random
import sys
import threading
from dataclasses import dataclass

from datenstrecke.steps.loading import ENTERED, modules_forget
from datenstrecke.tracking import estimator_load

LIBRARIES = ("KMP_", "MLFLOW_")
"""How the variables start that scikit-learn and MLflow set. They have to stay, and mean nothing to a step."""


@dataclass(frozen=True)
class Traces:
    """The parts of a process that only the end of it brings back."""

    environment: dict[str, str]
    folder: str
    threads: frozenset[threading.Thread]

    @classmethod
    def now(cls) -> "Traces":
        environment = {name: value for name, value in os.environ.items() if not name.startswith(LIBRARIES)}
        return cls(environment, os.getcwd(), frozenset(threading.enumerate()))

    def is_clean(self) -> bool:
        """Whether nothing has changed since. Threads that have ended do not count."""
        found = Traces.now()
        return (found.environment, found.folder) == (self.environment, self.folder) and found.threads <= self.threads


def step_begin() -> Traces:
    """Takes back what a step before this one has done: its modules are imported again, and chance starts anew."""
    for root in ENTERED:
        modules_forget(root)
    # The class of a model may come from one of the modules.
    estimator_load.cache_clear()
    random.seed()
    if numpy := sys.modules.get("numpy"):
        numpy.random.seed()
    return Traces.now()
