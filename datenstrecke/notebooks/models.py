import uuid
from urllib.parse import urlsplit

from django.conf import settings
from django.db import models

from datenstrecke.common.models import BaseModel
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


class NotebookSession(BaseModel):
    """One marimo edit server. Only its owner reaches it."""

    class Status(models.TextChoices):
        STARTING = "starting"
        RUNNING = "running"
        STOPPED = "stopped"
        FAILED = "failed"

    class Theme(models.TextChoices):
        SYSTEM = "system"
        LIGHT = "light"
        DARK = "dark"

    ACTIVE = (Status.STARTING, Status.RUNNING)

    owner_id: uuid.UUID

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="notebook_sessions")
    environment = models.CharField(max_length=128)
    path = models.CharField(max_length=300)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    token_maker = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    """The person who made the token of the service account that owns it, and so stands behind its commit."""
    theme = models.CharField(max_length=16, choices=Theme, default=Theme.SYSTEM)
    """How marimo looks, unless the project says it. With `system`, it follows the browser."""
    status = models.CharField(max_length=16, choices=Status, default=Status.STARTING)
    address = models.CharField(max_length=128, blank=True)
    """Host and port of the worker that runs it."""
    error = models.CharField(max_length=500, blank=True)
    commit = models.CharField(max_length=40, blank=True)
    seen_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    @property
    def url(self) -> str:
        """Its path. `notebook_session_open` knows the whole address."""
        return f"/notebooks/{self.id}/"

    @property
    def host(self) -> str:
        """The name that all notebooks of its owner have for themselves. No code of anybody else runs there, and none of
        the Studio."""
        return f"{self.owner_id.hex}.{settings.NOTEBOOK_HOST}"

    @property
    def origin(self) -> str:
        """The address of the page that it runs in. Development does not know its own, and it is empty there."""
        if not settings.NOTEBOOK_HOST:
            return settings.STUDIO_URL
        return f"{urlsplit(settings.STUDIO_URL).scheme or 'https'}://{self.host}"
