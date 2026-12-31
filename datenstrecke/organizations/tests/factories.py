import factory
from factory.django import DjangoModelFactory

from datenstrecke.organizations.models import Organization


class OrganizationFactory(DjangoModelFactory):
    class Meta:
        model = Organization

    slug = factory.Sequence(lambda n: f"company{n}")
    name = factory.Sequence(lambda n: f"Company {n}")
