import factory
from factory.django import DjangoModelFactory

from datenstrecke.packages.models import PackageChange
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.tests.factories import UserFactory


class PackageChangeFactory(DjangoModelFactory):
    class Meta:
        model = PackageChange

    project = factory.SubFactory(ProjectFactory)
    branch = "work"
    action = PackageChange.Action.SET
    name = "tiny"
    requirement = "tiny"
    actor = factory.SubFactory(UserFactory)
