from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from datenstrecke.engine.flow import MANIFEST, flow_files
from datenstrecke.engine.loading import project_load
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project


@dataclass(frozen=True)
class Listing:
    """Files of one commit."""

    commit: str
    files: list[Any]


@dataclass(frozen=True)
class TextFile:
    path: str
    hash: str
    content: str


def path_is_code(path: str) -> bool:
    """Whether a file is code as a whole. A flow is not, although a python transform in it can hold some."""
    return path != MANIFEST and not path.startswith(("flows/", "tests/", "reports/"))


def code_is_new(*, project: Project, refs: list[str], files: Mapping[str, str | None]) -> bool:
    """Whether files that are put on top of the first ref bring code that none of the refs has.

    Code is a file of code, or the code of a python transform in a flow. Parsing runs none of it.
    """
    if not files:
        return False
    versions = [repositories.files_read(project.slug, ref) for ref in refs]
    after = {path: text for path, text in {**versions[0], **files}.items() if text is not None}
    if any(path_is_code(path) and after.get(path) not in [version.get(path) for version in versions] for path in files):
        return True
    known = {script for version in versions for script in project_load(version).scripts}
    return not project_load(after).scripts <= known


def file_list(*, project: Project, ref: str) -> Listing:
    """Paths, hashes and sizes, without the text."""
    commit = repositories.commit_get(project.slug, ref).id
    return Listing(commit, repositories.file_list(project.slug, commit))


def file_get(*, project: Project, ref: str, path: str) -> TextFile:
    content, digest = repositories.file_read(project.slug, ref, path)
    return TextFile(path, digest, content)


def flow_file_list(*, project: Project, ref: str) -> Listing:
    """The text of the manifest and of every flow at once: what the editor opens."""
    commit = repositories.commit_get(project.slug, ref).id
    hashes = {file.path: file.hash for file in repositories.file_list(project.slug, commit)}
    texts = repositories.files_read(project.slug, commit)
    paths = [path for path in [MANIFEST, *flow_files(texts)] if path in texts]
    return Listing(commit, [TextFile(path, hashes[path], texts[path]) for path in paths])
