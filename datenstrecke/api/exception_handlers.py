from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext
from drf_standardized_errors.handler import ExceptionHandler as StandardExceptionHandler
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error

from datenstrecke.core.exceptions import ApplicationError, NotFoundError
from datenstrecke.integrations.posthog import error_record


def translated(error: ApplicationError) -> str:
    """The message of an error in the language of the request."""
    text = gettext(error.text) if error.text else ""
    return text.format(**error.values) if error.values else text


class ExceptionHandler(StandardExceptionHandler):
    def convert_known_exceptions(self, exc: Exception) -> Exception:
        if isinstance(exc, DjangoValidationError):
            return exceptions.ValidationError(as_serializer_error(exc))
        if isinstance(exc, NotFoundError):
            return exceptions.NotFound(translated(exc))
        if isinstance(exc, ApplicationError):
            return exceptions.ValidationError(translated(exc), code=exc.code)
        return super().convert_known_exceptions(exc)

    def get_response(self, exc: exceptions.APIException, data: Any) -> Response:
        response = super().get_response(exc, data)
        if isinstance(self.exc, ApplicationError):
            response.data["errors"] += self.exc.extra
        return response

    def report_exception(self, exc: exceptions.APIException, response: Response) -> None:
        super().report_exception(exc, response)
        if response.status_code >= 500:
            user = getattr(self.context["request"], "user", None)
            error_record(user=user, error=self.exc, operation=getattr(self.context["view"], "operation", ""))
