from typing import Any, ClassVar, Literal

from pydantic import Field

from datenstrecke.engine.connections.files import FileConnection


class S3(FileConnection):
    """Amazon S3, or any store that speaks its protocol."""

    secrets: ClassVar[tuple[str, ...]] = ("secret_access_key",)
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

    def storage(self) -> dict[str, Any]:
        polars = {
            "aws_access_key_id": self.access_key_id,
            "aws_secret_access_key": self.secret_access_key,
            "aws_region": self.region,
            "aws_endpoint_url": self.endpoint_url,
        }
        client = {"region_name": self.region, "endpoint_url": self.endpoint_url}
        files = {"key": self.access_key_id, "secret": self.secret_access_key}
        given = {key: value for key, value in files.items() if value}
        return {
            "polars": {key: value for key, value in polars.items() if value},
            "fsspec": {**given, "client_kwargs": {key: value for key, value in client.items() if value}},
        }
