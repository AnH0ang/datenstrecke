from dataclasses import dataclass

from datenstrecke.projects.models import Project


@dataclass(frozen=True)
class Upload:
    name: str
    size: int


def upload_list(*, project: Project) -> list[Upload]:
    """The files of the built-in `project` connection."""
    folder = project.data_folder / "uploads"
    files = sorted(folder.iterdir()) if folder.exists() else []
    return [Upload(file.name, file.stat().st_size) for file in files]
