from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.documents.markdown import markdown_write
from datenstrecke.registry.documents.page import page_write
from datenstrecke.registry.selectors.cards import model_card_document
from datenstrecke.registry.selectors.versions import model_version_get
from datenstrecke.registry.services.cards import model_card_set
from datenstrecke.registry.services.notes import model_note_set


class ModelCardSetApi(BaseApi):
    """Say what a model is for and where it must not be used."""

    scope = Scope.MODEL_WRITE

    class InputSerializer(serializers.Serializer):
        purpose = serializers.CharField(allow_blank=True, max_length=10_000)
        limitations = serializers.CharField(allow_blank=True, max_length=10_000)
        contact = serializers.CharField(allow_blank=True, max_length=200)

    class OutputSerializer(serializers.Serializer):
        purpose = serializers.CharField(allow_blank=True)
        limitations = serializers.CharField(allow_blank=True)
        contact = serializers.CharField(allow_blank=True)
        editor = serializers.CharField(allow_blank=True)
        updated_at = serializers.DateTimeField(allow_null=True)

    def post(self, request: Request, project: str, node: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        card = model_card_set(
            project=project_get(slug=project), node=node, actor=request.user, **serializer.validated_data
        )
        data = self.OutputSerializer(card).data
        return Response(data)


class ModelCardExportApi(BaseApi):
    """The card of one version with its metrics, its data and what people wrote, as Markdown and as a page to print."""

    scope = Scope.MODEL_READ

    class OutputSerializer(serializers.Serializer):
        markdown = serializers.CharField()
        html = serializers.CharField(help_text="A page that needs nothing else, with the curves of the evaluation")

    def get(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        document = model_card_document(project=project_get(slug=project), node=node, fingerprint=fingerprint)
        data = self.OutputSerializer({"markdown": markdown_write(document), "html": page_write(document)}).data
        return Response(data)


class ModelNoteSetApi(BaseApi):
    """Write a note about one version, and tag it."""

    scope = Scope.MODEL_WRITE

    class InputSerializer(serializers.Serializer):
        text = serializers.CharField(allow_blank=True, max_length=10_000)
        tags = serializers.ListField(child=serializers.CharField(max_length=40), max_length=20)

    class OutputSerializer(serializers.Serializer):
        text = serializers.CharField(allow_blank=True)
        tags = serializers.ListField(child=serializers.CharField())
        editor = serializers.CharField(allow_blank=True)
        updated_at = serializers.DateTimeField()

    def post(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        snapshot = model_version_get(project=project_get(slug=project), node=node, fingerprint=fingerprint)
        note = model_note_set(snapshot=snapshot, actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer(note).data
        return Response(data)
