from allauth.socialaccount.models import SocialAccount
from django.db import transaction

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.selectors.bindings import instance_admin_known
from datenstrecke.access.services.accounts import access_revoke
from datenstrecke.access.services.bindings import binding_set
from datenstrecke.authentication.models import SecondFactor
from datenstrecke.common.utils import email_normalize
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create, user_password_set


def instance_admin_ensure(*, user: User) -> None:
    role = Role.objects.get(name="instance-admin")
    binding_set(role=role, project=None, environments=RoleBinding.Environments.ALL, actor=None, user=user)


@transaction.atomic
def instance_admin_setup(*, email: str, password: str) -> User:
    """The administrator that the operator configured. Only a password that they have chosen since then wins over the
    configured one."""
    user = User.objects.filter(email=email_normalize(email)).first() or user_create(email=email, password=password)
    known = instance_admin_known(user=user)
    if not (known and user.password_changed_at) and not user.check_password(password):
        # Somebody else may have signed up with the address. This ends their sessions as well.
        user_password_set(user=user, password=password)
    if not known:
        # Or they came through a provider, or turned on a second factor of their own. The administrator can come through
        # the provider again, if it has checked the address.
        SecondFactor.objects.filter(user=user).delete()
        accounts = SocialAccount.objects.filter(user=user)
        if accounts or user.tokens.exists():
            access_revoke(user=user, accounts=accounts)
    instance_admin_ensure(user=user)
    return user
