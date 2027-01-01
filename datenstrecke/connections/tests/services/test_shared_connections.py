"""Connections that an administrator keeps for several projects."""

import pytest
from django.db import connection as database

from datenstrecke.connections.models import Binding, SharedBinding, SharedConnection
from datenstrecke.connections.selectors import connection_list, connection_resolve, shared_connection_list_lent
from datenstrecke.connections.services.connections import connection_set
from datenstrecke.connections.services.shared_connections import (
    shared_connection_delete,
    shared_connection_set,
    shared_connection_test,
)
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects.services.copies import project_copy
from datenstrecke.projects.services.projects import project_create

pytestmark = pytest.mark.django_db

PROD = {"type": "mysql", "host": "db.prod", "database": "crm", "user": "etl", "password": "hush-prod"}
DEV = {**PROD, "host": "db.dev", "password": "hush-dev"}


def lend(projects: list[str], **values) -> SharedConnection:
    given = {"description": "", "everywhere": False, "bindings": {"prod": PROD, "dev": DEV}, **values}
    return shared_connection_set(name="crm", projects=projects, **given)


def use(project, **bindings) -> None:
    connection_set(project=project, name="customers", description="", bindings=bindings or {"prod": {"shared": "crm"}})


def test_a_project_uses_it_under_a_name_of_its_own(shop):
    lend(["shop"])
    use(shop, prod={"shared": "crm"}, dev={"shared": "crm"})
    for environment, host, secret in (("prod", "db.prod", "hush-prod"), ("work", "db.dev", "hush-dev")):
        bindings, secrets = connection_resolve(project=shop, environment=environment)
        assert (bindings["customers"]["type"], bindings["customers"]["host"]) == ("mysql", host)
        assert secrets == {"customers": {"password": secret}}
        assert "hush" not in str(bindings)
    # Nothing was copied, so a new secret counts for everybody at once.
    assert set(Binding.objects.filter(shared__name="crm").values_list("type", flat=True)) == {""}
    lend(["shop"], bindings={"prod": {**PROD, "password": "new"}})
    assert connection_resolve(project=shop, environment="prod")[1] == {"customers": {"password": "new"}}


def test_a_secret_that_is_left_out_stays_and_is_encrypted(shop):
    lend(["shop"])
    given = {name: value for name, value in PROD.items() if name != "password"} | {"database": "new"}
    lend(["shop"], bindings={"prod": given})
    found = SharedBinding.objects.get(kind="prod")
    assert (found.config["database"], found.secrets) == ("new", {"password": "hush-prod"})
    with database.cursor() as cursor:
        cursor.execute("SELECT config, secrets FROM connections_sharedbinding")
        assert "hush" not in str(cursor.fetchall())


def test_what_it_has_for_prod_never_reaches_a_branch(shop):
    """A project can name it for a branch, but it gets nothing there."""
    lend(["shop"], bindings={"prod": PROD})
    with pytest.raises(ApplicationError, match="crm has nothing for dev"):
        use(shop, dev={"shared": "crm"})
    use(shop, prod={"shared": "crm"}, dev=DEV)
    assert connection_resolve(project=shop, environment="work")[1] == {"customers": {"password": "hush-dev"}}


def test_only_the_projects_that_are_named_may_use_it(shop, owner):
    other = project_create(slug="other", actor=owner)
    lend(["shop"])
    assert [item.name for item in shared_connection_list_lent(project=shop)] == ["crm"]
    assert shared_connection_list_lent(project=other) == []
    for name in ("crm", "nothing"):
        # It looks the same whether there is one.
        with pytest.raises(ApplicationError, match=f"may use no shared connection {name}") as refused:
            use(other, prod={"shared": name})
        assert refused.value.code == "unknown_connection"
    lend([], everywhere=True)
    use(other)
    assert connection_resolve(project=other, environment="prod")[1]
    with pytest.raises(ApplicationError, match="No project nowhere"):
        lend(["nowhere"])


def test_taking_it_away_is_announced_and_counts_at_once(shop, inline):
    lend(["shop"])
    use(shop)
    for change in ({"projects": []}, {"projects": ["shop"], "bindings": {"prod": None}}):
        with pytest.raises(ApplicationError, match="shop would lose this connection") as refused:
            lend(**change)
        assert refused.value.code == "in_use"
    assert connection_resolve(project=shop, environment="prod")[1]
    lend([], despite_projects=True)
    bindings, secrets = connection_resolve(project=shop, environment="prod")
    assert (bindings["customers"]["type"], secrets) == ("", {})
    [refusal] = [item.refusal for item in connection_list(project=shop).get(name="customers").bindings.all()]
    assert refusal == "This project may no longer use the shared connection crm"
    with pytest.raises(ApplicationError, match="may no longer use the shared connection crm"):
        task_run(project=shop, environment="prod", task="browse", connection="customers")
    # Only the connection that uses it fails.
    assert task_run(project=shop, environment="prod", task="browse", connection="files")["entries"]


def test_a_deleted_one_leaves_nothing_behind(shop):
    connection = lend(["shop"])
    use(shop)
    with pytest.raises(ApplicationError, match="shop would lose"):
        shared_connection_delete(connection=connection)
    shared_connection_delete(connection=connection, despite_projects=True)
    assert not SharedBinding.objects.exists()
    assert not connection_list(project=shop).get(name="customers").bindings.exists()


def test_own_settings_take_its_place_without_its_secrets(shop):
    lend(["shop"])
    use(shop)
    use(shop, prod={name: value for name, value in PROD.items() if name != "password"})
    binding = Binding.objects.get(connection__name="customers")
    assert (binding.shared, binding.secrets, binding.config["host"]) == (None, {}, "db.prod")


def test_a_copy_names_it_and_has_to_be_let_in(shop, owner):
    lend(["shop"])
    use(shop)
    copied = project_copy(source=shop, slug="twin", description="", data=False, actor=owner)
    assert (copied.refused, copied.without_secrets) == (["customers"], [])
    assert connection_resolve(project=copied.project, environment="prod")[1] == {}
    lend(["shop", "twin"])
    assert connection_resolve(project=copied.project, environment="prod")[1]


def test_a_folder_of_a_project_is_not_shared(shop):
    with pytest.raises(ApplicationError, match="belongs to one project"):
        lend([], bindings={"prod": {"type": "local", "root": "/etc"}})


def test_it_is_tested_in_the_environment_of_a_project(shop, inline, monkeypatch):
    connection = lend([], bindings={"prod": PROD, "dev": {"type": "database", "url": "sqlite:////nowhere/x.db"}})
    with pytest.raises(ApplicationError, match="Let a project use it first"):
        shared_connection_test(connection=connection, kind="prod")
    connection.projects.add(shop)
    result = shared_connection_test(connection=connection, kind="dev")
    assert not result.ok
    assert SharedBinding.objects.get(kind="dev").test_error == result.error != ""
    assert SharedBinding.objects.get(kind="prod").tested_at is None
    empty = shop.data_folder / "empty.db"
    lend(["shop"], bindings={"dev": {"type": "database", "url": f"sqlite:///{empty}"}})
    assert shared_connection_test(connection=connection, kind="dev").ok
