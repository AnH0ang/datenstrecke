from litestar.concurrency import sync_to_thread
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.projects.schemas import MergeRequestInput
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService


class MergeRequestService(BaseService[m.MergeRequest], model=m.MergeRequest):
    """Title and description of what a branch brings to `main`."""

    async def opened(self, project: m.Project, branch: str) -> m.MergeRequest | None:
        return await self.session.scalar(
            select(m.MergeRequest)
            .where(
                m.MergeRequest.project_id == project.id,
                m.MergeRequest.branch == branch,
                m.MergeRequest.status == "open",
            )
            .options(joinedload(m.MergeRequest.author))
        )

    async def define(self, project: m.Project, data: MergeRequestInput, *, actor: m.User) -> m.MergeRequest:
        """Open a merge request, or change the open one."""
        exists = await sync_to_thread(repositories.branch_exists, project.slug, data.branch)
        if not exists or data.branch == m.MAIN:
            raise ApplicationError(f"No branch {data.branch}", code="unknown_ref")
        request = await self.opened(project, data.branch) or m.MergeRequest(
            project_id=project.id, branch=data.branch, author_id=actor.id
        )
        request.title, request.description = data.title, data.description
        return await self.save(request)
