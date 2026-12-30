from pathlib import Path

from datenstrecke.projects.templates.base import BaseTemplate, Bindings
from datenstrecke.projects.templates.churn_data import churn_seed


class Churn(BaseTemplate):
    """Customer churn: features, a model, an evaluation and scores."""

    example = "churn"

    def seed(self, folder: Path, uploads: Path) -> None:
        churn_seed(folder / "lake")

    def connections(self, folder: Path) -> dict[str, Bindings]:
        return {
            "lake": {name: {"type": "local", "root": "lake"} for name in ("prod", "dev")},
            "warehouse": {name: {"type": "local", "root": f"warehouse/{name}"} for name in ("prod", "dev")},
        }
