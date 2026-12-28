from litestar import Controller, get
from litestar.concurrency import sync_to_thread
from litestar.params import MultipartBody

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.projects import schemas as s
from datenstrecke.server.domain.projects.services import uploads
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted


class UploadController(Controller):
    """The files of the built-in `project` connection."""

    path = "/projects/{project:str}/uploads"
    tags = ["projects"]

    @get(guards=[Requires(Scope.CONNECTION_READ)])
    async def upload_list(self, current_project: m.Project) -> s.UploadList:
        """The files of the built-in `project` connection."""
        return s.UploadList(await sync_to_thread(uploads.upload_list, current_project))

    @post("/create", guards=[Requires(Scope.FLOW_WRITE)], request_max_body_size=None)
    async def upload_create(self, data: MultipartBody[s.UploadInput], current_project: m.Project) -> s.UploadCreated:
        """Upload a file to the built-in `project` connection. It replaces a file with the same name."""
        return s.UploadCreated(await uploads.upload_create(current_project, data.file))

    @post("/delete", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def upload_delete(self, data: s.UploadDelete, current_project: m.Project) -> Deleted:
        """Delete a file of the built-in `project` connection, also when a dataset still reads it."""
        await sync_to_thread(uploads.upload_delete, current_project, data.name)
        return Deleted()
