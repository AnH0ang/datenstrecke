import tomllib

import pytest

from datenstrecke.authentication.tests.utils import service_sign_in
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.packages.models import PackageChange
from datenstrecke.packages.selectors import environment_get
from datenstrecke.packages.services.changes import package_change_fail, package_remove, package_set
from datenstrecke.packages.tests.factories import PackageChangeFactory
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of


def versions(project):
    found = environment_get(project=project, ref="work").packages
    return {package.name: (package.version, package.locked) for package in found}


def head():
    return repositories.commit_get(folder_of("shop"), "work")


def add(change, name, version="", extras=()):
    return change(package_set, name=name, version=version, extras=list(extras))


def test_a_package_is_locked_installed_and_committed(packed, change, settings):
    done = add(change, "tiny")
    assert (done.status, done.error, done.commit) == ("done", "", head().id)
    assert (head().message, head().author) == ("Add the package tiny", "Olga")
    assert versions(packed) == {"base": ("", "1.0"), "tiny": (">=2.0", "2.0"), "helper": ("", "1.0")}
    # It is installed before it is committed, so the next build starts at once.
    assert [path.name for path in settings.ENVIRONMENTS_DIR.rglob("site-packages/tiny.py")] == ["tiny.py"]
    assert "Resolved" in done.log
    assert "Installed" in done.log


def test_whoever_made_the_token_stands_behind_the_commit(packed, owner, change):
    done = change(package_set, actor=service_sign_in(packed, owner), name="tiny", version="", extras=[])
    assert (done.commit, head().author, head().committer) == (head().id, "ci", owner.email)


def test_another_version_replaces_the_entry(packed, change):
    add(change, "tiny")
    done = add(change, "Tiny", "1.0")
    assert (done.status, head().message) == ("done", "Change the package Tiny==1.0")
    # What only the newer version needed is gone.
    assert versions(packed) == {"base": ("", "1.0"), "tiny": ("==1.0", "1.0")}
    text, _ = repositories.file_read(folder_of("shop"), "work", "pyproject.toml")
    assert '"base",  # stays' in text
    assert "# What the steps import." in text
    add(change, "tiny")
    assert versions(packed)["tiny"] == ("", "2.0")


def test_a_package_leaves_with_what_it_needed(packed, change):
    add(change, "tiny")
    done = change(package_remove, name="tiny")
    assert (done.status, head().message) == ("done", "Remove the package tiny")
    assert versions(packed) == {"base": ("", "1.0")}


def test_nothing_is_committed_when_nothing_changes(packed, change):
    add(change, "tiny", "2.0")
    before = head().id
    done = add(change, "tiny", "2.0")
    assert (done.status, done.commit, head().id) == ("done", "", before)


@pytest.mark.parametrize(
    ("name", "version", "reason"),
    [
        ("nowhere", "", "The package index has no package nowhere"),
        ("tiny", "3.0", "tiny has no version 3.0"),
        ("tiny", ">=3", "tiny has no version that is new enough. The newest one is 2.0"),
        ("old", "", "This does not fit the other packages of the project: old needs base<1"),
        ("foreign", "", "The Python environment cannot be installed: The package has no file for the system"),
    ],
)
def test_a_failure_is_explained_and_changes_nothing(packed, change, name, version, reason):
    before = head().id
    failed = add(change, name, version)
    assert failed.status == "failed"
    assert failed.error.startswith(reason)
    assert failed.log
    assert head().id == before


def test_an_edit_in_the_meantime_is_not_overwritten(packed, change, monkeypatch):
    def meanwhile(folder, beat, output, **_):
        text = repositories.file_read(folder_of("shop"), "work", "pyproject.toml")[0].replace(
            'version = "0"', 'version = "1"'
        )
        repositories.commit_write(
            folder_of("shop"), "work", {"pyproject.toml": text}, "Edit", "Paul", "paul@example.com"
        )

    monkeypatch.setattr("datenstrecke.packages.services.execution.environment_ensure", meanwhile)
    failed = add(change, "tiny")
    assert (failed.status, head().message) == ("failed", "Edit")
    assert failed.error == "Somebody else changed the packages on work meanwhile. Try again"


def test_an_edit_of_a_flow_in_the_meantime_is_no_conflict(packed, change, monkeypatch):
    def meanwhile(folder, beat, output, **_):
        files = {"flows/new.yaml": "transforms: {}\n"}
        repositories.commit_write(folder_of("shop"), "work", files, "Add a flow", "Paul", "paul@example.com")

    monkeypatch.setattr("datenstrecke.packages.services.execution.environment_ensure", meanwhile)
    assert add(change, "tiny").status == "done"
    assert "flows/new.yaml" in repositories.files_read(folder_of("shop"), "work")


def test_one_change_at_a_time_on_a_branch(packed, owner, worker):
    PackageChangeFactory(project=packed, status=PackageChange.Status.INSTALLING)
    with pytest.raises(ApplicationError, match="still running on work"):
        package_set(project=packed, branch="work", name="tiny", extras=[], version="", actor=owner)


@pytest.mark.parametrize(
    ("service", "values", "code"),
    [
        (package_set, {"branch": "main", "name": "tiny", "extras": [], "version": ""}, "protected_branch"),
        (package_set, {"branch": "work", "name": "Datenstrecke", "extras": [], "version": "1"}, "engine_package"),
        (package_remove, {"branch": "work", "name": "datenstrecke"}, "engine_package"),
        (package_remove, {"branch": "work", "name": "tiny"}, "unknown_package"),
    ],
)
def test_what_cannot_be_changed_is_refused_at_once(packed, owner, worker, service, values, code):
    with pytest.raises(ApplicationError) as caught:
        service(project=packed, actor=owner, **values)
    assert caught.value.code == code
    assert not PackageChange.objects.exists()


def test_the_engine_gets_another_extra_and_keeps_its_place(shop, owner, change, monkeypatch):
    text, _ = repositories.file_read(folder_of("shop"), "main", "pyproject.toml")
    lock, _ = repositories.file_read(folder_of("shop"), "main", "uv.lock")
    files = {"pyproject.toml": text, "uv.lock": lock}
    repositories.commit_write(folder_of("shop"), "work", files, "Use datenstrecke", "Olga", "owner@example.com")
    seen = []

    def lock_only(arguments, *, folder, beat, output, **_):
        seen.append((arguments, (folder / "pyproject.toml").read_text()))

    monkeypatch.setattr("datenstrecke.packages.services.execution.uv_run", lock_only)
    monkeypatch.setattr("datenstrecke.packages.services.execution.environment_ensure", lambda *args, **_: None)
    assert add(change, "datenstrecke", extras=["ml", "snowflake"]).status == "done"
    [(arguments, written)] = seen
    assert arguments == ["lock", "--upgrade-package", "datenstrecke"]
    assert tomllib.loads(written)["project"]["dependencies"] == ["datenstrecke[ml,snowflake]"]
    assert tomllib.loads(written)["tool"]["uv"]["sources"] == tomllib.loads(text)["tool"]["uv"]["sources"]


def test_an_offline_pool_is_said_at_once(packed, owner, monkeypatch):
    monkeypatch.setattr(temporal, "pool_workers", lambda pool: [])
    with pytest.raises(ApplicationError) as caught:
        package_set(project=packed, branch="work", name="tiny", extras=[], version="", actor=owner)
    assert caught.value.code == "pool_offline"


def test_a_change_that_cannot_start_does_not_block_the_next(packed, owner, worker, monkeypatch):
    def offline(*args, **options):
        raise ApplicationError("The workflow service cannot be reached", code="temporal_offline")

    monkeypatch.setattr(temporal, "workflow_start", offline)
    monkeypatch.setattr("django.db.transaction.on_commit", lambda function: function())
    for _ in range(2):
        with pytest.raises(ApplicationError, match="cannot be reached"):
            package_set(project=packed, branch="work", name="tiny", extras=[], version="", actor=owner)
    assert list(PackageChange.objects.values_list("status", flat=True)) == ["failed", "failed"]


def test_a_lost_worker_ends_only_a_change_that_still_runs(db):
    running, done = PackageChangeFactory(status="locking"), PackageChangeFactory(status="done", commit="c1")
    for item in (running, done):
        package_change_fail(change_id=str(item.id), error="The worker did not finish: gone")
        item.refresh_from_db()
    assert (running.status, running.error) == ("failed", "The worker did not finish: gone")
    assert (done.status, done.error) == ("done", "")
