import math
import re
from typing import Any, NoReturn

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import exceptions, serializers
from rest_framework.pagination import CursorPagination
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from datenstrecke.access.scopes import ENVIRONMENT_SCOPES, Scope
from datenstrecke.access.services import audit_record
from datenstrecke.api.permissions import HasScope

METHODS = ("get", "post")
ENV = OpenApiParameter("env", str, required=True, description="Environment name")


class Api(APIView):
    """One operation. Its class name names it in the schema, the client and the audit log."""

    scope: Scope | None = None
    """None means that signing in is enough. The operation then only touches what belongs to the caller."""
    public = False
    needs_role = False
    """For what everybody in the installation may see, but not an account that nobody has given a role yet."""
    audited: bool | None = None
    """Every POST is audited, and every GET that sets this."""
    permission_classes = [HasScope]
    pagination_class: type[CursorPagination] | None = None
    parameters: list[OpenApiParameter] = []

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        operation = cls.__name__.removesuffix("Api")
        input = getattr(cls, "InputSerializer", None)
        output = getattr(cls, "OutputSerializer", None)
        for serializer, suffix in ((input, "Input"), (output, "Output")):
            if isinstance(serializer, type) and issubclass(serializer, serializers.BaseSerializer):
                serializer.Meta = type("Meta", (), {"ref_name": operation + suffix})  # type: ignore[attr-defined]
        answer = output
        if isinstance(output, type) and issubclass(output, serializers.BaseSerializer):
            answer = output(many=cls.pagination_class is not None)
        schema = extend_schema(
            operation_id=operation_name(cls),
            parameters=[*([ENV] if cls.scope in ENVIRONMENT_SCOPES else []), *cls.parameters],
            request=input,
            responses=answer,
            tags=[cls.__module__.split(".")[1]],
        )
        extend_schema_view(**{method: schema for method in METHODS if hasattr(cls, method)})(cls)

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

    def throttled(self, request: Request, wait: float | None) -> NoReturn:
        minutes = math.ceil((wait or 0) / 60)
        error = exceptions.Throttled(detail=f"Too many attempts. Try again in {minutes} min")
        vars(error)["wait"] = wait  # For the header Retry-After. As an argument it would add its own words.
        raise error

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
        user = getattr(request, "user", None)
        if audited and user is not None and user.is_authenticated:
            audit_record(
                actor=user,
                token=request.auth,
                operation=operation_name(type(self)),
                scope=self.scope or "",
                project=self.kwargs.get("project", ""),
                environment=request.query_params.get("env", ""),
                target=self.audit_target(),
                outcome=outcome_of(found.status_code),
                request_id=request.headers.get("X-Request-Id", ""),
            )
        return found

    def audit_target(self) -> str:
        """What the operation was about: the rest of its address."""
        return "/".join(str(value) for key, value in self.kwargs.items() if key != "project")


def operation_name(cls: type[Api]) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", cls.__name__.removesuffix("Api")).lower()


def outcome_of(status: int) -> str:
    return "allowed" if status < 400 else "denied" if status in (401, 403) else "failed"
