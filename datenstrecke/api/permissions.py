from typing import TYPE_CHECKING

from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from datenstrecke.access.selectors import has_role, scope_granted
from datenstrecke.authentication.models import Token
from datenstrecke.users.models import User

if TYPE_CHECKING:
    from datenstrecke.api.base import Api


class HasScope(BasePermission):
    """The one place where a request is authorized."""

    def has_permission(self, request: Request, view: "Api") -> bool:  # type: ignore[override]
        if view.public:
            return True
        user, token = request.user, request.auth
        if not isinstance(user, User) or not (token is None or isinstance(token, Token)):
            return False
        if view.needs_role and not has_role(user=user):
            self.message = "Nobody has given you a role yet"
            return False
        for scope in view.scopes_needed(request):
            self.message = f"Missing scope {scope}"
            if not scope_granted(
                user=user,
                scope=scope,
                project=view.kwargs.get("project", ""),
                environment=request.query_params.get("env", ""),
                token=token,
            ):
                return False
        return True
