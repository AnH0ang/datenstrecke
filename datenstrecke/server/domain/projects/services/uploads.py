import re
import shutil
from pathlib import Path

from litestar.concurrency import sync_to_thread
from litestar.datastructures import UploadFile

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.projects.schemas import Upload
from datenstrecke.server.lib.exceptions import ApplicationError


def upload_list(project: m.Project) -> list[Upload]:
    """The files of the built-in `project` connection."""
    folder = project.data_folder / "uploads"
    files = sorted(folder.iterdir()) if folder.exists() else []
    return [Upload(file.name, file.stat().st_size) for file in files]


async def upload_create(project: m.Project, file: UploadFile) -> str:
    """Store an uploaded data file for the built-in `project` connection."""
    name = Path(file.filename).name
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,199}", name):
        raise ApplicationError(f"{name!r} is not a valid file name", code="invalid_path")

    def write() -> None:
        folder = project.data_folder / "uploads"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / name).open("wb") as target:
            shutil.copyfileobj(file.file, target, 1024 * 1024)

    await sync_to_thread(write)
    return name


def upload_delete(project: m.Project, name: str) -> None:
    file = project.data_folder / "uploads" / Path(name).name
    if not file.exists():
        raise ApplicationError(f"No file {name}", code="unknown_file")
    file.unlink()
