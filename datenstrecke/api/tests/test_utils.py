from rest_framework import serializers

from datenstrecke.api.utils import inline_serializer


def test_an_inline_serializer_reads_and_writes():
    fields = {"id": serializers.IntegerField(), "name": serializers.CharField(source="label")}
    found = inline_serializer(many=True, fields=fields, instance=[{"id": 1, "label": "a"}])
    assert found.data == [{"id": 1, "name": "a"}]
    given = inline_serializer(fields=fields, data={"id": "x", "name": "a"})
    assert not given.is_valid()
    assert set(given.errors) == {"id"}
