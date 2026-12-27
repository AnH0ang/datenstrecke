import re
from typing import Any

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import serializers
from rest_framework.pagination import CursorPagination
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES, Scope
from datenstrecke.access.services import audit_record
from datenstrecke.api.permissions import HasScope

ENV = OpenApiParameter("env", str, required=True, description="Environment name")
ROLES = ["dataset", "transform"]
"""The two classes of nodes in a flow."""


def components_name(serializer: Any, name: str, prefix: str) -> None:
    """Name a serializer in the schema after its operation, and what is nested in it: `RunGetOutput`, `RunGetCheck`."""
    serializer.Meta = type("Meta", (), {"ref_name": name})
    for inner in list(vars(serializer).values()):
        if isinstance(inner, type) and issubclass(inner, serializers.BaseSerializer):
            title = prefix + inner.__name__.removesuffix("Serializer")
            components_name(inner, title, title)


class BaseApi(APIView):
    """One operation. Its class name names it in the schema, the client and the audit log."""

    # What it takes and gives is said by an `InputSerializer` and an `OutputSerializer` that are nested in it. They are
    # written out in every operation, so that a change of one operation never changes another.
    operation: str
    responses: Any = None
    """For an answer that is not JSON: what the schema says in the place of the `OutputSerializer`."""

    scope: Scope | None = None
    """None means that signing in is enough. The operation then only touches what belongs to the caller."""
    public = False
    audited: bool | None = None
    """Every POST is audited, and every GET that sets this."""
    permission_classes = [HasScope]
    pagination_class: type[CursorPagination] | None = None
    parameters: list[OpenApiParameter] = []

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        title = cls.__name__.removesuffix("Api")
        cls.operation = re.sub(r"(?<!^)(?=[A-Z])", "_", title).lower()
        input, output = getattr(cls, "InputSerializer", None), getattr(cls, "OutputSerializer", None)
        for serializer, suffix in ((input, "Input"), (output, "Output")):
            if serializer:
                components_name(serializer, title + suffix, title)
        schema = extend_schema(
            operation_id=cls.operation,
            parameters=[*([ENV] if cls.scope in ENVIRONMENT_SCOPES else []), *cls.parameters],
            request=input,
            responses=cls.responses or (output and output(many=cls.pagination_class is not None)),
            tags=[cls.__module__.split(".")[1]],
        )
        extend_schema_view(**{method: schema for method in ("get", "post") if hasattr(cls, method)})(cls)

    def scopes_needed(self, request: Request) -> list[Scope]:
        return [self.scope] if self.scope else []

    @property
    def user(self) -> Any:
        return self.request.user

    @property
    def token(self) -> Any:
        """The token that signed the request, or None for a session."""
        return self.request.auth

    @property
    def env(self) -> str:
        return self.request.query_params["env"]

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        if self.scope in ENVIRONMENT_SCOPES and "env" not in request.query_params:
            raise serializers.ValidationError({"env": "Name the environment"})

    def read(self, request: Request) -> dict[str, Any]:
        """The validated body of the request."""
        given = self.InputSerializer(data=request.data)  # type: ignore[attr-defined]
        given.is_valid(raise_exception=True)
        return given.validated_data

    def answer(self, value: Any, **options: Any) -> Response:
        return Response(self.OutputSerializer(value, **options).data)  # type: ignore[attr-defined]

    def page(self, queryset: Any, **options: Any) -> Response:
        assert self.pagination_class
        paginator = self.pagination_class()
        found = paginator.paginate_queryset(queryset, self.request, view=self)
        return paginator.get_paginated_response(self.OutputSerializer(found, many=True, **options).data)  # type: ignore[attr-defined]

    def finalize_response(self, request: Any, response: Any, *args: Any, **kwargs: Any) -> Any:
        found = super().finalize_response(request, response, *args, **kwargs)
        audited = self.audited if self.audited is not None else request.method == "POST"
        user, status = getattr(request, "user", None), found.status_code
        if audited and user is not None and user.is_authenticated:
            audit_record(
                actor=user,
                token=request.auth,
                operation=self.operation,
                scope=self.scope or "",
                project=self.kwargs.get("project", ""),
                environment=request.query_params.get("env", ""),
                # What it was about: the rest of its address.
                target="/".join(str(value) for key, value in self.kwargs.items() if key != "project"),
                outcome="allowed" if status < 400 else "denied" if status in (401, 403) else "failed",
                request_id=request.headers.get("X-Request-Id", ""),
            )
        return found
