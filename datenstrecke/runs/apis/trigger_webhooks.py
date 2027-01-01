from typing import Any
from uuid import UUID

from django.urls import reverse
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.throttling import BaseClientThrottle
from datenstrecke.common.utils import get_object
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.models import TriggerWebhook
from datenstrecke.runs.selectors.webhooks import trigger_webhook_get
from datenstrecke.runs.services.webhooks import trigger_webhook_call, trigger_webhook_create, trigger_webhook_delete


class TriggerWebhookCreateApi(BaseApi):
    """Make the address that starts a trigger from outside. It is shown once, and an older one stops to work."""

    scope = Scope.TRIGGER_WRITE

    class OutputSerializer(serializers.Serializer):
        url = serializers.CharField(help_text="The address with its secret, which cannot be read again")
        created_at = serializers.DateTimeField()

    def post(self, request: Request, project: str, name: str) -> Response:
        webhook, secret = trigger_webhook_create(project=project_get(slug=project), name=name, actor=request.user)
        url = request.build_absolute_uri(reverse("api:runs:trigger-webhook-call", args=[webhook.id, secret]))
        data = self.OutputSerializer({"url": url, "created_at": webhook.created_at}).data
        return Response(data)


class TriggerWebhookDeleteApi(BaseApi):
    """Take the address of a trigger back. Calls to it are refused from now on."""

    scope = Scope.TRIGGER_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, name: str) -> Response:
        trigger_webhook_delete(webhook=get_object(TriggerWebhook, project__slug=project, name=name))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class WebhookThrottle(BaseClientThrottle):
    """Calls from one address, right or wrong. Each process of the API counts for itself."""

    rate = "60/min"

    def get_cache_key(self, request: Any, view: Any) -> str:
        return f"webhook:{self.get_ident(request)}"


class TriggerWebhookCallApi(BaseApi):
    """Start the trigger that an address belongs to. The address is all that a caller needs, and starts nothing else.

    The body may set parameters of the project. Anything else in it is ignored.
    """

    public = True
    authentication_classes = []
    throttle_classes = [WebhookThrottle]

    class InputSerializer(serializers.Serializer):
        params = serializers.DictField(default=dict, help_text="Parameters of the project, by name")

    class OutputSerializer(serializers.Serializer):
        run = serializers.UUIDField(source="id")

    def post(self, request: Request, webhook: UUID, secret: str) -> Response:
        # Before the body is read, so that a wrong address costs nothing.
        found = trigger_webhook_get(webhook=webhook, secret=secret)
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        run = trigger_webhook_call(webhook=found, **serializer.validated_data)
        data = self.OutputSerializer(run).data
        return Response(data)
