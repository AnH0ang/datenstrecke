import pytest

from datenstrecke.access.models import AuditEntry
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.registry.tests.factories import ModelFactory
from datenstrecke.runs.models import Pointer
from datenstrecke.runs.services import pointers
from datenstrecke.runs.services.pointers import pointer_move, pointers_copy
from datenstrecke.runs.tests.factories import PointerFactory, SnapshotFactory
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_a_pointer_moves_and_is_audited_once():
    project, actor = ProjectFactory(), UserFactory()
    first, second = SnapshotFactory(project=project), SnapshotFactory(project=project)
    values = {"project": project, "environment": "work", "actor": actor}
    for snapshot in (first, second, second):
        pointer_move(**values, snapshot=snapshot)
    pointer = Pointer.objects.get()
    assert (pointer.snapshot, pointer.fingerprint) == (second, second.fingerprint)
    assert AuditEntry.objects.filter(operation="pointer_move").count() == 2


def test_the_alias_of_a_model_follows(monkeypatch, django_capture_on_commit_callbacks):
    moved = []
    monkeypatch.setattr(pointers, "model_alias_set", lambda **values: moved.append(values))
    model = ModelFactory()
    with django_capture_on_commit_callbacks(execute=True):
        pointer_move(project=model.project, environment="prod", snapshot=model, actor=UserFactory())
    assert moved == [{"workspace": model.project.folder, "node": "churn_model", "environment": "prod", "version": "3"}]


def test_a_new_environment_starts_where_its_origin_is():
    pointer = PointerFactory(environment="prod")
    pointers_copy(project=pointer.project, source="main", target="work")
    copy = Pointer.objects.get(environment="work")
    assert (copy.snapshot, copy.node) == (pointer.snapshot, pointer.node)
