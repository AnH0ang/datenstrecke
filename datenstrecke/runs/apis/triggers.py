from typing import Any
from uuid import UUID

from django.urls import reverse
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.throttling import BaseClientThrottle
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.models import Run, TriggerWebhook
from datenstrecke.runs.selectors.triggers import trigger_list
from datenstrecke.runs.selectors.webhooks import trigger_webhook_get
from datenstrecke.runs.services.triggers import trigger_pause, trigger_run
from datenstrecke.runs.services.webhooks import (
    trigger_webhook_call,
    trigger_webhook_create,
    trigger_webhook_delete,
)


class TriggerListApi(BaseApi):
    """The triggers in the manifest on `main`, each with its last run and the time of the next one."""

    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        triggers = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "cron": serializers.CharField(help_text="Empty for a trigger without a schedule"),
                "watch": inline_serializer(
                    allow_null=True,
                    fields={
                        "datasets": serializers.ListField(child=serializers.CharField()),
                        "connection": serializers.CharField(allow_null=True),
                        "query": serializers.CharField(allow_null=True),
                        "every": serializers.CharField(),
                    },
                ),
                "after": serializers.CharField(help_text="The trigger that it comes after, or empty"),
                "webhook": serializers.BooleanField(),
                "webhook_address": inline_serializer(
                    allow_null=True,
                    help_text="Null until somebody makes one",
                    fields={
                        "created_at": serializers.DateTimeField(),
                        "created_by": serializers.CharField(source="created_by.label"),
                        "used_at": serializers.DateTimeField(allow_null=True),
                    },
                ),
                "timezone": serializers.CharField(),
                "build": serializers.ListField(child=serializers.CharField()),
                "params": serializers.DictField(child=serializers.CharField()),
                "paused": serializers.BooleanField(),
                "error": serializers.CharField(help_text="Why it could not look at its data, or start a run"),
                "looked_at": serializers.DateTimeField(allow_null=True, help_text="The last look at the data"),
                "next_run_at": serializers.DateTimeField(
                    allow_null=True, help_text="The next time of a schedule, or the next look at the data"
                ),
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
            },
        )
        online = serializers.BooleanField(help_text="Whether the scheduler could be reached")

    def get(self, request: Request, project: str) -> Response:
        triggers, online = trigger_list(project=project_get(slug=project))
        data = self.OutputSerializer({"triggers": triggers, "online": online}).data
        return Response(data)


class TriggerPauseApi(BaseApi):
    """Pause a trigger, or let it go on. A paused trigger can still be started by hand."""

    scope = Scope.TRIGGER_WRITE

    class InputSerializer(serializers.Serializer):
        paused = serializers.BooleanField()

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        paused = serializers.BooleanField()

    def post(self, request: Request, project: str, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        trigger = trigger_pause(project=project_get(slug=project), name=name, **serializer.validated_data)
        data = self.OutputSerializer(trigger).data
        return Response(data)


class TriggerRunApi(BaseApi):
    """Start what a trigger starts, now and as the caller."""

    scope = Scope.FLOW_RUN

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        environment = serializers.CharField()
        commit = serializers.CharField()
        targets = serializers.ListField(child=serializers.CharField())
        params = serializers.DictField()
        run_date = serializers.DateField()
        force = serializers.BooleanField()
        status = serializers.ChoiceField(choices=Run.Status.choices)
        error = serializers.CharField(allow_blank=True)
        trigger = serializers.CharField(allow_blank=True)
        starter = serializers.CharField(source="created_by.label")
        created_at = serializers.DateTimeField()
        started_at = serializers.DateTimeField(allow_null=True)
        finished_at = serializers.DateTimeField(allow_null=True)
        duration = serializers.FloatField(allow_null=True)

    def post(self, request: Request, project: str, name: str) -> Response:
        run = trigger_run(project=project_get(slug=project), name=name, actor=request.user)
        data = self.OutputSerializer(run).data
        return Response(data)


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
