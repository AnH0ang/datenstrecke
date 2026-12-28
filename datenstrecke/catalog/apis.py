from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.catalog.selectors import KINDS, catalog_search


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
