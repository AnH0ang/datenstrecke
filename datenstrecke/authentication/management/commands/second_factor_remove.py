from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from datenstrecke.access.services.audit import audit_record
from datenstrecke.authentication.selectors import second_factor_list
from datenstrecke.authentication.services.second_factors import second_factor_remove
from datenstrecke.common.utils import email_normalize


class Command(BaseCommand):
    help = "Takes the second factor away from an account. For the last administrator, whom nobody else can help."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("email")

    def handle(self, *args: Any, **options: Any) -> None:
        factor = second_factor_list().filter(user__email=email_normalize(options["email"])).first()
        if factor is None:
            raise CommandError(f"{options['email']} has no second factor")
        second_factor_remove(user=factor.user)
        audit_record(actor=factor.user, operation="second_factor_take", target="on the server")
        self.stdout.write(f"{factor.user.email} signs in with the password alone again")
