from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.changes import change_get
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.merge_requests import merge_request_set
from datenstrecke.projects.services.reviews import branch_approve, review_ask, review_refuse, review_withdraw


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
        review = inline_serializer(
            fields={
                "required": serializers.BooleanField(help_text="As `main` says, whatever the branch says"),
                "missing": serializers.BooleanField(help_text="Nobody has approved the last commit yet"),
                "authors": serializers.ListField(
                    child=serializers.CharField(),
                    help_text="Addresses of everybody with a commit on the branch, also through a token that they made",
                ),
                "nameless": serializers.BooleanField(
                    help_text="A commit does not say which person stands behind it, so nobody can approve the branch"
                ),
                "approvals": inline_serializer(
                    many=True,
                    fields={
                        "reviewer": serializers.CharField(source="approval.reviewer.label"),
                        "comment": serializers.CharField(source="approval.comment"),
                        "commit": serializers.CharField(source="approval.commit"),
                        "created_at": serializers.DateTimeField(source="approval.created_at"),
                        "counts": serializers.BooleanField(help_text="False once there is a newer commit"),
                    },
                ),
                "requests": inline_serializer(
                    many=True,
                    help_text="Who was asked to look at the branch",
                    fields={
                        "reviewer_id": serializers.UUIDField(source="request.reviewer_id"),
                        "reviewer": serializers.CharField(source="request.reviewer.label"),
                        "asked_by": serializers.CharField(source="request.asked_by.label"),
                        "asked_at": serializers.DateTimeField(source="request.asked_at"),
                        "message": serializers.CharField(source="request.message", allow_blank=True),
                        "answer": serializers.ChoiceField(
                            source="request.answer", choices=["", "approved", "changes"], help_text="Empty if none yet"
                        ),
                        "comment": serializers.CharField(source="request.comment", allow_blank=True),
                        "answered_at": serializers.DateTimeField(source="request.answered_at", allow_null=True),
                        "current": serializers.BooleanField(help_text="False once there is a newer commit"),
                    },
                ),
            },
        )

        remote = inline_serializer(
            allow_null=True,
            help_text="The same branch on the git host, if commits come from there",
            fields={
                "pull_request_url": serializers.CharField(allow_blank=True, help_text="Where to open a pull request"),
                "check_error": serializers.CharField(
                    allow_blank=True, help_text="Why the git host did not take the result of the check"
                ),
                "held": inline_serializer(
                    many=True,
                    help_text="Commits of the git host that did not come here",
                    fields={
                        "source": serializers.ChoiceField(choices=["remote", "remote-main"]),
                        "problem": serializers.CharField(),
                        "mergeable": serializers.BooleanField(help_text="A merge into this branch brings them here"),
                        "conflicts": serializers.DictField(child=serializers.CharField()),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        change = change_get(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer(change).data
        return Response(data)


class BranchApproveApi(BaseApi):
    """Approve a branch, so that it can be published. It takes a person who has no commit on it."""

    scope = Scope.FLOW_PUBLISH

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        commit = serializers.CharField(help_text="The last commit of the branch, which was looked at")
        comment = serializers.CharField(allow_blank=True, default="", max_length=2000)

    class OutputSerializer(serializers.Serializer):
        reviewer = serializers.CharField(source="reviewer.label")
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        self.audit_target = f"{values['branch']} at {values['commit'][:7]}"
        approval = branch_approve(project=project_get(slug=project), actor=request.user, **values)
        data = self.OutputSerializer(approval).data
        return Response(data)


class ReviewAskApi(BaseApi):
    """Ask people to look at a branch. They find it in their inbox, and get a mail if the installation can send one."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        reviewers = serializers.ListField(
            child=serializers.UUIDField(), min_length=1, max_length=10, help_text="People who may publish the project"
        )
        message = serializers.CharField(allow_blank=True, default="", max_length=2000)

    class OutputSerializer(serializers.Serializer):
        asked = serializers.IntegerField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        self.audit_target = values["branch"]
        review_ask(project=project_get(slug=project), actor=request.user, **values)
        data = self.OutputSerializer({"asked": len(values["reviewers"])}).data
        return Response(data)


class ReviewWithdrawApi(BaseApi):
    """Take back that somebody should look at a branch."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        reviewer = serializers.UUIDField()

    class OutputSerializer(serializers.Serializer):
        withdrawn = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        self.audit_target = serializer.validated_data["branch"]
        review_withdraw(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer({"withdrawn": True}).data
        return Response(data)


class ReviewRefuseApi(BaseApi):
    """Say what has to change on a branch before it can be published. Only somebody who was asked can do that."""

    scope = Scope.FLOW_PUBLISH

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        commit = serializers.CharField(help_text="The last commit of the branch, which was looked at")
        comment = serializers.CharField(max_length=2000)

    class OutputSerializer(serializers.Serializer):
        reviewer = serializers.CharField(source="reviewer.label")
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        self.audit_target = f"{values['branch']} at {values['commit'][:7]}"
        refused = review_refuse(project=project_get(slug=project), actor=request.user, **values)
        data = self.OutputSerializer(refused).data
        return Response(data)


class MergeRequestSetApi(BaseApi):
    """Open a merge request for a branch, or change the open one. Its text becomes the message of the merge."""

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
