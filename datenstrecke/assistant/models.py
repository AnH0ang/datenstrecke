from django.conf import settings
from django.db import models
from encrypted_fields.fields import EncryptedJSONField

from datenstrecke.common.models import BaseModel
from datenstrecke.connections.models import NAME
from datenstrecke.projects.models import Project


class LanguageModel(BaseModel):
    """A model that a project connects itself, and that the assistant talks to.

    It is no `Connection`, because the secrets of connections are handed to the Python code of the project.
    """

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="language_models")
    name = models.CharField(max_length=64, validators=[NAME])
    type = models.CharField(max_length=32)
    config = models.JSONField(default=dict, blank=True)
    secrets = EncryptedJSONField(default=dict, blank=True)
    sees_rows = models.BooleanField(default=False)
    """Whether rows and single values may be sent to it, or only names and types."""
    tested_at = models.DateTimeField(null=True, blank=True)
    test_error = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "name"], name="language_model_name")]

    @property
    def provided(self) -> bool:
        """Whether the installation provides it to every project. Such a one is in no table."""
        return self._state.adding

    @property
    def secret_names(self) -> list[str]:
        """The secrets that are set. Their values can never be read back."""
        return sorted(self.secrets)


class Conversation(BaseModel):
    """What one person and the assistant said to each other about a project. Nobody else can read it."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="conversations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations")
    title = models.CharField(max_length=200, blank=True)
    """Its first question, until the person gives it a name. Empty for one from before there were several."""
    sees_rows = models.BooleanField(default=False)
    """Whether a model that may see rows took part. Rows can be in it from then on, so no other model may read it."""
    revision = models.CharField(max_length=64)
    """Changes with every answer, so that two of them cannot overwrite each other."""
    record = models.TextField()
    """What Pydantic AI keeps about a conversation besides its messages, as JSON."""


class Message(BaseModel):
    """One message, linked to the one before it. The JSON is that of Pydantic AI."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    # Text, because a JSON column of Postgres refuses the character 0, which rows can hold.
    content = models.TextField()
