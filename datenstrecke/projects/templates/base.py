import re
from abc import ABC
from importlib.metadata import version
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

    def files(self, name: str, source: str | None = None) -> dict[str, str]:
        """The files of a new project.

        `source` is the folder where the project finds datenstrecke. Without it, that is the checkout that the engine
        runs from. An installed package has no such folder, and the project takes datenstrecke from PyPI.
        """
        folder = (PACKAGED if PACKAGED.exists() else REPOSITORY / "examples") / self.example
        if source is None and not PACKAGED.exists():
            source = str(REPOSITORY)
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
            if source is not None:
                text = re.sub(r'(path|editable) = "\.\./\.\./?"', lambda found: f'{found[1]} = "{source}"', text)
            files[path] = text
        if source is None:
            # The lockfile stays as it is: uv corrects the entry of datenstrecke and keeps every other version.
            files["pyproject.toml"] = source_released(files["pyproject.toml"])
        return files

    def seed(self, folder: Path, uploads: Path) -> None:
        """Write the demo data. `uploads` is where the built-in connection `project` leads."""
        return

    def connections(self, folder: Path) -> dict[str, Bindings]:
        """The connections of a project on the server. `folder` is where the demo data was written."""
        return {}


def source_released(pyproject: str) -> str:
    """Require datenstrecke from PyPI, in the installed version or a newer one, instead of from a folder."""
    text = re.sub(r"\n\[tool\.uv\.sources\]\ndatenstrecke = .*\n", "", pyproject)
    return re.sub(r'"(datenstrecke\[.+?\])"', rf'"\1>={version("datenstrecke")}"', text)
