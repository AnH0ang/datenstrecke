from typing import TYPE_CHECKING, override

from rest_framework.permissions import BasePermission

from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.request import Request
from datenstrecke.authentication.models import Token
from datenstrecke.users.models import User

if TYPE_CHECKING:
    from datenstrecke.api.base import BaseApi


class HasScope(BasePermission):
    """The one place where a request is authorized."""

    message: str

    @override
    def has_permission(self, request: Request, view: "BaseApi") -> bool:  # pyrefly: ignore[bad-override]
        if view.public:
            return True
        user, token = request.user, request.auth
        if not isinstance(user, User) or not (token is None or isinstance(token, Token)):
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
