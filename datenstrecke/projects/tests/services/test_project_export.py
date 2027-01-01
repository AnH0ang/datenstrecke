import io
import json
import zipfile
from zipfile import ZipFile

import polars as pl
import pygit2
import pytest
from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.connections.services.connections import connection_set
from datenstrecke.projects.services import exports
from datenstrecke.runs.tests.utils import build
from datenstrecke.users.tests.factories import UserFactory

SECRET = "only-the-server-knows"


@pytest.fixture
def filled(shop, owner, inline):
    build(shop, owner, inline)
    bindings = {"prod": {"type": "database", "url": "postgresql://me@db.test/crm", "password": SECRET}}
    connection_set(project=shop, name="crm", description="", bindings=bindings)
    return shop


def exported(client, project) -> ZipFile:
    answer = client.get(reverse("api:projects:project-export", args=[project.slug]))
    assert answer.status_code == 200, answer.content
    return ZipFile(io.BytesIO(b"".join(answer.streaming_content)))


def test_everything_is_in_the_file_and_no_secret(filled, owner, client_of, tmp_path):
    archive = exported(client_of(owner), filled)
    names = {*archive.namelist()}
    assert {"README.txt", "project.json", "runs.jsonl", "audit.jsonl", "data/files/orders.parquet"} <= names
    rows = pl.read_parquet(archive.read("snapshots/work/totals.parquet"))
    assert rows.height == 2
    about = json.loads(archive.read("project.json"))
    assert about["connections"][0]["bindings"]["prod"]["secrets"] == ["password"]
    assert about["members"][0]["email"] == "owner@example.com"
    [run] = map(json.loads, archive.read("runs.jsonl").splitlines())
    assert run["status"] == "succeeded"
    archive.extractall(tmp_path)
    assert SECRET not in "".join(path.read_text(errors="replace") for path in tmp_path.rglob("*") if path.is_file())
    # The repository works as it is.
    cloned = pygit2.clone_repository(str(tmp_path / "repository.git"), str(tmp_path / "clone"))
    assert (tmp_path / "clone/flows/main.yaml").exists()
    assert "origin/work" in cloned.branches.remote


def test_a_link_in_the_files_of_a_project_leads_nowhere(filled, owner, client_of, tmp_path):
    (tmp_path / "of-the-server").write_text(SECRET)
    (filled.data_folder / "stolen").symlink_to(tmp_path / "of-the-server")
    (filled.data_folder / "folder").symlink_to(tmp_path)
    archive = exported(client_of(owner), filled)
    assert not [name for name in archive.namelist() if "stolen" in name or "of-the-server" in name]


def test_what_is_gone_is_named(filled, owner, client_of, server):
    for file in (server / "store" / filled.folder / "totals").rglob("*.parquet"):
        file.unlink()
    archive = exported(client_of(owner), filled)
    assert "Missing: the rows of work/totals" in archive.read("README.txt").decode()


def test_it_takes_every_right_to_read(filled, client_of):
    address = reverse("api:projects:project-export", args=[filled.slug])
    developer, half = UserFactory(), UserFactory()
    BindingFactory(user=developer, project=filled, role_name="developer")
    BindingFactory(user=half, project=filled, role_name="admin", environments="dev")
    assert client_of(developer).get(address).status_code == 403
    assert client_of(half).get(address).status_code == 403


def test_only_a_few_at_once(filled, owner, client_of, monkeypatch):
    monkeypatch.setattr(exports, "PLACES", exports.BoundedSemaphore(1))
    client, address = client_of(owner), reverse("api:projects:project-export", args=[filled.slug])
    first = client.get(address)
    assert client.get(address).json()["errors"][0]["code"] == "busy"
    assert zipfile.is_zipfile(io.BytesIO(b"".join(first.streaming_content)))
    assert client.get(address).status_code == 200
