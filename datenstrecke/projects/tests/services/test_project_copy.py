import pytest
from django.conf import settings
from django.utils import timezone

from datenstrecke.access.models import RoleBinding
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.connections.services.channels import channel_set
from datenstrecke.connections.services.connections import connection_set
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.projects.selectors.reviews import review_rules_get
from datenstrecke.projects.services.branches import branch_create
from datenstrecke.projects.services.copies import project_copy
from datenstrecke.projects.services.projects import project_create, project_update
from datenstrecke.projects.services.reviews import branch_approve
from datenstrecke.projects.tests.utils import folder_of, rules_set
from datenstrecke.runs.models import Run, Snapshot
from datenstrecke.runs.selectors.triggers import trigger_list
from datenstrecke.runs.services.triggers import trigger_follow, trigger_start, trigger_sync
from datenstrecke.runs.services.watches import Look, trigger_look
from datenstrecke.runs.services.webhooks import trigger_webhook_create
from datenstrecke.runs.tests.factories import RunFactory
from datenstrecke.runs.tests.utils import build, edit
from datenstrecke.users.tests.factories import UserFactory

MANIFEST = """\
version: 2
project: shop
description: What people buy
# Every morning.
triggers:
  nightly: {cron: "0 5 * * *", build: [totals]}
"""


@pytest.fixture
def stocked(shop):
    """The shop with a trigger, a connection that has a secret, and a git host."""
    files = {"datenstrecke.yaml": MANIFEST}
    repositories.commit_write(folder_of("shop"), "main", files, "Add a trigger", "Olga", "owner@example.com")
    postgres = {"type": "database", "url": "postgresql://reader@db.test/shop", "password": "hush"}
    connection_set(project=shop, name="crm", description="Customers", bindings={"prod": postgres, "dev": postgres})
    project_update(project=shop, data={"remote_url": "https://git.test/shop", "keep_days": 30})
    return shop


def copy(source, actor, **values):
    return project_copy(source=source, slug="twin", actor=actor, **{"description": "", "data": True, **values})


def test_a_copy_has_the_files_and_their_history(stocked):
    actor = UserFactory(first_name="Paula")
    copied = copy(stocked, actor)
    ours, theirs = (
        repositories.commit_list(folder_of("twin"), "main"),
        repositories.commit_list(folder_of("shop"), "main"),
    )
    assert (ours[0].message, ours[0].author) == ("Copy shop", "Paula")
    assert [commit.id for commit in ours[1:]] == [commit.id for commit in theirs]
    # Only the name in the manifest differs, because `datenstrecke push` finds the project by it.
    after, before = (
        repositories.files_read(folder_of("twin"), "main"),
        repositories.files_read(folder_of("shop"), "main"),
    )
    assert {path for path in before if after[path] != before[path]} == {"datenstrecke.yaml"}
    assert "# Every morning." in after["datenstrecke.yaml"]
    manifest = definition_get(project=copied.project, ref="main").manifest
    assert (manifest.project, copied.project.description) == ("twin", "What people buy")
    assert [branch.name for branch in repositories.branch_list(folder_of("twin"))] == ["main"]
    assert copied.project.keep_days == 30


def test_secrets_and_what_only_one_project_can_have_stay_behind(stocked, owner):
    channel_set(project=stocked, name="alerts", kind="email", target="team@example.com", url="")
    BindingFactory(user=UserFactory(), role_name="viewer", project=stocked, environments="all")
    actor = UserFactory()
    copied = copy(stocked, actor)
    twin = copied.project
    assert copied.without_secrets == ["crm"]
    crm = twin.connections.get(name="crm")
    assert {binding.kind: (binding.config, binding.secrets) for binding in crm.bindings.all()} == {
        kind: ({"url": "postgresql://reader@db.test/shop"}, {}) for kind in ("prod", "dev")
    }
    assert crm.description == "Customers"
    assert not twin.remote_url
    assert not twin.remote_token
    assert not twin.channels.exists()
    roles = RoleBinding.objects.filter(project=twin).values_list("role__name", "user__email")
    assert sorted(roles) == [("admin", actor.email), ("trigger", "")]


def test_the_triggers_of_a_copy_wait(stocked, owner, inline):
    copied = copy(stocked, owner)
    assert copied.paused == ["nightly"]
    trigger_sync(project=copied.project)
    assert inline.schedules["trigger:twin:nightly"]["paused"] is True
    [view], _ = trigger_list(project=copied.project)
    assert view.paused


def test_no_event_starts_a_trigger_of_a_copy(stocked, owner, inline):
    events = """\
  report: {after: nightly, build: [out]}
  upload: {webhook: true, build: [out]}
  arrival: {watch: {datasets: [orders], every: 5m}, build: [out]}
"""
    repositories.commit_write(folder_of("shop"), "main", {"datenstrecke.yaml": MANIFEST + events}, "Edit", "Olga", "")
    trigger_webhook_create(project=stocked, name="upload", actor=owner)
    copied = copy(stocked, owner)
    twin = copied.project
    assert copied.paused == ["nightly", "report", "upload", "arrival"]
    trigger_sync(project=twin)
    assert {name: found["paused"] for name, found in inline.schedules.items()} == {
        "trigger:twin:nightly": True, "trigger:twin:arrival": True,
    }  # fmt: skip
    before = RunFactory(project=twin, environment="prod", trigger="nightly", status=Run.Status.SUCCEEDED)
    trigger_follow(run_id=str(before.id))
    with pytest.raises(ApplicationError, match="The trigger upload is paused"):
        trigger_start(project=twin, name="upload")
    # The address of the original leads to the original only.
    assert not twin.trigger_webhooks.exists()
    for path in twin.data_folder.rglob("orders.parquet"):
        for _ in range(3):
            assert trigger_look(slug="twin", name="arrival", now=timezone.now(), beat=lambda: None) == Look()
            path.touch()
    assert [run.id for run in twin.runs.all()] == [before.id]


def test_a_copy_has_the_rules_for_a_second_person_and_no_approval(stocked, owner):
    rules_set(stocked, "publish: true")
    edit(stocked, owner, "SUM(amount)", "MAX(amount)")
    commit = repositories.commit_get(folder_of("shop"), "work").id
    branch_approve(project=stocked, branch="work", commit=commit, comment="", actor=UserFactory())
    twin = copy(stocked, owner).project
    assert stocked.branch_approvals.exists()
    assert not twin.branch_approvals.exists()
    assert review_rules_get(project=twin).publish


def test_a_copy_builds_from_data_of_its_own(stocked, owner, inline):
    assert build(stocked, owner, inline).status == "succeeded"
    twin = copy(stocked, owner).project
    assert not Snapshot.objects.filter(project=twin).exists()
    root = twin.connections.get(name="files").bindings.get(kind="dev").config["root"]
    assert root == str((twin.data_folder / "files").resolve())
    (stocked.data_folder / "files/orders.parquet").unlink()
    (twin.data_folder / "files/out/totals.parquet").unlink()
    branch_create(project=twin, name="work")
    assert build(twin, owner, inline).status == "succeeded"
    assert (twin.data_folder / "files/out/totals.parquet").exists()


def test_a_copy_without_data_has_empty_folders(stocked, owner):
    twin = copy(stocked, owner, data=False, description="For tries").project
    assert [path.name for path in twin.data_folder.rglob("*")] == ["files"]
    assert twin.description == "For tries"
    assert definition_get(project=twin, ref="main").manifest.description == "For tries"


def test_an_example_can_be_copied(server, owner, inline):
    source = project_create(slug="bikes", actor=owner, template="bikeshare")
    twin = copy(source, owner).project
    branch_create(project=twin, name="work")
    # Its connections lead into its data folder in several ways, one of them in the address of a database.
    assert f"/{twin.folder}/" in twin.connections.get(name="fleet").bindings.get(kind="prod").config["url"]
    assert task_run(project=twin, environment="work", task="inspect")["diagnostics"] == []


def test_nothing_is_left_of_a_copy_that_fails(stocked, owner, monkeypatch):
    def full(*args, **options):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("datenstrecke.projects.services.copies.shutil.copytree", full)
    with pytest.raises(ApplicationError, match=r"could not be copied: .*No space left"):
        copy(stocked, owner)
    assert not Project.objects.filter(slug="twin").exists()
    assert not [*settings.REPOS_DIR.glob("*.git")][1:]
    assert stocked.data_folder.exists()


def test_a_manifest_with_errors_is_not_copied(stocked, owner):
    """Its triggers are unknown, so they could not be paused."""
    text = MANIFEST.replace("build: [totals]", "bild: [totals]")
    repositories.commit_write(
        folder_of("shop"), "main", {"datenstrecke.yaml": text}, "Break it", "Olga", "owner@example.com"
    )
    with pytest.raises(ApplicationError, match="has errors"):
        copy(stocked, owner)
    assert not [*settings.REPOS_DIR.glob("*.git")][1:]
