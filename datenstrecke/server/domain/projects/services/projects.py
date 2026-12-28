import shutil

import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import select

from datenstrecke.engine.documents import document_dump, document_load
from datenstrecke.engine.flow import MANIFEST
from datenstrecke.engine.formatting import document_format
from datenstrecke.engine.templates import template_get
from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.services.bindings import RoleBindingService
from datenstrecke.server.domain.access.services.roles import RoleService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.domain.connections.services.connections import ConnectionService
from datenstrecke.server.domain.projects.definitions import definition_get
from datenstrecke.server.domain.projects.schemas import ProjectChange, ProjectInput
from datenstrecke.server.domain.projects.services.remotes import remote_check, remote_push
from datenstrecke.server.integrations import repositories
from datenstrecke.server.integrations.store import store_open
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService
from datenstrecke.server.settings import ROOT

logger = structlog.get_logger(__name__)


class ProjectService(BaseService[m.Project], model=m.Project):
    async def make(self, data: ProjectInput, *, actor: m.User) -> m.Project:
        """A project with its first commit, its administrator and the account that its triggers run as."""
        if await self.exists(slug=data.slug):
            raise ApplicationError(f"There is a project {data.slug} already", code="unique", attr="slug")
        project = m.Project(
            slug=data.slug,
            description=data.description,
            remote_url=data.remote_url,
            remote_token=data.remote_token,
            created_by_id=actor.id,
        )
        await self.save(project)
        try:
            await self.fill(project, data, actor)
            await self.describe(project)
            await self.staff(project, actor)
        except BaseException:
            # The database forgets the project by itself, and the disk does not.
            await sync_to_thread(files_delete, project)
            raise
        logger.info("project created", project=data.slug, template=data.template, cloned=bool(data.remote_url))
        return project

    async def fill(self, project: m.Project, data: ProjectInput, actor: m.User) -> None:
        """The first commit: a clone of a remote, or the files of a template with its demo data and connections."""
        if data.remote_url:
            remote_check(data.remote_url)
            await sync_to_thread(repositories.repository_clone, project.slug, data.remote_url, data.remote_token)
            return
        template = template_get(data.template)
        await sync_to_thread(template_commit, project, data, actor)
        connections = ConnectionService(self.session)
        for name, bindings in template.connections(project.data_folder).items():
            await connections.define(project, name=name, description="Demo data", bindings=bindings)

    async def staff(self, project: m.Project, actor: m.User) -> None:
        roles, bindings = RoleService(self.session), RoleBindingService(self.session)
        await bindings.give(await roles.get_one(name="admin"), project=project, user=actor)
        account = await UserService(self.session).add_service_account(project, "trigger")
        await bindings.give(await roles.get_one(name="trigger"), project=project, environments="prod", user=account)

    async def describe(self, project: m.Project) -> None:
        """Take the description from the manifest on `main`."""
        manifest = (await definition_get(project, m.MAIN)).manifest
        if manifest:
            project.description = manifest.description[:500]
            await self.save(project)

    async def change(self, project: m.Project, data: ProjectChange) -> m.Project:
        if data.given.get("remote_url"):
            remote_check(data.given["remote_url"])
        for name, value in data.given.items():
            setattr(project, name, value)
        return await self.save(project)

    async def push(self, project: m.Project) -> None:
        """Copy the branches to the connected git host."""
        # The token is read only here, because everything else has no use for it.
        token = await self.session.scalar(select(m.Project.remote_token).where(m.Project.id == project.id))
        await remote_push(project, token)
        await self.save(project)

    async def remove(self, project: m.Project) -> None:
        """The database takes along everything that belongs to a project. The disk follows after the commit."""
        store = store_open(project.slug)

        async def clean() -> None:
            await sync_to_thread(files_delete, project)
            await sync_to_thread(store.delete, store.root)
            logger.info("project deleted", project=project.slug)

        await self.session.delete(project)
        await self.session.flush()
        self.session.after_commit(clean)

    async def readable(self, principal: Principal, scope: str, environment: str = "") -> list[m.Project]:
        """The projects in which somebody holds a scope."""
        found = select(m.Project).where(principal.projects(scope, environment)).order_by(m.Project.slug)
        return list(await self.session.scalars(found))


def files_delete(project: m.Project) -> None:
    repositories.repository_delete(project.slug)
    shutil.rmtree(project.data_folder, ignore_errors=True)


def template_commit(project: m.Project, data: ProjectInput, actor: m.User) -> None:
    template = template_get(data.template)
    files = template.files(project.slug, source=str(ROOT))
    if data.description:
        manifest = document_load(files[MANIFEST])
        manifest["description"] = data.description
        files[MANIFEST] = document_format(document_dump(manifest))
    repositories.repository_create(project.slug)
    repositories.commit_write(project.slug, m.MAIN, files, "Create the project", actor.label, actor.email)
    template.seed(project.data_folder, project.data_folder / "uploads")
