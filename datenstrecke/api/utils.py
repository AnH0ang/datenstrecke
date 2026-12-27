from typing import Any

from rest_framework import serializers


def inline_serializer(*, fields: dict[str, Any], **kwargs: Any) -> serializers.Serializer[Any]:
    """A serializer that is nested in another one: `inline_serializer(many=True, fields={"id": …})`."""
    # Django REST framework takes the fields out of the dictionary that it is given, so it gets a copy.
    return type("InlineSerializer", (serializers.Serializer,), {**fields})(**kwargs)
