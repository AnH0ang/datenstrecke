import factory
from factory.django import DjangoModelFactory

from datenstrecke.access.models import Role, RoleBinding


class RoleFactory(DjangoModelFactory):
    """A role of one's own: `RoleFactory(scopes=["dataset:*"])`"""

    class Meta:
        model = Role

    name = factory.Sequence(lambda n: f"role-{n}")


class BindingFactory(DjangoModelFactory):
    """`BindingFactory(user=…, role_name="viewer", project=…, environments="dev")`"""

    class Meta:
        model = RoleBinding

    class Params:
        role_name = "viewer"

    role = factory.LazyAttribute(lambda binding: Role.objects.get(name=binding.role_name))
    environments = "all"
