import pytest

from datenstrecke.access.selectors.places import organization_list_granted
from datenstrecke.access.selectors.scopes import scopes_effective
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services.accounts import account_welcome
from datenstrecke.catalog.selectors.sharing import shared_list
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.services.sessions import session_limits_check
from datenstrecke.organizations.limits import limits_get
from datenstrecke.organizations.models import Organization, UsageRecord
from datenstrecke.organizations.selectors.organizations import month_end, month_start
from datenstrecke.organizations.services.default_organization import organization_default_ensure
from datenstrecke.organizations.services.limits import limit_tokens_check
from datenstrecke.organizations.services.organizations import organization_limits_set, project_move
from datenstrecke.organizations.services.usage import storage_measure, usage_add
from datenstrecke.organizations.tests.factories import OrganizationFactory
from datenstrecke.projects.services.projects import project_create
from datenstrecke.projects.services.uploads import upload_create
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.selectors.payloads import tenancy_get
from datenstrecke.runs.services.nodes import node_execute, place_take
from datenstrecke.runs.services.runs import run_create, run_plan
from datenstrecke.runs.tests.factories import RunFactory
from datenstrecke.runs.tests.utils import build
from datenstrecke.users.tests.factories import UserFactory


def limit(project, **values):
    organization_limits_set(organization=project.organization, data=values)
    project.refresh_from_db()


def refused(call, **values):
    with pytest.raises(ApplicationError) as error:
        call(**values)
    return error.value.code


def test_a_limit_comes_from_the_installation_unless_an_organization_has_its_own(settings, shop):
    settings.LIMITS = {"projects": "5", "memory_gb": "1.5"}
    limit(shop, projects=2)
    found = limits_get(organization=shop.organization)
    assert (found.projects, found.memory_gb, found.steps) == (2, 1.5, None)
    limit(shop, projects=None, cpus=3, step_minutes=10)
    assert limits_get(organization=shop.organization).projects == 5
    room = tenancy_get(project=shop).limits
    assert (room.memory, room.cpus, room.seconds) == (int(1.5 * 1024**3), 3, 600)


def test_no_more_projects_than_allowed(shop, owner):
    limit(shop, projects=1)
    assert refused(project_create, slug="second", actor=owner, organization=shop.organization) == "limit_projects"
    assert project_create(slug="second", actor=owner, organization=OrganizationFactory()).slug == "second"


def test_nothing_starts_once_the_hours_of_the_month_are_used(shop, owner, inline):
    limit(shop, compute_hours=1)
    usage_add(project=shop, kind=UsageRecord.Kind.NOTEBOOK, seconds=3500)
    run_create(project=shop, environment="work", actor=owner)
    usage_add(project=shop, kind=UsageRecord.Kind.TASK, seconds=200)
    assert refused(run_create, project=shop, environment="work", actor=owner) == "limit_compute"
    # Another month has hours of its own.
    UsageRecord.objects.update(created_at=month_start() - (month_end(month_start()) - month_start()) / 2)
    run_create(project=shop, environment="work", actor=owner)


def test_a_full_store_takes_no_builds_and_no_uploads(shop, owner, inline, settings):
    from django.core.files.uploadedfile import SimpleUploadedFile

    build(shop, owner, inline)
    limit(shop, storage_gb=0.0000001)
    assert refused(run_create, project=shop, environment="work", actor=owner) == "limit_storage"
    file = SimpleUploadedFile("more.csv", b"id\n1\n")
    assert refused(upload_create, project=shop, file=file) == "limit_storage"


def test_only_the_tokens_that_the_installation_pays_count(shop):
    limit(shop, model_tokens=1000)
    usage_add(project=shop, kind=UsageRecord.Kind.TOKENS, amount=5000, metered=False)
    limit_tokens_check(organization=shop.organization)
    usage_add(project=shop, kind=UsageRecord.Kind.TOKENS, amount=1000)
    assert refused(limit_tokens_check, organization=shop.organization) == "limit_tokens"


def test_notebook_sessions_are_counted_for_the_whole_organization(shop, owner):
    limit(shop, notebooks=1)
    NotebookSession.objects.create(project=shop, environment="work", path="notebooks/a.py", owner=owner)
    assert refused(session_limits_check, organization=shop.organization) == "limit_notebooks"
    session_limits_check(organization=OrganizationFactory())


def test_a_step_waits_until_its_organization_has_a_place(shop, owner, inline):
    limit(shop, steps=1)
    running = NodeExecution.objects.create(
        run=RunFactory(project=shop, status=Run.Status.RUNNING), node="slow", type="python", position=0,
        action="build", status=NodeExecution.Status.RUNNING,
    )  # fmt: skip
    run = run_create(project=shop, environment="work", actor=owner)
    [step, *_] = run_plan(run_id=str(run.id), beat=lambda: None)
    assert node_execute(run_id=str(run.id), node=step.node, beat=lambda: None) == "busy"
    execution = run.nodes.select_related("run__project__organization").get(node=step.node)
    assert (execution.status, execution.attempts) == ("queued", 0)
    # An attempt that comes again after a crash has its place already.
    assert place_take(execution=running)
    NodeExecution.objects.filter(id=running.id).update(status=NodeExecution.Status.BUILT)
    assert node_execute(run_id=str(run.id), node=step.node, beat=lambda: None) == "good"


def test_every_step_and_task_leaves_a_record(shop, owner, inline):
    run = build(shop, owner, inline)
    kinds = [*UsageRecord.objects.order_by("id").values_list("kind", "detail")]
    built = [("step", node.node) for node in run.nodes.filter(status="built").order_by("position")]
    assert kinds[0] == ("task", "plan")
    assert {*built} <= {*kinds}


def test_the_storage_of_a_day_counts_once(shop, owner, inline):
    build(shop, owner, inline)
    storage_measure()
    storage_measure()
    [record] = UsageRecord.objects.filter(kind="storage")
    files = sum(path.stat().st_size for path in shop.data_folder.rglob("*") if path.is_file())
    assert record.amount > files > 0


def test_a_pool_that_is_closed_to_an_organization(shop, owner, inline, monkeypatch):
    limit(shop, pools=["small"])
    run = run_create(project=shop, environment="work", actor=owner)
    monkeypatch.setattr("datenstrecke.runs.services.runs.temporal.DEFAULT", "other")
    assert run_plan(run_id=str(run.id), beat=lambda: None) == []
    run.refresh_from_db()
    assert "may not use the pool default" in run.error


def test_datasets_are_shared_inside_of_an_organization_only(shop, owner, inline):
    from datenstrecke.catalog.tests.utils import shared

    shared("shop", "totals", "true")
    neighbour = project_create(slug="finance", actor=owner, organization=shop.organization)
    assert [item.dataset for item in shared_list(project=neighbour)] == ["totals"]
    project_move(project=neighbour, organization=OrganizationFactory())
    neighbour.refresh_from_db()
    assert shared_list(project=neighbour) == []


def test_whoever_signs_up_gets_an_organization_of_their_own(settings, roles):
    settings.SIGN_UP_ORGANIZATIONS = True
    first, second = UserFactory(email="pat@acme.test"), UserFactory(email="pat@other.test")
    for user in (first, second, first):
        account_welcome(user=user)
    ours, theirs = (Organization.objects.get(created_by=user) for user in (first, second))
    assert ours.slug != theirs.slug
    assert ours.slug.startswith("pat-")
    assert [*organization_list_granted(user=first, scope="project:create")] == [ours]
    assert "member:write" in scopes_effective(user=first, project="", environment="", organization=ours.slug)
    assert scopes_effective(user=first, project="", environment="", organization=theirs.slug) == []


def test_without_that_everybody_comes_into_the_first_one(roles):
    user = UserFactory()
    account_welcome(user=user)
    first = organization_default_ensure()
    assert [*organization_list_granted(user=user, scope="project:create")] == [first]
    assert "member:write" not in scopes_effective(user=user, project="", environment="", organization=first.slug)


def test_a_role_in_an_organization_counts_in_its_projects(shop):
    user = UserFactory()
    BindingFactory(user=user, organization=shop.organization, role_name="viewer")
    assert "flow:read" in scopes_effective(user=user, project="shop", environment="prod")
    project_move(project=shop, organization=OrganizationFactory())
    assert scopes_effective(user=user, project="shop", environment="prod") == []
