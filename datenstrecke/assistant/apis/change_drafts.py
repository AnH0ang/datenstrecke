from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.assistant.selectors import language_model_get
from datenstrecke.assistant.services.change_drafts import change_draft_create
from datenstrecke.projects.models import environment_of
from datenstrecke.projects.selectors.projects import project_get


class ChangeDraftCreateApi(BaseApi):
    """Let a language model write the title and the description of a branch, out of what the branch changes.

    Nothing is saved. The answer also holds the facts that the model got.
    """

    scope = Scope.ASSISTANT_USE

    class InputSerializer(serializers.Serializer):
        language_model = serializers.CharField()
        branch = serializers.CharField()
        about = serializers.CharField(
            allow_blank=True,
            default="",
            max_length=20_000,
            help_text="What else the model should know, such as columns that go away",
        )

    class OutputSerializer(serializers.Serializer):
        title = serializers.CharField()
        description = serializers.CharField(allow_blank=True)
        sent = serializers.CharField(help_text="The facts, as the model got them")
        usage = inline_serializer(
            help_text="Tokens, as the model counts them",
            fields={
                "input": serializers.IntegerField(),
                "output": serializers.IntegerField(),
                "cached": serializers.IntegerField(help_text="Part of the input"),
                "unreported": serializers.IntegerField(help_text="Steps for which the model gave no number"),
            },
        )

    def scopes_needed(self, request: Request) -> list[Scope]:
        return [Scope.ASSISTANT_USE, Scope.FLOW_READ]

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values, found = serializer.validated_data, project_get(slug=project)
        self.audit_target = values["branch"]
        language_model = language_model_get(project=found, name=values.pop("language_model"))
        may_see = scope_granted(
            user=request.user,
            scope=Scope.DATASET_PREVIEW,
            project=project,
            environment=environment_of(values["branch"]),
            token=request.auth,
        )
        draft = change_draft_create(
            project=found, language_model=language_model, sees_rows=language_model.sees_rows and may_see, **values
        )
        data = self.OutputSerializer(draft).data
        return Response(data)
