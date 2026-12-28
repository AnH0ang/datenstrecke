from collections.abc import AsyncIterator
from typing import Annotated

from litestar import Controller, Request, get
from litestar.params import Parameter
from litestar.response import Stream

from datenstrecke.server import config
from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.schemas import AuditPage
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.access.services.audit import entries_export, entries_find
from datenstrecke.server.lib.openapi import file_answer
from datenstrecke.server.lib.pagination import Cursor, Limit, page_read

Search = Annotated[str, Parameter(description="Part of a principal, an operation or a target")]
LINES = "application/x-ndjson"


class AuditController(Controller):
    tags = ["access"]

    @get("/projects/{project:str}/audit", guards=[Requires(Scope.AUDIT_READ)])
    async def audit_list(
        self,
        request: Request,
        project: str,
        db_session: Session,
        search: Search = "",
        cursor: Cursor = "",
        limit: Limit = 50,
    ) -> AuditPage:
        """The audit log of a project, newest entry first. It also holds what was refused or has failed."""
        found = entries_find(project=project, search=search)
        return await page_read(db_session, found, m.AuditEntry, AuditPage, request=request, cursor=cursor, limit=limit)

    @get("/instance/audit", guards=[Requires(Scope.INSTANCE_ADMIN)])
    async def instance_audit_list(
        self, request: Request, db_session: Session, search: Search = "", cursor: Cursor = "", limit: Limit = 50
    ) -> AuditPage:
        """The audit log of the instance and of every project, newest entry first."""
        found = entries_find(search=search)
        return await page_read(db_session, found, m.AuditEntry, AuditPage, request=request, cursor=cursor, limit=limit)

    @get(
        "/projects/{project:str}/audit/export",
        guards=[Requires(Scope.AUDIT_READ)],
        audited=True,
        answer=file_answer(LINES, binary=False),
    )
    async def audit_export(self, project: str) -> Stream:
        """The log of a project as JSON lines."""
        lines: AsyncIterator[bytes] = entries_export(config.alchemy.open(), project)
        name = {"Content-Disposition": f'attachment; filename="{project}-audit.jsonl"'}
        return Stream(lines, media_type=LINES, headers=name)
