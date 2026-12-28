from litestar import Controller, get
from litestar.di import Provide

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.runs import schemas as s
from datenstrecke.server.domain.runs.queries.triggers import triggers_read
from datenstrecke.server.domain.runs.services.triggers import TriggerService
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post


class TriggerController(Controller):
    path = "/projects/{project:str}/triggers"
    tags = ["runs"]
    dependencies = {"triggers": Provide(TriggerService, sync_to_thread=False)}

    @get(guards=[Requires(Scope.FLOW_READ)])
    async def trigger_list(self, current_project: m.Project, db_session: Session) -> s.TriggerList:
        """The triggers in the manifest on `main`, each with its last run and the time of the next one."""
        return await triggers_read(db_session, current_project)

    @post("/{name:str}/pause", guards=[Requires(Scope.TRIGGER_WRITE)])
    async def trigger_pause(
        self, name: str, data: s.TriggerPause, current_project: m.Project, triggers: TriggerService
    ) -> s.TriggerPaused:
        """Pause a trigger, or let it go on. A paused trigger can still be started by hand."""
        return s.TriggerPaused.of(await triggers.pause(current_project, name, paused=data.paused))

    @post("/{name:str}/run", guards=[Requires(Scope.FLOW_RUN)])
    async def trigger_run(
        self,
        name: str,
        env: Environment,
        current_project: m.Project,
        triggers: TriggerService,
        principal: Principal,
        db_session: Session,
    ) -> s.Run:
        """Start what a trigger starts, now and as the caller."""
        run = await triggers.run(current_project, name, actor=principal.user)
        await db_session.commit()
        return s.Run.of(run)
