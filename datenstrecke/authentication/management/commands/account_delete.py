from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from datenstrecke.authentication.services.deletions import account_delete
from datenstrecke.common.utils import email_normalize
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User


class Command(BaseCommand):
    help = "Deletes the account of a person who asks for it and cannot sign in."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("email")

    def handle(self, *args: Any, **options: Any) -> None:
        user = User.objects.filter(email=email_normalize(options["email"]), kind=User.Kind.PERSON).first()
        if user is None:
            raise CommandError(f"Nobody has the address {options['email']}")
        try:
            account_delete(user=user)
        except ApplicationError as error:
            raise CommandError(error.message) from error
        self.stdout.write(f"The account of {options['email']} is deleted")
