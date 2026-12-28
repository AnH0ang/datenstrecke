from typing import Annotated

from litestar import Controller, get
from litestar.concurrency import sync_to_thread
from litestar.di import Provide
from litestar.params import Parameter

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.projects import schemas as s
from datenstrecke.server.domain.projects.changes import change_get
from datenstrecke.server.domain.projects.services.merge_requests import MergeRequestService
from datenstrecke.server.lib.routes import post


class ChangeController(Controller):
    path = "/projects/{project:str}"
    tags = ["projects"]
    dependencies = {"requests": Provide(MergeRequestService, sync_to_thread=False)}

    @get("/change", guards=[Requires(Scope.FLOW_READ)])
    async def change_get(
        self,
        current_project: m.Project,
        requests: MergeRequestService,
        branch: Annotated[str, Parameter(description="Its name")],
    ) -> s.Change:
        """What a branch brings to `main`."""
        change = await sync_to_thread(change_get, current_project.slug, branch)
        request = await requests.opened(current_project, branch)
        change.request = s.MergeRequest.of(request, author=request.author_label) if request else None
        return change

    @post("/merge-request", guards=[Requires(Scope.FLOW_WRITE)])
    async def merge_request_set(
        self,
        data: s.MergeRequestInput,
        current_project: m.Project,
        requests: MergeRequestService,
        principal: Principal,
        db_session: Session,
    ) -> s.MergeRequestText:
        """Open a merge request for a branch, or change the open one. Its text becomes the message of the merge."""
        request = await requests.define(current_project, data, actor=principal.user)
        await db_session.commit()
        return s.MergeRequestText.of(request)
