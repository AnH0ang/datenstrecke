from litestar import Controller, get
from litestar.concurrency import sync_to_thread

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.guards import Requires, permission_check
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.projects import schemas as s
from datenstrecke.server.domain.projects.files import code_is_new, commit_has_code, path_is_code
from datenstrecke.server.domain.projects.services.commits import commit_create, commit_revert
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.params import Ref
from datenstrecke.server.lib.routes import post


class CommitController(Controller):
    path = "/projects/{project:str}"
    tags = ["projects"]

    @get("/history", guards=[Requires(Scope.FLOW_READ)])
    async def commit_list(self, current_project: m.Project, ref: Ref = m.MAIN) -> s.CommitList:
        """The last 50 commits up to a branch or commit, newest first."""
        found = await sync_to_thread(repositories.commit_list, current_project.slug, ref)
        return s.CommitList([s.Commit.of(commit) for commit in found])

    @post("/commits", scope=Scope.FLOW_WRITE)
    async def commit_create(
        self, project: str, data: s.CommitInput, principal: Principal, current_project: m.Project
    ) -> s.Committed:
        """Validate one or more files and commit them. Each file carries the hash it was based on.

        A flow takes the scope `flow:write`, and code takes `code:write`, also inside of a flow.
        """
        code = [file for file in data.files if path_is_code(file.path)]
        if len(code) < len(data.files):
            permission_check(principal, Scope.FLOW_WRITE, project)
        if code:
            permission_check(principal, Scope.CODE_WRITE, project)
        if not principal.holds(Scope.CODE_WRITE, project):
            texts = {file.path: file.content for file in data.files}
            if await sync_to_thread(code_is_new, project, [data.branch], texts):
                permission_check(principal, Scope.CODE_WRITE, project)
        return await commit_create(
            current_project, branch=data.branch, message=data.message, files=data.files, actor=principal.user
        )

    @post("/commits/revert", guards=[Requires(Scope.FLOW_WRITE)])
    async def commit_revert(self, data: s.CommitRevert, current_project: m.Project, principal: Principal) -> s.CommitId:
        """Undo a commit with a new one on a branch other than `main`. To undo code takes the scope `code:write`."""
        slug = current_project.slug
        if not principal.holds(Scope.CODE_WRITE, slug) and await sync_to_thread(commit_has_code, slug, data.commit):
            permission_check(principal, Scope.CODE_WRITE, slug)
        return s.CommitId(
            await commit_revert(current_project, branch=data.branch, commit=data.commit, actor=principal.user)
        )
