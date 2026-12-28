from litestar import Controller, get
from litestar.concurrency import sync_to_thread
from litestar.di import Provide

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires, permission_check
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.projects import schemas as s
from datenstrecke.server.domain.projects.files import code_is_new
from datenstrecke.server.domain.projects.services.branches import BranchService
from datenstrecke.server.domain.runs.queries.branches import branches_read
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted


class BranchController(Controller):
    path = "/projects/{project:str}/branches"
    tags = ["projects"]
    dependencies = {"branches": Provide(BranchService, sync_to_thread=False)}

    @get(guards=[Requires(Scope.FLOW_READ)])
    async def branch_list(self, current_project: m.Project, db_session: Session) -> s.BranchList:
        """Every branch with its last commit, its distance to `main`, and what its environment stores."""
        return s.BranchList(await branches_read(db_session, current_project))

    @post("/create", guards=[Requires(Scope.FLOW_WRITE)])
    async def branch_create(
        self, data: s.BranchInput, current_project: m.Project, branches: BranchService, db_session: Session
    ) -> s.BranchCreated:
        """Create a branch. Its environment starts with the snapshots of the one it comes from, and copies no data."""
        commit = await branches.make(current_project, data.name, data.start)
        await db_session.commit()
        return s.BranchCreated(data.name, commit)

    @post("/update", guards=[Requires(Scope.FLOW_WRITE)])
    async def branch_update(
        self, data: s.BranchUpdate, current_project: m.Project, branches: BranchService, principal: Principal
    ) -> s.CommitId:
        """Merge `main` into a branch, with the text of the files that had conflicts."""
        slug = current_project.slug
        # What stands on one of the two sides is no new code.
        if not principal.holds(Scope.CODE_WRITE, slug) and await sync_to_thread(
            code_is_new, slug, [data.branch, m.MAIN], data.resolutions
        ):
            permission_check(principal, Scope.CODE_WRITE, slug)
        return s.CommitId(await branches.refresh(current_project, data.branch, data.resolutions, principal.user))

    @post("/delete", guards=[Requires(Scope.FLOW_WRITE)])
    async def branch_delete(
        self, data: s.BranchDelete, current_project: m.Project, branches: BranchService, db_session: Session
    ) -> Deleted:
        """Delete a branch and its environment, and close its open merge request. `main` cannot be deleted."""
        await branches.remove(current_project, data.name)
        await db_session.commit()
        return Deleted()
