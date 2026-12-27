import factory
from factory.django import DjangoModelFactory

from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.tests.factories import UserFactory


class NotebookSessionFactory(DjangoModelFactory):
    class Meta:
        model = NotebookSession

    project = factory.SubFactory(ProjectFactory)
    environment = "work"
    path = "notebooks/explore.py"
    owner = factory.SubFactory(UserFactory)
