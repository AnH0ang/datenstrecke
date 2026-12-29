"""Does things for the engine, inside the environment of a project.

This is where the code of a project runs. The process does its imports first and then asks the engine what to do,
because the imports take longer than most things that it does.
"""

import logging
import os
import shutil
import sys
import traceback
from contextlib import suppress
from importlib import import_module
from typing import Any

import polars as pl

from datenstrecke.bridge import Bridge
from datenstrecke.errand import Answer, Errand
from datenstrecke.errors import DefinitionError, StepError, message_of
from datenstrecke.steps.traces import Traces, step_begin
from datenstrecke.tracking import settings_apply

HEAVY = ("sklearn.pipeline", "sklearn.compose", "sklearn.ensemble", "lightgbm", "mlflow.sklearn")
"""Modules that take seconds to import, and that only some errands need."""


def used() -> list[str]:
    """The heavy modules that an errand needed, so that the next process of the project can have them ready."""
    return [name for name in HEAVY if name in sys.modules]


MOST = 1_500_000_000
"""Bytes of memory, after which a process makes room for a new one. Python seldom gives any back."""


def stays(before: Traces | None) -> bool:
    """Whether this process takes another errand, after a step only when it has left nothing behind."""
    return memory() < MOST and (before is None or before.is_clean())


def memory() -> int:
    """The most that this process has used so far, in bytes. Windows does not tell."""
    try:
        from resource import RUSAGE_SELF, getrusage
    except ImportError:
        return 0
    return getrusage(RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def step(errand: Errand) -> Answer:
    from datenstrecke.steps.call import PythonStep

    return PythonStep.model_validate(errand.settings).run(errand)


def check(errand: Errand) -> Answer:
    from datenstrecke.steps.call import PythonStep

    return PythonStep.model_validate(errand.settings).check(errand)


def settings(errand: Errand) -> Answer:
    from datenstrecke.training import BaseTrain

    # The settings may still name parameters, which only a run knows.
    return BaseTrain.parse({**errand.settings, "outputs": {}}).check(errand)


def train(errand: Errand) -> Answer:
    from datenstrecke.training import BaseTrain

    return BaseTrain.parse(errand.settings).run(errand)


def evaluate(errand: Errand) -> Answer:
    from datenstrecke.training import Evaluate

    return Evaluate.model_validate(errand.settings).run(errand)


def score(errand: Errand) -> Answer:
    """The rows with what the model says about them."""
    model, rows = errand.models["model"], errand.frames["data"].collect()
    scored = model.predict(rows, errand.settings["threshold"])
    if count := errand.settings["reasons"]:
        from datenstrecke.learning.reasons import reasons_give

        scored = scored.with_columns(reasons_give(model, rows, count))
    return Answer(tables={"data": scored.lazy()})


def question(errand: Errand) -> Answer:
    from datenstrecke.questions import BaseQuestion

    return Answer(BaseQuestion.parse(errand.settings).answer(errand))


def notebook(errand: Errand) -> Answer:
    from datenstrecke.learning.model import ModelManifest
    from datenstrecke.learning.notebook import notebook_write

    manifest = ModelManifest.model_validate(errand.settings["manifest"])
    return Answer(notebook_write(errand.settings["name"], manifest))


def connected(errand: Errand) -> tuple[Any, Any]:
    from datenstrecke.connections import BaseConnection, Place

    return BaseConnection.parse(errand.settings["connection"]), Place.model_validate(errand.settings.get("place", {}))


def read(errand: Errand) -> Answer:
    connection, place = connected(errand)
    return Answer(tables={"data": connection.scan(place)})


def write(errand: Errand) -> Answer:
    connection, place = connected(errand)
    connection.sink(errand.frames["data"], place)
    return Answer()


def state(errand: Errand) -> Answer:
    connection, place = connected(errand)
    return Answer(connection.state(place))


def browse(errand: Errand) -> Answer:
    connection, _ = connected(errand)
    return Answer([entry.model_dump(mode="json") for entry in connection.browse(errand.settings["prefix"])])


KINDS = {
    kind.__name__: kind
    for kind in (step, check, settings, train, evaluate, score, question, notebook, read, write, state, browse)
}


def refusal(error: Exception) -> dict[str, Any]:
    """What the engine shows for an error, and whether trying again could help."""
    if isinstance(error, DefinitionError):
        return {"error": error.message, "field": error.field}
    if not isinstance(error, StepError | ValueError | pl.exceptions.PolarsError | ImportError):
        traceback.print_exc()
    named = isinstance(error, StepError | ValueError | pl.exceptions.PolarsError)
    message = message_of(error) if named else f"{type(error).__name__}: {message_of(error)}".rstrip(": ")
    return {"error": message, "retryable": isinstance(error, OSError)}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings_apply()
    bridge = Bridge.connect()
    warm = os.environ.pop("DATENSTRECKE_WARM", "")
    for name in HEAVY if warm == "models" else filter(None, warm.split(",")):
        with suppress(ImportError):
            import_module(name)
    try:
        while told := bridge.next():
            stay, before = False, step_begin() if told["kind"] == "step" else None
            try:
                found = KINDS[told["kind"]](bridge.open(told))
                stay = stays(before)
                bridge.answer(told["id"], found, used, stays=stay)
            except Exception as error:
                stay = stays(before)
                bridge.reply(told["id"], {**refusal(error), "stays": stay})
            finally:
                bridge.tidy(told["id"])
            if not stay:
                break
    finally:
        shutil.rmtree(bridge.scratch, ignore_errors=True)


if __name__ == "__main__":
    main()
