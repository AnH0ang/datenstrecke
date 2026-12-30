from pathlib import Path

from datenstrecke.projects.templates.bakery_data import bakery_seed
from datenstrecke.projects.templates.base import BaseTemplate, Bindings


class Bakery(BaseTemplate):
    """A chain of bakeries: what each shop will sell in the coming days, and what the chain earns in the next months."""

    example = "bakery"

    def seed(self, folder: Path, uploads: Path) -> None:
        bakery_seed(folder, uploads)

    def connections(self, folder: Path) -> dict[str, Bindings]:
        return {
            "lake": {name: {"type": "local", "root": "lake"} for name in ("prod", "dev")},
            "warehouse": {name: {"type": "local", "root": f"warehouse/{name}"} for name in ("prod", "dev")},
        }
