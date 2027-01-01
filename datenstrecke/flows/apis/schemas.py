from django.conf import settings
from django.utils.translation import get_language
from drf_spectacular.types import OpenApiTypes
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.flows.schemas import Subject
from datenstrecke.flows.selectors import schema_get


class BaseSchemaApi(BaseApi):
    """The JSON Schema of a part of the file format, with its descriptions in the language of the reader."""

    public = True
    subject: Subject
    responses = OpenApiTypes.OBJECT

    def get(self, request: Request) -> Response:
        schema = schema_get(subject=self.subject, language=get_language() or settings.LANGUAGE_CODE)
        # The language comes from a cookie or from the browser. The middleware adds the header of the browser itself.
        return Response(schema, headers={"Cache-Control": "public, max-age=300", "Vary": "Cookie"})


class FlowSchemaGetApi(BaseSchemaApi):
    subject = "flow"


class ManifestSchemaGetApi(BaseSchemaApi):
    subject = "manifest"


class ConnectionSchemaGetApi(BaseSchemaApi):
    subject = "connection"


class CheckSchemaGetApi(BaseSchemaApi):
    subject = "check"


class ReportSchemaGetApi(BaseSchemaApi):
    subject = "report"
