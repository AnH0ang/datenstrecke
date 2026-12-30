from typing import TYPE_CHECKING, Any

from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext
from encrypted_fields.fields import EncryptedJSONField

from datenstrecke.common.models import BaseModel
from datenstrecke.connections.types import BaseConnection
from datenstrecke.projects.models import Project

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager

NAME = RegexValidator(r"^[a-z][a-z0-9_-]*$", "Use lower-case letters, digits, - and _")


class Connection(BaseModel):
    """A name that flow files use. Where it leads depends on the environment."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="connections")
    name = models.CharField(max_length=64, validators=[NAME])
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "name"], name="connection_name")]


class SharedConnection(BaseModel):
    """A connection that an administrator of the instance keeps for several projects, with its secrets in one place."""

    # The reverse of `Binding.shared`, which Django adds at run time.
    used_in: "RelatedManager[Binding]"
    bindings: "RelatedManager[SharedBinding]"

    name = models.CharField(max_length=64, unique=True, validators=[NAME])
    description = models.CharField(max_length=200, blank=True)
    everywhere = models.BooleanField(default=False)
    """Whether every project may use it, also one that somebody creates later."""
    projects = models.ManyToManyField(Project, blank=True, related_name="+")
    """The projects that may use it."""

    @property
    def project_names(self) -> list[str]:
        return sorted(project.slug for project in self.projects.all())

    @property
    def users(self) -> list["Binding"]:
        """Where projects have put it."""
        return sorted(
            self.used_in.all(), key=lambda item: (item.connection.project.slug, item.connection.name, item.kind)
        )

    def lent_to(self, project: Project) -> bool:
        return self.everywhere or any(item.id == project.id for item in self.projects.all())


class BaseBinding(BaseModel):
    """What a connection means in `prod`, or in every dev environment."""

    class Kind(models.TextChoices):
        PROD = "prod"
        DEV = "dev"

    kind = models.CharField(max_length=8, choices=Kind)
    type = models.CharField(max_length=32, blank=True)
    config = models.JSONField(default=dict, blank=True)
    secrets = EncryptedJSONField(default=dict, blank=True)
    tested_at = models.DateTimeField(null=True, blank=True)
    test_error = models.CharField(max_length=500, blank=True)

    class Meta:
        abstract = True

    def apart(self) -> tuple[dict[str, Any], dict[str, str]]:
        """The settings and the secrets. One that was made before can have a secret in its settings."""
        if self.type not in BaseConnection.registry:
            return self.config, self.secrets
        config, found = BaseConnection.registry[self.type].apart(self.config)
        return config, {**found, **self.secrets}

    @property
    def settings(self) -> dict[str, Any]:
        """What everybody may see who may see the connection."""
        return self.apart()[0]

    @property
    def secret_names(self) -> list[str]:
        """The secrets that are set. Their values can never be read back."""
        return sorted(self.apart()[1])


class SharedBinding(BaseBinding):
    """One of `prod` is never used for a branch, and the other way round, whatever a project asks for."""

    connection = models.ForeignKey(SharedConnection, on_delete=models.CASCADE, related_name="bindings")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["connection", "kind"], name="shared_binding_kind")]


class Binding(BaseBinding):
    connection = models.ForeignKey(Connection, on_delete=models.CASCADE, related_name="bindings")
    shared = models.ForeignKey(
        SharedConnection, null=True, blank=True, on_delete=models.CASCADE, related_name="used_in"
    )
    """Stands in the place of settings and secrets of its own."""

    class Meta:
        constraints = [models.UniqueConstraint(fields=["connection", "kind"], name="binding_kind")]

    @property
    def source(self) -> "Binding | SharedBinding | None":
        """What it means: itself, or what the shared connection has for the same kind of environment."""
        if self.shared is None:
            return self
        if not self.shared.lent_to(self.connection.project):
            return None
        return next((item for item in self.shared.bindings.all() if item.kind == self.kind), None)

    @property
    def refusal(self) -> str:
        """Why it cannot be used any more."""
        if self.source or self.shared is None:
            return ""
        if not self.shared.lent_to(self.connection.project):
            return gettext("This project may no longer use the shared connection {name}").format(name=self.shared.name)
        return gettext("The shared connection {name} has nothing for {kind}").format(
            name=self.shared.name, kind=self.kind
        )

    @property
    def shared_name(self) -> str:
        return self.shared.name if self.shared else ""

    @property
    def source_type(self) -> str:
        return self.source.type if self.source else ""

    @property
    def source_config(self) -> dict[str, Any]:
        return self.source.settings if self.source else {}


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
