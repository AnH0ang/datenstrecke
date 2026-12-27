from typing import Any, override

from django.core.exceptions import ValidationError as DjangoValidationError
from drf_standardized_errors.handler import ExceptionHandler as StandardExceptionHandler
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error

from datenstrecke.core.exceptions import ApplicationError, NotFoundError


class ExceptionHandler(StandardExceptionHandler):
    @override
    def convert_known_exceptions(self, exc: Exception) -> Exception:
        if isinstance(exc, DjangoValidationError):
            return exceptions.ValidationError(as_serializer_error(exc))
        if isinstance(exc, NotFoundError):
            return exceptions.NotFound(exc.message)
        if isinstance(exc, ApplicationError):
            return exceptions.ValidationError(exc.message, code=exc.code)
        return super().convert_known_exceptions(exc)

    @override
    def get_response(self, exc: exceptions.APIException, data: Any) -> Response:
        response = super().get_response(exc, data)
        if isinstance(self.exc, ApplicationError):
            response.data["errors"] += self.exc.extra
        return response
