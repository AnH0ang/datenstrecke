from litestar.concurrency import sync_to_thread
from sqlalchemy import update

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.connections.schemas import ConnectionTest
from datenstrecke.server.domain.flows.tasks import task_run
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError


async def environment_with(project: m.Project, kind: str) -> str:
    """An environment that uses the bindings of a kind: `prod`, or any branch."""
    if kind == "prod":
        return m.PROD
    branches = await sync_to_thread(repositories.branch_names, project.slug)
    others = [name for name in branches if name != m.MAIN]
    if not others:
        raise ApplicationError("Create a branch first. Dev bindings are used on branches", code="no_branch")
    return others[0]


async def connection_test(session: Session, project: m.Project, connection: m.Connection, kind: str) -> ConnectionTest:
    """List the root of a connection from a worker, and remember how it ended."""
    environment, error, entries = await environment_with(project, kind), "", 0
    try:
        listing = await task_run(session, project, environment, "browse", connection=connection.name)
        entries = len(listing["entries"])
    except ApplicationError as failure:
        if failure.code in ("pool_offline", "temporal_offline"):
            # This says nothing about the connection.
            raise
        error = failure.message
    await session.execute(
        update(m.Binding)
        .where(m.Binding.connection_id == connection.id, m.Binding.kind == kind)
        .values(tested_at=now(), test_error=error[:500])
    )
    return ConnectionTest(ok=not error, error=error, entries=entries)
