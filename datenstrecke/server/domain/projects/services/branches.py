from litestar.concurrency import sync_to_thread
from sqlalchemy import delete, update

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.projects.services.commits import file_format, path_check
from datenstrecke.server.domain.projects.services.merge_requests import MergeRequestService
from datenstrecke.server.domain.projects.services.projects import ProjectService
from datenstrecke.server.domain.runs.services.pointers import PointerService
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError


class BranchService:
    """Branches are in git. Their environments and merge requests are in the database."""

    def __init__(self, db_session: Session) -> None:
        self.session = db_session

    async def make(self, project: m.Project, name: str, start: str = m.MAIN) -> str:
        """A branch with its own environment. It starts with the pointers of the environment it comes from."""
        repositories.branch_check(name)
        commit = await sync_to_thread(repositories.branch_create, project.slug, name, start)
        await PointerService(self.session).copy(project, source=start, target=name)
        return commit

    async def remove(self, project: m.Project, name: str) -> None:
        if name == m.MAIN:
            raise ApplicationError("main cannot be deleted", code="protected_branch")
        await sync_to_thread(repositories.branch_delete, project.slug, name)
        await self.session.execute(
            delete(m.Pointer).where(m.Pointer.project_id == project.id, m.Pointer.environment == name)
        )
        await self.session.execute(
            update(m.MergeRequest)
            .where(
                m.MergeRequest.project_id == project.id,
                m.MergeRequest.branch == name,
                m.MergeRequest.status == "open",
            )
            .values(status="closed")
        )

    async def refresh(self, project: m.Project, branch: str, resolutions: dict[str, str], actor: m.User) -> str:
        """Bring the newest `main` into a branch."""
        if branch == m.MAIN:
            raise ApplicationError("main is always up to date with itself", code="protected_branch")
        if any("<<<<<<<" in text or ">>>>>>>" in text for text in resolutions.values()):
            raise ApplicationError("Conflict markers are left in the text", code="conflict")
        cleaned = {path: str(file_format(path_check(path), text)) for path, text in resolutions.items()}
        merged = await sync_to_thread(
            repositories.merge,
            project.slug,
            source=m.MAIN,
            target=branch,
            message=f"Update {branch} from main",
            author=actor.label,
            email=actor.email,
            resolutions=cleaned,
        )
        if merged.commit is None:
            paths = [{"code": "conflict", "detail": path, "attr": "resolutions"} for path in merged.conflicts]
            raise ApplicationError("Both sides changed the same lines", code="conflict", extra=paths)
        return merged.commit

    async def merge(self, project: m.Project, branch: str, actor: m.User) -> str:
        """Merge a branch into `main`. Callers check the result first."""
        if branch == m.MAIN:
            raise ApplicationError("Publish a branch, not main", code="protected_branch")
        request = await MergeRequestService(self.session).opened(project, branch)
        title = request.title if request else f"Publish {branch}"
        merged = await sync_to_thread(
            repositories.merge,
            project.slug,
            source=branch,
            target=m.MAIN,
            message=f"{title}\n\n{request.description}".strip() if request else title,
            author=actor.label,
            email=actor.email,
        )
        if merged.commit is None:
            paths = [{"code": "conflict", "detail": path, "attr": None} for path in merged.conflicts]
            raise ApplicationError(
                "main has changed the same lines. Update the branch first", code="conflict", extra=paths
            )
        if request:
            request.status, request.merged_by_id, request.merged_commit = "merged", actor.id, merged.commit
            await self.session.flush()
        await ProjectService(self.session).describe(project)
        return merged.commit
