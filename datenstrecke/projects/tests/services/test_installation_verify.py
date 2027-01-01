import shutil
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from datenstrecke.connections.services.connections import connection_set
from datenstrecke.projects import repositories
from datenstrecke.projects.services.verification import installation_verify
from datenstrecke.runs.tests.utils import build


@pytest.fixture
def built(shop, owner, inline):
    build(shop, owner, inline)
    return shop


def test_an_installation_that_is_complete(built):
    out = StringIO()
    call_command("installation_verify", stdout=out)
    assert out.getvalue().startswith("1 projects with ")


def test_rows_and_repositories_that_are_missing(built, server):
    totals = server / "store" / built.folder / "totals"
    [rows] = totals.rglob("*.parquet")
    rows.unlink()
    assert [*installation_verify()] == ["shop: totals in work has lost its rows"]
    shutil.rmtree(totals)
    assert [*installation_verify()] == ["shop: totals in work has no snapshot"]
    shutil.rmtree(repositories.repository_path(built.folder))
    [problem] = installation_verify()
    assert problem.startswith("shop: the repository can't be opened")
    with pytest.raises(CommandError, match="1 problems"):
        call_command("installation_verify", stderr=StringIO())


def test_the_key_of_another_installation(built, settings):
    bindings = {"prod": {"type": "database", "url": "postgresql://me@db.test/crm", "password": "secret"}}
    connection_set(project=built, name="crm", description="", bindings=bindings)
    assert [*installation_verify()] == []
    settings.SECRET_KEY = "another"
    from datenstrecke.connections.models import Binding, SharedBinding

    # The field keeps the key that it has seen first.
    for model in (Binding, SharedBinding):
        field = model._meta.get_field("secrets")
        for name in ("keys", "f"):
            field.__dict__.pop(name, None)
    try:
        assert [*installation_verify()] == ["The secrets of the connection crm belong to another DJANGO_SECRET_KEY"]
    finally:
        for model in (Binding, SharedBinding):
            for name in ("keys", "f"):
                model._meta.get_field("secrets").__dict__.pop(name, None)
