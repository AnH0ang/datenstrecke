from pathlib import Path
from typing import override

from datenstrecke.engine.templates.base import BaseTemplate, Bindings
from datenstrecke.engine.templates.churn_data import churn_seed


class Churn(BaseTemplate):
    """Customer churn: features, a model, an evaluation and scores."""

    example = "churn"

    @override
    def seed(self, folder: Path, uploads: Path) -> None:
        churn_seed(folder / "lake")

    @override
    def connections(self, folder: Path) -> dict[str, Bindings]:
        return {
            "lake": {name: {"type": "local", "root": "lake"} for name in ("prod", "dev")},
            "warehouse": {name: {"type": "local", "root": f"warehouse/{name}"} for name in ("prod", "dev")},
        }
