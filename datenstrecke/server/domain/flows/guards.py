from litestar.concurrency import sync_to_thread

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.guards import permission_check
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.projects.files import code_is_new


async def overrides_allowed(
    principal: Principal, project: m.Project, environment: str, overrides: dict[str, str]
) -> None:
    """A check runs the code of python transforms, so trying code out takes the same scope as saving it."""
    if not overrides or principal.holds(Scope.CODE_WRITE, project.slug):
        return
    if await sync_to_thread(code_is_new, project.slug, [m.branch_of(environment)], overrides):
        permission_check(principal, Scope.CODE_WRITE, project.slug)
