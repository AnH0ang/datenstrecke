import re
from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.views import APIView

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.scopes import ENVIRONMENT_SCOPES, Scope
from datenstrecke.access.services.audit import audit_record
from datenstrecke.api.permissions import HasScope
from datenstrecke.api.request import Request
from datenstrecke.integrations.posthog import usage_record

ROLES = ["dataset", "transform"]
"""The two classes of nodes in a flow."""


PLACES = ("project", "organization")
"""Parts of an address that the audit log has a column for."""


class BaseApi(APIView):
    """One operation: who may call it, and that the call is in the audit log."""

    scope: Scope | None = None
    """None means that signing in is enough. The operation then only touches what belongs to the caller."""
    public = False
    audited: bool | None = None
    """Every POST is audited, and every GET that sets this."""
    audit_target = ""
    """What a request was about, when its address does not say it. The handler sets it."""
    permission_classes = [HasScope]
    pagination_class: Any = None
    responses: Any = None
    """For an answer that is not JSON: what the schema says in the place of the `OutputSerializer`."""

    @property
    def operation(self) -> str:
        """The name in the schema, the client and the audit log: `run_create` for `RunCreateApi`."""
        return re.sub(r"(?<!^)(?=[A-Z])", "_", type(self).__name__.removesuffix("Api")).lower()

    @property
    def env(self) -> str:
        """The environment that the scope was checked for."""
        return self.request.query_params["env"]

    def scopes_needed(self, request: Request) -> list[Scope]:
        return [self.scope] if self.scope else []

    def check_throttles(self, request: Any) -> None:
        """One limit that is reached is enough. The ones after it count nothing then, or a single client could fill the
        room for the counts with the addresses that it makes up."""
        for throttle in self.get_throttles():
            if not throttle.allow_request(request, self):
                self.throttled(request, throttle.wait())  # type: ignore[arg-type]

    def initial(self, request: Any, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        if self.scope in ENVIRONMENT_SCOPES and "env" not in request.query_params:
            raise serializers.ValidationError({"env": _("Name the environment")})

    def finalize_response(self, request: Any, response: Any, *args: Any, **kwargs: Any) -> Any:
        found = super().finalize_response(request, response, *args, **kwargs)
        audited = self.audited if self.audited is not None else request.method == "POST"
        user, status = getattr(request, "user", None), found.status_code
        if audited and user is not None and user.is_authenticated:
            outcome = AuditEntry.Outcome.ALLOWED if status < 400 else AuditEntry.Outcome.FAILED
            if status in (401, 403):
                outcome = AuditEntry.Outcome.DENIED
            audit_record(
                actor=user,
                token=request.auth,
                operation=self.operation,
                scope=self.scope or "",
                project=self.kwargs.get("project", ""),
                organization=self.kwargs.get("organization", ""),
                environment=request.query_params.get("env", ""),
                # What it was about: the rest of its address, or what the handler says.
                target=self.audit_target
                or "/".join(str(value) for key, value in self.kwargs.items() if key not in PLACES),
                outcome=outcome,
                request_id=request.headers.get("X-Request-Id", ""),
            )
            usage_record(user=user, event=self.operation, outcome=outcome, via="token" if request.auth else "studio")
        return found
