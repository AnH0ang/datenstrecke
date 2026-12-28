import pytest
from litestar import Litestar, get
from litestar.testing import AsyncTestClient

from datenstrecke.server.lib.exceptions import ApplicationError, application_error_answer
from datenstrecke.server.lib.hosts import HostMiddleware


@pytest.mark.parametrize(
    ("host", "status"),
    [
        ("data.example.com", 200),
        ("Data.Example.com:8443", 200),
        ("localhost:8000", 200),
        ("example.com", 400),
        ("data.example.com.evil.com", 400),
        ("", 400),
    ],
)
async def test_only_the_names_of_the_installation_are_answered(host, status):
    @get("/", sync_to_thread=False)
    def hello() -> str:
        return "Hello"

    app = Litestar(
        [hello],
        middleware=[HostMiddleware(["data.example.com", "localhost"])],
        exception_handlers={ApplicationError: application_error_answer},
    )
    async with AsyncTestClient(app) as client:
        assert (await client.get("/", headers={"Host": host})).status_code == status
