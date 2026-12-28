from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.models import Run
from datenstrecke.runs.selectors.triggers import trigger_list
from datenstrecke.runs.services.triggers import trigger_pause, trigger_run


class TriggerListApi(BaseApi):
    """The triggers in the manifest on `main`, each with its last run and the time of the next one."""

    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        triggers = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "cron": serializers.CharField(),
                "timezone": serializers.CharField(),
                "build": serializers.ListField(child=serializers.CharField()),
                "params": serializers.DictField(child=serializers.CharField()),
                "paused": serializers.BooleanField(),
                "next_run_at": serializers.DateTimeField(allow_null=True),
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
