from django.http import StreamingHttpResponse
from django.utils import timezone
from django.utils.text import format_lazy
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import organization_creatable, scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.models import PROD, Project
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.selectors.remotes import remote_get
from datenstrecke.projects.services.copies import project_copy
from datenstrecke.projects.services.demos import demo_open
from datenstrecke.projects.services.exports import project_export
from datenstrecke.projects.services.projects import project_create, project_delete, project_update
from datenstrecke.projects.services.remotes import remote_sync_now
from datenstrecke.projects.templates import TEMPLATES
from datenstrecke.runs.selectors.health import project_health, project_overview_list


class ProjectListApi(BaseApi):
    """The projects that the caller can see, each with the health of `prod`."""

    class OutputSerializer(serializers.Serializer):
        projects = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(source="project.id"),
                "slug": serializers.CharField(source="project.slug"),
                "organization": serializers.CharField(source="project.organization.slug"),
                "description": serializers.CharField(source="project.description"),
                "remote_url": serializers.CharField(source="project.remote_url"),
                "remote_synced_at": serializers.DateTimeField(source="project.remote_synced_at", allow_null=True),
                "remote_error": serializers.CharField(source="project.remote_error"),
                "keep_snapshots": serializers.IntegerField(source="project.keep_snapshots"),
                "keep_days": serializers.IntegerField(source="project.keep_days"),
                "created_at": serializers.DateTimeField(source="project.created_at"),
                "demo": serializers.BooleanField(source="project.demo"),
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
        projects = project_overview_list(user=request.user, token=request.auth)
        data = self.OutputSerializer({"projects": projects}).data
        return Response(data)


class ProjectCreateApi(BaseApi):
    """Create a project from a template or from a git repository. The caller becomes its administrator."""

    scope = Scope.PROJECT_CREATE

    class InputSerializer(serializers.Serializer):
        slug = serializers.RegexField(r"^[a-z][a-z0-9_-]*$", max_length=64)
        description = serializers.CharField(max_length=500, allow_blank=True, default="")
        template = serializers.ChoiceField(choices=list(TEMPLATES), default="empty")
        remote_url = serializers.CharField(max_length=500, allow_blank=True, default="")
        remote_token = serializers.CharField(max_length=1000, allow_blank=True, default="", write_only=True)
        organization = serializers.CharField(
            max_length=48,
            default="",
            help_text="Where it belongs. By default, the first one that lets the caller create it",
        )

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        slug = serializers.CharField()
        description = serializers.CharField()
        remote_url = serializers.CharField()
        remote_kind = serializers.CharField(help_text="Empty if the address says it")
        remote_pull = serializers.BooleanField(help_text="Whether commits of the git host come here as well")
        remote_synced_at = serializers.DateTimeField(allow_null=True)
        remote_error = serializers.CharField()
        keep_snapshots = serializers.IntegerField()
        keep_days = serializers.IntegerField()
        created_at = serializers.DateTimeField()

    def scopes_needed(self, request: Request) -> list[Scope]:
        """The scope counts in the organization, which only the body names."""
        return []

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        place = organization_creatable(user=request.user, token=request.auth, slug=values.pop("organization"))
        if place is None:
            self.permission_denied(request, message=f"Missing scope {self.scope}")
        project = project_create(actor=request.user, organization=place, **values)
        data = self.OutputSerializer(project).data
        return Response(data)


class DemoOpenApi(BaseApi):
    """The demo project of the caller. The first call creates it from the churn example and builds it in `prod`."""

    scope = Scope.PROJECT_CREATE

    class OutputSerializer(serializers.Serializer):
        slug = serializers.CharField()

    def scopes_needed(self, request: Request) -> list[Scope]:
        """The scope counts in the organization, and any will do."""
        return []

    def post(self, request: Request) -> Response:
        place = organization_creatable(user=request.user, token=request.auth)
        if place is None:
            self.permission_denied(request, message=f"Missing scope {self.scope}")
        project = demo_open(actor=request.user, organization=place)
        data = self.OutputSerializer(project).data
        return Response(data)


class ProjectGetApi(BaseApi):
    """One project, with the git host it is connected to and which old snapshots it keeps."""

    scope = Scope.PROJECT_READ

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        slug = serializers.CharField()
        description = serializers.CharField()
        remote_url = serializers.CharField()
        remote_kind = serializers.CharField(help_text="Empty if the address says it")
        remote_pull = serializers.BooleanField(help_text="Whether commits of the git host come here as well")
        remote_synced_at = serializers.DateTimeField(allow_null=True)
        remote_error = serializers.CharField()
        keep_snapshots = serializers.IntegerField()
        keep_days = serializers.IntegerField()
        created_at = serializers.DateTimeField()
        demo = serializers.BooleanField(help_text="Whether a newcomer looks around in it")

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        data = self.OutputSerializer(found).data
        return Response(data)


class HealthGetApi(BaseApi):
    """The last run of an environment, and how many checks fail and approvals wait in it. Warnings are not counted."""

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
    """Change the git host of a project and which old snapshots it keeps. What is left out keeps its value."""

    scope = Scope.PROJECT_UPDATE

    class InputSerializer(serializers.Serializer):
        remote_url = serializers.CharField(max_length=500, allow_blank=True, required=False)
        remote_token = serializers.CharField(max_length=1000, required=False, write_only=True)
        remote_kind = serializers.ChoiceField(
            choices=Project.RemoteKind.choices, required=False, help_text="Whose API takes the checks of a commit"
        )
        remote_pull = serializers.BooleanField(
            required=False, help_text="Whether commits of the git host come here as well, also the ones on `main`"
        )
        keep_snapshots = serializers.IntegerField(min_value=1, max_value=1000, required=False)
        keep_days = serializers.IntegerField(min_value=0, max_value=3650, required=False)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        slug = serializers.CharField()
        description = serializers.CharField()
        remote_url = serializers.CharField()
        remote_kind = serializers.CharField(help_text="Empty if the address says it")
        remote_pull = serializers.BooleanField(help_text="Whether commits of the git host come here as well")
        remote_synced_at = serializers.DateTimeField(allow_null=True)
        remote_error = serializers.CharField()
        keep_snapshots = serializers.IntegerField()
        keep_days = serializers.IntegerField()
        created_at = serializers.DateTimeField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        updated = project_update(project=project_get(slug=project), data=serializer.validated_data)
        data = self.OutputSerializer(updated).data
        return Response(data)


class ProjectCopyApi(BaseApi):
    """Create a project from the files and the history of another one. The caller becomes its administrator.

    It takes the scope to create projects, and `flow:read` and `connection:read` in the project that is copied. The
    caller can read everything in the copy, so taking the data along needs `dataset:export` in `prod` as well.
    """

    scope = Scope.PROJECT_CREATE

    class InputSerializer(serializers.Serializer):
        slug = serializers.RegexField(r"^[a-z][a-z0-9_-]*$", max_length=64)
        description = serializers.CharField(max_length=500, allow_blank=True, default="")
        data = serializers.BooleanField(
            default=False, help_text="Whether to copy the uploaded files and the folders of `local` connections"
        )

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField(source="project.id")
        slug = serializers.CharField(source="project.slug")
        description = serializers.CharField(source="project.description")
        without_secrets = serializers.ListField(
            child=serializers.CharField(), help_text="Connections that need their secrets again"
        )
        paused = serializers.ListField(child=serializers.CharField(), help_text="Triggers that wait to be resumed")
        not_shared = serializers.ListField(
            child=serializers.CharField(),
            help_text="Datasets of other projects, as `PROJECT/DATASET`, that are shared with the original by its name",
        )
        refused = serializers.ListField(
            child=serializers.CharField(),
            help_text="Connections that lead to a shared one, which an administrator has to let the copy use",
        )

    def scopes_needed(self, request: Request) -> list[Scope]:
        return [Scope.FLOW_READ, Scope.CONNECTION_READ]

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        # A role in the project that is copied says nothing about creating one.
        source, caller = project_get(slug=project), {"user": request.user, "token": request.auth}
        # Next to the original, or else wherever the caller may.
        place = organization_creatable(**caller, slug=source.organization.slug) or organization_creatable(**caller)
        if place is None:
            self.permission_denied(request, message=f"Missing scope {self.scope}")
        export = Scope.DATASET_EXPORT
        if values["data"] and not scope_granted(**caller, scope=export, project=project, environment=PROD):
            self.permission_denied(request, message=f"Missing scope {export}")
        copied = project_copy(source=source, actor=request.user, organization=place, **values)
        data = self.OutputSerializer(copied).data
        return Response(data)


class RemoteGetApi(BaseApi):
    """What keeps the branches here and on the git host from being the same."""

    scope = Scope.PROJECT_READ

    class OutputSerializer(serializers.Serializer):
        checks = serializers.BooleanField(help_text="Whether the git host gets the result of the check of each branch")
        problems = inline_serializer(
            many=True,
            fields={"branch": serializers.CharField(source="name"), "problem": serializers.CharField(source="text")},
        )

    def get(self, request: Request, project: str) -> Response:
        data = self.OutputSerializer(remote_get(project=project_get(slug=project))).data
        return Response(data)


class ProjectSyncApi(BaseApi):
    """Bring the branches here and on the connected git host together, and try again what did not work before."""

    scope = Scope.PROJECT_UPDATE

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        slug = serializers.CharField()
        description = serializers.CharField()
        remote_url = serializers.CharField()
        remote_kind = serializers.CharField(help_text="Empty if the address says it")
        remote_pull = serializers.BooleanField(help_text="Whether commits of the git host come here as well")
        remote_synced_at = serializers.DateTimeField(allow_null=True)
        remote_error = serializers.CharField()
        keep_snapshots = serializers.IntegerField()
        keep_days = serializers.IntegerField()
        created_at = serializers.DateTimeField()

    def post(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        remote_sync_now(project=found)
        data = self.OutputSerializer(found).data
        return Response(data)


class ProjectExportApi(BaseApi):
    """Everything of a project as a ZIP file: the repository, its files, what each environment holds, the models, and
    the history. Secrets are left out.

    It takes the scopes to change the project, to read its members, connections and log, and to download the rows of
    every environment.
    """

    scope = Scope.PROJECT_UPDATE
    audited = True
    responses = {(200, "application/zip"): OpenApiTypes.BINARY}

    def get(self, request: Request, project: str) -> StreamingHttpResponse:
        needed = [(scope, "") for scope in (Scope.MEMBER_READ, Scope.CONNECTION_READ, Scope.AUDIT_READ)]
        # `prod`, and every branch.
        needed += [(Scope.DATASET_EXPORT, environment) for environment in (PROD, "dev")]
        for scope, environment in needed:
            if not scope_granted(
                user=request.user, scope=scope, project=project, environment=environment, token=request.auth
            ):
                self.permission_denied(request, message=f"Missing scope {scope}")
        pieces = project_export(project=project_get(slug=project))
        response = StreamingHttpResponse(pieces, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="{project}-{timezone.localdate()}.zip"'
        return response


class ProjectDeleteApi(BaseApi):
    """Delete a project with its repository, runs, snapshots and uploads. The body repeats its key to confirm that."""

    scope = Scope.PROJECT_DELETE

    class InputSerializer(serializers.Serializer):
        confirm = serializers.CharField(help_text="The key of the project")
        despite_readers = serializers.BooleanField(
            default=False, help_text="Also if other projects read its shared datasets. Their builds fail afterwards"
        )

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if serializer.validated_data["confirm"] != project:
            raise serializers.ValidationError(
                {"confirm": format_lazy(_("Write {project} to delete the project"), project=project)}
            )
        project_delete(project=project_get(slug=project), despite_readers=serializer.validated_data["despite_readers"])
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)
