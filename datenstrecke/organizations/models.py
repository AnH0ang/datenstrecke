from typing import TYPE_CHECKING

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

from datenstrecke.common.models import BaseModel

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager

    from datenstrecke.projects.models import Project

SLUG = r"^[a-z][a-z0-9-]*$"


class Organization(BaseModel):
    """A company or a team: its projects, its people, and how much it may use. An installation has one at least.

    A limit that is empty is the one of the installation, `DATENSTRECKE_LIMITS`. Zero means that nothing is left of it.
    """

    # Reverse relations, which Django adds at run time.
    projects: "RelatedManager[Project]"
    usage: "RelatedManager[UsageRecord]"

    slug = models.CharField(
        max_length=48, unique=True, validators=[RegexValidator(SLUG, "Use lower-case letters, digits and -")]
    )
    name = models.CharField(max_length=100)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    pools = models.JSONField(default=list, blank=True)
    """The pools that its transforms may name besides the built-in ones. An empty list means every pool."""

    max_projects = models.PositiveIntegerField(null=True, blank=True)
    max_steps = models.PositiveIntegerField(null=True, blank=True)
    """How many steps of its builds run at the same time."""
    max_notebooks = models.PositiveIntegerField(null=True, blank=True)
    max_memory_gb = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0)])
    """For one step, preview or notebook."""
    max_cpus = models.PositiveIntegerField(null=True, blank=True)
    """For one step, preview or notebook."""
    max_step_minutes = models.PositiveIntegerField(null=True, blank=True)
    max_storage_gb = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0)])
    max_compute_hours = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0)])
    """In a calendar month, for steps, previews and notebooks together."""
    max_model_tokens = models.PositiveBigIntegerField(null=True, blank=True)
    """In a calendar month, of the language models that the installation provides."""

    def __str__(self) -> str:
        return self.slug


class UsageRecord(models.Model):
    """What an organisation has used, for limits and bills. It is only added to, and outlives what it is about: names
    are copied, and no project takes its records along."""

    class Kind(models.TextChoices):
        STEP = "step"
        TASK = "task"
        """A preview, a check, or whatever else somebody waits for."""
        NOTEBOOK = "notebook"
        TOKENS = "tokens"
        STORAGE = "storage"
        """How much was stored on a day."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    organization = models.ForeignKey(Organization, null=True, on_delete=models.SET_NULL, related_name="usage")
    organization_slug = models.CharField(max_length=48)
    project = models.CharField(max_length=64, blank=True)
    kind = models.CharField(max_length=16, choices=Kind)
    detail = models.CharField(max_length=128, blank=True)
    """The step, the task, or the language model."""
    seconds = models.FloatField(default=0)
    """How long a process ran."""
    memory = models.BigIntegerField(null=True, blank=True)
    """The most that it held, in bytes, if anybody has measured it."""
    amount = models.BigIntegerField(default=0)
    """Tokens, or stored bytes."""
    metered = models.BooleanField(default=True)
    """Whether it counts for a limit. The tokens of a model that a project pays itself do not."""
    source = models.CharField(max_length=200, unique=True)
    """What it was measured at, so that nothing counts twice."""

    class Meta:
        indexes = [models.Index(fields=["organization", "kind", "created_at"])]
