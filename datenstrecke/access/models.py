import uuid

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from datenstrecke.access.scopes import INSTANCE_SCOPES
from datenstrecke.common.models import BaseModel
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


class Role(BaseModel):
    """A named set of scopes. A scope may be a pattern with *, such as `dataset:*`."""

    name = models.SlugField(max_length=64, unique=True)
    description = models.CharField(max_length=200, blank=True)
    scopes = models.JSONField()
    preset = models.BooleanField(default=False)

    def __str__(self) -> str:
        return self.name

    @property
    def about(self) -> str:
        """The description. The ones of the preset roles are in the language of whoever reads them."""
        return gettext(self.description) if self.preset and self.description else self.description

    @property
    def instance(self) -> bool:
        """Whether it holds a scope that only exists on the instance."""
        return "*" in self.scopes or not INSTANCE_SCOPES.isdisjoint(self.scopes)


class RoleBinding(BaseModel):
    """Gives a role to a user or a group, on one project or on the instance."""

    user_id: uuid.UUID | None
    group_id: int | None
    project_id: uuid.UUID | None

    class Environments(models.TextChoices):
        ALL = "all"
        PROD = "prod"
        DEV = "dev"

    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="bindings")
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name="bindings")
    group = models.ForeignKey(Group, null=True, blank=True, on_delete=models.CASCADE, related_name="bindings")
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.CASCADE, related_name="bindings")
    environments = models.CharField(max_length=8, choices=Environments, default=Environments.ALL)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(user=None, group__isnull=False) | Q(user__isnull=False, group=None),
                name="binding_one_principal",
            ),
            models.UniqueConstraint(
                fields=["role", "user", "group", "project", "environments"],
                name="binding_unique",
                nulls_distinct=False,
            ),
        ]

    def clean(self) -> None:
        if (self.user is None) == (self.group is None):
            raise ValidationError(_("Bind a role to a user or to a group"))

    @property
    def kind(self) -> str:
        return self.user.kind if self.user else "group"

    @property
    def pending(self) -> bool:
        """Whether it waits for a person who has never signed in."""
        return self.user is not None and self.user.pending

    @property
    def principal_id(self) -> str:
        return str(self.user_id or self.group_id)

    @property
    def name(self) -> str:
        return self.user.label if self.user else self.group.name if self.group else ""

    @property
    def email(self) -> str:
        return self.user.email if self.user else ""


class AuditEntry(models.Model):
    """Append-only. Names are copied, so an entry outlives what it is about."""

    class Outcome(models.TextChoices):
        ALLOWED = "allowed"
        DENIED = "denied"
        FAILED = "failed"

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    principal = models.CharField(max_length=254)
    token = models.CharField(max_length=64, blank=True)
    operation = models.CharField(max_length=64)
    scope = models.CharField(max_length=64, blank=True)
    project = models.CharField(max_length=64, blank=True, db_index=True)
    environment = models.CharField(max_length=128, blank=True)
    target = models.CharField(max_length=300, blank=True)
    outcome = models.CharField(max_length=16, choices=Outcome)
    request_id = models.CharField(max_length=64, blank=True)
