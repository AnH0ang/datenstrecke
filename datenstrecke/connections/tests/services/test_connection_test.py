import pytest

from datenstrecke.connections.selectors import connection_get
from datenstrecke.connections.services import connections
from datenstrecke.connections.services.connections import connection_test
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.services.branches import branch_delete


@pytest.fixture
def files(shop):
    return connection_get(project=shop, name="files")


def fail_with(code):
    def task_run(**values):
        raise ApplicationError("It does not work", code=code)

    return task_run


def test_a_listing_is_counted_and_remembered(files, inline):
    result = connection_test(connection=files, kind="prod")
    assert (result.ok, result.error, result.entries) == (True, "", 1)
    binding = files.bindings.get(kind="prod")
    assert binding.tested_at is not None
    assert files.bindings.get(kind="dev").tested_at is None


def test_an_error_of_the_connection_is_remembered(files, monkeypatch):
    monkeypatch.setattr(connections, "task_run", fail_with("project_error"))
    assert connection_test(connection=files, kind="prod").error == "It does not work"
    assert files.bindings.get(kind="prod").test_error == "It does not work"


@pytest.mark.parametrize("code", ["pool_offline", "temporal_offline"])
def test_an_offline_worker_says_nothing_about_the_connection(files, monkeypatch, code):
    monkeypatch.setattr(connections, "task_run", fail_with(code))
    with pytest.raises(ApplicationError):
        connection_test(connection=files, kind="prod")
    assert files.bindings.get(kind="prod").tested_at is None


def test_dev_bindings_need_a_branch(shop, files):
    branch_delete(project=shop, name="work")
    with pytest.raises(ApplicationError, match="Create a branch first"):
        connection_test(connection=files, kind="dev")
