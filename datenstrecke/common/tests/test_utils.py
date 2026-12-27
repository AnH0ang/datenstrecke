import pytest

from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.projects.models import Project
from datenstrecke.projects.tests.factories import ProjectFactory

pytestmark = pytest.mark.django_db


def test_a_model_and_a_queryset_can_be_searched():
    project = ProjectFactory(slug="shop")
    assert get_object(Project, slug="shop") == project
    assert get_object(Project.objects.filter(slug="shop"), id=project.id) == project


def test_a_miss_is_no_http_error():
    ProjectFactory(slug="shop")
    with pytest.raises(NotFoundError):
        get_object(Project, slug="other")
    with pytest.raises(NotFoundError):
        get_object(Project.objects.exclude(slug="shop"), slug="shop")
