from typing import Any, override

from drf_spectacular.utils import Direction, OpenApiParameter
from drf_standardized_errors.openapi import AutoSchema
from rest_framework.serializers import Serializer

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES


class OperationSchema(AutoSchema):
    """Describes an operation from its class: the name, and the serializers that are nested in it."""

    view: Any

    @override
    def get_operation_id(self) -> str:
        return self.view.operation

    @override
    def get_tags(self) -> list[str]:
        return [type(self.view).__module__.split(".")[1]]

    @override
    def get_override_parameters(self) -> list[Any]:
        env = OpenApiParameter("env", str, required=True, description="Environment name")
        filters = getattr(self.view, "FilterSerializer", None)
        return [*([env] if self.view.scope in ENVIRONMENT_SCOPES else []), *([filters] if filters else [])]

    @override
    def get_request_serializer(self) -> Any:
        return getattr(self.view, "InputSerializer", None)

    @override
    def get_response_serializers(self) -> Any:
        output = getattr(self.view, "OutputSerializer", None)
        return self.view.responses or (output and output(many=self.view.pagination_class is not None))

    @override
    def get_serializer_name(self, serializer: Serializer[Any], direction: Direction) -> str:
        """`RunGetOutput` for a serializer of `RunGetApi`, and `RunGetOutputChecks` for its field `checks`."""
        path, root = "", serializer
        while root.parent:
            path, root = (root.field_name or "").title().replace("_", "") + path, root.parent
        root = getattr(root, "child", root)
        if type(root) not in vars(type(self.view)).values():
            return super().get_serializer_name(serializer, direction)
        return type(self.view).__name__.removesuffix("Api") + type(root).__name__.removesuffix("Serializer") + path
