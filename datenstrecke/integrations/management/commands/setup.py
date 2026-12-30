from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand

from datenstrecke.access.services import instance_admin_setup, roles_setup
from datenstrecke.assistant.services.language_models import ollama_connect
from datenstrecke.projects.models import Project
from datenstrecke.runs.services.pools import pools_setup


class Command(BaseCommand):
    help = "Writes the preset roles and pools, and the first administrator if one is configured."

    def handle(self, *args: Any, **options: Any) -> None:
        roles_setup()
        pools_setup()
        email = settings.DATENSTRECKE_ADMIN_EMAIL
        password = settings.DATENSTRECKE_ADMIN_PASSWORD
        if email and password and settings.DATENSTRECKE_PASSWORD_SIGN_IN:
            instance_admin_setup(email=email, password=password)
        for project in Project.objects.all():
            ollama_connect(project=project)
        self.stdout.write("Roles and pools are ready")
