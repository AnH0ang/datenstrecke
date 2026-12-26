import uuid

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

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


class RoleBinding(BaseModel):
    """Gives a role to a user or a group, on one project or on the instance."""

    user_id: uuid.UUID | None
    group_id: int | None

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
            raise ValidationError("Bind a role to a user or to a group")


class AuditEntry(models.Model):
    """Append-only. Names are copied, so an entry outlives what it is about."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    principal = models.CharField(max_length=254)
    token = models.CharField(max_length=64, blank=True)
    operation = models.CharField(max_length=64)
    scope = models.CharField(max_length=64, blank=True)
    project = models.CharField(max_length=64, blank=True, db_index=True)
    environment = models.CharField(max_length=128, blank=True)
    target = models.CharField(max_length=300, blank=True)
    outcome = models.CharField(max_length=16)
    request_id = models.CharField(max_length=64, blank=True)
