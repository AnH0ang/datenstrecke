"""What every handler can ask for by name."""

from litestar import Request
from litestar.params import FromPath

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.projects.services.projects import ProjectService


async def principal_provide(request: Request) -> Principal | None:
    """Who asks. Only an operation that is `public` can get None."""
    return request.scope.get("user")


async def project_provide(project: FromPath[str], db_session: Session) -> m.Project:
    """The project that the address names."""
    return await ProjectService(db_session).get_one(slug=project)
