from datetime import UTC, date, datetime

import pytest
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.models import Run
from datenstrecke.runs.selectors.triggers import trigger_list
from datenstrecke.runs.services.publishing import branch_publish
from datenstrecke.runs.services.triggers import trigger_fire, trigger_pause
from datenstrecke.runs.tests.utils import edit

pytestmark = pytest.mark.django_db


def test_publishing_checks_prod_and_syncs_triggers(shop, owner, inline):
    manifest = repositories.file_read(folder_of("shop"), "work", "datenstrecke.yaml")[0]
    trigger = '\ntriggers:\n  nightly:\n    cron: "0 5 * * *"\n    timezone: Europe/Berlin\n    build: [out]\n'
    hashes = {file.path: file.hash for file in repositories.file_list(folder_of("shop"), "work")}
    files = [FileWrite("datenstrecke.yaml", manifest + trigger, hashes["datenstrecke.yaml"])]
    commit_create(project=shop, branch="work", message="Schedule", files=files, actor=owner)
    run = branch_publish(project=shop, branch="work", build=True, actor=owner).run
    assert run.environment == "prod"
    assert list(inline.schedules) == ["trigger:shop:nightly"]
    trigger_pause(project=shop, name="nightly", paused=True)
    assert inline.schedules["trigger:shop:nightly"]["paused"]
    assert trigger_list(project=shop)[0][0].paused


def test_publishing_refuses_what_fails_in_prod(shop, owner, inline):
    edit(shop, owner, "SUM(amount)", "SUM(nope)")
    with pytest.raises(ApplicationError, match="The check in prod failed"):
        branch_publish(project=shop, branch="work", build=False, actor=owner)


def test_publishing_refuses_a_branch_whose_flow_tests_fail(shop, owner, inline):
    case = "sums:\n  transform: sum_up\n  inputs: {data: in.csv}\n  expect: {data: out.csv}\n"
    files = [
        FileWrite("tests/main.yaml", case),
        FileWrite("tests/in.csv", "id,kind,amount\n1,a,1.0\n2,a,2.0\n"),
        FileWrite("tests/out.csv", "kind,amount\na,4.0\n"),
    ]
    commit_create(project=shop, branch="work", message="Test", files=files, actor=owner)
    before = repositories.commit_get(folder_of("shop"), "main")
    with pytest.raises(ApplicationError, match=r"1 of 1 flow tests fail\. sums: ") as refused:
        branch_publish(project=shop, branch="work", build=True, actor=owner)
    assert refused.value.code == "tests_failed"
    assert repositories.commit_get(folder_of("shop"), "main") == before
    assert not Run.objects.exists()

    hashes = {file.path: file.hash for file in repositories.file_list(folder_of("shop"), "work")}
    right = [FileWrite("tests/out.csv", "kind,amount\na,3.0\n", hashes["tests/out.csv"])]
    commit_create(project=shop, branch="work", message="Expect the sum", files=right, actor=owner)
    commit = branch_publish(project=shop, branch="work", build=False, actor=owner).commit
    assert commit


def test_a_trigger_with_nothing_to_do_records_no_run(shop, owner, inline):
    test_publishing_checks_prod_and_syncs_triggers(shop, owner, inline)
    Run.objects.all().delete()
    first = trigger_fire(slug="shop", name="nightly", scheduled_at=timezone.now())
    assert inline(first) == "succeeded"
    assert Run.objects.get().created_by.label == "trigger"
    second = trigger_fire(slug="shop", name="nightly", scheduled_at=timezone.now())
    assert inline(second) == "nothing"
    assert Run.objects.count() == 1


def test_the_date_of_a_triggered_run_is_the_date_in_its_time_zone(shop, owner, inline):
    test_publishing_checks_prod_and_syncs_triggers(shop, owner, inline)
    # Half past midnight in Berlin is still the day before in UTC.
    run = trigger_fire(slug="shop", name="nightly", scheduled_at=datetime(2026, 7, 1, 22, 30, tzinfo=UTC))
    assert Run.objects.get(id=run).run_date == date(2026, 7, 2)


def test_a_trigger_is_paused_by_its_name(shop, owner, inline):
    with pytest.raises(ApplicationError, match="No trigger nope on main"):
        trigger_pause(project=shop, name="nope", paused=True)
    test_publishing_checks_prod_and_syncs_triggers(shop, owner, inline)
    assert not trigger_pause(project=shop, name="nightly", paused=False).paused
    assert shop.trigger_states.count() == 1
