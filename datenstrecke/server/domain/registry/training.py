"""How a version came about."""

import msgspec

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.learning.metrics import MINIMIZED, metrics_sort
from datenstrecke.engine.learning.model import ModelManifest
from datenstrecke.engine.learning.notebook import notebook_write
from datenstrecke.server.db import models as m
from datenstrecke.server.domain.registry.schemas import Training
from datenstrecke.server.lib.exceptions import ApplicationError


def training_read(snapshot: m.Snapshot) -> Training:
    """What a version was chosen from. One from before a part of the report was recorded has none of it."""
    report, metric = snapshot.manifest.get("report") or {}, next(iter(snapshot.metrics), "")
    return msgspec.convert(
        {
            "metric": metric,
            "minimize": metric in MINIMIZED or snapshot.manifest["model"].get("minimize", False),
            "folds": [metrics_sort(fold, metric) for fold in report.get("folds", [])],
            "leaderboard": [
                entry | {"metrics": metrics_sort(entry["metrics"], metric)} for entry in report.get("leaderboard", [])
            ],
            "trials": report.get("trials", []),
            "classes": report.get("classes", []),
        },
        Training,
        strict=False,
    )


def notebook_text(snapshot: m.Snapshot) -> str:
    """The training code of a version, as a notebook."""
    try:
        return notebook_write(snapshot.node, ModelManifest.model_validate(snapshot.manifest["model"]))
    except DefinitionError as error:
        raise ApplicationError(error.message, code="no_code") from error
