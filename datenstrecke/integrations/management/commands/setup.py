from typing import Any

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandParser

from datenstrecke.access.services import instance_admin_setup, roles_setup
from datenstrecke.runs.services.pools import pools_setup


class Command(BaseCommand):
    help = "Writes the preset roles and pools, and the first administrator if one is configured."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--migrate", action="store_true", help="Apply the migrations first, in the same process.")

    def handle(self, *args: Any, **options: Any) -> None:
        if options["migrate"]:
            call_command("migrate", interactive=False)
        roles_setup()
        pools_setup()
        email = settings.DATENSTRECKE_ADMIN_EMAIL
        password = settings.DATENSTRECKE_ADMIN_PASSWORD
        if email and password and settings.DATENSTRECKE_PASSWORD_SIGN_IN:
            instance_admin_setup(email=email, password=password)
        self.stdout.write("Roles and pools are ready")
