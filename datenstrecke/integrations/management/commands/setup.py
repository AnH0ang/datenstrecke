from typing import Any

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from datenstrecke.access.services import roles_setup
from datenstrecke.authentication.services import administrator_ensure
from datenstrecke.runs.services import pools_setup


class Command(BaseCommand):
    help = "Writes the cache table, the preset roles and pools, and the first administrator if one is configured."

    def handle(self, *args: Any, **options: Any) -> None:
        call_command("createcachetable")
        roles_setup()
        pools_setup()
        email = settings.DATENSTRECKE_ADMIN_EMAIL
        password = settings.DATENSTRECKE_ADMIN_PASSWORD
        if email and password and settings.DATENSTRECKE_PASSWORD_SIGN_IN:
            administrator_ensure(email=email, password=password)
        self.stdout.write("Roles and pools are ready")
