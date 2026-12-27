from rest_framework import serializers
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import projects_readable, scope_granted
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.engine.flow import MANIFEST, flow_files
from datenstrecke.engine.templates import TEMPLATES
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, environment_of
from datenstrecke.projects.selectors import change_get, project_get
from datenstrecke.projects.services import (
    FileWrite,
    branch_create,
    branch_delete,
    branch_update,
    commit_create,
    commit_revert,
    file_merge,
    merge_request_set,
    path_is_code,
    project_create,
    project_delete,
    project_update,
    remote_push,
    upload_create,
    upload_delete,
)
from datenstrecke.runs.selectors import executions_latest, project_health, storage_used


class ProjectListApi(BaseApi):
    """The projects that the caller can see, each with the health of `prod`."""

    class OutputSerializer(serializers.Serializer):
        projects = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(source="project.id"),
                "slug": serializers.CharField(source="project.slug"),
                "description": serializers.CharField(source="project.description"),
                "remote_url": serializers.CharField(source="project.remote_url"),
                "remote_synced_at": serializers.DateTimeField(source="project.remote_synced_at", allow_null=True),
                "remote_error": serializers.CharField(source="project.remote_error"),
                "keep_snapshots": serializers.IntegerField(source="project.keep_snapshots"),
                "keep_days": serializers.IntegerField(source="project.keep_days"),
                "created_at": serializers.DateTimeField(source="project.created_at"),
                "health": inline_serializer(
                    fields={
                        "last_run": inline_serializer(
                            allow_null=True,
                            fields={
                                "id": serializers.UUIDField(),
                                "status": serializers.CharField(),
                                "created_at": serializers.DateTimeField(),
                                "finished_at": serializers.DateTimeField(allow_null=True),
                                "trigger": serializers.CharField(),
                            },
                        ),
                        "failing_checks": serializers.IntegerField(),
                        "waiting": serializers.IntegerField(),
                    }
                ),
            },
        )

    def get(self, request: Request) -> Response:
        projects = projects_readable(user=request.user, token=request.auth).order_by("slug")
        rows = [{"project": project, "health": project_health(project=project)} for project in projects]
        data = self.OutputSerializer({"projects": rows}).data
        return Response(data)


class ProjectCreateApi(BaseApi):
    scope = Scope.PROJECT_CREATE

    class InputSerializer(serializers.Serializer):
        slug = serializers.RegexField(r"^[a-z][a-z0-9_-]*$", max_length=64)
        description = serializers.CharField(max_length=500, allow_blank=True, default="")
        template = serializers.ChoiceField(choices=list(TEMPLATES), default="empty")
        remote_url = serializers.CharField(max_length=500, allow_blank=True, default="")
        remote_token = serializers.CharField(max_length=1000, allow_blank=True, default="", write_only=True)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        slug = serializers.CharField()
        description = serializers.CharField()
        remote_url = serializers.CharField()
        remote_synced_at = serializers.DateTimeField(allow_null=True)
        remote_error = serializers.CharField()
        keep_snapshots = serializers.IntegerField()
        keep_days = serializers.IntegerField()
        created_at = serializers.DateTimeField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        project = project_create(actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer(project).data
        return Response(data)


class ProjectGetApi(BaseApi):
    scope = Scope.PROJECT_READ

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        slug = serializers.CharField()
        description = serializers.CharField()
        remote_url = serializers.CharField()
        remote_synced_at = serializers.DateTimeField(allow_null=True)
        remote_error = serializers.CharField()
        keep_snapshots = serializers.IntegerField()
        keep_days = serializers.IntegerField()
        created_at = serializers.DateTimeField()

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        data = self.OutputSerializer(found).data
        return Response(data)


class HealthGetApi(BaseApi):
    scope = Scope.RUN_READ

    class OutputSerializer(serializers.Serializer):
        last_run = inline_serializer(
            allow_null=True,
            fields={
                "id": serializers.UUIDField(),
                "status": serializers.CharField(),
                "created_at": serializers.DateTimeField(),
                "finished_at": serializers.DateTimeField(allow_null=True),
                "trigger": serializers.CharField(),
            },
        )
        failing_checks = serializers.IntegerField()
        waiting = serializers.IntegerField()

    def get(self, request: Request, project: str) -> Response:
        health = project_health(project=project_get(slug=project), environment=self.env)
        data = self.OutputSerializer(health).data
        return Response(data)


class ProjectUpdateApi(BaseApi):
    scope = Scope.PROJECT_UPDATE

    class InputSerializer(serializers.Serializer):
        remote_url = serializers.CharField(max_length=500, allow_blank=True, required=False)
        remote_token = serializers.CharField(max_length=1000, required=False, write_only=True)
        keep_snapshots = serializers.IntegerField(min_value=1, max_value=1000, required=False)
        keep_days = serializers.IntegerField(min_value=0, max_value=3650, required=False)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        slug = serializers.CharField()
        description = serializers.CharField()
        remote_url = serializers.CharField()
        remote_synced_at = serializers.DateTimeField(allow_null=True)
        remote_error = serializers.CharField()
        keep_snapshots = serializers.IntegerField()
        keep_days = serializers.IntegerField()
        created_at = serializers.DateTimeField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        updated = project_update(project=project_get(slug=project), values=dict(serializer.validated_data))
        data = self.OutputSerializer(updated).data
        return Response(data)


class ProjectSyncApi(BaseApi):
    """Push every branch to the connected git host."""

    scope = Scope.PROJECT_UPDATE

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        slug = serializers.CharField()
        description = serializers.CharField()
        remote_url = serializers.CharField()
        remote_synced_at = serializers.DateTimeField(allow_null=True)
        remote_error = serializers.CharField()
        keep_snapshots = serializers.IntegerField()
        keep_days = serializers.IntegerField()
        created_at = serializers.DateTimeField()

    def post(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        remote_push(project=found)
        data = self.OutputSerializer(found).data
        return Response(data)


class ProjectDeleteApi(BaseApi):
    scope = Scope.PROJECT_DELETE

    class InputSerializer(serializers.Serializer):
        confirm = serializers.CharField(help_text="The key of the project")

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if serializer.validated_data["confirm"] != project:
            raise serializers.ValidationError({"confirm": f"Write {project} to delete the project"})
        project_delete(project=project_get(slug=project))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class BranchListApi(BaseApi):
    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        branches = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "environment": serializers.CharField(),
                "protected": serializers.BooleanField(),
                "commit": inline_serializer(
                    fields={
                        "id": serializers.CharField(),
                        "message": serializers.CharField(),
                        "author": serializers.CharField(),
                        "email": serializers.CharField(),
                        "created_at": serializers.DateTimeField(),
                        "parents": serializers.ListField(child=serializers.CharField()),
                    }
                ),
                "ahead": serializers.IntegerField(),
                "behind": serializers.IntegerField(),
                "storage": serializers.IntegerField(),
                "last_built_at": serializers.DateTimeField(allow_null=True),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        rows = []
        for branch in repositories.branch_list(project):
            environment = environment_of(branch.name)
            built = [item.finished_at for item in executions_latest(project=found, environment=environment).values()]
            rows.append(
                {
                    "name": branch.name,
                    "environment": environment,
                    "protected": branch.name == MAIN,
                    "commit": branch.commit,
                    "ahead": branch.ahead,
                    "behind": branch.behind,
                    "storage": storage_used(project=found, environment=environment),
                    "last_built_at": max((time for time in built if time), default=None),
                }
            )
        data = self.OutputSerializer({"branches": rows}).data
        return Response(data)


class BranchCreateApi(BaseApi):
    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=100)
        start = serializers.CharField(max_length=100, default=MAIN)

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        commit = branch_create(project=project_get(slug=project), **values)
        data = self.OutputSerializer({"name": values["name"], "commit": commit}).data
        return Response(data)


class BranchDeleteApi(BaseApi):
    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        branch_delete(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class BranchUpdateApi(BaseApi):
    """Merge `main` into a branch, with the text of the files that had conflicts."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        resolutions = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        commit = branch_update(project=project_get(slug=project), actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer({"commit": commit}).data
        return Response(data)


class FileListApi(BaseApi):
    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        files = inline_serializer(
            many=True,
            fields={
                "path": serializers.CharField(),
                "hash": serializers.CharField(),
                "size": serializers.IntegerField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        ref = filters_serializer.validated_data["ref"]
        commit = repositories.commit_get(project, ref).id
        data = self.OutputSerializer({"commit": commit, "files": repositories.file_list(project, commit)}).data
        return Response(data)


class FlowFileListApi(BaseApi):
    """The text of every flow and of the manifest at once: what the editor opens."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        files = inline_serializer(
            many=True,
            fields={
                "path": serializers.CharField(),
                "hash": serializers.CharField(),
                "content": serializers.CharField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        commit = repositories.commit_get(project, filters_serializer.validated_data["ref"]).id
        hashes = {file.path: file.hash for file in repositories.file_list(project, commit)}
        texts = repositories.files_read(project, commit)
        files = [
            {"path": path, "hash": hashes[path], "content": texts[path]}
            for path in [MANIFEST, *flow_files(texts)]
            if path in texts
        ]
        data = self.OutputSerializer({"commit": commit, "files": files}).data
        return Response(data)


class FileGetApi(BaseApi):
    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        path = serializers.CharField()
        hash = serializers.CharField()
        content = serializers.CharField()

    def get(self, request: Request, project: str, path: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        content, digest = repositories.file_read(project, filters_serializer.validated_data["ref"], path)
        data = self.OutputSerializer({"path": path, "hash": digest, "content": content}).data
        return Response(data)


class CommitListApi(BaseApi):
    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        commits = inline_serializer(
            many=True,
            fields={
                "id": serializers.CharField(),
                "message": serializers.CharField(),
                "author": serializers.CharField(),
                "email": serializers.CharField(),
                "created_at": serializers.DateTimeField(),
                "parents": serializers.ListField(child=serializers.CharField()),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        commits = repositories.commit_list(project, filters_serializer.validated_data["ref"])
        data = self.OutputSerializer({"commits": commits}).data
        return Response(data)


class CommitCreateApi(BaseApi):
    """Validate one or more files and commit them. Each file carries the hash it was based on."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        message = serializers.CharField(max_length=2000, allow_blank=True, default="")
        files = inline_serializer(
            many=True,
            allow_empty=False,
            fields={
                "path": serializers.CharField(max_length=300),
                "content": serializers.CharField(allow_blank=True, allow_null=True, trim_whitespace=False),
                "base_hash": serializers.CharField(allow_null=True, default=None),
            },
        )

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        changed = serializers.BooleanField()
        files = inline_serializer(
            many=True,
            fields={
                "path": serializers.CharField(),
                "hash": serializers.CharField(allow_null=True),
                "content": serializers.CharField(allow_null=True),
            },
        )

    def scopes_needed(self, request: Request) -> list[Scope]:
        files = request.data.get("files", []) if isinstance(request.data, dict) else []
        paths = [str(file.get("path", "")) for file in files if isinstance(file, dict)]
        code = [path for path in paths if path_is_code(path)]
        needed = [Scope.FLOW_WRITE] if len(code) < len(paths) or not paths else []
        return [*needed, *([Scope.CODE_WRITE] if code else [])]

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        files = [FileWrite(**file) for file in values.pop("files")]
        commit = commit_create(project=project_get(slug=project), files=files, actor=request.user, **values)
        data = self.OutputSerializer(commit).data
        return Response(data)


class CommitRevertApi(BaseApi):
    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        commit = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        if not scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        ):
            changed = repositories.commit_paths(project, values["commit"])
            if any(path_is_code(path) for path in changed):
                self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        commit = commit_revert(project=project_get(slug=project), actor=request.user, **values)
        data = self.OutputSerializer({"commit": commit}).data
        return Response(data)


class FileMergeApi(BaseApi):
    """Merge an edit that was based on an older version with the version on the branch."""

    scope = Scope.FLOW_READ

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        path = serializers.CharField()
        base_hash = serializers.CharField(allow_null=True)
        content = serializers.CharField(trim_whitespace=False)

    class OutputSerializer(serializers.Serializer):
        content = serializers.CharField()
        conflict = serializers.BooleanField()
        base_hash = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        merged = file_merge(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer(merged).data
        return Response(data)


class ChangeGetApi(BaseApi):
    """What a branch brings to `main`."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        branch = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        base = serializers.CharField()
        head = serializers.CharField()
        ahead = serializers.IntegerField()
        behind = serializers.IntegerField()
        files = inline_serializer(
            many=True,
            fields={
                "path": serializers.CharField(),
                "status": serializers.ChoiceField(choices=["added", "changed", "removed"]),
                "before": serializers.CharField(allow_null=True),
                "after": serializers.CharField(allow_null=True),
            },
        )
        nodes = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "role": serializers.ChoiceField(choices=ROLES),
                "flow": serializers.CharField(),
                "type": serializers.CharField(allow_blank=True, help_text="Type of a transform, or kind of a dataset"),
                "status": serializers.ChoiceField(choices=["added", "changed", "removed"]),
            },
        )
        conflicts = serializers.DictField(child=serializers.CharField())
        request = inline_serializer(
            allow_null=True,
            fields={
                "title": serializers.CharField(),
                "description": serializers.CharField(),
                "author": serializers.CharField(source="author.label"),
                "created_at": serializers.DateTimeField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        branch = filters_serializer.validated_data["branch"]
        if not repositories.branch_exists(project, branch):
            raise serializers.ValidationError({"branch": f"No branch {branch}"})
        change = change_get(project=project_get(slug=project), branch=branch)
        data = self.OutputSerializer(change).data
        return Response(data)


class MergeRequestSetApi(BaseApi):
    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        title = serializers.CharField(max_length=200)
        description = serializers.CharField(allow_blank=True, default="")

    class OutputSerializer(serializers.Serializer):
        title = serializers.CharField()
        description = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        merge_request = merge_request_set(
            project=project_get(slug=project), actor=request.user, **serializer.validated_data
        )
        data = self.OutputSerializer(merge_request).data
        return Response(data)


class UploadListApi(BaseApi):
    """The files of the built-in `project` connection."""

    scope = Scope.CONNECTION_READ

    class OutputSerializer(serializers.Serializer):
        files = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "size": serializers.IntegerField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        folder = project_get(slug=project).data_folder / "uploads"
        files = sorted(folder.iterdir()) if folder.exists() else []
        data = self.OutputSerializer(
            {"files": [{"name": file.name, "size": file.stat().st_size} for file in files]}
        ).data
        return Response(data)


class UploadCreateApi(BaseApi):
    scope = Scope.FLOW_WRITE
    parser_classes = [MultiPartParser]

    class InputSerializer(serializers.Serializer):
        file = serializers.FileField()

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        name = upload_create(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer({"name": name}).data
        return Response(data)


class UploadDeleteApi(BaseApi):
    scope = Scope.CONNECTION_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        upload_delete(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)
