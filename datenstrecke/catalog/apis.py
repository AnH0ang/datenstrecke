from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.catalog.selectors.search import KINDS, catalog_search
from datenstrecke.catalog.selectors.sharing import reader_list, shared_list
from datenstrecke.projects.selectors.projects import project_get


class CatalogSearchApi(BaseApi):
    """Datasets, columns, models, reports and flows on `main` of every project that the caller may read.

    Every word of the text has to be in the name, the description, the tags, the owner or the label. `tag:money`,
    `owner:anna` and `trust:certified` look only there.
    """

    class FilterSerializer(serializers.Serializer):
        text = serializers.CharField(max_length=200)
        limit = serializers.IntegerField(default=8, min_value=1, max_value=50, help_text="Of each kind")

    class OutputSerializer(serializers.Serializer):
        entries = inline_serializer(
            many=True,
            fields={
                "kind": serializers.ChoiceField(choices=KINDS),
                "project": serializers.CharField(),
                "name": serializers.CharField(help_text="Of a flow, its file"),
                "flow": serializers.CharField(help_text="The file in which it stands"),
                "description": serializers.CharField(allow_blank=True, help_text="Of a report, with its title"),
                "dataset": serializers.CharField(allow_blank=True, help_text="Of a column"),
                "owner": serializers.CharField(allow_blank=True),
                "tags": serializers.ListField(child=serializers.CharField()),
                "trust": serializers.ChoiceField(choices=["certified", "deprecated"], allow_blank=True),
            },
        )

    def get(self, request: Request) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        entries = catalog_search(user=request.user, token=request.auth, **filters_serializer.validated_data)
        data = self.OutputSerializer({"entries": entries}).data
        return Response(data)


class SharedListApi(BaseApi):
    """The datasets that other projects share with this one, with what they hold in `prod`.

    A dataset reads one with its field `dataset`. Which projects may do that stands on `main` of the project that owns
    it.
    """

    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        datasets = inline_serializer(
            many=True,
            fields={
                "project": serializers.CharField(),
                "dataset": serializers.CharField(),
                "description": serializers.CharField(source="spec.description", allow_blank=True),
                "owner": serializers.CharField(source="spec.owner", allow_blank=True),
                "trust": serializers.ChoiceField(
                    choices=["certified", "deprecated"], source="spec.trust", allow_null=True
                ),
                "rows": serializers.IntegerField(allow_null=True, help_text="null as long as nobody has built it"),
                "built_at": serializers.DateTimeField(allow_null=True),
                "columns": inline_serializer(
                    many=True,
                    fields={
                        "name": serializers.CharField(),
                        "type": serializers.CharField(),
                        "description": serializers.CharField(allow_blank=True),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        datasets = shared_list(project=project_get(slug=project))
        data = self.OutputSerializer({"datasets": datasets}).data
        return Response(data)


class ReaderListApi(BaseApi):
    """Which projects read the shared datasets of this one, on their `main`. Their builds fail without them."""

    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        readers = inline_serializer(
            many=True,
            fields={
                "dataset": serializers.CharField(help_text="Of this project"),
                "project": serializers.CharField(help_text="The project that reads it"),
                "name": serializers.CharField(help_text="What it is called there"),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        readers = reader_list(project=project_get(slug=project))
        data = self.OutputSerializer({"readers": readers}).data
        return Response(data)
