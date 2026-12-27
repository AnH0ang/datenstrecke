import pytest
from django.core.exceptions import ValidationError
from rest_framework.test import APIRequestFactory

from datenstrecke.api.base import BaseApi
from datenstrecke.core.exceptions import ApplicationError, NotFoundError

EXTRA = {"code": "stale_file", "detail": "b.yaml", "attr": "files"}


@pytest.mark.parametrize(
    ("error", "status", "expected"),
    [
        (ApplicationError("No", code="nope"), 400, [{"code": "nope", "detail": "No", "attr": None}]),
        (
            ApplicationError("No", code="nope", extra=[EXTRA]),
            400,
            [{"code": "nope", "detail": "No", "attr": None}, EXTRA],
        ),
        (NotFoundError(), 404, [{"code": "not_found", "detail": "Not found.", "attr": None}]),
        (ValidationError({"name": "Too long"}), 400, [{"code": "invalid", "detail": "Too long", "attr": "name"}]),
    ],
)
def test_errors_of_services_get_a_status(error, status, expected):
    class BrokenApi(BaseApi):
        public = True

        def get(self, request):
            raise error

    response = BrokenApi.as_view()(APIRequestFactory().get("/"))
    assert (response.status_code, response.data["errors"]) == (status, expected)
