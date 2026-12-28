"""What services raise, and how every error looks as an answer."""

import re
from typing import Any

import structlog
from litestar import Request, Response
from litestar.exceptions import HTTPException, ValidationException
from litestar.status_codes import (
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
    HTTP_500_INTERNAL_SERVER_ERROR,
)

from datenstrecke.server.lib.schema import ErrorAnswer, ErrorDetail

logger = structlog.get_logger(__name__)

CODES = {
    400: "invalid",
    401: "not_authenticated",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    413: "too_large",
    415: "unsupported_media_type",
    429: "throttled",
}


class ApplicationError(Exception):
    """A rule of the domain was broken. Services raise it and the API answers 400."""

    status = HTTP_400_BAD_REQUEST

    def __init__(
        self, message: str, code: str = "invalid", extra: list[dict[str, Any]] | None = None, attr: str | None = None
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.attr = attr
        """The field of the request that the error is about."""
        self.extra = extra or []
        """Further errors of the same request, each with `detail`, `code` and `attr`."""


class NotFoundError(ApplicationError):
    """What was asked for does not exist. The API answers 404."""

    status = HTTP_404_NOT_FOUND

    def __init__(self, message: str = "Not found.") -> None:
        super().__init__(message, code="not_found")


class AuthenticationError(HTTPException):
    """The request names a token, and the token is none."""

    status_code = 401


def answer(status: int, errors: list[ErrorDetail], headers: dict[str, str] | None = None) -> Response[ErrorAnswer]:
    kind = "validation_error" if status == HTTP_400_BAD_REQUEST else "client_error" if status < 500 else "server_error"
    return Response(ErrorAnswer(kind, errors), status_code=status, headers=headers, media_type="application/json")


def application_error_answer(_: Request, error: ApplicationError) -> Response[ErrorAnswer]:
    first = ErrorDetail(error.code, error.message, error.attr)
    return answer(error.status, [first, *(ErrorDetail(**item) for item in error.extra)])


def http_error_answer(_: Request, error: HTTPException) -> Response[ErrorAnswer]:
    status = error.status_code
    if isinstance(error, ValidationException) and isinstance(error.extra, list):
        return answer(status, [validation_detail(item) for item in error.extra], error.headers)
    if missing := re.match(r"Missing required \w+ parameter '(\w+)'", error.detail):
        return answer(status, [ErrorDetail("required", "This field is required.", missing[1])])
    code = "authentication_failed" if isinstance(error, AuthenticationError) else CODES.get(status, "error")
    return answer(status, [ErrorDetail(code, error.detail)], error.headers)


def validation_detail(problem: dict[str, Any]) -> ErrorDetail:
    """One problem that msgspec found in a request, with the field that it is about."""
    message, field = problem["message"], problem.get("key")
    if message.startswith("Object missing required field"):
        # msgspec names the object in the place of the field.
        missing = message.split("`")[1]
        inside = f"{field}." if field not in (None, "data") else ""
        return ErrorDetail("required", "This field is required.", f"{inside}{missing}")
    if message == "'data'":
        return ErrorDetail("required", "The request has no body")
    return ErrorDetail("invalid", message.replace("`", ""), None if field == "data" else field)


def unexpected_error_answer(request: Request, error: Exception) -> Response[ErrorAnswer]:
    logger.error("request failed", method=request.method, path=request.url.path, exc_info=error)
    return answer(HTTP_500_INTERNAL_SERVER_ERROR, [ErrorDetail("error", "A server error occurred.")])
