import re
import unicodedata
from pathlib import Path

from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.organizations.services.limits import limit_storage_check
from datenstrecke.projects.models import Project


def upload_create(*, project: Project, file: UploadedFile) -> str:
    """Store an uploaded data file for the built-in `project` connection."""
    # A Mac takes ä apart into a letter and its dots, and nobody could type such a name again.
    name = unicodedata.normalize("NFC", Path(file.name or "").name)
    # Letters of every language, and no sign that makes a pattern or a variable of a path.
    if not re.fullmatch(r"\w[\w .,()+&@'-]{0,199}", name):
        raise ApplicationError(_("{name!r} is not a valid file name"), code="invalid_path", values={"name": name})
    limit_storage_check(organization=project.organization, more=file.size or 0)
    folder = project.data_folder / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / name).open("wb") as target:
        for chunk in file.chunks():
            target.write(chunk)
    return name


def upload_delete(*, project: Project, name: str) -> None:
    file = project.data_folder / "uploads" / Path(name).name
    if not file.exists():
        raise ApplicationError(_("No file {name}"), code="unknown_file", values={"name": name})
    file.unlink()
