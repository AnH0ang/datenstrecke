from django.db import models

from datenstrecke.common.models import BaseModel
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


class PackageChange(BaseModel):
    """A package that is added, changed or removed on a branch. A worker does it, and commits the result."""

    class Action(models.TextChoices):
        SET = "set"
        REMOVE = "remove"

    class Status(models.TextChoices):
        QUEUED = "queued"
        LOCKING = "locking"
        INSTALLING = "installing"
        SAVING = "saving"
        DONE = "done"
        FAILED = "failed"

    ACTIVE = (Status.QUEUED, Status.LOCKING, Status.INSTALLING, Status.SAVING)

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="package_changes")
    branch = models.CharField(max_length=128)
    action = models.CharField(max_length=8, choices=Action)
    name = models.CharField(max_length=128)
    requirement = models.CharField(max_length=500)
    """What is asked for, such as `pandas[excel]>=3`. Of a package that is removed, its name."""
    status = models.CharField(max_length=16, choices=Status, default=Status.QUEUED)
    error = models.CharField(max_length=1000, blank=True)
    log = models.TextField(blank=True)
    """What uv printed."""
    commit = models.CharField(max_length=40, blank=True)
    """Empty while it runs, and when nothing had to change."""
    actor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    token_maker = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    """The person who made the token of the service account that asked, and so stands behind the commit."""
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["project", "branch", "-created_at"])]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "branch"],
                condition=models.Q(status__in=["queued", "locking", "installing", "saving"]),
                name="package_change_one_at_a_time",
            )
        ]

    @property
    def active(self) -> bool:
        return self.status in self.ACTIVE
