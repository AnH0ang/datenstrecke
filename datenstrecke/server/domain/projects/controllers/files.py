from litestar import Controller, get
from litestar.concurrency import sync_to_thread

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.projects import files
from datenstrecke.server.domain.projects import schemas as s
from datenstrecke.server.domain.projects.services.commits import file_merge
from datenstrecke.server.lib.params import Ref
from datenstrecke.server.lib.routes import post


class FileController(Controller):
    path = "/projects/{project:str}"
    tags = ["projects"]
    guards = [Requires(Scope.FLOW_READ)]

    @get("/files")
    async def file_list(self, current_project: m.Project, ref: Ref = m.MAIN) -> s.FileList:
        """The path, hash and size of every file of a branch or commit, without the text."""
        return await sync_to_thread(files.file_list, current_project.slug, ref)

    @get("/files/{path:path}")
    async def file_get(self, current_project: m.Project, path: str, ref: Ref = m.MAIN) -> s.TextFile:
        """The text of one file of a branch or commit, with the hash that a commit of an edit has to carry."""
        return await sync_to_thread(files.file_get, current_project.slug, ref, path.lstrip("/"))

    @get("/flow-files")
    async def flow_file_list(self, current_project: m.Project, ref: Ref = m.MAIN) -> s.TextFileList:
        """The text of every flow and of the manifest at once: what the editor opens."""
        return await sync_to_thread(files.flow_file_list, current_project.slug, ref)

    @post("/files/merge")
    async def file_merge(self, data: s.FileMergeInput, current_project: m.Project) -> s.FileMerged:
        """Merge an edit that was based on an older version with the version on the branch."""
        return await sync_to_thread(
            file_merge, current_project.slug, data.branch, data.path, data.base_hash, data.content
        )
