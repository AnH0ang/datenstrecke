import factory
from factory.django import DjangoModelFactory

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


class UserFactory(DjangoModelFactory):
    class Meta:
        model = User

    email = factory.Sequence(lambda n: f"person{n}@example.com")
    username = factory.LazyAttribute(lambda user: user.email)
    first_name = factory.Sequence(lambda n: f"Person {n}")


class BindingFactory(DjangoModelFactory):
    """`BindingFactory(user=…, role="viewer", project=…, environments="dev")`"""

    class Meta:
        model = RoleBinding

    class Params:
        role_name = "viewer"

    role = factory.LazyAttribute(lambda binding: Role.objects.get(name=binding.role_name))
    environments = "all"


__all__ = ["BindingFactory", "Project", "UserFactory"]
