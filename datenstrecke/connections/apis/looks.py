from typing import get_args

from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.connections.types.formats import FormatName
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects.selectors.projects import project_get


class FileLookApi(BaseApi):
    """What the start of a CSV or Excel file says about how to read it, with its first lines as they stand there."""

    scope = Scope.DATASET_PREVIEW
    audited = True

    class FilterSerializer(serializers.Serializer):
        path = serializers.CharField(help_text="A file of the connection. Of a pattern, the first one")
        # Not `format`, which Django REST framework reads itself.
        kind = serializers.ChoiceField(
            choices=get_args(FormatName.__value__),
            allow_blank=True,
            default="",
            help_text="The format. Inferred from the file extension when omitted",
        )
        sheet = serializers.CharField(allow_blank=True, default="", help_text="Of a workbook. Empty is the first one")

    class OutputSerializer(serializers.Serializer):
        options = serializers.DictField(help_text="The options for a dataset that reads it")
        lines = inline_serializer(
            many=True,
            fields={
                "number": serializers.IntegerField(help_text="Where it is in the file, from 1"),
                "cells": serializers.ListField(child=serializers.CharField(allow_blank=True)),
            },
        )
        header = serializers.IntegerField(help_text="The number of the line with the names of the columns")
        letters = serializers.ListField(
            child=serializers.CharField(), help_text="What the columns of a sheet are called, such as A"
        )
        sheet = serializers.CharField(help_text="The sheet that the lines are from", allow_blank=True)
        sheets = serializers.ListField(child=serializers.CharField())
        unsure = serializers.ListField(
            child=serializers.CharField(), help_text="Columns whose numbers can be read in two ways, such as 1.234"
        )

    def get(self, request: Request, project: str, name: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        # Whoever may not write flows sees the rows of datasets, and not of any file.
        editor = scope_granted(
            user=request.user, scope=Scope.FLOW_WRITE, project=project, environment="", token=request.auth
        )
        if not editor:
            self.permission_denied(request, message=f"Missing scope {Scope.FLOW_WRITE}")
        path, kind, sheet = (filters_serializer.validated_data[key] for key in ("path", "kind", "sheet"))
        place = {"path": path, "format": kind or None, "options": {"sheet_name": sheet} if sheet else {}}
        look = task_run(
            project=project_get(slug=project), environment=self.env, task="look", connection=name, place=place
        )
        data = self.OutputSerializer(look).data
        return Response(data)
