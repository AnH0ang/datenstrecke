from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.models import PROD
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.services.contracts import contract_get
from datenstrecke.runs.services.publishing import branch_publish


class ContractGetApi(BaseApi):
    """What a branch does to the datasets that are certified on `main` or shared with other projects there: columns that
    go away or get another type, and projects that may no longer read them.

    If there is anything, somebody who has no commit on the branch has to approve it before it can be published. It
    takes the scope `dataset:read` in `prod`.
    """

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        branch = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        breaches = inline_serializer(
            many=True,
            fields={
                "dataset": serializers.CharField(),
                "column": serializers.CharField(allow_blank=True, help_text="Empty if the whole dataset goes away"),
                "before": serializers.CharField(allow_blank=True, help_text="Its type in `prod`"),
                "after": serializers.CharField(allow_blank=True, help_text="Its new type. Empty if it goes away"),
                "certified": serializers.BooleanField(source="promise.certified"),
                "readers": serializers.ListField(
                    child=serializers.CharField(), source="promise.readers", help_text="The projects that read it"
                ),
                "unshared": serializers.BooleanField(help_text="It stays, and these projects may no longer read it"),
            },
        )
        unknown = serializers.ListField(
            child=serializers.CharField(),
            help_text="Datasets whose new columns nobody can tell before the branch has built them",
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)
        if not scope_granted(
            user=request.user, scope=Scope.DATASET_READ, project=project, environment=PROD, token=request.auth
        ):
            self.permission_denied(request, message=f"Missing scope {Scope.DATASET_READ} in {PROD}")

        contract = contract_get(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer(contract).data
        return Response(data)


class BranchPublishApi(BaseApi):
    """Merge a branch into `main`, after its flow tests and its check with the connections of `prod` pass.

    Somebody who has no commit on the branch has to approve it first if the project asks for it, or if a certified
    dataset loses a column.
    """

    scope = Scope.FLOW_PUBLISH

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        build = serializers.BooleanField(default=False, help_text="Build prod afterwards")
        unreviewed = serializers.BooleanField(
            default=False, help_text="Without the approval that is missing. Takes the scope `instance:admin`"
        )

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        run = serializers.UUIDField(allow_null=True)
        missing = serializers.ListField(
            child=serializers.CharField(),
            help_text="Projects that the files name in `shared` or in a dataset, and that do not exist",
        )

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        self.audit_target = f"{values['branch']} without a review" if values["unreviewed"] else values["branch"]
        needed = [
            *([Scope.FLOW_RUN, Scope.CONNECTION_USE] if values["build"] else []),
            *([Scope.INSTANCE_ADMIN] if values["unreviewed"] else []),
        ]
        for scope in needed:
            if not scope_granted(user=request.user, scope=scope, project=project, environment=PROD, token=request.auth):
                self.permission_denied(request, message=f"Missing scope {scope}")
        published = branch_publish(project=project_get(slug=project), actor=request.user, **values)
        run = published.run.id if published.run else None
        data = self.OutputSerializer({"commit": published.commit, "run": run, "missing": published.missing}).data
        return Response(data)
