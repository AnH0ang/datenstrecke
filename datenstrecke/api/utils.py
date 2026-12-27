from typing import Any

from rest_framework import serializers


def inline_serializer(*, fields: dict[str, Any], **kwargs: Any) -> serializers.Serializer:
    """A serializer that is nested in another one: `inline_serializer(many=True, fields={"id": …})`."""
    return type("InlineSerializer", (serializers.Serializer,), fields)(**kwargs)
