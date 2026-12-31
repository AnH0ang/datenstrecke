import os

from django.db import models

from datenstrecke.common.models import BaseModel


class Release(BaseModel):
    """The newest release of datenstrecke, as GitHub named it the last time. There is one row at most."""

    version = models.CharField(max_length=32)

    @property
    def notes(self) -> str:
        """The page that says what is new in it."""
        return f"https://github.com/AnH0ang/datenstrecke/releases/tag/v{self.version}"

    @property
    def guide(self) -> str:
        """The page that says how to update this installation. Kubernetes tells every container that it runs there."""
        page = "kubernetes" if "KUBERNETES_SERVICE_HOST" in os.environ else "docker-compose"
        return f"https://anh0ang.github.io/datenstrecke/docs/self-hosting/{page}/#update"
