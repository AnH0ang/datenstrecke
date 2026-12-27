import pytest
from django.core.exceptions import ValidationError

from datenstrecke.common.services import model_update
from datenstrecke.projects.tests.factories import ProjectFactory

pytestmark = pytest.mark.django_db


def test_only_the_named_fields_are_written():
    project = ProjectFactory(description="old")
    updated, changed = model_update(
        instance=project, fields=["description"], data={"description": "new", "slug": "other"}
    )
    updated.refresh_from_db()
    assert (changed, updated.description, updated.slug != "other") == (True, "new", True)


def test_nothing_is_saved_when_nothing_changes(django_assert_num_queries):
    project = ProjectFactory(description="same")
    with django_assert_num_queries(0):
        assert model_update(instance=project, fields=["description"], data={"description": "same"}) == (project, False)
        assert model_update(instance=project, fields=["description"], data={}) == (project, False)


def test_another_writer_keeps_its_fields():
    project = ProjectFactory()
    type(project).objects.filter(id=project.id).update(remote_error="written meanwhile")
    model_update(instance=project, fields=["description"], data={"description": "new"})
    project.refresh_from_db()
    assert (project.description, project.remote_error) == ("new", "written meanwhile")


def test_the_time_of_the_change_is_kept():
    project = ProjectFactory()
    before = project.updated_at
    model_update(instance=project, fields=["description"], data={"description": "new"})
    project.refresh_from_db()
    assert project.updated_at > before


def test_invalid_values_are_refused_before_the_save():
    project = ProjectFactory(description="old")
    with pytest.raises(ValidationError):
        model_update(instance=project, fields=["description"], data={"description": "x" * 501})
    project.refresh_from_db()
    assert project.description == "old"
