from typing import ClassVar, Literal

from pydantic import Field

from datenstrecke.connections.types.file_format import Storage
from datenstrecke.connections.types.files import BaseFileConnection, given


class S3(BaseFileConnection):
    """Amazon S3, or any store that speaks its protocol."""

    secrets: ClassVar[tuple[str, ...]] = ("secret_access_key",)
    tuning: ClassVar[tuple[str, ...]] = ("bucket", "access_key_id")
    type: Literal["s3"] = "s3"
    bucket: str = Field(description="Bucket, with an optional prefix such as lake/raw")
    region: str = ""
    endpoint_url: str = Field(default="", description="Only for stores other than AWS")
    access_key_id: str = Field(default="", description="Empty uses the credentials of the machine")
    secret_access_key: str = ""

    def base(self) -> str:
        return f"s3://{self.bucket}"

    def identity(self) -> str:
        return f"{self.endpoint_url}|{self.base()}"

    def storage(self) -> Storage:
        return Storage(
            # None, unlike an empty mapping, makes Polars look for the credentials of the machine.
            polars=given(
                aws_access_key_id=self.access_key_id,
                aws_secret_access_key=self.secret_access_key,
                aws_region=self.region,
                aws_endpoint_url=self.endpoint_url,
            )
            or None,
            fsspec={
                **given(key=self.access_key_id, secret=self.secret_access_key),
                "client_kwargs": given(region_name=self.region, endpoint_url=self.endpoint_url),
            },
        )
