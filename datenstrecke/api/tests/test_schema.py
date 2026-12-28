from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.plumbing import get_doc

from datenstrecke.api.base import BaseApi


def test_every_operation_says_what_it_does():
    """An endpoint without a docstring would be described with the one of `BaseApi`."""
    paths = SchemaGenerator().get_schema(request=None, public=True)["paths"]
    operations = [operation for methods in paths.values() for operation in methods.values()]
    nothing_said = ("", get_doc(BaseApi))
    assert [item["operationId"] for item in operations if item.get("description", "") in nothing_said] == []
