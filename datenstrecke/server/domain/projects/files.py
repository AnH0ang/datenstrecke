"""What the files of a project say, and which of them are code."""

from collections.abc import Mapping

from datenstrecke.engine.flow import MANIFEST, flow_files
from datenstrecke.engine.loading import project_load
from datenstrecke.server.domain.projects import schemas as s
from datenstrecke.server.domain.projects.definitions import definition_at
from datenstrecke.server.integrations import repositories


def path_is_code(path: str) -> bool:
    """Whether a file is code as a whole. A flow is not, although a python transform in it can hold some."""
    return path != MANIFEST and not path.startswith(("flows/", "tests/"))


def code_is_new(slug: str, refs: list[str], files: Mapping[str, str | None]) -> bool:
    """Whether files that are put on top of the first ref bring code that none of the refs has.

    Code is a file of code, or the code of a python transform in a flow. Parsing runs none of it.
    """
    if not files:
        return False
    versions = [definition_at(slug, ref) for ref in refs]
    after = {path: text for path, text in {**versions[0].files, **files}.items() if text is not None}
    if any(
        path_is_code(path) and after.get(path) not in [version.files.get(path) for version in versions]
        for path in files
    ):
        return True
    known = {script for version in versions for script in version.scripts}
    return not project_load(after).scripts <= known


def commit_has_code(slug: str, commit: str) -> bool:
    """Whether undoing a commit changes a file of code, or brings back other code in a flow."""
    undone = repositories.commit_undone(slug, commit)
    return any(path_is_code(path) for path in undone) or code_is_new(slug, [commit], undone)


def file_list(slug: str, ref: str) -> s.FileList:
    commit = repositories.commit_get(slug, ref).id
    return s.FileList(commit, [s.FileInfo.of(file) for file in repositories.commit_files(slug, commit)])


def file_get(slug: str, ref: str, path: str) -> s.TextFile:
    content, digest = repositories.file_read(slug, ref, path)
    return s.TextFile(path, digest, content)


def flow_file_list(slug: str, ref: str) -> s.TextFileList:
    commit = repositories.commit_get(slug, ref).id
    hashes = {file.path: file.hash for file in repositories.commit_files(slug, commit)}
    texts = definition_at(slug, commit).files
    paths = [path for path in [MANIFEST, *flow_files(texts)] if path in texts]
    return s.TextFileList(commit, [s.TextFile(path, hashes[path], texts[path]) for path in paths])
