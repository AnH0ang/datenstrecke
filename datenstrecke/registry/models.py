from django.db import models

from datenstrecke.common.models import BaseModel
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import Snapshot
from datenstrecke.users.models import User


class ModelNote(BaseModel):
    """What people wrote about one version of a model. It goes when the version goes."""

    snapshot = models.OneToOneField(Snapshot, on_delete=models.CASCADE, related_name="note")
    text = models.TextField(blank=True)
    tags = models.JSONField(default=list, blank=True)
    edited_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    @property
    def editor(self) -> str:
        return self.edited_by.label if self.edited_by else ""


class ModelCard(BaseModel):
    """What only a person can say about a model, whatever its version. The rest of its card is known already."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="model_cards")
    node = models.CharField(max_length=128)
    purpose = models.TextField(blank=True)
    limitations = models.TextField(blank=True)
    contact = models.CharField(max_length=200, blank=True)
    edited_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "node"], name="model_card_key")]

    @property
    def editor(self) -> str:
        return self.edited_by.label if self.edited_by else ""
