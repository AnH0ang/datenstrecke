import re

import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.db.models.notebook_session import SessionStatus
from datenstrecke.server.domain.notebooks.schemas import NotebookInput
from datenstrecke.server.domain.projects.schemas import FileWrite
from datenstrecke.server.domain.projects.services.commits import commit_create, path_check
from datenstrecke.server.integrations import repositories, temporal
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)

EMPTY = """import marimo

app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    import datenstrecke as ds

    return ds, mo


@app.cell
def _({arguments}):
    {body}
    return


if __name__ == "__main__":
    app.run()
"""


async def notebook_create(project: m.Project, data: NotebookInput, *, actor: m.User) -> str:
    """A new notebook, empty or with a dataset already loaded."""
    path = path_check(f"notebooks/{data.name}.py")
    body = f'ds.dataset("{data.dataset}").collect()' if data.dataset else f'mo.md("# {data.name}")'
    text = EMPTY.format(arguments="ds" if data.dataset else "mo", body=body)
    message = f"Add the notebook {data.name}"
    await commit_create(project, branch=data.branch, message=message, files=[FileWrite(path, text)], actor=actor)
    return path


class NotebookSessionService(BaseService[m.NotebookSession], model=m.NotebookSession):
    """Notebooks that somebody has open."""

    async def opened(self, project: m.Project, environment: str) -> list[m.NotebookSession]:
        found = select(m.NotebookSession).where(
            m.NotebookSession.project_id == project.id,
            m.NotebookSession.environment == environment,
            m.NotebookSession.status.in_(m.OPEN),
        )
        return list(await self.session.scalars(found.options(joinedload(m.NotebookSession.owner))))

    async def behind(self, uri: str, user: m.User) -> m.NotebookSession | None:
        """The running session behind an address, if it belongs to the user."""
        found = re.match(r"/notebooks/([0-9a-f-]{36})(/|\?|$)", uri)
        if not found:
            return None
        return await self.session.scalar(
            select(m.NotebookSession).where(
                m.NotebookSession.id == found[1],
                m.NotebookSession.owner_id == user.id,
                m.NotebookSession.status.in_(m.OPEN),
                m.NotebookSession.address != "",
            )
        )

    async def start(self, project: m.Project, environment: str, path: str, *, actor: m.User) -> m.NotebookSession:
        """Open a notebook after the commit. If it is open already, that session goes on."""
        await sync_to_thread(repositories.file_read, project.slug, m.branch_of(environment), path)
        running = next(
            (
                session
                for session in await self.opened(project, environment)
                if session.path == path and session.owner_id == actor.id
            ),
            None,
        )
        if running:
            return running
        session = m.NotebookSession(project=project, environment=environment, path=path[:300], owner=actor)
        await self.save(session)
        self.session.after_commit(lambda: self.launch(session))
        return session

    async def launch(self, session: m.NotebookSession) -> None:
        try:
            await temporal.workflow_start(
                "notebook", str(session.id), id=f"notebook:{session.id}", pool=temporal.INTERACTIVE
            )
        except ApplicationError as error:
            # Without this the session counts as open for ever, and nobody can start another one.
            await self.end(session, "failed", error=error.message)
            raise

    async def stop(self, session: m.NotebookSession) -> None:
        if session.status not in m.OPEN:
            raise ApplicationError("The session has already stopped", code="session_ended")
        await self.session.commit()
        await temporal.workflow_cancel(f"notebook:{session.id}")

    async def end(
        self, session: m.NotebookSession, status: SessionStatus, *, error: str = "", commit: str = ""
    ) -> None:
        """Write down how a session ended, at once."""
        session.status, session.error, session.commit = status, error[:500], commit
        session.ended_at, session.address = now(), ""
        await self.session.commit()
        log = logger.bind(session=str(session.id), project=session.project.slug, status=status)
        if error:
            log.warning("notebook session ended", error=session.error)
        else:
            log.info("notebook session ended")
