import factory
from factory.django import DjangoModelFactory

from datenstrecke.access.models import Role, RoleBinding


class BindingFactory(DjangoModelFactory):
    """`BindingFactory(user=…, role_name="viewer", project=…, environments="dev")`"""

    class Meta:
        model = RoleBinding

    class Params:
        role_name = "viewer"

    role = factory.LazyAttribute(lambda binding: Role.objects.get(name=binding.role_name))
    environments = "all"
