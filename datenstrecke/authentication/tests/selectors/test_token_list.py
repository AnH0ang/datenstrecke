from datenstrecke.authentication.selectors import token_list, token_list_services
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.services import service_account_create


def test_tokens_come_with_their_owner_and_project(owner, django_assert_num_queries):
    project = ProjectFactory()
    for name in ("one", "two", "three"):
        token_create(owner=owner, project=project, name=name, scopes=["run:read"], days=5)
    with django_assert_num_queries(1):
        found = [(token.name, token.user.label, token.project.slug) for token in token_list(user=owner)]
    assert found == [(name, "Olga", project.slug) for name in ("three", "two", "one")]


def test_a_project_lists_the_tokens_of_its_accounts(owner):
    project = ProjectFactory()
    account = service_account_create(project=project, name="ci")
    token_create(owner=owner, project=project, name="mine", scopes=["run:read"], days=5)
    assert not token_list_services(project=project).exists()
    assert not token_list(user=account).exists()
