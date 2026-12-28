from litestar import Controller, get
from litestar.di import Provide

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.projects import schemas as s
from datenstrecke.server.domain.projects.services.projects import ProjectService
from datenstrecke.server.domain.runs.queries.health import health_read
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted


class ProjectController(Controller):
    path = "/projects"
    tags = ["projects"]
    dependencies = {"projects": Provide(ProjectService, sync_to_thread=False)}

    @get()
    async def project_list(self, projects: ProjectService, principal: Principal, db_session: Session) -> s.ProjectList:
        """The projects that the caller can see, each with the health of `prod`."""
        found = await projects.readable(principal, Scope.PROJECT_READ)
        health = await health_read(db_session, [project.id for project in found], m.PROD)
        return s.ProjectList([s.ProjectRow.of(project, health=health[project.id]) for project in found])

    @post("/create", guards=[Requires(Scope.PROJECT_CREATE)])
    async def project_create(
        self, data: s.ProjectInput, projects: ProjectService, principal: Principal, db_session: Session
    ) -> s.Project:
        """Create a project from a template or from a git repository. The caller becomes its administrator."""
        project = await projects.make(data, actor=principal.user)
        await db_session.commit()
        return s.Project.of(project)

    @get("/{project:str}", guards=[Requires(Scope.PROJECT_READ)])
    async def project_get(self, current_project: m.Project) -> s.Project:
        """One project, with the git host it is connected to and which old snapshots it keeps."""
        return s.Project.of(current_project)

    @get("/{project:str}/health", guards=[Requires(Scope.RUN_READ)])
    async def health_get(self, current_project: m.Project, env: Environment, db_session: Session) -> s.Health:
        """The last run of an environment, and how many checks fail and approvals wait in it. Warnings do not count."""
        return (await health_read(db_session, [current_project.id], env))[current_project.id]

    @post("/{project:str}/update", guards=[Requires(Scope.PROJECT_UPDATE)])
    async def project_update(
        self, data: s.ProjectChange, current_project: m.Project, projects: ProjectService, db_session: Session
    ) -> s.Project:
        """Change the git host of a project and which old snapshots it keeps. What is left out keeps its value."""
        updated = await projects.change(current_project, data)
        await db_session.commit()
        return s.Project.of(updated)

    @post("/{project:str}/sync", guards=[Requires(Scope.PROJECT_UPDATE)])
    async def project_sync(
        self, current_project: m.Project, projects: ProjectService, db_session: Session
    ) -> s.Project:
        """Push every branch to the connected git host."""
        await projects.push(current_project)
        await db_session.commit()
        return s.Project.of(current_project)

    @post("/{project:str}/delete", guards=[Requires(Scope.PROJECT_DELETE)])
    async def project_delete(
        self, data: s.ProjectConfirm, current_project: m.Project, projects: ProjectService, db_session: Session
    ) -> Deleted:
        """Delete a project with its repository, runs, snapshots and uploads. The body repeats its key to confirm it."""
        if data.confirm != current_project.slug:
            raise ApplicationError(f"Write {current_project.slug} to delete the project", attr="confirm")
        await projects.remove(current_project)
        await db_session.commit()
        return Deleted()
