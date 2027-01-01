"""What becomes of the changes that somebody has made in a session."""

from collections.abc import Mapping
from pathlib import Path

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.services.sessions import notebook_session_end
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, branch_of
from datenstrecke.projects.services.commits import FileWrite, commit_create


def notebook_keep(*, session: NotebookSession, folder: Path, commit: str) -> None:
    """End a session, and commit the notebooks that somebody has changed in it."""
    session.refresh_from_db()
    if session.status not in NotebookSession.ACTIVE:
        return
    project, branch = session.project, branch_of(session.environment)
    changed = notebooks_changed(folder=folder, before=repositories.files_read(project.folder, commit))
    allowed = branch != MAIN and scope_granted(
        user=session.owner, scope=Scope.CODE_WRITE, project=project.slug, environment=session.environment
    )
    saved = error = ""
    if changed and not allowed:
        error = "The changes were not saved"
    elif changed:
        try:
            saved = notebooks_commit(session=session, changed=changed, commit=commit)
        except ApplicationError as problem:
            # Such as a branch that is gone. The session has ended all the same.
            error = f"The changes were not saved: {problem.message}"
    notebook_session_end(session=session, status=NotebookSession.Status.STOPPED, error=error, commit=saved)


def notebooks_changed(*, folder: Path, before: Mapping[str, str]) -> dict[str, str]:
    """The notebooks in the folder of a session that are different from the files it began with."""
    changed = {}
    for file in (folder / "notebooks").rglob("*.py"):
        path = file.relative_to(folder).as_posix()
        text = file.read_text(errors="replace")
        if "__marimo__" not in path and before.get(path) != text:
            changed[path] = text
    return changed


def notebooks_commit(*, session: NotebookSession, changed: Mapping[str, str], commit: str) -> str:
    """Put notebooks on top of whatever the branch holds by now. `commit` is the one that the session began with."""
    project, branch = session.project, branch_of(session.environment)
    hashes = {file.path: file.hash for file in repositories.file_list(project.folder, branch)}
    old = {file.path: file.hash for file in repositories.file_list(project.folder, commit)}
    files = []
    for path, text in changed.items():
        if path in hashes and hashes[path] != old.get(path):
            current, _ = repositories.file_read(project.folder, branch, path)
            merged, conflict = repositories.text_merge(project.folder, old.get(path), text, current, path)
            if conflict:
                # Both versions stay, so this one goes to a file of its own.
                path = path.replace(".py", f"_{str(session.id)[-6:]}.py")
            else:
                text = merged
        files.append(FileWrite(path=path, content=text, base_hash=hashes.get(path)))
    names = ", ".join(Path(file.path).stem for file in files)
    session.owner.token_maker = session.token_maker
    message = f"Edit {names} in a notebook session"
    return commit_create(project=project, branch=branch, message=message, files=files, actor=session.owner).commit
