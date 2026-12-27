import re
from abc import ABC
from pathlib import Path
from typing import Any, ClassVar

REPOSITORY = Path(__file__).parents[3]
PACKAGED = Path(__file__).parents[1] / "template_files"
"""Where the examples are in an installed package."""

type Bindings = dict[str, dict[str, Any]]
"""What a connection means in `prod` and in `dev`."""


class BaseTemplate(ABC):
    """A starting point for a project: its files, its demo data and the connections that lead there."""

    example: ClassVar[str]
    """The folder in `examples` that holds the files. It is also the name of the project in them."""

    def files(self, name: str, source: str = str(REPOSITORY)) -> dict[str, str]:
        """The files of a new project. `source` is where the project's lockfile finds datenstrecke."""
        folder = (PACKAGED if PACKAGED.exists() else REPOSITORY / "examples") / self.example
        left_out = {"data", ".venv", ".datenstrecke", "__pycache__", ".DS_Store"}
        files = {
            path.relative_to(folder).as_posix(): path.read_text()
            for path in sorted(folder.rglob("*"))
            if path.is_file() and not left_out & set(path.relative_to(folder).parts)
        }
        manifest = files["datenstrecke.yaml"]
        files["datenstrecke.yaml"] = manifest.replace(f"project: {self.example}", f"project: {name}")
        for path in ("pyproject.toml", "uv.lock"):
            text = files[path].replace(f'name = "{self.example}"', f'name = "{name}"')
            files[path] = re.sub(r'(path|editable) = "\.\./\.\./?"', lambda found: f'{found[1]} = "{source}"', text)
        return files

    def seed(self, folder: Path, uploads: Path) -> None:
        """Write the demo data. `uploads` is where the built-in connection `project` leads."""
        return

    def connections(self, folder: Path) -> dict[str, Bindings]:
        """The connections of a project on the server. `folder` is where the demo data was written."""
        return {}
