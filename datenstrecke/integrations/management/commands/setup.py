from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand

from datenstrecke.access.services import instance_admin_ensure, roles_setup
from datenstrecke.runs.services.pools import pools_setup
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create


class Command(BaseCommand):
    help = "Writes the preset roles and pools, and the first administrator if one is configured."

    def handle(self, *args: Any, **options: Any) -> None:
        roles_setup()
        pools_setup()
        email = settings.DATENSTRECKE_ADMIN_EMAIL
        password = settings.DATENSTRECKE_ADMIN_PASSWORD
        if email and password and settings.DATENSTRECKE_PASSWORD_SIGN_IN:
            user = User.objects.filter(email=email.lower()).first() or user_create(email=email, password=password)
            if not user.check_password(password):
                # Somebody else may have signed up with the address. This ends their sessions as well.
                user.set_password(password)
                user.save()
            instance_admin_ensure(user=user)
        self.stdout.write("Roles and pools are ready")
