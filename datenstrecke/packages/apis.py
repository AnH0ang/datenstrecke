import uuid

from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.packages.models import PackageChange
from datenstrecke.packages.selectors import environment_get, package_change_get, package_change_latest
from datenstrecke.packages.services.changes import package_remove, package_set
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.projects import project_get


class PackageListApi(BaseApi):
    """The Python packages on a branch or commit, and the newest change of them that was started on the branch."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        python = serializers.CharField(help_text="What versions of Python the project allows")
        locked = serializers.BooleanField(help_text="Whether the project has a lockfile")
        packages = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "direct": serializers.BooleanField(help_text="Whether pyproject.toml names it"),
                "locked": serializers.CharField(help_text="The version in the lockfile"),
                "version": serializers.CharField(help_text="What versions pyproject.toml allows"),
                "extras": serializers.ListField(child=serializers.CharField()),
                "needed_by": serializers.ListField(child=serializers.CharField()),
                "engine": serializers.BooleanField(help_text="Whether it runs the project, so that it has to stay"),
            },
        )
        change = inline_serializer(
            allow_null=True,
            fields={
                "id": serializers.UUIDField(),
                "action": serializers.ChoiceField(choices=PackageChange.Action.choices),
                "name": serializers.CharField(),
                "requirement": serializers.CharField(),
                "status": serializers.ChoiceField(choices=PackageChange.Status.choices),
                "active": serializers.BooleanField(),
                "error": serializers.CharField(),
                "log": serializers.CharField(),
                "commit": serializers.CharField(),
                "actor": serializers.CharField(source="actor.label"),
                "created_at": serializers.DateTimeField(),
                "finished_at": serializers.DateTimeField(allow_null=True),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found, ref = project_get(slug=project), filters_serializer.validated_data["ref"]
        environment = environment_get(project=found, ref=ref)
        data = self.OutputSerializer(
            {
                "commit": environment.commit,
                "python": environment.python,
                "locked": environment.locked,
                "packages": environment.packages,
                "change": package_change_latest(project=found, branch=ref),
            }
        ).data
        return Response(data)


class PackageSetApi(BaseApi):
    """Add a package to a branch, or change its version and its extras. A worker locks, installs and commits it."""

    scope = Scope.CODE_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        name = serializers.CharField(max_length=128)
        extras = serializers.ListField(child=serializers.CharField(max_length=64), max_length=50, default=list)
        version = serializers.CharField(
            max_length=200,
            allow_blank=True,
            default="",
            help_text="Such as 2.1 or >=2,<3. Empty takes the newest version that fits the other packages",
        )

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        change = package_set(project=project_get(slug=project), actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer(change).data
        return Response(data)


class PackageRemoveApi(BaseApi):
    """Remove a package from a branch, with everything that only this package needs."""

    scope = Scope.CODE_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        name = serializers.CharField(max_length=128)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        change = package_remove(project=project_get(slug=project), actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer(change).data
        return Response(data)


class PackageChangeGetApi(BaseApi):
    """How far a change of the packages is, with what uv printed. A failed one says why in `error`."""

    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        action = serializers.ChoiceField(choices=PackageChange.Action.choices)
        name = serializers.CharField()
        requirement = serializers.CharField()
        status = serializers.ChoiceField(choices=PackageChange.Status.choices)
        active = serializers.BooleanField()
        error = serializers.CharField()
        log = serializers.CharField()
        commit = serializers.CharField()
        actor = serializers.CharField(source="actor.label")
        created_at = serializers.DateTimeField()
        finished_at = serializers.DateTimeField(allow_null=True)

    def get(self, request: Request, project: str, change: uuid.UUID) -> Response:
        found = package_change_get(project=project_get(slug=project), id=change)
        data = self.OutputSerializer(found).data
        return Response(data)
