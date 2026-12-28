from uuid import UUID

from litestar import Controller, Request, Response, get
from litestar.concurrency import sync_to_thread
from litestar.di import Provide
from litestar.exceptions import PermissionDeniedException
from sqlalchemy.orm import joinedload

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.schemas import Allowed
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.notebooks import schemas as s
from datenstrecke.server.domain.notebooks.service import NotebookSessionService, notebook_create
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post


async def own(
    sessions: NotebookSessionService, session: UUID, project: m.Project, environment: str, principal: Principal
) -> m.NotebookSession:
    """A session of the caller. Nobody reaches the one of somebody else."""
    return await sessions.get_one(
        id=session,
        project_id=project.id,
        environment=environment,
        owner_id=principal.user.id,
        load=[joinedload(m.NotebookSession.owner)],
    )


class NotebookController(Controller):
    path = "/projects/{project:str}/notebooks"
    tags = ["notebooks"]
    dependencies = {"sessions": Provide(NotebookSessionService, sync_to_thread=False)}

    @get(guards=[Requires(Scope.FLOW_READ)])
    async def notebook_list(
        self, env: Environment, current_project: m.Project, sessions: NotebookSessionService
    ) -> s.NotebookList:
        """The notebooks on the branch of an environment, and everybody's open sessions in it."""
        files = await sync_to_thread(repositories.file_list, current_project.slug, m.branch_of(env))
        return s.NotebookList(
            [
                s.Notebook(file.path, file.size)
                for file in files
                if file.path.startswith("notebooks/") and file.path.endswith(".py")
            ],
            [s.NotebookSession.of(session) for session in await sessions.opened(current_project, env)],
        )

    @post("/create", guards=[Requires(Scope.CODE_WRITE)])
    async def notebook_create(
        self, data: s.NotebookInput, current_project: m.Project, principal: Principal
    ) -> s.NotebookCreated:
        """Commit a new notebook to a branch, empty or with a dataset already loaded."""
        return s.NotebookCreated(await notebook_create(current_project, data, actor=principal.user))

    @post("/sessions", guards=[Requires(Scope.NOTEBOOK_RUN)])
    async def notebook_session_start(
        self,
        data: s.SessionInput,
        env: Environment,
        current_project: m.Project,
        sessions: NotebookSessionService,
        principal: Principal,
        db_session: Session,
    ) -> s.NotebookSession:
        """Open a notebook in an editor on a worker. If the caller has an open session for it, that one is returned."""
        session = await sessions.start(current_project, env, data.path, actor=principal.user)
        await db_session.commit()
        return s.NotebookSession.of(session)

    @get("/sessions/{session:uuid}", guards=[Requires(Scope.NOTEBOOK_RUN)])
    async def notebook_session_get(
        self,
        session: UUID,
        env: Environment,
        current_project: m.Project,
        sessions: NotebookSessionService,
        principal: Principal,
    ) -> s.NotebookSession:
        """The state of a session of the caller, which says when the editor is ready."""
        return s.NotebookSession.of(await own(sessions, session, current_project, env, principal))

    @post("/sessions/{session:uuid}/stop", guards=[Requires(Scope.NOTEBOOK_RUN)])
    async def notebook_session_stop(
        self,
        session: UUID,
        env: Environment,
        current_project: m.Project,
        sessions: NotebookSessionService,
        principal: Principal,
    ) -> s.NotebookSession:
        """Stop a session of the caller.

        The worker then commits the notebooks that were changed in it, unless the branch is `main` or the caller may
        not write code.
        """
        found = await own(sessions, session, current_project, env, principal)
        await sessions.stop(found)
        return s.NotebookSession.of(found)


class NotebookGateController(Controller):
    path = "/gates"
    tags = ["notebooks"]
    dependencies = {"sessions": Provide(NotebookSessionService, sync_to_thread=False)}

    @get("/notebook")
    async def gate_notebook(
        self, request: Request, principal: Principal, sessions: NotebookSessionService
    ) -> Response[Allowed]:
        """Caddy asks before each request to a session. The answer names the worker that hosts it."""
        session = await sessions.behind(request.headers.get("X-Forwarded-Uri", ""), principal.user)
        if session is None:
            raise PermissionDeniedException("Only the owner of a running session can open it")
        return Response(Allowed(), headers={"X-Upstream": session.address})
