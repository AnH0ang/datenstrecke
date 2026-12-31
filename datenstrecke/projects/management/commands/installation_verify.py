from typing import Any

from django.core.management.base import BaseCommand, CommandError

from datenstrecke.projects.models import Project
from datenstrecke.projects.services.verification import installation_verify
from datenstrecke.runs.models import Pointer


class Command(BaseCommand):
    help = "Checks that the database and the files fit together, such as after a backup was restored."

    def handle(self, *args: Any, **options: Any) -> None:
        problems = [*installation_verify()]
        for problem in problems:
            self.stderr.write(problem)
        if problems:
            raise CommandError(f"{len(problems)} problems")
        projects, pointers = Project.objects.count(), Pointer.objects.count()
        self.stdout.write(f"{projects} projects with {pointers} current datasets and models are complete")
