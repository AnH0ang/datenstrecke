from typing import Annotated

import msgspec
from litestar import Controller, get
from litestar.di import Provide
from litestar.params import Parameter

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.connections import schemas as s
from datenstrecke.server.domain.connections.services.connections import ConnectionService
from datenstrecke.server.domain.connections.services.testing import connection_test
from datenstrecke.server.domain.flows.tasks import task_run
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted


class ConnectionController(Controller):
    path = "/projects/{project:str}/connections"
    tags = ["connections"]
    dependencies = {"connections": Provide(ConnectionService, sync_to_thread=False)}

    @get(guards=[Requires(Scope.CONNECTION_READ)])
    async def connection_list(self, current_project: m.Project, connections: ConnectionService) -> s.ConnectionList:
        """The connections of a project, and the datasets on `main` that use them. A secret shows only its name."""
        used = await connections.users(current_project)
        found = await connections.of_project(current_project)
        return s.ConnectionList([s.Connection.of(item, used_by=used.get(item.name, [])) for item in found])

    @post("/{name:str}", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def connection_set(
        self,
        name: str,
        data: s.ConnectionInput,
        current_project: m.Project,
        connections: ConnectionService,
        db_session: Session,
    ) -> s.Connection:
        """Define a connection and its bindings. A secret that is left out keeps its value."""
        connection = await connections.define(
            current_project, name=name, description=data.description, bindings=data.bindings
        )
        await db_session.commit()
        used = await connections.users(current_project)
        return s.Connection.of(connection, used_by=used.get(name, []))

    @post("/{name:str}/delete", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def connection_delete(
        self, name: str, current_project: m.Project, connections: ConnectionService, db_session: Session
    ) -> Deleted:
        """Delete a connection with its bindings and secrets, also when datasets still use it."""
        await connections.remove(await connections.find(current_project, name))
        await db_session.commit()
        return Deleted()

    @post("/{name:str}/test", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def connection_test(
        self,
        name: str,
        data: s.ConnectionTestInput,
        current_project: m.Project,
        connections: ConnectionService,
        db_session: Session,
    ) -> s.ConnectionTest:
        """List the root of a connection, from a worker."""
        connection = await connections.find(current_project, name)
        result = await connection_test(db_session, current_project, connection, data.kind)
        await db_session.commit()
        return result

    @get("/{name:str}/browse", guards=[Requires(Scope.CONNECTION_USE)])
    async def connection_browse(
        self,
        name: str,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
        prefix: Annotated[str, Parameter(description="Folder, or the start of a table name")] = "",
    ) -> s.EntryList:
        """Files and tables of a connection, for the source form."""
        listing = await task_run(db_session, current_project, env, "browse", connection=name, prefix=prefix)
        return msgspec.convert(listing, s.EntryList)
