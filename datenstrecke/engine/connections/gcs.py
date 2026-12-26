import json
from typing import Any, ClassVar, Literal

from pydantic import Field

from datenstrecke.engine.connections.files import FileConnection


class Gcs(FileConnection):
    """Google Cloud Storage."""

    secrets: ClassVar[tuple[str, ...]] = ("service_account_key",)
    type: Literal["gcs"] = "gcs"
    bucket: str = Field(description="Bucket, with an optional prefix")
    service_account_key: str = Field(default="", description="The JSON key. Empty uses the machine's credentials")

    def base(self) -> str:
        return f"gs://{self.bucket}"

    def storage(self) -> dict[str, Any]:
        if not self.service_account_key:
            return {}
        return {
            "polars": {"google_service_account_key": self.service_account_key},
            "fsspec": {"token": json.loads(self.service_account_key)},
        }
