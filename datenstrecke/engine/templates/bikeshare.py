from pathlib import Path
from typing import override

from datenstrecke.engine.templates.base import BaseTemplate, Bindings
from datenstrecke.engine.templates.bikeshare_data import bikeshare_seed


class Bikeshare(BaseTemplate):
    """A bike share in a city: five flows and four models that use every feature of the engine."""

    example = "bikeshare"

    @override
    def seed(self, folder: Path, uploads: Path) -> None:
        bikeshare_seed(folder, uploads)

    @override
    def connections(self, folder: Path) -> dict[str, Bindings]:
        return {
            "lake": {name: {"type": "local", "root": "lake"} for name in ("prod", "dev")},
            "warehouse": {name: {"type": "local", "root": f"warehouse/{name}"} for name in ("prod", "dev")},
            "fleet": {
                name: {"type": "database", "url": f"sqlite:///{folder.resolve() / 'fleet' / name}.db"}
                for name in ("prod", "dev")
            },
        }
