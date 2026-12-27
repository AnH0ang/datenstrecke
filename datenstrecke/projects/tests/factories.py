import factory
from factory.django import DjangoModelFactory

from datenstrecke.projects.models import Project


class ProjectFactory(DjangoModelFactory):
    """Only the row. A project with a repository is the fixture `shop`."""

    class Meta:
        model = Project

    slug = factory.Sequence(lambda n: f"project{n}")
