import pytest
from django.core.exceptions import ValidationError

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.services.projects import project_update
from datenstrecke.projects.tests.factories import ProjectFactory

pytestmark = pytest.mark.django_db


def test_only_settings_can_be_changed():
    project = ProjectFactory(slug="shop")
    project_update(project=project, data={"keep_days": 30, "slug": "other", "remote_error": "x"})
    project.refresh_from_db()
    assert (project.keep_days, project.slug, project.remote_error) == (30, "shop", "")


def test_bad_settings_are_refused():
    project = ProjectFactory()
    with pytest.raises(ApplicationError, match="https address"):
        project_update(project=project, data={"remote_url": "file:///etc"})
    with pytest.raises(ValidationError):
        project_update(project=project, data={"keep_days": -1})


def test_a_project_outlives_who_made_it(django_user_model):
    # The account is gone, so `created_by` is empty. The settings can still be changed.
    project = ProjectFactory(created_by=None)
    assert project_update(project=project, data={"keep_snapshots": 9}).keep_snapshots == 9


def test_the_token_of_the_git_host_goes_to_no_other_address(shop):
    project_update(project=shop, data={"remote_url": "https://git.example.com/shop", "remote_token": "hush"})
    with pytest.raises(ApplicationError, match="the token has to be given again") as refused:
        project_update(project=shop, data={"remote_url": "https://evil.example.com/shop"})
    assert refused.value.code == "secrets_needed"
    shop.refresh_from_db()
    assert (shop.remote_url, shop.remote_token) == ("https://git.example.com/shop", "hush")
    project_update(project=shop, data={"remote_url": "https://git.example.com/shop", "keep_days": 3})
    assert shop.remote_token == "hush"
    project_update(project=shop, data={"remote_url": ""})
    shop.refresh_from_db()
    assert not shop.remote_token
