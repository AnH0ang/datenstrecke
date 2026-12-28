from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.engine.templates import TEMPLATES
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.projects import project_create, project_delete, project_update
from datenstrecke.projects.services.remotes import remote_push
from datenstrecke.runs.selectors.health import project_health, project_overview_list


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
    """One project, with the git host it is connected to and which old snapshots it keeps."""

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

        updated = project_update(project=project_get(slug=project), data=serializer.validated_data)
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
    """Delete a project with its repository, runs, snapshots and uploads. The body repeats its key to confirm that."""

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
