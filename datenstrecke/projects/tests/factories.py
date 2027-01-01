import factory
from factory.django import DjangoModelFactory

from datenstrecke.organizations.services.default_organization import organization_default_ensure
from datenstrecke.projects.models import Project


class ProjectFactory(DjangoModelFactory):
    """Only the row. A project with a repository is the fixture `shop`."""

    class Meta:
        model = Project

    slug = factory.Sequence(lambda n: f"project{n}")
    organization = factory.LazyFunction(organization_default_ensure)
