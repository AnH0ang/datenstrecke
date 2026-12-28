from django.core.validators import RegexValidator
from django.db import models
from encrypted_fields.fields import EncryptedJSONField

from datenstrecke.common.models import BaseModel
from datenstrecke.projects.models import Project

NAME = RegexValidator(r"^[a-z][a-z0-9_-]*$", "Use lower-case letters, digits, - and _")


class Connection(BaseModel):
    """A name that flow files use. Where it leads depends on the environment."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="connections")
    name = models.CharField(max_length=64, validators=[NAME])
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "name"], name="connection_name")]


class Binding(BaseModel):
    """What a connection means in `prod`, or in every dev environment."""

    class Kind(models.TextChoices):
        PROD = "prod"
        DEV = "dev"

    connection = models.ForeignKey(Connection, on_delete=models.CASCADE, related_name="bindings")
    kind = models.CharField(max_length=8, choices=Kind)
    type = models.CharField(max_length=32)
    config = models.JSONField(default=dict, blank=True)
    secrets = EncryptedJSONField(default=dict, blank=True)
    tested_at = models.DateTimeField(null=True, blank=True)
    test_error = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["connection", "kind"], name="binding_kind")]

    @property
    def secret_names(self) -> list[str]:
        """The secrets that are set. Their values can never be read back."""
        return sorted(self.secrets)


class Channel(BaseModel):
    """Where notifications go. The manifest refers to it by name."""

    class Kind(models.TextChoices):
        WEBHOOK = "webhook"
        SLACK = "slack"
        TEAMS = "teams"
        DISCORD = "discord"
        EMAIL = "email"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="channels")
    name = models.CharField(max_length=64, validators=[NAME])
    kind = models.CharField(max_length=16, choices=Kind)
    target = models.CharField(max_length=500, blank=True)
    """An address that is no secret: the e-mail address, or the host of a webhook."""
    secrets = EncryptedJSONField(default=dict, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    send_error = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "name"], name="channel_name")]
