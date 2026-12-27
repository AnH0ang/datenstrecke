from drf_spectacular.utils import OpenApiParameter
from rest_framework import serializers
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import projects_readable, scope_granted
from datenstrecke.api.base import ROLES, Api
from datenstrecke.engine.templates import TEMPLATES
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project, environment_of
from datenstrecke.projects.selectors import change_get, project_get
from datenstrecke.projects.services import (
    FileWrite,
    branch_create,
    branch_delete,
    branch_update,
    commit_create,
    data_folder,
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

REF = OpenApiParameter("ref", str, description="Branch or commit. main when omitted")
BRANCH = OpenApiParameter("branch", str, required=True)


def ref_of(request: Request) -> str:
    return request.query_params.get("ref") or MAIN


class ProjectSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    description = serializers.CharField()
    remote_url = serializers.CharField()
    remote_synced_at = serializers.DateTimeField(allow_null=True)
    remote_error = serializers.CharField()
    keep_snapshots = serializers.IntegerField()
    keep_days = serializers.IntegerField()
    created_at = serializers.DateTimeField()


class LastRunSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()
    finished_at = serializers.DateTimeField(allow_null=True)
    trigger = serializers.CharField()


class HealthSerializer(serializers.Serializer):
    last_run = LastRunSerializer(allow_null=True)
    failing_checks = serializers.IntegerField()
    waiting = serializers.IntegerField()


class ProjectListApi(Api):
    """The projects that the caller can see, each with the health of `prod`."""

    class OutputSerializer(serializers.Serializer):
        class ProjectRowSerializer(ProjectSerializer):
            health = serializers.SerializerMethodField()

            def get_health(self, project: Project) -> HealthSerializer:
                return HealthSerializer(project_health(project=project)).data  # type: ignore[return-value]

        projects = ProjectRowSerializer(many=True)

    def get(self, request: Request) -> Response:
        projects = projects_readable(user=self.user, token=self.token).order_by("slug")
        return self.answer({"projects": projects})


class ProjectCreateApi(Api):
    scope = Scope.PROJECT_CREATE

    class InputSerializer(serializers.Serializer):
        slug = serializers.RegexField(r"^[a-z][a-z0-9_-]*$", max_length=64)
        description = serializers.CharField(max_length=500, allow_blank=True, default="")
        template = serializers.ChoiceField(choices=list(TEMPLATES), default="empty")
        remote_url = serializers.CharField(max_length=500, allow_blank=True, default="")
        remote_token = serializers.CharField(max_length=1000, allow_blank=True, default="", write_only=True)

    class OutputSerializer(ProjectSerializer):
        pass

    def post(self, request: Request) -> Response:
        return self.answer(project_create(actor=self.user, **self.read(request)))


class ProjectGetApi(Api):
    scope = Scope.PROJECT_READ

    class OutputSerializer(ProjectSerializer):
        pass

    def get(self, request: Request, project: str) -> Response:
        return self.answer(project_get(slug=project))


class HealthGetApi(Api):
    scope = Scope.RUN_READ

    class OutputSerializer(HealthSerializer):
        pass

    def get(self, request: Request, project: str) -> Response:
        return self.answer(project_health(project=project_get(slug=project), environment=self.env))


class ProjectUpdateApi(Api):
    scope = Scope.PROJECT_UPDATE

    class InputSerializer(serializers.Serializer):
        remote_url = serializers.CharField(max_length=500, allow_blank=True, required=False)
        remote_token = serializers.CharField(max_length=1000, required=False, write_only=True)
        keep_snapshots = serializers.IntegerField(min_value=1, max_value=1000, required=False)
        keep_days = serializers.IntegerField(min_value=0, max_value=3650, required=False)

    class OutputSerializer(ProjectSerializer):
        pass

    def post(self, request: Request, project: str) -> Response:
        return self.answer(project_update(project=project_get(slug=project), values=dict(self.read(request))))


class ProjectSyncApi(Api):
    """Push every branch to the connected git host."""

    scope = Scope.PROJECT_UPDATE

    class OutputSerializer(ProjectSerializer):
        pass

    def post(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        remote_push(project=found)
        return self.answer(found)


class ProjectDeleteApi(Api):
    scope = Scope.PROJECT_DELETE

    class InputSerializer(serializers.Serializer):
        confirm = serializers.CharField(help_text="The key of the project")

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        if self.read(request)["confirm"] != project:
            raise serializers.ValidationError({"confirm": f"Write {project} to delete the project"})
        project_delete(project=project_get(slug=project))
        return self.answer({"deleted": True})


class CommitSerializer(serializers.Serializer):
    id = serializers.CharField()
    message = serializers.CharField()
    author = serializers.CharField()
    email = serializers.CharField()
    created_at = serializers.DateTimeField()
    parents = serializers.ListField(child=serializers.CharField())


class BranchListApi(Api):
    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        class BranchSerializer(serializers.Serializer):
            name = serializers.CharField()
            environment = serializers.CharField()
            protected = serializers.BooleanField()
            commit = CommitSerializer()
            ahead = serializers.IntegerField()
            behind = serializers.IntegerField()
            storage = serializers.IntegerField()
            last_built_at = serializers.DateTimeField(allow_null=True)

        branches = BranchSerializer(many=True)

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
        return self.answer({"branches": rows})


class BranchCreateApi(Api):
    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=100)
        start = serializers.CharField(max_length=100, default=MAIN)

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        values = self.read(request)
        return self.answer(
            {"name": values["name"], "commit": branch_create(project=project_get(slug=project), **values)}
        )


class BranchDeleteApi(Api):
    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        branch_delete(project=project_get(slug=project), **self.read(request))
        return self.answer({"deleted": True})


class BranchUpdateApi(Api):
    """Merge `main` into a branch, with the text of the files that had conflicts."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        resolutions = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        return self.answer(
            {"commit": branch_update(project=project_get(slug=project), actor=self.user, **self.read(request))}
        )


class FileSerializer(serializers.Serializer):
    path = serializers.CharField()
    hash = serializers.CharField()
    size = serializers.IntegerField()


class FileListApi(Api):
    scope = Scope.FLOW_READ
    parameters = [REF]

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        files = FileSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        ref = ref_of(request)
        commit = repositories.commit_get(project, ref).id
        return self.answer({"commit": commit, "files": repositories.file_list(project, commit)})


class FlowFileListApi(Api):
    """The text of every flow and of the manifest at once: what the editor opens."""

    scope = Scope.FLOW_READ
    parameters = [REF]

    class OutputSerializer(serializers.Serializer):
        class FlowFileSerializer(serializers.Serializer):
            path = serializers.CharField()
            hash = serializers.CharField()
            content = serializers.CharField()

        commit = serializers.CharField()
        files = FlowFileSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        commit = repositories.commit_get(project, ref_of(request)).id
        hashes = {file.path: file.hash for file in repositories.file_list(project, commit)}
        texts = repositories.files_read(project, commit)
        files = [
            {"path": path, "hash": hashes[path], "content": text}
            for path, text in sorted(texts.items())
            if path == "datenstrecke.yaml" or (path.startswith("flows/") and path.endswith((".yaml", ".yml")))
        ]
        return self.answer({"commit": commit, "files": files})


class FileGetApi(Api):
    scope = Scope.FLOW_READ
    parameters = [REF]

    class OutputSerializer(serializers.Serializer):
        path = serializers.CharField()
        hash = serializers.CharField()
        content = serializers.CharField()

    def get(self, request: Request, project: str, path: str) -> Response:
        content, digest = repositories.file_read(project, ref_of(request), path)
        return self.answer({"path": path, "hash": digest, "content": content})


class CommitListApi(Api):
    scope = Scope.FLOW_READ
    parameters = [REF]

    class OutputSerializer(serializers.Serializer):
        commits = CommitSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        return self.answer({"commits": repositories.commit_list(project, ref_of(request))})


class CommitCreateApi(Api):
    """Validate one or more files and commit them. Each file carries the hash it was based on."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        class FileWriteSerializer(serializers.Serializer):
            path = serializers.CharField(max_length=300)
            content = serializers.CharField(allow_blank=True, allow_null=True, trim_whitespace=False)
            base_hash = serializers.CharField(allow_null=True, default=None)

        branch = serializers.CharField()
        message = serializers.CharField(max_length=2000, allow_blank=True, default="")
        files = FileWriteSerializer(many=True, allow_empty=False)

    class OutputSerializer(serializers.Serializer):
        class CommittedFileSerializer(serializers.Serializer):
            path = serializers.CharField()
            hash = serializers.CharField(allow_null=True)
            content = serializers.CharField(allow_null=True)

        commit = serializers.CharField()
        changed = serializers.BooleanField()
        files = CommittedFileSerializer(many=True)

    def scopes_needed(self, request: Request) -> list[Scope]:
        files = request.data.get("files", []) if isinstance(request.data, dict) else []
        paths = [str(file.get("path", "")) for file in files if isinstance(file, dict)]
        code = [path for path in paths if path_is_code(path)]
        needed = [Scope.FLOW_WRITE] if len(code) < len(paths) or not paths else []
        return [*needed, *([Scope.CODE_WRITE] if code else [])]

    def post(self, request: Request, project: str) -> Response:
        values = self.read(request)
        files = [FileWrite(**file) for file in values.pop("files")]
        return self.answer(commit_create(project=project_get(slug=project), files=files, actor=self.user, **values))


class CommitRevertApi(Api):
    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        commit = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        values = self.read(request)
        if values["branch"] == MAIN:
            raise serializers.ValidationError({"branch": "main changes only through a publish"})
        if not scope_granted(user=self.user, scope=Scope.CODE_WRITE, project=project, environment="", token=self.token):
            changed = repositories.commit_paths(project, values["commit"])
            if any(path_is_code(path) for path in changed):
                self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        commit = repositories.commit_revert(
            project, values["branch"], values["commit"], self.user.label, self.user.email
        )
        return self.answer({"commit": commit})


class FileMergeApi(Api):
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
        return self.answer(file_merge(project=project_get(slug=project), **self.read(request)))


class ChangeGetApi(Api):
    """What a branch brings to `main`."""

    scope = Scope.FLOW_READ
    parameters = [BRANCH]

    class OutputSerializer(serializers.Serializer):
        class FileChangeSerializer(serializers.Serializer):
            path = serializers.CharField()
            status = serializers.ChoiceField(choices=["added", "changed", "removed"])
            before = serializers.CharField(allow_null=True)
            after = serializers.CharField(allow_null=True)

        class NodeChangeSerializer(serializers.Serializer):
            node = serializers.CharField()
            role = serializers.ChoiceField(choices=ROLES)
            flow = serializers.CharField()
            type = serializers.CharField(allow_blank=True, help_text="Type of a transform, or kind of a data node")
            status = serializers.ChoiceField(choices=["added", "changed", "removed"])

        class MergeRequestSerializer(serializers.Serializer):
            title = serializers.CharField()
            description = serializers.CharField()
            author = serializers.CharField(source="author.label")
            created_at = serializers.DateTimeField()

        branch = serializers.CharField()
        base = serializers.CharField()
        head = serializers.CharField()
        ahead = serializers.IntegerField()
        behind = serializers.IntegerField()
        files = FileChangeSerializer(many=True)
        nodes = NodeChangeSerializer(many=True)
        conflicts = serializers.DictField(child=serializers.CharField())
        request = MergeRequestSerializer(allow_null=True)

    def get(self, request: Request, project: str) -> Response:
        branch = request.query_params.get("branch", "")
        if not repositories.branch_exists(project, branch):
            raise serializers.ValidationError({"branch": f"No branch {branch}"})
        return self.answer(change_get(project=project_get(slug=project), branch=branch))


class MergeRequestSetApi(Api):
    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        title = serializers.CharField(max_length=200)
        description = serializers.CharField(allow_blank=True, default="")

    class OutputSerializer(serializers.Serializer):
        title = serializers.CharField()
        description = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        return self.answer(merge_request_set(project=project_get(slug=project), actor=self.user, **self.read(request)))


class UploadListApi(Api):
    """The files of the built-in `project` connection."""

    scope = Scope.CONNECTION_READ

    class OutputSerializer(serializers.Serializer):
        class UploadSerializer(serializers.Serializer):
            name = serializers.CharField()
            size = serializers.IntegerField()

        files = UploadSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        folder = data_folder(project_get(slug=project)) / "uploads"
        files = sorted(folder.iterdir()) if folder.exists() else []
        return self.answer({"files": [{"name": file.name, "size": file.stat().st_size} for file in files]})


class UploadCreateApi(Api):
    scope = Scope.FLOW_WRITE
    parser_classes = [MultiPartParser]

    class InputSerializer(serializers.Serializer):
        file = serializers.FileField()

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        return self.answer({"name": upload_create(project=project_get(slug=project), **self.read(request))})


class UploadDeleteApi(Api):
    scope = Scope.CONNECTION_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        upload_delete(project=project_get(slug=project), **self.read(request))
        return self.answer({"deleted": True})
