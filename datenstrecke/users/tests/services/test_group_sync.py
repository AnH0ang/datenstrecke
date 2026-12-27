import pytest
from django.contrib.auth.models import Group

from datenstrecke.users.services import group_sync
from datenstrecke.users.tests.factories import UserFactory


@pytest.mark.django_db
def test_groups_are_those_of_the_provider():
    user = UserFactory()
    user.groups.add(Group.objects.create(name="left"), Group.objects.create(name="stays"))
    group_sync(user=user, names=["stays", "new"])
    assert set(user.group_names) == {"stays", "new"}
    assert Group.objects.filter(name="left").exists()
