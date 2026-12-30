from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.assistant.selectors import language_model_get, language_model_list
from datenstrecke.assistant.services.language_models import (
    language_model_delete,
    language_model_set,
    language_model_test,
)
from datenstrecke.projects.selectors.projects import project_get

TYPES = ["openai", "anthropic"]


class LanguageModelListApi(BaseApi):
    """The language models that the assistant of a project can use, the ones that the installation provides last."""

    scope = Scope.CONNECTION_READ

    class OutputSerializer(serializers.Serializer):
        language_models = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "type": serializers.ChoiceField(choices=[*TYPES, "named"]),
                "config": inline_serializer(
                    fields={
                        "model": serializers.CharField(),
                        "base_url": serializers.CharField(default=""),
                        "provider": serializers.CharField(
                            default="", help_text="Which one it is, for the type `named` of the installation"
                        ),
                    },
                ),
                "secrets": serializers.ListField(child=serializers.CharField(), source="secret_names"),
                "sees_rows": serializers.BooleanField(),
                "provided": serializers.BooleanField(
                    help_text="Whether it comes from the settings of the installation"
                ),
                "tested_at": serializers.DateTimeField(allow_null=True),
                "test_error": serializers.CharField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        found = language_model_list(project=project_get(slug=project))
        data = self.OutputSerializer({"language_models": found}).data
        return Response(data)


class LanguageModelSetApi(BaseApi):
    """Connect a language model. A secret that is left out keeps its value, as long as the address is the same."""

    scope = Scope.CONNECTION_WRITE

    class InputSerializer(serializers.Serializer):
        type = serializers.ChoiceField(choices=TYPES)
        model = serializers.CharField(max_length=200, help_text="The name that the server knows it by")
        base_url = serializers.CharField(max_length=500, allow_blank=True, default="")
        api_key = serializers.CharField(max_length=2000, allow_blank=True, default="", write_only=True)
        headers = serializers.DictField(
            child=serializers.CharField(), default=dict, write_only=True, help_text="Sent with every request"
        )
        sees_rows = serializers.BooleanField(default=False, help_text="Whether rows and values may be sent to it")

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        type = serializers.ChoiceField(choices=TYPES)
        config = inline_serializer(
            fields={
                "model": serializers.CharField(),
                "base_url": serializers.CharField(default=""),
            },
        )
        secrets = serializers.ListField(child=serializers.CharField(), source="secret_names")
        sees_rows = serializers.BooleanField()
        tested_at = serializers.DateTimeField(allow_null=True)
        test_error = serializers.CharField()

    def post(self, request: Request, project: str, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        language_model = language_model_set(
            project=project_get(slug=project),
            name=name,
            type=values["type"],
            config={"model": values["model"], "base_url": values["base_url"]},
            secrets={"api_key": values["api_key"], "headers": values["headers"]},
            sees_rows=values["sees_rows"],
        )
        data = self.OutputSerializer(language_model).data
        return Response(data)


class LanguageModelDeleteApi(BaseApi):
    """Disconnect a language model and forget its secrets. The conversations with it stay."""

    scope = Scope.CONNECTION_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, name: str) -> Response:
        language_model_delete(language_model=language_model_get(project=project_get(slug=project), name=name))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class LanguageModelTestApi(BaseApi):
    """Ask the model to use a tool, which is what the assistant needs it for."""

    scope = Scope.CONNECTION_WRITE

    class OutputSerializer(serializers.Serializer):
        ok = serializers.BooleanField()
        error = serializers.CharField()

    def post(self, request: Request, project: str, name: str) -> Response:
        language_model = language_model_get(project=project_get(slug=project), name=name)
        result = language_model_test(language_model=language_model)
        data = self.OutputSerializer(result).data
        return Response(data)
