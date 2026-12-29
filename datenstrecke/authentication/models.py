import uuid

from django.db import models
from django.utils import timezone

from datenstrecke.common.models import BaseModel
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


class Token(BaseModel):
    """A key for the CLI or CI. It carries a subset of its owner's scopes in one project."""

    project_id: uuid.UUID

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="tokens")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tokens")
    name = models.CharField(max_length=64)
    prefix = models.CharField(max_length=12)
    digest = models.CharField(max_length=64, unique=True)
    scopes = models.JSONField()
    expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    """The person who made it, also with a token. Empty for a token from before this was recorded."""

    @property
    def expired(self) -> bool:
        return self.expires_at <= timezone.now()
