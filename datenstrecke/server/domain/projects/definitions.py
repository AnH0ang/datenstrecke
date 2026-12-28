"""The parsed files of projects. Parsing runs no project code."""

from functools import lru_cache

from litestar.concurrency import sync_to_thread

from datenstrecke.engine.loading import project_load
from datenstrecke.engine.project import Project as Definition
from datenstrecke.server.db import models as m
from datenstrecke.server.integrations import repositories


@lru_cache(maxsize=32)
def definition_load(slug: str, commit: str) -> Definition:
    """A commit never changes, so it is parsed once in each process. Everybody shares the result and only reads it."""
    return project_load(repositories.files_read(slug, commit))


def definition_at(slug: str, ref: str) -> Definition:
    return definition_load(slug, repositories.commit_get(slug, ref).id)


async def definition_get(project: m.Project, ref: str) -> Definition:
    """The project at a branch or commit."""
    return await sync_to_thread(definition_at, project.slug, ref)


async def environment_commit(project: m.Project, environment: str) -> str:
    return (await sync_to_thread(repositories.commit_get, project.slug, m.branch_of(environment))).id
