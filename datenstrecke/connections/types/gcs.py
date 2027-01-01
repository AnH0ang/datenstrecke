import json
from typing import ClassVar, Literal

from pydantic import Field

from datenstrecke.connections.types.fields import Multiline
from datenstrecke.connections.types.file_format import Storage
from datenstrecke.connections.types.files import BaseFileConnection


class Gcs(BaseFileConnection):
    """Google Cloud Storage."""

    secrets: ClassVar[tuple[str, ...]] = ("service_account_key",)
    tuning: ClassVar[tuple[str, ...]] = ("bucket",)
    type: Literal["gcs"] = "gcs"
    bucket: str = Field(description="Bucket, with an optional prefix")
    service_account_key: Multiline = Field(default="", description="The JSON key. Empty uses the machine's credentials")

    def base(self) -> str:
        return f"gs://{self.bucket}"

    def storage(self) -> Storage:
        key = self.service_account_key
        return Storage({"google_service_account_key": key}, {"token": json.loads(key)}) if key else Storage()
